# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""OpenAI Realtime GA over WebSocket with client-controlled turns."""

import struct
from base64 import b64encode
from dataclasses import asdict
from io import BytesIO
from urllib.parse import urlencode

from PIL import Image

from .session import ToolSpec
from .websocket_session import WebSocketSession

DEFAULT_MODEL = "gpt-realtime"


class OpenAIRealtime(WebSocketSession):
    """Send text and images as user messages and commit only real microphone or file audio."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_MODEL,
        instructions: str = "",
        text: str | None = None,
        tools: tuple[ToolSpec, ...] = (),
        timeout: float = 30,
    ):
        if not api_key or not all((api_key.isascii(), api_key.isprintable(), " " not in api_key)):
            raise ValueError("Set OPENAI_REALTIME_API_KEY")
        if not model.strip():
            raise ValueError("A model is required")
        url = "wss://api.openai.com/v1/realtime?" + urlencode({"model": model})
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
        self._previous = None
        self._odd = False

    async def _message(self, content):
        await self._send("conversation.item.create", item={"type": "message", "role": "user", "content": [content]})
        self._has_message = True

    async def _start_input(self):
        if self._text is not None:
            await self._message({"type": "input_text", "text": self._text})
            self._text = None

    async def push_frame(self, jpeg: bytes):
        self._require("input")
        with Image.open(BytesIO(jpeg)) as image:
            if image.format != "JPEG":
                raise ValueError("Expected a JPEG frame")
        await self._message({"type": "input_image", "image_url": "data:image/jpeg;base64," + b64encode(jpeg).decode()})

    def _pcm24(self, pcm):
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

    async def push_audio(self, pcm: bytes):
        self._require("input")
        if not pcm or len(pcm) % 2:
            raise ValueError("Expected nonempty mono s16le PCM samples")
        await self._send("input_audio_buffer.append", audio=b64encode(self._pcm24(pcm)).decode("ascii"))
        self._has_audio = True

    async def commit(self):
        self._require("input")
        if not self._has_message and not self._has_audio:
            raise RuntimeError("Cannot commit an empty turn")
        self._state = "committing"
        if self._has_audio:
            await self._send("input_audio_buffer.commit")
            await self._wait("input_audio_buffer.committed")
            self._has_audio = False
            self._previous = None
            self._odd = False
        self._has_message = False
        await self._request()

    async def _continue_input(self, frames, speech):
        for jpeg in frames:
            await self.push_frame(jpeg)
        for chunk in speech:
            await self.push_audio(chunk)
        await self.commit()

    async def reprompt(self, instruction: str):
        self._require("input")
        if self._has_message or self._has_audio or self._cancelled:
            raise RuntimeError("Cannot correct an active or cancelled input")
        original = self._options.get("instructions", "")
        await self._request(response={"instructions": f"{original}\n{instruction}".strip()})
