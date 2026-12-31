# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Desktop startup, context and failure guidance adapted from agent-core."""

import json
import logging
import re

from computer_use.frames.output import image_version
from computer_use.protocol.primitives import is_exact_type
from openjiuwen.core.foundation.llm import UserMessage
from openjiuwen.core.single_agent.rail.base import AgentRail, ModelCallInputs, ToolCallInputs

from .connection import turn_updates
from .diagnosis import diagnose
from .history import (
    MAX_TOOL_CHARS,
    ScopedImage,
    compact_observations,
    compact_screenshots,
    compact_superseded_observations,
    compact_transient_screenshots,
    remember_observations,
    remember_route,
    tree_evidence,
    trim_tool_text,
)
from .outcome import execution_facts, user_stopped
from .state import TaskState, publish_state

_ADVISE_AFTER = 3
# A still image alone cannot establish whether a dispatched action took effect.
_STILL_ON = (1, 4, 8)
_STILL_MARKER = (
    "Still frame: this window's pixels match the previous capture. "
    "This does not establish that the action had no effect. "
    "Check the receipt, the control's state and related windows before deciding what to do next.\n"
)
# Image payloads are billed per tile, not per base64 character, so they must be
# counted apart from text or the estimate is off by two orders of magnitude.
_IMAGE_TOKENS = 1600
# Mutating earlier large text trees on every model call invalidates the
# provider's prefix KV cache across 20k-50k token accessibility snapshots. Keep
# historical text trees append-only until estimated context crosses this rolling
# watermark, while deduplicating multi-megabyte window screenshots per scope.
# Delivery already shortens a reply the script narrowed, so the next turn sees
# that shorter text without rewriting the prefix that was already sent.
COMPACT_TOKEN_WATERMARK = 96_000
_LOG = logging.getLogger(__name__)


def _content_size(content):
    """Return (text chars, image count) for a message body of either shape."""
    if isinstance(content, str):
        return len(content), 0
    chars = images = 0
    if isinstance(content, (list, tuple)):
        for block in content:
            if not isinstance(block, dict):
                chars += len(str(block))
                continue
            kind = block.get("type")
            if kind == "text":
                chars += len(block.get("text") or "")
            elif kind == "image_url":
                images += 1
            else:
                chars += len(json.dumps(block, ensure_ascii=False, default=str))
    return chars, images


def _context_watermark(messages):
    """Estimate what the next model call will actually carry."""
    chars = images = tool_chars = 0
    for message in messages:
        size, count = _content_size(getattr(message, "content", ""))
        chars += size
        images += count
        if getattr(message, "role", "") == "tool":
            tool_chars += size
    # Mixed English UI trees with CJK titles sit near 3.5 characters per token.
    return {
        "msgs": len(messages),
        "chars": chars,
        "tool_chars": tool_chars,
        "images": images,
        "est_tokens": int(chars / 3.5 + images * _IMAGE_TOKENS),
    }


def _should_compact_trees(messages) -> bool:
    """Only rewrite earlier large text trees when the soft context watermark is crossed."""
    mark = _context_watermark(messages)
    return mark["est_tokens"] >= COMPACT_TOKEN_WATERMARK or mark["tool_chars"] > MAX_TOOL_CHARS


