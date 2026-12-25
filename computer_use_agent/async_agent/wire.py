"""DeepSeek Chat Completions SSE stream with per-call metrics."""

import asyncio
import json
import time
from dataclasses import dataclass

import httpx

from .common import API, MODEL, digest

HIGH = {"solve", "strategy"}


@dataclass(frozen=True)
class Part:
    label: str
    text: str
    sources: tuple[int, ...]


def span(start, end):
    return round(end - start, 3) if start is not None and end is not None else None


def _count(value):
    return value if type(value) is int and value >= 0 else None


def counts(usage):
    usage = usage or {}
    prompt = _count(usage.get("prompt_tokens"))
    hit = _count(usage.get("prompt_cache_hit_tokens"))
    if hit is None:
        hit = _count((usage.get("prompt_tokens_details") or {}).get("cached_tokens"))
    miss = _count(usage.get("prompt_cache_miss_tokens"))
    derived = None
    if prompt is not None:
        if miss is None and hit is not None and hit <= prompt:
            miss, derived = prompt - hit, "miss"
        elif hit is None and miss is not None and miss <= prompt:
            hit, derived = prompt - miss, "hit"
    return {
        "prompt_tokens": prompt,
        "prompt_cache_hit_tokens": hit,
        "prompt_cache_miss_tokens": miss,
        "cache_derived": derived,
        "completion_tokens": _count(usage.get("completion_tokens")),
        "reasoning_tokens": _count((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")),
        "total_tokens": _count(usage.get("total_tokens")),
    }


def stream_stats(meta):
    """Offsets are measured from HTTP send, not the scheduler or the TCP connection."""
    start = meta.get("start")
    reason, text = meta.get("first_reason"), meta.get("first_text")
    first = min((t for t in (reason, text) if t is not None), default=None)
    return dict(
        **counts(meta.get("usage")),
        headers_ms=span(start, meta.get("headers")),
        first_sse_ms=span(start, meta.get("first_sse")),
        ttft_ms=span(start, first),
        first_reason_ms=span(start, reason),
        first_text_ms=span(start, text),
        last_delta_ms=span(start, meta.get("last_delta")),
        stream_ms=span(first, meta.get("last_delta")),
        tail_ms=span(meta.get("last_delta"), meta.get("end")),
        usage_ms=span(start, meta.get("usage_at")),
        request_ms=span(start, meta.get("end")),
        reasoning_chunks=meta.get("reasoning_chunks"),
        text_chunks=meta.get("text_chunks"),
    )


def completion(role, messages, limit):
    """Share transport parameters with projections that supply their own messages."""
    payload = {
        "model": MODEL,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_tokens": limit,
    }
    if role in HIGH:
        payload.update(thinking={"type": "enabled"}, reasoning_effort="high")
    else:
        payload.update(thinking={"type": "disabled"}, temperature=0)
    return payload


class Trace:
    def __init__(self, http, goal, *, compose, keep_requests=False, ordered=False):
        self.http = http
        self.compose = compose
        self.keep_requests = keep_requests
        self.zero = time.perf_counter_ns()
        self.log = {"records": [], "calls": [], "events": []}
        self.order = None
        if ordered:
            # One writer (the event loop). Ordering never depends on rounded clocks.
            self.order = self.log["order"] = []
        self.images = {}
        self.goal = self.record("goal", goal)
        self.log["utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def now(self):
        return round((time.perf_counter_ns() - self.zero) / 1e6, 3)

    def event(self, kind, **kw):
        self.log["events"].append(dict(at=self.now(), kind=kind, **kw))
        if self.order is not None:
            self.order.append(["event", len(self.log["events"]) - 1])

    def record(self, kind, text, *, image=None, call=None):
        records = self.log["records"]
        idx = len(records)
        r = {"at": self.now(), "kind": kind, "text": text}
        if image is not None:
            r["image"] = digest(image)
            self.images[idx] = image
        if call is not None:
            r["call"] = call
        records.append(r)
        if self.order is not None:
            self.order.append(["record", idx])
        return idx

    def text(self, ids):
        return "".join(self.log["records"][i]["text"] for i in ids)

    async def _headers(self, request, meta):
        return await self.http.send(request, stream=True)

    async def call(self, role, fields, *, limit, publish=None):
        fs = [Part(name, self.text(ids), tuple(ids)) for name, ids in fields]
        wire = self.compose(role, fs, (), limit, "")
        on_reasoning = None
        calls = self.log["calls"]
        cid = len(calls)
        m = {
            "id": cid,
            "role": role,
            "fields": {p.label: p.sources for p in fs},
            "frames": (),
            "continuation": (),
            "limit": limit,
            "request": digest(wire),
            "request_bytes": len(wire),
            "pieces": [],
            "start": self.now(),
            "reasoning_chunks": 0,
            "text_chunks": 0,
        }
        if self.keep_requests:
            # This is the reproducible public transcript. Never archive a reasoning delta.
            m["body"] = wire.decode("utf-8")
        native = getattr(self, "native", None) if role == "strategy" else None
        if native:
            wire = native.attach(wire, m)
            on_reasoning = native.thought
            m.update(
                public_request=m["request"],
                public_bytes=m["request_bytes"],
                request=digest(wire),
                request_bytes=len(wire),
            )
        calls.append(m)
        req = self.http.build_request("POST", API, content=wire, headers={"content-type": "application/json"})
        if req.content != wire:
            raise ValueError("wire changed")
        m["start"] = self.now()
        if self.order is not None:
            self.order.append(["open", cid])
        try:
            async with asyncio.timeout(65):
                for attempt in range(2):
                    try:
                        res = await self._headers(req, m) if attempt == 0 else await self.http.send(req, stream=True)
                        break
                    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError) as exc:
                        # This catch ends at receipt of the response headers. No
                        # SSE delta has been published and no tool could have
                        # run from this request. Do not retry the stream below.
                        if getattr(self, "recover_headers", False) and attempt == 0 and not m.get("header_retries"):
                            m.setdefault("header_retries", []).append(
                                {"at": self.now(), "cause": type(exc).__name__, "request": digest(req.content)}
                            )
                            continue
                        raise
                try:
                    m.update(headers=self.now(), status=res.status_code)
                    if self.order is not None:
                        self.order.append(["headers", cid])
                    if res.status_code != 200:
                        try:
                            err = json.loads(await res.aread())["error"]
                            m["code"] = err.get("code")
                        except (ValueError, TypeError, KeyError):
                            pass
                        raise RuntimeError(f"HTTP {res.status_code} {m.get('code')}")
                    async for line in res.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            break
                        if not raw:
                            continue
                        t = self.now()
                        m.setdefault("first_sse", t)
                        chunk = json.loads(raw)
                        if chunk.get("usage"):
                            m["usage"] = chunk["usage"]
                            m["usage_at"] = t
                        if chunk.get("model"):
                            m["model"] = chunk["model"]
                        for c in chunk.get("choices", []):
                            d = c.get("delta") or {}
                            if d.get("reasoning_content"):
                                m.setdefault("first_reason", t)
                                m["reasoning_chunks"] += 1
                                if self.order is not None:
                                    self.order.append(["thinking", cid, self.now()])
                                m["last_delta"] = t
                                if on_reasoning is not None:
                                    on_reasoning(d["reasoning_content"])
                            if native and ("tool_calls" in d or d.get("content")):
                                native.delta(m, d, t)
                            if not native and (s := d.get("content")):
                                m.setdefault("first_text", t)
                                m["text_chunks"] += 1
                                m["last_delta"] = t
                                i = self.record("text", s, call=cid)
                                m["pieces"].append(i)
                                if publish and publish(i, s) is True:
                                    # Buffered SSE lines need not yield to the device task.
                                    await asyncio.sleep(0)
                            if c.get("finish_reason"):
                                m["finish"] = c["finish_reason"]
                                if native:
                                    native.finish(m)
                                if self.order is not None:
                                    self.order.append(["finish", cid, self.now()])
                finally:
                    await res.aclose()
            if m.get("finish") not in ("stop", "length") or not m["pieces"]:
                raise RuntimeError(f"{role}: empty or incomplete public output ({m.get('finish')})")
            return m
        except BaseException as e:
            m["error"] = type(e).__name__
            raise
        finally:
            m["end"] = self.now()
            if self.order is not None:
                self.order.append(["close", cid])
            m.update(stream_stats(m))
