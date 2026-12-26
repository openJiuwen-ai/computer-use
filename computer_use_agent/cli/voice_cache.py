# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Explicit caching of the fixed ordinary desktop prompt on Bailian."""

import asyncio
from contextlib import aclosing, suppress
from time import monotonic, perf_counter
from urllib.parse import urlsplit

from openjiuwen.core.foundation.llm import SystemMessage, UserMessage
from openjiuwen.core.foundation.tool import ToolInfo

from ..connection import turn_updates
from ..resilience import preheating

WARM_SECONDS = 2.0


def supported(settings):
    host = urlsplit(settings.get("api_base") or "").hostname or ""
    return (
        settings.get("model") == "qwen4-35b-a3b"
        and settings.get("protocol", "chat_completions") == "chat_completions"
        and (host.endswith(".cn-beijing.maas.aliyuncs.com") or host == "dashscope.aliyuncs.com")
    )


def _tool_info(toolkit):
    return [
        ToolInfo(name=t.card.name, description=t.card.description or "", parameters=t.card.input_params or {})
        for t in toolkit.tools
    ]


class Prefix:
    """One instance per configured model, account and session. Never retain request history."""

    def __init__(self, toolkit):
        self.toolkit = toolkit
        self.text = self.tools = None
        self.expiry = self.backoff = 0
        self.disabled = False

    def system(self, suffix):
        content = [{"type": "text", "text": self.text, "cache_control": {"type": "ephemeral"}}]
        if suffix:
            content.append({"type": "text", "text": suffix})
        return SystemMessage(content=content)

    def warm_request(self):
        # All task-specific data stays outside this constructor.
        text, tools = self.toolkit.system_prompt, _tool_info(self.toolkit)
        if self.text != text or self.tools != tools:
            self.text, self.tools = text, tools
            self.expiry = self.backoff = 0
        if self.disabled or monotonic() < max(self.expiry, self.backoff):
            return None
        return {"messages": [self.system(""), UserMessage(content="OK")], "tools": self.tools, "max_tokens": 1}

    def project(self, request):
        messages = request["messages"]
        if self.disabled or not self.text:
            return request
        if not messages or not request.get("tools"):
            return request
        first = messages[0]
        text = getattr(first, "content", None)
        matches = isinstance(text, str) and text.startswith(self.text)
        if getattr(first, "role", None) != "system" or not matches or request["tools"] != self.tools:
            # Do not pay for future warmups if the actual Harness prefix differs.
            self.disabled = True
            return request
        suffix = text.removeprefix(self.text)
        return dict(request, messages=[self.system(suffix), *messages[1:]])

    def observe(self, usage):
        if max(usage.get("cached_tokens", 0), usage.get("cache_creation_input_tokens", 0)) >= 1024:
            self.expiry = monotonic() + 300
        else:
            self.backoff = monotonic() + 10

    def failure(self, error):
        current = error
        for _ in range(6):
            if current is None:
                break
            status = getattr(current, "status_code", None)
            if status in (400, 422):
                self.disabled = True
                return True
            if status == 429:
                headers = getattr(getattr(current, "response", None), "headers", {})
                seconds = headers.get("retry-after", "")
                self.backoff = monotonic() + (int(seconds) if seconds.isdigit() else 60)
                return False
            current = current.__cause__ or current.__context__
        self.backoff = monotonic() + 10
        return False


def capture_creation_tokens(client):
    # This version of the OpenAI adapter reads top-level cache_creation_input_tokens,
    # but Bailian also returns it inside prompt_tokens_details.
    hook = "_parse_stream_chunk"
    parse = getattr(client, hook, None)
    if not callable(parse):
        return None

    def parse_chunk(chunk):
        parsed = parse(chunk)
        details = getattr(getattr(chunk, "usage", None), "prompt_tokens_details", None)
        created = getattr(details, "cache_creation_input_tokens", None)
        usage = getattr(parsed, "usage_metadata", None)
        if isinstance(created, int):
            if isinstance(usage, dict):
                usage["cache_creation_input_tokens"] = created
            elif hasattr(usage, "cache_creation_input_tokens"):
                usage.cache_creation_input_tokens = created
        return parsed

    def restore():
        if getattr(client, hook, None) is parse_chunk:
            setattr(client, hook, parse)

    setattr(client, hook, parse_chunk)
    return restore


