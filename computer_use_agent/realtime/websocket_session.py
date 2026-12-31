# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Ordered WebSocket turns shared by providers with the Realtime event protocol."""

import asyncio
import json
import logging
import math
from abc import ABC, abstractmethod
from base64 import b64encode
from collections import deque
from collections.abc import AsyncIterator
from uuid import uuid4

from .diagnostics import ServiceError
from .session import FunctionCall, Response
from .wire_diagnostics import WireDiagnostics

_RESPONSE_FAILURE = object()


def _reject_redirect(error):
    # Return the handshake error so the client never forwards credentials to another endpoint.
    return error


def _function(item):
    args = json.loads(item["arguments"])
    call_id, name = item["call_id"], item["name"]
    if not isinstance(args, dict) or not all(isinstance(s, str) and s for s in (call_id, name)):
        raise ValueError("Invalid realtime function call")
    return FunctionCall(call_id, name, args)


def _token_count(value):
    # Keep exact JSON integers only. A boolean is not a usage measurement.
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**53:
        return value
    return None


def _completed(response, arguments):
    calls = []
    for item in response.get("output", []):
        if item["type"] == "function_call":
            if item.get("status", "completed") != "completed":
                raise RuntimeError("Incomplete realtime function call")
            calls.append(_function(item))
    # arguments.done and the final snapshot can both describe the same call.
    # Never run partial argument deltas or silently accept inconsistent snapshots.
    snapshot = {call.call_id: call for call in calls}
    for key, event in arguments.items():
        call = snapshot.get(key)
        # Some providers only include the function name in the completed response.
        if (
            call is None
            or event.get("name", call.name) != call.name
            or json.loads(event["arguments"]) != call.arguments
        ):
            raise RuntimeError("Inconsistent realtime function calls")
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return Response(tuple(calls))
    details = usage.get("input_tokens_details")
    return Response(
        tuple(calls),
        input_tokens=_token_count(usage.get("input_tokens")),
        output_tokens=_token_count(usage.get("output_tokens")),
        video_tokens=_token_count(details.get("video_tokens")) if isinstance(details, dict) else None,
    )


