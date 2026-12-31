"""One complete, validated public reply per decision. Reasoning deltas are counted only."""

import asyncio
import json
import time
from dataclasses import dataclass

import httpx

from .common import ModelTimeout, ModelTruncated, digest, pack
from .pictures import image_usage
from .protocols import completion, stream_chunk
from .providers import capabilities
from .replies import AnswerPreview

# A streaming provider can keep the socket alive indefinitely without producing a token.
OUTPUT_IDLE_SECONDS = 35


@dataclass
class View:
    actor: str
    cut: int
    frame: object
    messages: list


def span(start, end):
    return round(end - start, 3) if start is not None and end is not None else None


def _count(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value >= 0 else None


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


def check_chunk(chunk, finished):
    """One text completion. Empty deltas and usage may follow the finish."""
    if not isinstance(chunk, dict) or chunk.get("error") is not None:
        raise ValueError("Invalid completion stream")
    choices = chunk.get("choices", [])
    if not isinstance(choices, list) or len(choices) > 1:
        raise ValueError("Invalid completion stream")
    for choice in choices:
        if not isinstance(choice, dict) or _count(choice.get("index", 0)) != 0 or choice.get("error") is not None:
            raise ValueError("Invalid completion choice")
        delta = choice.get("delta")
        delta = {} if delta is None else delta
        if not isinstance(delta, dict) or any(
            delta.get(k) is not None for k in ("error", "tool_calls", "function_call")
        ):
            raise ValueError("Invalid completion delta")
        text, end = delta.get("content"), choice.get("finish_reason")
        if any(value is not None and not isinstance(value, str) for value in (text, end)):
            raise ValueError("Invalid completion delta")
        has_output = text or _reasoning(delta)
        if finished and (has_output or end not in (None, "", finished)):
            raise ValueError("Unexpected output after completion")


def _reasoning(delta):
    return delta.get("reasoning_content") or delta.get("reasoning") or delta.get("reasoning_details")


def request_headers(provider, images):
    headers = {"content-type": "application/json"}
    if (images.get("current_files") or images.get("history_files")) and capabilities(provider)["images"] == "dashscope":
        headers["X-DashScope-OssResourceResolve"] = "enable"
    return headers


async def file_rejection(response):
    # Retry only a definitive rejection of a file reference, never a started response stream.
    if response.status_code not in (400, 404, 422):
        return None
    try:
        code = json.loads(await response.aread())["error"]["code"]
        if code in ("invalid_file_id", "file_not_found", "file_expired", "invalid_image_file_id"):
            return code
    except (ValueError, KeyError, TypeError):
        return None


class DeviceTrace:
    def __init__(self, name, model):
        self.zero = time.perf_counter_ns()
        self.log = {
            "provider": name,
            "model": model,
            "events": [],
            "calls": [],
            "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    def now(self):
        return round((time.perf_counter_ns() - self.zero) / 1e6, 3)

    def event(self, kind, **kw):
        self.log["events"].append(dict(at=self.now(), kind=kind, **kw))


class Trace(DeviceTrace):
    """One turn. Only keep full request bodies when the user opts in to recording."""

    def __init__(self, http, provider):
        super().__init__(provider.name, provider.model)
        self.http, self.provider = http, provider
        self.fast_sent = asyncio.Event()
        self.fast_sent.set()
        self.archive = None
        self.screen_files = None

    async def _headers(self, request, meta):
        fast = meta["actor"] == "fast"

        async def timing(event, _info):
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
            for attempt in range(2):
                try:
                    return await self.http.send(request, stream=True)
                except (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError) as exc:
                    # Only reconnect before response headers. Never replay a started SSE stream.
                    if attempt:
                        raise
                    meta["header_retry"] = type(exc).__name__
        finally:
            if fast:
                self.fast_sent.set()

    def _request(self, view, meta):
        wire = pack(completion(self.provider, view.actor, view.messages)).encode()
        images = image_usage(view.messages)
        headers = request_headers(self.provider, images)
        request = self.http.build_request("POST", self.provider.endpoint, content=wire, headers=headers)
        meta.update(request=digest(wire), request_bytes=len(wire), image_usage=images)
        meta.setdefault("start", self.now())
        if hasattr(self.archive, "request"):
            self.archive.request(meta, wire)
        return request, wire

    async def call(self, journal, view):
        if view.actor != "summary" and getattr(view.frame, "web", None) is None:
            frames = self.log.setdefault("frame_images", {})
            key = str(view.frame.seq)
            if key not in frames:
                raw = view.frame.view.image.jpeg
                frames[key] = {"checksum": digest(raw), "bytes": len(raw)}
                if self.archive:
                    self.archive.screen(frames[key]["checksum"], view.frame.image)
        inline, files = view, self.screen_files
        if files:
            view = files.request(self, view)
        calls = self.log["calls"]
        cid = len(calls)
        link = {"call": cid, "through": view.cut, "frame": view.frame.seq, "observed_ms": view.frame.observed_ms}
        journal.add(view.actor, "request", **link)
        meta = dict(
            id=cid,
            actor=view.actor,
            reasoning_chunks=0,
            text_chunks=0,
            **link,
        )
        request, wire = self._request(view, meta)
        calls.append(meta)
        pieces = []
        preview = AnswerPreview() if view.actor in {"think", "fast"} else None
        try:
            loop = asyncio.get_running_loop()
            async with asyncio.timeout(OUTPUT_IDLE_SECONDS) as deadline:
                response = await self._headers(request, meta)
                try:
                    images = meta["image_usage"]
                    referenced = images.get("current_files") or images.get("history_files")
                    code = await file_rejection(response) if files and referenced else None
                    if code:
                        await response.aclose()
                        meta["file_rejected"] = {
                            "status": response.status_code,
                            "code": code,
                            "request": meta["request"],
                            "at": self.now(),
                        }
                        files.reject(self)
                        request, wire = self._request(inline, meta)
                        response = await self._headers(request, meta)
                    meta.update(status=response.status_code, headers=self.now())
                    if response.status_code != 200:
                        try:
                            meta["code"] = json.loads(await response.aread())["error"]["code"]
                        except (ValueError, KeyError, TypeError):
                            pass
                        raise RuntimeError(f"HTTP {response.status_code} {meta.get('code')}")
                    async for line in response.aiter_lines():
                        if line.startswith(":"):
                            meta["sse_comments"] = meta.get("sse_comments", 0) + 1
                            meta["last_comment"] = self.now()
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            break
                        if not raw:
                            continue
                        t = self.now()
                        meta.setdefault("first_sse", t)
                        chunk = stream_chunk(self.provider, json.loads(raw), meta)
                        check_chunk(chunk, meta.get("finish"))
                        if chunk.get("usage"):
                            meta.update(usage=chunk["usage"], usage_at=t)
                        if chunk.get("model"):
                            meta["model"] = chunk["model"]
                        for choice in chunk.get("choices", []):
                            delta = choice.get("delta") or {}
                            reason = _reasoning(delta)
                            if reason or delta.get("content"):
                                deadline.reschedule(loop.time() + OUTPUT_IDLE_SECONDS)
                            if reason:
                                if "last_delta" not in meta:
                                    journal.model_progress(view.actor, "reasoning")
                                meta.setdefault("first_reason", t)
                                meta["reasoning_chunks"] += 1
                                meta["last_delta"] = t
                            text = delta.get("content")
                            if text:
                                if not pieces:
                                    journal.model_progress(view.actor, "text")
                                pieces.append(text)
                                if preview is not None:
                                    journal.answer_delta(view.actor, cid, preview.feed(text))
                                meta.setdefault("first_text", t)
                                meta["text_chunks"] += 1
                                meta["last_delta"] = t
                            end = choice.get("finish_reason")
                            if end:
                                meta["finish"] = end
                finally:
                    await response.aclose()
            if meta.get("finish") == "length":
                raise ModelTruncated("Incomplete response (length)")
            if meta.get("finish") != "stop":
                raise RuntimeError("Incomplete response")
            journal.add(view.actor, "response", **link)
            return meta
        except (TimeoutError, httpx.TimeoutException) as exc:
            phase = "stream" if "last_delta" in meta else "first_output" if "headers" in meta else "headers"
            meta.update(error="ModelTimeout", timeout_phase=phase, timeout_seconds=OUTPUT_IDLE_SECONDS)
            raise ModelTimeout(phase) from exc
        except BaseException as exc:
            meta["error"] = type(exc).__name__
            raise
        finally:
            meta.update(text="".join(pieces), end=self.now())
            meta.update(stream_stats(meta))
            if self.archive:
                self.archive.seal(meta, wire)
