# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Alibaba Cloud Model Studio Realtime over WebSocket, manual turn detection."""

import asyncio
import json
import logging
import math
import re
from base64 import b64encode
from collections.abc import AsyncIterator
from dataclasses import asdict
from io import BytesIO
from urllib.parse import urlencode
from uuid import uuid4

from PIL import Image

from .session import FunctionCall, Response, ToolSpec

DEFAULT_MODEL = "qwen3.8-omni-flash-realtime"
SILENT_CHUNK = bytes(3200)  # 100 ms of mono 16 kHz s16le PCM.
_PCM = {
    "type": "pcm",
    "sample_rate": 16000,
    "sample_format": "s16le",
    "channels": 1,
    "packing": "interleaved",
    "channel_layout": "mono",
}


def _function(item):
    args = json.loads(item["arguments"])
    call_id, name = item["call_id"], item["name"]
    if not isinstance(args, dict) or not all(isinstance(s, str) and s for s in (call_id, name)):
        raise ValueError("Invalid realtime function call")
    return FunctionCall(call_id, name, args)


def _completed(response, arguments):
    if response.get("status") != "completed":
        raise RuntimeError("Realtime response did not complete: " + str(response.get("status")))
    calls = []
    for item in response.get("output", []):
        if item["type"] == "function_call":
            if item.get("status", "completed") != "completed":
                raise RuntimeError("Incomplete realtime function call")
            calls.append(_function(item))
    # arguments.done and the final snapshot can both describe the same call.
    # Never run partial argument deltas or silently accept inconsistent snapshots.
    snapshot = {call.call_id: call for call in calls}
    if any(snapshot.get(key) != value for key, value in arguments.items()):
        raise RuntimeError("Inconsistent realtime function calls")
    usage = response.get("usage") or {}
    return Response(tuple(calls), usage.get("input_tokens"), usage.get("output_tokens"))


