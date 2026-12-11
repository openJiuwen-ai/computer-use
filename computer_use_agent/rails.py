# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Desktop startup, context and failure guidance adapted from agent-core."""

from computer_use.errors import confirmed_no_requested_input
from openjiuwen.core.single_agent.rail.base import AgentRail, ToolCallInputs

from .history import compact_observations, compact_screenshots, remember_observations

_ADVISE_AFTER = 3


class ComputerUseRail(AgentRail):
    """Retain desktop evidence and guide recovery from actual SDK results."""

    def __init__(self, toolkit):
        super().__init__()
        self._toolkit = toolkit
        self._image_scopes = {}
        self._no_effect_failures = {}

    async def before_invoke(self, ctx):
        self._no_effect_failures.clear()
        await self._toolkit.check_desktop()

    async def after_tool_call(self, ctx):
        inputs = ctx.inputs
        if not isinstance(inputs, ToolCallInputs):
            return
        if inputs.tool_name != "computer_use":
            self._no_effect_failures.clear()
            return
        data = getattr(inputs.tool_result, "data", None)
        if not isinstance(data, dict):
            self._no_effect_failures.clear()
            return
        for item in data.get("multimodal", ()):
            scope = item.get("observation_scope")
            if scope:
                label = f"Image loaded from {item['source']}: {item['source_path']}"
                self._image_scopes[label] = (scope, item["data_url"])

        raw = data.get("mcp_result")
        metadata = raw.get("_meta", {}).get("computer-use", {}) if isinstance(raw, dict) else {}
        note = self._failure_advisory(data.get("execution_progress") or {}, metadata)
        if note and inputs.tool_msg is not None and isinstance(inputs.tool_msg.content, str):
            inputs.tool_msg.content += "\n\n" + note
        if isinstance(raw, dict):
            remember_observations(inputs.tool_msg, raw)

    def _failure_advisory(self, progress, metadata=None):
        metadata = metadata or {}
        failure = progress.get("failure") or {}
        if progress.get("completion") == "unknown" or failure.get("effect") in ("possible", "partial"):
            self._no_effect_failures.clear()
            return "Observe the affected state before retrying. This call may already have changed it."
        # Final MCP receipts retain impact; the recovery summary does not.
        receipts = list(metadata.get("receipts", progress.get("receipts", ())))
        if failure.get("receipt"):
            receipts.append({**failure["receipt"], "impact": metadata.get("failure", {}).get("impact")})
        if any(
            isinstance(receipt, dict)
            and (
                receipt.get("status") == "dispatched"
                or receipt.get("status") == "verified" and not confirmed_no_requested_input(receipt.get("impact"))
            )
            for receipt in receipts
        ):
            # Successful action evidence resets unless the SDK confirms no input.
            self._no_effect_failures.clear()
            return None
        finished_with_error = progress.get("completion") == "finished" and progress.get("isError")
        code, target = failure.get("code"), failure.get("target")
        no_effect_failure = finished_with_error and failure.get("effect") == "none"
        identified_failure = isinstance(code, str) and isinstance(target, str) and target not in ("", "request")
        if no_effect_failure and identified_failure:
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

    async def before_model_call(self, ctx):
        if ctx.context is None:
            return
        messages = list(ctx.context.get_messages())
        changed = compact_observations(messages)
        if self._image_scopes:
            self._image_scopes, images_changed = compact_screenshots(messages, self._image_scopes)
            changed |= images_changed
        if changed:
            ctx.context.set_messages(messages)