class ComputerUseRail(AgentRail):
    """Retain desktop evidence and guide recovery from actual SDK results."""

    def __init__(self, toolkit, *, images=None):
        super().__init__()
        self._toolkit = toolkit
        self._images = images
        self._image_scopes = {}
        self._required_trees = set()
        self._no_effect_failures = {}
        self._frame_versions = {}
        self._still_streak = {}
        self._pending_window = None
        self._model_calls = 0
        self._state = TaskState()

    def _clear_advisories(self):
        self._no_effect_failures.clear()
        self._frame_versions.clear()
        self._still_streak.clear()
        self._pending_window = None

    async def before_invoke(self, ctx):
        self._clear_advisories()
        query = getattr(getattr(ctx, "inputs", None), "query", None)
        if isinstance(query, str):
            self._state.set_task(query)
        await self._toolkit.check_desktop()

    async def after_tool_call(self, ctx):
        inputs = ctx.inputs
        if not isinstance(inputs, ToolCallInputs):
            return
        if self._images:
            self._images.after_tool()
        if inputs.tool_name == "route_task":
            remember_route(inputs.tool_msg, getattr(inputs.tool_result, "data", None))
            if inputs.tool_msg is not None:
                self._required_trees.update(tree_evidence((inputs.tool_msg,)))
        data = getattr(inputs.tool_result, "data", None)
        if inputs.tool_name == "browser_action" and isinstance(data, dict):
            self._state.observe_browser(inputs.tool_args, data.get("receipt"))
        if inputs.tool_name not in ("computer_use", "computer_use_reset"):
            self._pending_window = None
            self._no_effect_failures.clear()
            return
        if not isinstance(data, dict):
            self._no_effect_failures.clear()
            return
        for item in data.get("multimodal", ()):
            scope = item.get("observation_scope")
            if scope:
                label = f"Image loaded from {item['source']}: {item['source_path']}"
                self._image_scopes[label] = ScopedImage(scope, item["data_url"], item.get("superseded") is True)

        raw = data.get("mcp_result")
        stopped = user_stopped(data)
        if stopped or inputs.tool_name == "computer_use_reset":
            # A reset may carry an earlier script's receipts. It isn't a new
            # failed input. A user stop also supersedes every retry advisory.
            self._clear_advisories()
            if isinstance(raw, dict):
                remember_observations(inputs.tool_msg, raw, stopped=stopped, display_blocks=data.get("display_blocks"))
            return
        facts = execution_facts(data)
        note = self._failure_advisory(facts)
        # Providers with a compact result have already rendered the guidance.
        if not note and isinstance(raw, dict) and "content" in raw:
            args = inputs.tool_args if isinstance(inputs.tool_args, dict) else {}
            note = diagnose(args.get("code", ""), facts, raw).advice
        if note and inputs.tool_msg is not None and isinstance(inputs.tool_msg.content, str):
            inputs.tool_msg.content += "\n\n" + note
        still = self._frame_advisory(data)
        if still and self._toolkit is not None:
            self._toolkit.emit("desktop_recovery", {"reason": "still_frame"})
        if still and inputs.tool_msg is not None and isinstance(inputs.tool_msg.content, str):
            inputs.tool_msg.content += "\n\n" + still
        if isinstance(raw, dict):
            remember_observations(inputs.tool_msg, raw, display_blocks=data.get("display_blocks"))
            if inputs.tool_msg is not None:
                self._required_trees.update(tree_evidence((inputs.tool_msg,)))
        content = inputs.tool_msg.content if inputs.tool_msg is not None else ""
        self._state.observe_tool(content if isinstance(content, str) else "", facts.receipts)

    def _frame_advisory(self, data):
        """Report unchanged pixels without contradicting the action receipt.

        A save or a change elsewhere can leave this window visually unchanged.
        Only frames captured after a specific action are judged, and only against
        that action's own receipt — an unrelated window's still pixels must not
        contradict a verified change elsewhere in the same call.
        """
        progress = data.get("execution_progress") or {}
        if progress.get("stopReason") == "user_stopped":
            return None
        raw = data.get("mcp_result")
        metadata = raw.get("_meta", {}).get("computer-use", {}) if isinstance(raw, dict) else {}
        full = metadata.get("receipts") or ()
        # Progress retains only the last eight receipts. Captions use absolute
        # action numbers even after the first receipts have fallen out.
        receipts = {
            item.get("number", position): item
            for position, item in enumerate(progress.get("receipts") or (), 1)
            if isinstance(item, dict)
        }
        # A window click can return only a tree. Compare its very next standalone
        # read against the same capture scope if it names the clicked window.
        pending = self._pending_window
        self._pending_window = None
        if len(receipts) == 1 and not data.get("multimodal") and not progress.get("isError"):
            single = next(iter(receipts.values()))
            if single.get("status") == "dispatched" and single.get("intent") == "click":
                window = re.fullmatch(r"Window (\d+)", str(single.get("target")))
                if window:
                    self._pending_window = window.group(1)
        repeated = False
        for item in data.get("multimodal", ()):
            scope, url = item.get("observation_scope"), item.get("data_url")
            has_scope = isinstance(scope, str) and bool(scope)
            has_url = isinstance(url, str) and bool(url)
            if not has_scope or not has_url or item.get("superseded") is True:
                continue
            version = image_version(url.encode("utf-8", "ignore"))
            before = self._frame_versions.get(scope)
            self._frame_versions[scope] = version
            if before is None:
                continue
            # Only structured metadata binds a frame to an action. OCR can contain action-like text.
            action = item.get("captured_after_action")
            if action is None:
                if pending is None or receipts:
                    continue
                if progress.get("completion") != "finished" or progress.get("isError"):
                    continue
                path = str(item.get("source_path") or "")
                refs = re.search(r"^Window references?: (\d+(?:, \d+)*)$", path, re.MULTILINE)
                if not refs or pending not in refs.group(1).split(", "):
                    continue
            elif is_exact_type(action, int) and action > 0:
                receipt = receipts.get(action)
                if receipt is None and len(full) == progress.get("receiptCount") and action <= len(full):
                    receipt = full[action - 1]
                if not isinstance(receipt, dict) or receipt.get("status") not in ("dispatched", "verified"):
                    continue
            else:
                continue
            if before == version:
                streak = self._still_streak.get(scope, 0) + 1
                self._still_streak[scope] = streak
                repeated = repeated or streak in _STILL_ON
            else:
                self._still_streak.pop(scope, None)
        return _STILL_MARKER if repeated else None

    def _failure_advisory(self, facts):
        progress = facts.progress
        if progress.get("stopReason") == "user_stopped":
            self._no_effect_failures.clear()
            return None
        failure = facts.failure
        if facts.failed_with_possible_input:
            self._no_effect_failures.clear()
            return "Observe the affected state before retrying. This call may already have changed it."
        if facts.has_input or facts.unconfirmed:
            # An earlier native post may have no SDK receipt when the reply was lost.
            self._no_effect_failures.clear()
            return None
        code, target = failure.get("code"), failure.get("target")
        identified_failure = isinstance(code, str) and isinstance(target, str) and target not in ("", "request")
        if facts.failed_without_input and identified_failure:
            # Script edits, printed text and reads alone do not establish input progress.
            identity = (code, target)
            count = self._no_effect_failures.get(identity, 0) + 1
            self._no_effect_failures[identity] = count
            if count % _ADVISE_AFTER == 0:
                return (
                    f"SDK-reported target {target!r} returned the same no-effect failure {count} times ({code}) "
                    "without intervening action progress. "
                    "Use the available evidence to change the approach before retrying."
                )
        return None

    def _check_tree_baselines(self, messages):
        # Only track trees since the last invalidation. Further pruning of
        # older history must not force subsequent reads back to full trees.
        if self._required_trees and not self._required_trees.issubset(tree_evidence(messages)):
            self._toolkit.connection.require_full_tree()
            self._required_trees.clear()

    async def after_model_call(self, ctx):
        # The final request may omit trees that survived before_model_call.
        # Check it before the model's next tool call can consume a stale diff.
        if isinstance(ctx.inputs, ModelCallInputs):
            self._check_tree_baselines(ctx.inputs.messages)
            if self._images and ctx.inputs.response is not None:
                self._images.sent()

    async def before_model_call(self, ctx):
        if ctx.context is None:
            self._check_tree_baselines(())
            return
        if self._images:
            await self._images.prepare(ctx.context)
        messages = list(ctx.context.get_messages())
        if not self._state.task:
            for message in messages:
                content = getattr(message, "content", None)
                if getattr(message, "role", "") == "user" and isinstance(content, str) and content.strip():
                    self._state.set_task(content)
                    break
        changed = compact_observations(messages)
        if _should_compact_trees(messages):
            changed |= compact_superseded_observations(messages)
        # Keep only the latest capture per scope and drop closed-window/tooltip
        # frames each turn so multi-megabyte PNG payloads never accumulate on the
        # wire while large accessibility trees stay append-only for prefix caching.
        changed |= compact_transient_screenshots(messages)
        self._image_scopes, images_changed = compact_screenshots(messages, self._image_scopes)
        changed |= images_changed
        # Enforce the hard text cap and mark any producer gaps if an external
        # compressor dropped an earlier baseline; no-op below MAX_TOOL_CHARS.
        changed |= trim_tool_text(messages)
        updates = turn_updates.get()
        if updates is not None and updates.held:
            await updates.wait_ready()
        latest = updates.take() if updates is not None else ""
        if latest:
            self._state.set_task(latest)
        changed |= publish_state(messages, self._state)
        if latest:
            messages.append(UserMessage(content=latest))
        if changed or latest:
            ctx.context.set_messages(messages)
        self._check_tree_baselines(messages)
        self._model_calls += 1
        # One short line per model call: the only way to tell a run that is
        # merely slow from one that is about to hit the 262k window.  Keeping it
        # in stderr also puts it in agent.log, which the host already copies back
        # even when the trajectory file is too large to fetch.
        mark = _context_watermark(messages)
        _LOG.info(
            "[ctx] call=%s msgs=%s chars=%s tool_chars=%s images=%s est_tokens=%s",
            self._model_calls,
            mark["msgs"],
            mark["chars"],
            mark["tool_chars"],
            mark["images"],
            mark["est_tokens"],
        )
