# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Preserve input effect evidence in the text delivered to the model.

Use the current execution's failures and receipts when available. Text
extracted from controls, user output, and recovery notices can contain
the same words as an input diagnostic.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from computer_use.errors import confirmed_no_requested_input
from computer_use.protocol.primitives import is_exact_type
from computer_use_mcp.progress import aggregate_posts, post_notice, unconfirmed_posts
from computer_use_mcp.receipts import input_refusal

_UNCONFIRMED = "unconfirmed"
_NONE = "none"

_EFFECT = re.compile(r"^Effect:\s*(none|possible|partial)\b", re.MULTILINE)
_RECEIPT = re.compile(r"^Action \[(dispatched|unknown|uncertain)\b", re.MULTILINE)
_DIAGNOSTIC = re.compile(
    r"^ComputerUseError: (?:[^\n]*?\[[^\n]*\]: )?([^\n]+)\nEffect: (?:none|possible)\b", re.MULTILINE
)

MARKER = (
    "OUTCOME: unconfirmed by the receipt alone. Input may already have been delivered. "
    "Check the returned observation first. Read the target only if evidence is missing. "
    "Never repeat this action to test delivery. A toggle counts once. A second click undoes the first.\n\n"
)

SCOPE_MARKER = (
    "SCOPE: this point did not reach the app: it lies outside the captured window scope. "
    "Read the intended window again and select a point within that capture. The same "
    "coordinates against the same frame cannot land.\n\n"
)

UNSENT_MARKER = (
    "NOT SENT: the requested click could not reach the control. Preparation may have moved the viewport. "
    "Read the window, scroll the relevant list into view if necessary, and check the current state. "
    "The old handle may be stale.\n\n"
)

LAST_STEP_UNSENT_MARKER = (
    "NOT SENT (last step only): the requested click could not reach the control. "
    "Check the effects of earlier steps before repeating them. "
    "Read the current window and scroll the relevant list into view if necessary.\n\n"
)

INPUT_UNSENT_MARKER = (
    "NOT SENT. The requested input was not dispatched. Check the reported cause and any preparation effects. "
    "Earlier action receipts still apply.\n\n"
)


def _posted_annotation(progress):
    # A reset already reports pending steps. A script can catch a lost
    # native reply and finish normally while the input remains unconfirmed.
    if progress.get("completion") != "finished":
        return ""
    posted = post_notice(unconfirmed_posts(progress), aggregate=True)
    return f"{posted} Do not replay.\n\n" if posted else ""


def strip_annotation(text: str, progress=None) -> str:
    """Remove only exact agent-owned prefixes when matching original tool evidence."""
    for marker in (MARKER, SCOPE_MARKER, UNSENT_MARKER, LAST_STEP_UNSENT_MARKER, INPUT_UNSENT_MARKER):
        if text.startswith(marker):
            text = text[len(marker):]
            break
    return text.removeprefix(_posted_annotation(progress or {}))


def _receipts(progress: Mapping[str, Any] | None) -> tuple[dict, ...]:
    if not isinstance(progress, Mapping):
        return ()
    items = progress.get("receipts")
    if not isinstance(items, list):
        return ()
    return tuple(item for item in items if isinstance(item, dict))


def _prior_dispatch(progress: Mapping[str, Any] | None) -> bool:
    if progress:
        for key in ("dispatchCount", "verifiedCount"):
            count = progress.get(key)
            if is_exact_type(count, int) and count > 0:
                return True
        if unconfirmed_posts(progress):
            return True
    return any(str(item.get("status") or "") in ("dispatched", "verified") for item in _receipts(progress))


def _legacy_refusal(text):
    diagnostic = _DIAGNOSTIC.search(text)
    return input_refusal(diagnostic[1]) if diagnostic else None


def effect_of(text: str) -> str | None:
    """Classify an older text-only tool result."""
    if not isinstance(text, str) or not text:
        return None
    if _RECEIPT.search(text):
        return _UNCONFIRMED
    effects = set(_EFFECT.findall(text))
    # Preparation (e.g. scrolling or focusing) can change the interface
    # independently of the requested input. The marker describes dispatch.
    if effects & {"possible", "partial"}:
        return _UNCONFIRMED
    return _NONE if effects else None


def _refusal_marker(reason, prior_dispatch):
    if reason == "outsideViewport":
        return LAST_STEP_UNSENT_MARKER if prior_dispatch else UNSENT_MARKER
    if reason == "outsideCapture":
        return SCOPE_MARKER
    if reason == "notDispatched":
        return INPUT_UNSENT_MARKER
    return ""


def _legacy_marker(text, prior_dispatch):
    if not isinstance(text, str) or not text:
        return ""
    return _refusal_marker(_legacy_refusal(text), prior_dispatch) or (
        MARKER if effect_of(text) == _UNCONFIRMED else ""
    )


def _prefix(text, marker):
    return marker + text if isinstance(text, str) and text and not text.startswith(marker) else text


def annotate(text: str, *, prior_dispatch: bool = False) -> str:
    """Annotate the standalone text supplied by an older host."""
    return _prefix(text, _legacy_marker(text, prior_dispatch))


