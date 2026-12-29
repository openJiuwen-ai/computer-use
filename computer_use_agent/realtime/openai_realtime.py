# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""OpenAI Realtime GA over WebSocket with client-controlled turns."""

import struct
from base64 import b64encode
from collections import deque
from dataclasses import asdict
from io import BytesIO
from urllib.parse import urlencode

from PIL import Image

from .session import ToolSpec
from .websocket_session import WebSocketSession

DEFAULT_MODEL = "gpt-realtime"


class OpenAIRealtime(WebSocketSession):
    """Send text and images as user messages and commit only real microphone or file audio."""

    supports_incremental = False

    def __init__(
        self,
        *,
        api_key: str,
        endpoint: str | None = None,
        model: str = DEFAULT_MODEL,
        instructions: str = "",
        text: str | None = None,
        tools: tuple[ToolSpec, ...] = (),
        timeout: float = 30,
    ):
        if (not endpoint and not api_key) or not all((api_key.isascii(), api_key.isprintable(), " " not in api_key)):
            raise ValueError("Set OPENAI_REALTIME_API_KEY")
        if not model.strip():
            raise ValueError("A model is required")
        url = (endpoint or "wss://api.openai.com/v1/realtime") + "?" + urlencode({"model": model})
        options = {
            "type": "realtime",
            "output_modalities": ["text"],
            "audio": {"input": {"format": {"type": "audio/pcm", "rate": 24000}, "turn_detection": None}},
        }
        if instructions:
            options["instructions"] = instructions
        if tools:
            options["tools"] = [{"type": "function", **asdict(tool)} for tool in tools]
        super().__init__(url=url, api_key=api_key, options=options, timeout=timeout)
        self._text = text
        self._has_message = False
        self._frames = deque(maxlen=4)
        self._previous = None
        self._odd = False

    async def _message(self, content):
        await self._send("conversation.item.create", item={"type": "message", "role": "user", "content": [content]})
        self._has_message = True

    async def _start_input(self):
        if self._text is not None:
            await self._message({"type": "input_text", "text": self._text})
            self._text = None

    async def stream_frame(self, jpeg: bytes, *, on_sent=None):
        self._require("input", "tools", "responding", "reading")
        with Image.open(BytesIO(jpeg)) as image:
            if image.format != "JPEG":
                raise ValueError("Expected a JPEG frame")
        # An image is a permanent conversation item here. Stage recent changes so
        # a tool's output precedes its visual evidence and withdrawn input can be cleared.
        self._frames.append((jpeg, on_sent))

    def _encode_audio(self, pcm):
        # 16 to 24 kHz by linear interpolation. Delay 1/3 of an input sample so the
        # 3:2 converter needs no lookahead. Keep the phase across arbitrary chunks.
        output = bytearray()
        for (sample,) in struct.iter_unpack("<h", pcm):
            previous = sample if self._previous is None else self._previous
            if self._odd:
                output.extend(struct.pack("<hh", round((2 * previous + sample) / 3), sample))
            else:
                output.extend(struct.pack("<h", round((previous + 2 * sample) / 3)))
            self._previous = sample
            self._odd = not self._odd
        return output

    async def clear_media(self):
        await super().clear_media()
        self._frames.clear()
        self._previous = None
        self._odd = False

    async def decide(self, guidance="", *, available=None):
        self._require("input", "tools")
        if self._pending:
            raise RuntimeError("Cannot decide with pending tool calls")
        if self._state == "input" and not (self._has_message or self._has_audio or self._frames or guidance):
            raise RuntimeError("Cannot commit an empty turn")
        while self._frames:
            jpeg, on_sent = self._frames.popleft()
            url = "data:image/jpeg;base64," + b64encode(jpeg).decode("ascii")
            await self._message({"type": "input_image", "image_url": url})
            if on_sent is not None:
                on_sent()
        if self._has_audio:
            await self._commit_audio()
            self._previous = None
            self._odd = False
        self._has_message = False
        response = {}
        if guidance:
            original = self._options.get("instructions", "")
            response["instructions"] = f"{original}\n{guidance}".strip()
        if available is not None and self._options.get("tools"):
            response["tools"] = [tool for tool in self._options["tools"] if tool["name"] in available]
        await self._request(**({"response": response} if response else {}))
