# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Alibaba Cloud Model Studio Realtime over WebSocket, manual turn detection."""

import re
from base64 import b64encode
from dataclasses import asdict
from io import BytesIO
from urllib.parse import urlencode

from PIL import Image

from .session import ToolSpec
from .websocket_session import WebSocketSession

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


class DashScopeRealtime(WebSocketSession):
    """A single-use connection supporting multiple manual audio/image turns."""

    def __init__(
        self,
        *,
        workspace_id: str,
        api_key: str,
        model: str = DEFAULT_MODEL,
        region: str = "cn-beijing",
        instructions: str = "",
        text: str | None = None,
        tools: tuple[ToolSpec, ...] = (),
        timeout: float = 30,
    ):
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,63}", workspace_id):
            raise ValueError("Set a valid DASHSCOPE_WORKSPACE_ID")
        if region not in ("cn-beijing", "ap-southeast-1"):
            raise ValueError("Unsupported DashScope region")
        if not api_key.strip() or "\n" in api_key or "\r" in api_key:
            raise ValueError("Set DASHSCOPE_API_KEY")
        if not model.strip():
            raise ValueError("A model is required")
        query = urlencode({"model": model})
        url = f"wss://{workspace_id}.{region}.maas.aliyuncs.com/api-ws/v1/realtime?{query}"
        self._guidance = None
        self._spacing = 0
        self.audio_bytes = 0
        self._typed = text is not None
        if self._typed:
            instructions = f"{instructions}\nUser task (typed, no speech): {text}".strip()
        options = {"modalities": ["text"], "turn_detection": None, "audio": {"input": {"format": _PCM}}}
        if instructions:
            options["instructions"] = instructions
        if tools:
            options["tools"] = [{"type": "function", "function": asdict(tool)} for tool in tools]
        super().__init__(url=url, api_key=api_key, options=options, timeout=timeout)

    async def _start_input(self):
        if self._typed:
            # The manual DashScope protocol requires audio before a frame or commit.
            await self.push_audio(SILENT_CHUNK)

    async def push_audio(self, pcm: bytes):
        if self._inbox is None:
            self._require("input")
        if not pcm or len(pcm) % 2:
            raise ValueError("Expected nonempty mono s16le PCM samples")
        await self._send("input_audio_buffer.append", audio=b64encode(pcm).decode("ascii"))
        self._has_audio = True
        self.audio_bytes += len(pcm)
        self._spacing = max(0, self._spacing - len(pcm))

    async def push_frame(self, jpeg: bytes):
        if self._inbox is None:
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
        await self._commit_audio()
        await self._request()

    async def _commit_audio(self):
        self._state = "committing"
        await self._send("input_audio_buffer.commit")
        await self._wait("input_audio_buffer.committed")
        self._has_audio = False

    async def clear_media(self):
        if self._has_audio:
            await self._send("input_audio_buffer.clear")
            await self._wait("input_audio_buffer.cleared")
            self._has_audio = False
            self._spacing = 0

    async def _pad_frame(self):
        while self._spacing:
            await self.push_audio(SILENT_CHUNK)

    async def stream_frame(self, jpeg):
        await self._pad_frame()
        if not self._has_audio:
            await self.push_audio(SILENT_CHUNK)
        await self.push_frame(jpeg)
        self._spacing = 32000

    async def decide(self, guidance, *, available=None):
        """Commit only new media. A tool result alone can trigger a continuation."""
        self._require("input", "tools")
        if (guidance, available) != self._guidance:
            original = self._options.get("instructions", "")
            update = {"instructions": f"{original}\n{guidance}"}
            tools = self._options.get("tools")
            if tools:
                update["tools"] = [t for t in tools if available is None or t["function"]["name"] in available]
            await self._send("session.update", session=update)
            await self._wait("session.updated")
            self._guidance = (guidance, available)
        await self._pad_frame()
        if self._has_audio:
            await self._commit_audio()
        await self._request()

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

    async def _continue_input(self, frames, speech):
        # In manual-mode tests, images buffered before function_call_output were missing at inference.
        # Space successive images on its audio timeline, without sleeping or using a mic.
        for jpeg in frames:
            await self.push_audio(SILENT_CHUNK)
            await self.push_frame(jpeg)
            # Complete the last image's time slot too, or it can be absent from the response.
            for _ in range(10):
                await self.push_audio(SILENT_CHUNK)
        for chunk in speech:
            await self.push_audio(chunk)
        await self.commit()