class DashScopeRealtime:
    """A single-use connection supporting multiple manual audio/image turns."""

    def __init__(
        self,
        *,
        workspace_id: str,
        api_key: str,
        model: str = DEFAULT_MODEL,
        region: str = "cn-beijing",
        instructions: str = "",
        tools: tuple[ToolSpec, ...] = (),
        timeout: float = 30,
    ):
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,63}", workspace_id):
            raise ValueError("Set a valid DASHSCOPE_WORKSPACE_ID")
        if region not in ("cn-beijing", "ap-southeast-1"):
            raise ValueError("Unsupported DashScope region")
        if not api_key.strip() or "\n" in api_key or "\r" in api_key:
            raise ValueError("Set DASHSCOPE_API_KEY")
        if not model.strip() or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("A model and positive timeout are required")
        query = urlencode({"model": model})
        self.url = f"wss://{workspace_id}.{region}.maas.aliyuncs.com/api-ws/v1/realtime?{query}"
        self._key = api_key
        self._timeout = timeout
        self._options = {"modalities": ["text"], "turn_detection": None, "audio": {"input": {"format": _PCM}}}
        if instructions:
            self._options["instructions"] = instructions
        if tools:
            self._options["tools"] = [{"type": "function", "function": asdict(tool)} for tool in tools]
        self._ws = None
        self._state = "new"
        self._has_audio = False
        self._pending = ()
        self._seen: set[str] = set()
        self._cancelled = False

    def _require(self, state):
        if self._state != state:
            raise RuntimeError(f"Expected {state} session, got {self._state}")

    async def __aenter__(self):
        from websockets.asyncio.client import connect

        self._require("new")
        self._state = "connecting"
        # Websocket DEBUG traces include headers and media payloads.
        logger = logging.getLogger(__name__ + ".transport")
        logger.setLevel(logging.WARNING)
        self._ws = await connect(
            self.url,
            logger=logger,
            additional_headers={"Authorization": f"Bearer {self._key}"},
            open_timeout=self._timeout,
            compression=None,
        )
        try:
            await self._wait("session.created")
            await self._send("session.update", session=self._options)
            await self._wait("session.updated")
            self._state = "input"
            return self
        except BaseException:
            await self.close()
            raise

    async def __aexit__(self, *_exc):
        await self.close()

    async def close(self):
        self._state = "closed"
        ws, self._ws = self._ws, None
        if ws is not None:
            await ws.close()

    async def _send(self, kind, **fields):
        data = {"event_id": "event_" + uuid4().hex, "type": kind, **fields}
        async with asyncio.timeout(self._timeout):
            await self._ws.send(json.dumps(data, ensure_ascii=False))

    async def _receive(self):
        event = json.loads(await self._ws.recv())
        if event["type"] == "error":
            error = event.get("error") or {}
            # Provider messages may echo submitted data. Keep only the diagnostic code.
            raise RuntimeError(f"DashScope Realtime error: {error.get('code', 'unknown')}")
        return event

    async def _wait(self, kind):
        async with asyncio.timeout(self._timeout):
            while (await self._receive())["type"] != kind:
                pass

    async def push_audio(self, pcm: bytes):
        self._require("input")
        if not pcm or len(pcm) % 2:
            raise ValueError("Expected nonempty mono s16le PCM samples")
        await self._send("input_audio_buffer.append", audio=b64encode(pcm).decode("ascii"))
        self._has_audio = True

    async def push_frame(self, jpeg: bytes):
        self._require("input")
        if not self._has_audio:
            raise RuntimeError("Append audio before frames in each turn")
        if len(jpeg) > 192 * 1024:
            raise ValueError("Base64 frame exceeds 256 KiB")
        with Image.open(BytesIO(jpeg)) as image:
            short, long = sorted(image.size)
            if image.format != "JPEG" or short > 1080 or long > 1920:
                raise ValueError("Expected a JPEG up to 1080p")
        await self._send("input_image_buffer.append", image=b64encode(jpeg).decode("ascii"))

    async def commit(self):
        self._require("input")
        if not self._has_audio:
            raise RuntimeError("Cannot commit without audio")
        self._state = "committing"
        await self._send("input_audio_buffer.commit")
        await self._wait("input_audio_buffer.committed")
        self._has_audio = False
        await self._request()

    async def _request(self):
        await self._send("response.create")
        self._state = "responding"

    async def reprompt(self, instruction: str):
        """Continue the original manual turn. No user audio, media or action is replayed."""
        self._require("input")
        if self._has_audio or self._cancelled:
            raise RuntimeError("Cannot correct an active or cancelled input")
        # Instructions replace the whole field. Keep the original goal, not prior reminders.
        original = self._options.get("instructions", "")
        self._state = "updating"
        await self._send("session.update", session={"instructions": f"{original}\n{instruction}"})
        await self._wait("session.updated")
        self._state = "input"
        await self.push_audio(SILENT_CHUNK)
        await self.commit()

    async def interrupt(self):
        if self._state in ("responding", "reading") and not self._cancelled:
            self._cancelled = True
            await self._send("response.cancel")

    async def response(self) -> AsyncIterator[str | Response]:
        self._require("responding")
        self._state = "reading"
        arguments = {}
        streamed = set()
        response_id = None
        while True:
            async with asyncio.timeout(self._timeout):
                event = await self._receive()
            kind = event["type"]
            current_id = event.get("response_id")
            if kind in ("response.created", "response.done"):
                current_id = event["response"].get("id")
            if current_id is not None:
                if response_id is not None and current_id != response_id:
                    raise RuntimeError("Unrelated realtime response")
                response_id = current_id
            if kind == "response.done":
                if self._cancelled:
                    raise RuntimeError("Realtime response cancelled")
                final = event["response"]
                reply = _completed(final, arguments)
                self._pending = tuple(c.call_id for c in reply.calls)
                if len(set(self._pending)) != len(self._pending) or not self._seen.isdisjoint(self._pending):
                    raise RuntimeError("Missing or repeated tool call ID")
                self._seen.update(self._pending)
                self._state = "tools" if self._pending else "input"
                yield reply
                return
            if self._cancelled:
                continue
            part = event.get("output_index", 0), event.get("content_index", 0)
            if kind == "response.text.delta":
                streamed.add(part)
                yield event["delta"]
            elif kind == "response.text.done" and part not in streamed:
                yield event["text"]
            elif kind == "response.function_call_arguments.done":
                call = _function(event)
                if call.call_id in arguments:
                    raise RuntimeError("Duplicate function completion")
                arguments[call.call_id] = call

    async def submit_results(
        self, results: dict[str, str], *, frames: tuple[bytes, ...] = (), speech: tuple[bytes, ...] = ()
    ):
        self._require("input" if speech and not results else "tools")
        if set(self._pending) != results.keys() or len(self._pending) != len(results):
            raise ValueError("Expected exactly one result per pending call")
        self._state = "submitting"
        for call_id in self._pending:
            item = {"type": "function_call_output", "call_id": call_id, "output": results[call_id]}
            await self._send("conversation.item.create", item=item)
        if not frames and not speech:
            await self._request()
            return

        # In manual-mode tests, images buffered before function_call_output were missing at inference.
        # Space successive images on its audio timeline, without sleeping or using a mic.
        self._state = "input"
        for jpeg in frames:
            await self.push_audio(SILENT_CHUNK)
            await self.push_frame(jpeg)
            # Complete the last image's time slot too, or it can be absent from the response.
            for _ in range(10):
                await self.push_audio(SILENT_CHUNK)
        for chunk in speech:
            await self.push_audio(chunk)
        await self.commit()
