"""Use the repository's DeepSeek SSE transport and timing. Secrets stay in memory."""

import asyncio
import json
from functools import partial

from . import DEFAULT_FAST_EFFORT, FAST_EFFORTS
from .common import pack
from .fast_summary import SUMMARY_LIMIT
from .images import image_usage
from .native import Native, merge
from .wire import Trace, completion


class DesktopTrace(Trace):
    """Give the live Chat body priority over background file uploads."""

    async def _headers(self, request, meta):
        fast = meta["role"] == "consider"

        async def timing(event, info):
            if event.endswith(".send_request_body.started"):
                meta["body_start"] = self.now()
            elif event.endswith(".send_request_body.complete"):
                meta["body_sent"] = self.now()
                if fast:
                    self.fast_sent.set()

        request.extensions["trace"] = timing
        if fast:
            self.fast_sent.clear()
        try:
            return await super()._headers(request, meta)
        finally:
            # Some transports do not expose httpcore trace events.
            if fast:
                self.fast_sent.set()


def compose(role, parts, images, limit, prefix, *, fast_effort=DEFAULT_FAST_EFFORT):
    request = json.loads(next(p.text for p in parts if p.label == "inputs"))
    payload = completion(role, request["messages"], limit)
    if role == "consider" and fast_effort != "off":
        payload.pop("temperature", None)
        payload.update(thinking={"type": "enabled"}, reasoning_effort=fast_effort)
    if limit is None:
        payload.pop("max_tokens", None)
    if request["tools"]:
        payload["tools"] = request["tools"]
    if role == "consider" and request.get("stop"):
        payload["stop"] = request["stop"]
    return pack(payload).encode()


class MainTransport(Native):
    """Only the single main loop can issue native calls. Workers use a text channel."""

    def __init__(self, trace):
        super().__init__(trace)
        self.sources = ()

    def attach(self, wire, call):
        body = json.loads(wire)
        prior = [m for m in body["messages"] if m["role"] == "assistant"]
        for m, source in zip(prior, self.sources, strict=True):
            if m != self.trace.log["calls"][source]["native_message"]:
                raise ValueError("Main conversation source mismatch")
            m["reasoning_content"] = self.memory[source]
        call["private_sources"] = self.sources
        self.thoughts.set([])
        call["native_deltas"] = []
        return pack(body).encode()

    def finish(self, call):
        call["provider_finish"] = call["finish"]
        if call["finish"] not in ("tool_calls", "stop"):
            return
        message = call["native_message"] = merge(call["native_deltas"])
        text = message["content"] or pack(message.get("tool_calls", []))
        self.memory[call["id"]] = "".join(self.thoughts.get())
        call["finish"] = "stop"
        call["pieces"].append(self.trace.record("text", text, call=call["id"]))


def new_trace(http, goal, *, fast_effort=DEFAULT_FAST_EFFORT):
    if fast_effort not in FAST_EFFORTS:
        raise ValueError("Unknown Fast reasoning effort")
    build = partial(compose, fast_effort=fast_effort)
    trace = DesktopTrace(http, goal, compose=build, keep_requests=True, ordered=True)
    trace.fast_sent = asyncio.Event()
    trace.fast_sent.set()
    trace.log["fast_effort"] = fast_effort
    # One reconnect before response headers only. Never replay a stream or device action.
    trace.recover_headers = True
    trace.native = MainTransport(trace)
    return trace


async def generate(trace, journal, decision, publish=None):
    actor = decision.actor
    role = {"main": "strategy", "fast": "consider"}.get(actor, "solve")
    payload = decision.inputs()
    rid = trace.record("inputs", payload)
    cid = len(trace.log["calls"])
    if role == "strategy":
        trace.native.sources = decision.private_sources
    journal.add(
        actor,
        "request",
        call=cid,
        through=decision.cut,
        frame=decision.frame.seq,
        observed_ms=decision.frame.observed_ms,
    )
    try:
        limit = SUMMARY_LIMIT if actor == "summary" else None
        call = await trace.call(role, [("inputs", (rid,))], limit=limit, publish=publish)
        if call["finish"] != "stop":
            raise RuntimeError(f"Incomplete response ({call['finish']})")
        journal.add(actor, "response", call=cid, through=decision.cut)
        return call
    finally:
        if cid < len(trace.log["calls"]):
            trace.log["calls"][cid].update(
                actor=actor,
                through=decision.cut,
                frame=decision.frame.seq,
                observed_ms=decision.frame.observed_ms,
            )
            if decision.frame.image:
                trace.log["calls"][cid]["image_usage"] = image_usage(decision.messages)
            if archive := getattr(trace, "archive", None):
                archive.seal(cid)