def _counts(chunk):
    usage = getattr(chunk, "usage_metadata", None) or {}
    fields = {"cached_tokens": "cache_read_tokens", "cache_creation_input_tokens": "cache_creation_input_tokens"}
    counts = {}
    for name, key in fields.items():
        value = usage.get(key) if isinstance(usage, dict) else getattr(usage, key, None)
        if isinstance(value, int):
            counts[name] = value
    return counts


def _detail(counts):
    parts = []
    for name, label in (("cached_tokens", "命中"), ("cache_creation_input_tokens", "创建")):
        if name in counts:
            parts.append(f"{label} {counts[name]} Token")
    return " · ".join(parts) or "无缓存用量回执"


class Warmup:
    """One optional, isolated prefix request. No Agent, history, tools or business retries."""

    def __init__(self, model, toolkit, trace):
        self.prefix = Prefix(toolkit)
        self.model = model
        self.original = model.stream
        self.trace = trace
        self.task = self.capture = self.bound = None
        self.points = []
        self.deadline = 0.0
        self.restore_parser = capture_creation_tokens(getattr(model, "_client", None))
        model.stream = self.stream

    def point(self, kind, reason=""):
        if not self.trace:
            return
        self.points.append((perf_counter(), kind, reason))
        if self.bound == self.trace.origin:
            self.flush()

    def flush(self):
        for at, kind, reason in self.points:
            self.trace.emit("cache", "", point=kind, reason=reason, offsetMs=(at - self.trace.origin) * 1000)
        self.points.clear()

    def open(self, capture, busy):
        if not isinstance(capture, str) or not capture or capture == self.capture:
            return
        if busy:
            return
        self.capture = capture
        if self.task and not self.task.done():
            # A rapid reopen shares the existing request and its original deadline.
            return
        self.bound = None
        self.points.clear()
        self.point("mic_open")
        self.deadline = asyncio.get_running_loop().time() + WARM_SECONDS
        self.task = asyncio.create_task(self._warm())

    async def wait_first(self):
        task = self.task
        if not task or task.done() or not self.capture:
            return
        remaining = self.deadline - asyncio.get_running_loop().time()
        if remaining > 0:
            self.point("warm_wait")
            await asyncio.wait((task,), timeout=remaining)

    async def _warm(self):
        token = preheating.set(True)
        try:
            request = self.prefix.warm_request()
            if not request:
                self.point("warm_skip")
                return
            self.point("warm_start")
            counts = {}
            async with asyncio.timeout_at(self.deadline), aclosing(self.original(**request)) as stream:
                async for chunk in stream:
                    counts.update(_counts(chunk))
            if self.capture and self.task is asyncio.current_task():
                self.prefix.observe(counts)
                self.point("warm_end", _detail(counts))
        except Exception as exc:  # noqa: BLE001 - the microphone must work without caching
            if self.capture and self.task is asyncio.current_task():
                self.prefix.failure(exc)
                self.point("warm_failed")
        finally:
            preheating.reset(token)

    def stop(self):
        self.capture = self.bound = None
        self.points.clear()
        if self.task and not self.task.done():
            self.task.cancel()

    async def close(self):
        self.stop()
        if self.task:
            with suppress(asyncio.CancelledError):
                await self.task
        self.model.stream = self.original
        if self.restore_parser:
            self.restore_parser()

    async def stream(self, *args, **kwargs):
        inputs = turn_updates.get()
        spoken = inputs and inputs.phrases
        if args or not spoken or "messages" not in kwargs:
            async with aclosing(self.original(*args, **kwargs)) as stream:
                async for chunk in stream:
                    yield chunk
            return
        if self.trace and any(capture == self.capture for capture, _ in inputs.phrases):
            self.bound = self.trace.origin
            self.flush()
        request = self.prefix.project(kwargs)
        produced = False
        counts = {}
        try:
            async with aclosing(self.original(**request)) as stream:
                async for chunk in stream:
                    produced = True
                    counts.update(_counts(chunk))
                    yield chunk
        except Exception as exc:
            if request is kwargs:
                raise
            rejected = self.prefix.failure(exc)
            if produced or not rejected:
                raise
            # A provider that rejects the marker before streaming gets its original request.
            async with aclosing(self.original(**kwargs)) as stream:
                async for chunk in stream:
                    yield chunk
            return
        if request is not kwargs:
            self.prefix.observe(counts)
            if self.trace:
                self.trace.emit("cache", "", point="cache_use", reason=_detail(counts))