def _mcp_marker(raw, progress, prior_dispatch):
    metadata = (raw.get("_meta") or {}).get("computer-use") or {}
    failure = metadata.get("failure") or progress.get("failure") or {}
    refusal = _refusal_marker(failure.get("inputRefusal"), prior_dispatch or _prior_dispatch(metadata))
    if refusal:
        return refusal
    if failure.get("effect") in ("possible", "partial") or progress.get("dispatchCount"):
        return MARKER
    for item in (*_receipts(metadata), *_receipts(progress), failure.get("receipt") or {}):
        if item.get("status") in ("dispatched", "uncertain", "unknown"):
            return MARKER
    if "receiptCount" in progress or "receipts" in metadata or "receipts" in progress:
        return ""
    # Older MCP hosts supplied a separate terminal error or numbered Action
    # block. Never search the concatenated UI, stdout or recovery notices.
    blocks = [
        item["text"] for item in (raw.get("content") or ())
        if isinstance(item, Mapping) and item.get("type") == "text" and isinstance(item.get("text"), str)
    ]
    if raw.get("isError") and blocks and blocks[-1].startswith("ComputerUseError: "):
        return _legacy_marker(blocks[-1], prior_dispatch)
    if progress and any(re.match(r"Action \[(?:dispatched|uncertain|unknown)\]: #\d+", body) for body in blocks):
        return MARKER
    return ""


def has_input_receipt(progress, metadata):
    """A later failure cannot erase a successful action in the same script."""
    # Final MCP receipts retain impact. Recovery summaries do not.
    receipts = list(metadata.get("receipts", progress.get("receipts", ())))
    if progress.get("dispatchCount") or progress.get("verifiedCount", 0) > len(receipts):
        return True
    failure = metadata.get("failure") or progress.get("failure") or {}
    if failure.get("receipt"):
        receipts.append({**failure["receipt"], "impact": failure.get("impact")})
    return any(
        isinstance(receipt, dict)
        and (
            receipt.get("status") == "dispatched"
            or receipt.get("status") == "verified" and not confirmed_no_requested_input(receipt.get("impact"))
        )
        for receipt in receipts
    )


def unconfirmed_input(result: Mapping[str, Any]) -> bool:
    """Use the same receipt evidence for the terminal's status line."""
    body = result.get("content")
    if isinstance(body, str):
        return effect_of(body) == _UNCONFIRMED
    metadata = (result.get("_meta") or {}).get("computer-use") or {}
    progress = metadata.get("progress") or {}
    return bool(progress.get("dispatchCount") or unconfirmed_posts(progress)) or (
        _mcp_marker(result, progress, False) == MARKER
    )


def _reports(data):
    return (
        data.get("execution_progress") or {},
        data.get("interrupted_progress") or {},
        *(data.get("earlier_interrupted_progress") or ()),
    )


def user_stopped(data):
    # The turn rejected the next script before it received any execution ID.
    metadata = ((data.get("mcp_result") or {}).get("_meta") or {}).get("computer-use") or {}
    if metadata.get("scriptDispatched") is False and metadata.get("stopReason") == "user_stopped":
        return True
    if data.get("previous_turn_stop"):
        return (data.get("execution_progress") or {}).get("stopReason") == "user_stopped"
    omitted = data.get("omitted_interruptions") or {}
    return bool(omitted.get("userStopped")) or any(item.get("stopReason") == "user_stopped" for item in _reports(data))


def annotate_result(data: Mapping[str, Any], error: Any) -> tuple[dict, Any]:
    """Determine the marker from the current execution before annotating the output."""
    progress = data.get("execution_progress") or {}
    omitted = data.get("omitted_interruptions") or {}
    if user_stopped(data):
        return dict(data), error
    prior_dispatch = (
        _prior_dispatch(omitted)
        or bool(aggregate_posts(omitted))
        or any(_prior_dispatch(item) for item in _reports(data))
    )
    content = data.get("content")
    raw = data.get("mcp_result")
    if isinstance(raw, Mapping):
        marker = _mcp_marker(raw, progress, prior_dispatch)
        posted = _posted_annotation(progress)
        if posted:
            marker = posted if marker == MARKER else marker + posted
    elif progress.get("completion") == "finished" and not progress.get("isError") and not progress.get("failure"):
        # A successful read can contain a verbatim error from another application.
        dispatched = progress.get("dispatchCount") or any(
            item.get("status") == "dispatched" for item in _receipts(progress)
        )
        marker = MARKER if dispatched else ""
    else:
        failure = progress.get("failure") or {}
        receipt = failure.get("receipt") or {}
        if receipt.get("status") in ("dispatched", "verified") or failure.get("effect") == "partial":
            marker = MARKER
        elif failure.get("impact"):
            marker = _mcp_marker({}, progress, prior_dispatch)
        else:
            marker = _legacy_marker(error, prior_dispatch) or _legacy_marker(content, prior_dispatch)
    if not marker:
        return dict(data), error
    marked = _prefix(content, marker)
    if error or not raw or raw.get("isError"):
        error = _prefix(error, marker) if error else marked
    return {**data, "content": marked}, error
