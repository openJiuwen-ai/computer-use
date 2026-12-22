# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Cancellable Qwen chat over an explicit loopback endpoint."""

import json
import os
from collections.abc import Iterator
from contextlib import ExitStack
from queue import Empty, SimpleQueue
from threading import Event
from time import perf_counter

import httpx
from anyio.from_thread import start_blocking_portal

_MODEL = "qwen4-35b-a3b"


def _loopback():
    url = httpx.URL(os.getenv("QWEN_BASE_URL", "").rstrip("/"))
    local = url.scheme in ("http", "https") and url.host in ("127.0.0.1", "::1")
    if not local or any((url.userinfo, url.query, url.fragment)) or url.path != "/v1":
        raise ValueError("Set an explicit loopback QWEN_BASE_URL ending in /v1")
    return str(url), os.getenv("QWEN_API_KEY", "")


class Cloud:
    """One reusable HTTP pool. The public iterator stays synchronous on any caller thread."""

    model = _MODEL

    def __init__(self):
        self.base_url = self.key = ""
        self._portal = self._client = self._stack = None

    def __enter__(self):
        with ExitStack() as stack:
            url, key = _loopback()
            if not key or not all(32 < ord(ch) < 127 for ch in key):
                raise ValueError("A valid Qwen API key is required")
            self.base_url, self.key = url, key
            stack.callback(setattr, self, "key", "")
            self._portal = stack.enter_context(start_blocking_portal())
            client = httpx.AsyncClient(
                base_url=url.removesuffix("/v1"),
                headers={"Authorization": f"Bearer {key}"},
                trust_env=False,
                follow_redirects=False,
                timeout=httpx.Timeout(60, connect=5),
                limits=httpx.Limits(keepalive_expiry=4),
            )
            self._client = stack.enter_context(self._portal.wrap_async_context_manager(client))
            stack.callback(client.headers.pop, "Authorization", None)
            self.health_ms()
            models = self._get("/v1/models").json()["data"]
            if self.model not in {row["id"] for row in models}:
                raise RuntimeError("Expected Qwen model not served on this endpoint")
            self._stack = stack.pop_all()
        return self

    def __exit__(self, *exc):
        return self._stack.__exit__(*exc)

    def _get(self, path):
        try:
            reply = self._portal.call(self._client.get, path)
        except httpx.RemoteProtocolError:
            # A server may have closed a pooled socket. Only repeat a read, never a generation.
            reply = self._portal.call(self._client.get, path)
        return reply.raise_for_status()

    def health_ms(self) -> float:
        """HTTP round trip, including the local tunnel and server response."""
        start = perf_counter()
        self._get("/health")
        return (perf_counter() - start) * 1000

    def stream(self, messages: list, stats: dict, cancel: Event, *, max_tokens: int = 256) -> Iterator[str]:
        """Yield only non-empty assistant text. Missing usage after interruption stays unknown."""
        stats.update(
            ttft_ms=None,
            total_ms=None,
            prompt_tokens=None,
            completion_tokens=None,
            cached_tokens=None,
            cancelled=False,
            finish_reason=None,
        )
        if cancel.is_set():
            stats.update(cancelled=True, total_ms=0.0)
            return
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        chunks = SimpleQueue()
        start = perf_counter()
        future = self._portal.start_task_soon(self._read, body, chunks, stats, start)
        future.add_done_callback(lambda _: chunks.put(None))
        try:
            while not cancel.is_set():
                try:
                    text = chunks.get(timeout=0.015)
                except Empty:
                    continue
                if text is None:
                    future.result()
                    return
                if not cancel.is_set():
                    yield text
        except GeneratorExit:
            stats["cancelled"] = True
            raise
        finally:
            if not future.done():
                future.cancel()
            stats["cancelled"] |= cancel.is_set()
            if stats["total_ms"] is None:
                stats["total_ms"] = (perf_counter() - start) * 1000

    async def _read(self, body, chunks, stats, start):
        async with self._client.stream("POST", "/v1/chat/completions", json=body) as response:
            response.raise_for_status()
            # Drain the chunked body after [DONE] so HTTPX can reuse the connection.
            done = False
            async for line in response.aiter_lines():
                if done or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    stats["total_ms"] = (perf_counter() - start) * 1000
                    done = True
                    continue
                packet = json.loads(data)
                if packet.get("error") or packet.get("object") == "error":
                    raise RuntimeError("Qwen returned a stream error")
                usage = packet.get("usage")
                if usage:
                    stats.update(
                        prompt_tokens=usage.get("prompt_tokens"),
                        completion_tokens=usage.get("completion_tokens"),
                        cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                    )
                for choice in packet.get("choices", []):
                    if choice.get("finish_reason"):
                        stats["finish_reason"] = choice["finish_reason"]
                    text = choice.get("delta", {}).get("content")
                    if text:
                        if stats["ttft_ms"] is None:
                            stats["ttft_ms"] = (perf_counter() - start) * 1000
                        chunks.put(text)
        if not done:
            raise RuntimeError("Qwen stream ended without [DONE]")
