# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One streaming transport contract for realtime model providers."""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import asyncio


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict


@dataclass(frozen=True)
class FunctionCall:
    call_id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class Response:
    """Only completed responses can carry executable calls. Missing usage stays unknown."""

    calls: tuple[FunctionCall, ...] = ()
    input_tokens: int | None = None
    output_tokens: int | None = None
    video_tokens: int | None = None


class RealtimeSession(Protocol):
    """One ordered input stream and one response consumer per connection."""

    supports_incremental: bool
    audio_bytes: int

    def start_reader(self, group: "asyncio.TaskGroup", on_output: Callable[[], None]) -> "asyncio.Task":
        """Route acknowledgements separately from the current response."""

    async def push_audio(self, pcm: bytes) -> None:
        """Append mono 16 kHz, signed little-endian 16-bit PCM."""

    def response(self) -> AsyncIterator[str | Response]:
        """Stream text deltas followed by a single completed response, or raise."""

    async def interrupt(self) -> None:
        """Cancel an active response."""

    async def close(self) -> None:
        """Release the connection without replaying any input."""

    async def stream_frame(self, jpeg: bytes, *, on_sent: Callable[[], None] | None = None) -> None:
        """Notify the sender only after this image has been written to the WebSocket."""

    async def clear_media(self) -> None:
        """Discard only input not yet submitted."""

    async def decide(self, guidance: str = "", *, available: tuple[str, ...] | None = None) -> None:
        """Request one decision. Incremental providers may review pending tools."""

    async def send_tool_result(self, call_id: str, output: str) -> None:
        """Deliver one actual result without forcing a continuation."""


async def read_response(session, on_text, on_response, seen):
    reply = None
    async for event in session.response():
        if reply is not None:
            raise RuntimeError("Unexpected event after completed response")
        if isinstance(event, str):
            on_text(event)
        else:
            reply = event
    if reply is None:
        raise RuntimeError("Realtime response ended without a completion")
    if on_response is not None:
        on_response(reply)
    ids = {call.call_id for call in reply.calls}
    if not all(ids) or len(ids) != len(reply.calls) or ids & seen:
        raise RuntimeError("Missing or repeated tool call ID")
    seen.update(ids)
    return reply
