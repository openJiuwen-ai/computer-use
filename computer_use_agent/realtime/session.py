# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Provider-independent multimodal turns and optional streaming transport capabilities."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import nullcontext
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import asyncio

    from .vision import ActionVision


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

    async def push_audio(self, pcm: bytes) -> None:
        """Append mono 16 kHz, signed little-endian 16-bit PCM."""

    async def push_frame(self, jpeg: bytes) -> None:
        """Append a JPEG to the current turn."""

    async def commit(self) -> None:
        """Submit buffered input and request a response."""

    def response(self) -> AsyncIterator[str | Response]:
        """Stream text deltas followed by a single completed response, or raise."""

    async def submit_results(
        self, results: dict[str, str], *, frames: tuple[bytes, ...] = (), speech: tuple[bytes, ...] = ()
    ) -> None:
        """Report each tool output, then optional ordered JPEGs and follow-up audio, and request one continuation."""

    async def reprompt(self, instruction: str) -> None:
        """Request a new decision for an unresolved task without replaying any inputs."""

    async def interrupt(self) -> None:
        """Cancel an active response."""

    async def close(self) -> None:
        """Release the connection without replaying any input."""


class StreamingSession(RealtimeSession, Protocol):
    """Independent media, decision and result operations on a single connection."""

    audio_bytes: int

    def start_reader(self, group: "asyncio.TaskGroup", on_output: Callable[[], None]) -> "asyncio.Task":
        """Route acknowledgements separately from the current response."""

    async def stream_frame(self, jpeg: bytes) -> None:
        """Send a frame with any provider-specific audio padding."""

    async def clear_media(self) -> None:
        """Discard only input not yet submitted."""

    async def decide(self, guidance: str, *, available: tuple[str, ...] | None = None) -> None:
        """Request a decision on new input without waiting for pending tools."""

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


async def run_response(
    session: RealtimeSession,
    *,
    on_text: Callable[[str], None],
    execute: Callable[[FunctionCall], Awaitable[str]] | None = None,
    max_calls: int | None = None,
    vision: "ActionVision | None" = None,
    on_response: Callable[[Response], None] | None = None,
) -> None:
    """Consume a committed turn. Complete each batch before requesting the next decision."""
    seen = set()
    dispatched = 0
    while True:
        reply = await read_response(session, on_text, on_response, seen)
        if not reply.calls:
            return
        if execute is None:
            raise RuntimeError("Model requested a tool with execution disabled")
        if max_calls is not None and dispatched + len(reply.calls) > max_calls:
            raise RuntimeError("Realtime tool call limit exceeded")
        results = {}
        for call in reply.calls:
            async with vision.during_action() if vision else nullcontext():
                results[call.call_id] = await execute(call)
                dispatched += 1
        if vision:
            await vision.submit(session, results)
        else:
            await session.submit_results(results)
