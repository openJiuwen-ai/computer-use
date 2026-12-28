# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Developer-only adapter for model replies and tool receipts."""

import json
from time import perf_counter
from uuid import uuid4


def _attachment(value):
    # Image bytes are already in the observation stream. Do not duplicate large base64 payloads in the text pane.
    if isinstance(value, dict):
        if value.get("type") in {"image", "image_url", "audio"}:
            return {k: v for k, v in value.items() if k not in {"data", "image_url", "audio"}}
        return {k: _attachment(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_attachment(v) for v in value]
    return value


class Trace:
    """Call ids, not completion order, determine which round receives each receipt."""

    def __init__(self, send):
        self.send = send
        self.origin = perf_counter()
        self.calls = {}
        self.round = 0
        self.log = None
        self.task = 0
        # Other trace consumers (including replay and evaluation) never opt in.
        self.reasoning_filter = None

    def reset(self, task=0):
        self.origin = perf_counter()
        self.calls.clear()
        self.round = 0
        self.task = task
        self.record("task_start")

    def finish_task(self, status):
        if self.task:
            self.record("task_end", status=status)
            self.task = 0

    def record(self, kind, *, number=None, **data):
        """Local-only detail. Do not send model inputs or images to the renderer."""
        if self.log:
            self.log.record(
                kind,
                {
                    "task": self.task,
                    "round": self.round if number is None else number,
                    "atMs": (perf_counter() - self.origin) * 1000,
                    **data,
                },
            )

    def emit(self, kind, value, *, key="", name="", number=None, **usage):
        at_ms = (perf_counter() - self.origin) * 1000
        if self.log:
            self.record(kind, number=number, atMs=at_ms, callId=key, name=name, value=value, **usage)
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
        self.send(
            {
                "type": "trace",
                "round": number or self.round,
                "kind": kind,
                "atMs": at_ms,
                "text": text,
                "callId": key,
                "name": name,
                **usage,
            }
        )

    def model_start(self, number):
        self.emit("model_start", "", number=number)

    def tool_start(self, key):
        pair = self.calls.get(key)
        if pair:
            self.emit("tool_start", "", key=key, name=pair[1], number=pair[0])

    def response(self, number, text, calls, *, reasoning=None, partial=False, **usage):
        self.round = number
        if self.reasoning_filter and isinstance(reasoning, str) and reasoning.strip():
            self.emit("reasoning", self.reasoning_filter(reasoning), number=number, partial=partial)
        self.emit("output", text if isinstance(text, str) else "", **usage)
        for call in calls:
            key = getattr(call, "call_id", None) or getattr(call, "id", None) or uuid4().hex
            self.call(number, key, call.name, call.arguments)

    def call(self, number, key, name, arguments):
        self.calls[key] = (number, name)
        self.emit("call", arguments, key=key, name=name, number=number)

    def receipt(self, key, value, kind="result"):
        pair = self.calls.pop(key, None)
        if pair:
            self.emit(kind, _attachment(value), key=key, name=pair[1], number=pair[0])


def ordinary_trace(send):
    # Import only for ordinary developer sessions. The realtime client has no Harness dependency.
    from openjiuwen.core.single_agent.rail.base import AgentRail

    class PanelRail(AgentRail):
        async def before_model_call(self, ctx):
            trace.model_start(trace.round + 1)

        async def after_model_call(self, ctx):
            reply = ctx.inputs.response
            usage = getattr(reply, "usage_metadata", None) or {}
            tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
            trace.response(
                trace.round + 1,
                getattr(reply, "content", ""),
                getattr(reply, "tool_calls", ()) or (),
                reasoning=getattr(reply, "reasoning_content", None),
                partial=getattr(reply, "finish_reason", None) in ("length", "content_filter"),
                **({"tokens": tokens} if isinstance(tokens, int) else {}),
            )

        @staticmethod
        def _key(inputs):
            key = getattr(inputs.tool_call, "id", None)
            return key or next((k for k, (_, name) in trace.calls.items() if name == inputs.tool_name), None)

        async def before_tool_call(self, ctx):
            trace.tool_start(self._key(ctx.inputs))

        async def after_tool_call(self, ctx):
            inputs = ctx.inputs
            key = self._key(inputs)
            data = getattr(inputs.tool_result, "data", None)
            result = data.get("mcp_result") if isinstance(data, dict) else None
            if result is None:
                result = getattr(inputs.tool_msg, "content", None)
            trace.receipt(key, result, "error" if getattr(inputs.tool_result, "error", None) else "result")

    trace = Trace(send)
    return trace, PanelRail()