class WebSocketSession(ABC):
    """One ordered connection. Adapters own input encoding and provider session options."""

    def __init__(self, *, url: str, api_key: str, options: dict, timeout: float):
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("A positive timeout is required")
        self.url = url
        self._key = api_key
        self._timeout = timeout
        self._options = options
        self._ws = None
        self._state = "new"
        self.audio_bytes = 0
        self._has_audio = False
        self._pending = ()
        self._seen: set[str] = set()
        self._cancelled = False
        self._deferred = deque()
        self._inbox = self._acks = None
        self._response_ids = set()
        self._wire = WireDiagnostics()

    def _require(self, *state):
        if self._state not in state:
            raise RuntimeError(f"Expected {state} session, got {self._state}")

    async def __aenter__(self):
        from websockets.asyncio.client import connect

        self._require("new")
        self._state = "connecting"
        # Websocket DEBUG traces include headers and media payloads.
        logger = logging.getLogger(__name__ + ".transport")
        logger.setLevel(logging.WARNING)
        connection = connect(
            self.url,
            logger=logger,
            additional_headers={"Authorization": f"Bearer {self._key}"} if self._key else {},
            open_timeout=self._timeout,
            compression=None,
        )
        if hasattr(connection, "process_redirect"):
            connection.process_redirect = _reject_redirect
        self._ws = await connection
        try:
            await self._wait("session.created")
            await self._send("session.update", session=self._options)
            await self._wait("session.updated")
            self._state = "input"
            await self._start_input()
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
            payload = json.dumps(data, ensure_ascii=False)
            entry = self._wire.sending(data, len(payload))
            await self._ws.send(payload)
            self._wire.sent(entry)

    async def _read_wire(self):
        event = json.loads(await self._ws.recv())
        kind = event["type"]
        self._wire.received(kind)
        if kind in ("error", "response.failed"):
            raise ServiceError(event, self._wire)
        if kind == "response.done" and event["response"].get("status") != "completed":
            # Freeze the wire state at receipt, but check cancellation and response identity first.
            event[_RESPONSE_FAILURE] = ServiceError(event, self._wire)
        return event

    def start_reader(self, group, on_output=None):
        """The streaming runtime owns the only wire reader, even while tools are running."""
        self._require("input")
        if self._inbox is not None:
            raise RuntimeError("Reader already running")
        self._inbox = asyncio.Queue(maxsize=128)
        self._acks = asyncio.Queue(maxsize=8)
        return group.create_task(self._listen(on_output))

    async def _listen(self, on_output):
        started = False
        while True:
            event = await self._read_wire()
            kind = event["type"]
            if kind in ("session.updated", "input_audio_buffer.committed", "input_audio_buffer.cleared"):
                self._acks.put_nowait(kind)
            elif kind.startswith("response."):
                if not started and kind.endswith((".delta", "output_item.done", "function_call_arguments.done")):
                    started = True
                    if on_output:
                        on_output()
                if kind == "response.done":
                    started = False
                await self._inbox.put(event)

    async def _receive(self):
        if self._inbox is None:
            return await self._read_wire()
        return await self._inbox.get()

    async def _wait(self, kind):
        # An acknowledgement can be interleaved with output. Keep response events
        # in order for their consumer. The custom protocol has one outstanding ACK.
        async with asyncio.timeout(self._timeout):
            if self._inbox is not None:
                if await self._acks.get() != kind:
                    raise RuntimeError("Unexpected realtime acknowledgement")
                return
            while True:
                event = await self._receive()
                if event["type"] == kind:
                    return
                if event["type"].startswith("response."):
                    if len(self._deferred) >= 128:
                        raise RuntimeError("Too many events before acknowledgement")
                    self._deferred.append(event)

    @abstractmethod
    async def _start_input(self):
        """Begin an optional typed turn in the provider's input format."""

    @abstractmethod
    def _encode_audio(self, pcm):
        """Advance the provider's audio timeline and encode a 16 kHz PCM chunk."""

    async def push_audio(self, pcm: bytes):
        self._require("input", "tools", "responding", "reading")
        if not pcm or len(pcm) % 2:
            raise ValueError("Expected nonempty mono s16le PCM samples")
        await self._send("input_audio_buffer.append", audio=b64encode(self._encode_audio(pcm)).decode("ascii"))
        self._has_audio = True
        self.audio_bytes += len(pcm)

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

    async def _request(self, **fields):
        await self._send("response.create", **fields)
        self._state = "responding"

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
                event = self._deferred.popleft() if self._deferred else await self._receive()
            kind = event["type"]
            current_id = event.get("response_id")
            if kind in ("response.created", "response.done"):
                current_id = event["response"].get("id")
            if current_id is not None:
                if current_id in self._response_ids:
                    raise RuntimeError("Repeated realtime response")
                if response_id is not None and current_id != response_id:
                    raise RuntimeError("Unrelated realtime response")
                response_id = current_id
            if kind == "response.done":
                if self._cancelled:
                    raise RuntimeError("Realtime response cancelled")
                if _RESPONSE_FAILURE in event:
                    raise event[_RESPONSE_FAILURE]
                reply = _completed(event["response"], arguments)
                if response_id is not None and self._inbox is not None:
                    self._response_ids.add(response_id)
                incoming = tuple(c.call_id for c in reply.calls)
                if len(set(incoming)) != len(incoming) or not self._seen.isdisjoint(incoming):
                    raise RuntimeError("Missing or repeated tool call ID")
                self._seen.update(incoming)
                self._pending += incoming
                self._state = "tools" if self._pending else "input"
                yield reply
                return
            if self._cancelled:
                continue
            part = event.get("output_index", 0), event.get("content_index", 0)
            if kind in ("response.text.delta", "response.output_text.delta"):
                streamed.add(part)
                yield event["delta"]
            elif kind in ("response.text.done", "response.output_text.done"):
                if part not in streamed:
                    yield event["text"]
            elif kind == "response.function_call_arguments.done":
                call_id = event["call_id"]
                if call_id in arguments:
                    raise RuntimeError("Duplicate function completion")
                arguments[call_id] = event

    async def send_tool_result(self, call_id, output):
        if call_id not in self._pending:
            raise ValueError("No matching pending call")
        item = {"type": "function_call_output", "call_id": call_id, "output": output}
        await self._send("conversation.item.create", item=item)
        self._pending = tuple(key for key in self._pending if key != call_id)
