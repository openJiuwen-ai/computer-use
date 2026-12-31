# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Alibaba Cloud Model Studio Realtime over WebSocket, client-controlled audio commits."""

import re
from asyncio import sleep
from base64 import b64encode
from dataclasses import asdict
from io import BytesIO
from time import monotonic
from urllib.parse import urlencode

from PIL import Image

from .session import ToolSpec
from .websocket_session import WebSocketSession

DEFAULT_MODEL = "qwen3.8-omni-flash-realtime"
SILENT_CHUNK = bytes(3200)  # 100 ms of mono 16 kHz s16le PCM.
_FRAME_AUDIO_BYTES = 32000  # One second on the audio timeline.
_MEDIA_GAP = 0.040  # Spread synthetic media writes without delaying each live PCM chunk.
_PCM = {
    "type": "pcm",
    "sample_rate": 16000,
    "sample_format": "s16le",
    "channels": 1,
    "packing": "interleaved",
    "channel_layout": "mono",
}


class DashScopeRealtime(WebSocketSession):
    """Request decisions on speech fragments, including while earlier tools are pending."""

    supports_incremental = True

    def __init__(
        self,
        *,
        workspace_id: str,
        api_key: str,
        endpoint: str | None = None,
        model: str = DEFAULT_MODEL,
        region: str = "cn-beijing",
        instructions: str = "",
        text: str | None = None,
        tools: tuple[ToolSpec, ...] = (),
        timeout: float = 30,
    ):
        if not endpoint and not re.fullmatch(r"[a-zA-Z0-9-]{1,63}", workspace_id):
            raise ValueError("Set a valid DASHSCOPE_WORKSPACE_ID")
        if region not in ("cn-beijing", "ap-southeast-1"):
            raise ValueError("Unsupported DashScope region")
        if (not endpoint and not api_key.strip()) or any(c in api_key for c in "\r\n"):
            raise ValueError("Set DASHSCOPE_API_KEY")
        if not model.strip():
            raise ValueError("A model is required")
        query = urlencode({"model": model})
        base = endpoint or f"wss://{workspace_id}.{region}.maas.aliyuncs.com/api-ws/v1/realtime"
        url = f"{base}?{query}"
        self._guidance = ("", None)
        self._spacing = 0
        self._media_ready_at = 0.0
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
            # The DashScope protocol requires audio before a frame or commit.
            await self._send_silence(SILENT_CHUNK)

    def _encode_audio(self, pcm):
        self._spacing = max(0, self._spacing - len(pcm))
        return pcm

    async def push_frame(self, jpeg: bytes):
        self._require("input", "tools", "responding", "reading")
        if not self._has_audio:
            raise RuntimeError("Append audio before frames in each turn")
        if len(jpeg) > 192 * 1024:
            raise ValueError("Base64 frame exceeds 256 KiB")
        with Image.open(BytesIO(jpeg)) as image:
            short, long = sorted(image.size)
            if image.format != "JPEG" or short > 1080 or long > 1920:
                raise ValueError("Expected a JPEG up to 1080p")
        await self._send("input_image_buffer.append", image=b64encode(jpeg).decode("ascii"))

    async def clear_media(self):
        await super().clear_media()
        self._spacing = 0
        self._media_ready_at = 0.0

    async def _wait_media(self):
        delay = self._media_ready_at - monotonic()
        if delay > 0:
            await sleep(delay)

    async def _send_silence(self, pcm):
        await self._wait_media()
        await self.push_audio(pcm)
        self._media_ready_at = monotonic() + _MEDIA_GAP

    async def _pad_frame(self):
        # Live PCM already advanced the timeline. Send only the remaining silence
        # in one message, leaving a gap before the next image or commit.
        if self._spacing:
            await self._send_silence(bytes(self._spacing))
        await self._wait_media()

    async def stream_frame(self, jpeg, *, on_sent=None):
        if not self._has_audio:
            await self._send_silence(SILENT_CHUNK)
        await self._pad_frame()
        await self.push_frame(jpeg)
        self._media_ready_at = monotonic() + _MEDIA_GAP
        self._spacing = _FRAME_AUDIO_BYTES
        if on_sent is not None:
            on_sent()

    async def continue_receipts(self):
        """Continue the current tool turn without a new commit or a session update."""
        self._require("input", "tools")
        if self._has_audio:
            raise RuntimeError("Uncommitted media before tool continuation")
        await self._request()

    async def decide(self, guidance="", *, available=None):
        """Commit only new media. A tool result alone can trigger a continuation."""
        self._require("input", "tools")
        if not self._has_audio and not guidance and self._state != "tools":
            raise RuntimeError("Cannot request a decision without input")
        if (guidance, available) != self._guidance:
            original = self._options.get("instructions", "")
            update = {"instructions": f"{original}\n{guidance}"}
            tools = self._options.get("tools")
            if tools:
                update["tools"] = [t for t in tools if available is None or t["function"]["name"] in available]
            await self._send("session.update", session=update)
            await self._wait("session.updated")
            self._guidance = (guidance, available)
        if self._spacing:
            await self._pad_frame()
        if self._has_audio:
            await self._commit_audio()
        await self._request()
