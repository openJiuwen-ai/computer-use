# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Ordered WebSocket turns shared by providers with the Realtime event protocol."""

import asyncio
import json
import logging
import math
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from uuid import uuid4

from .session import FunctionCall, Response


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
    for key, event in arguments.items():
        call = snapshot.get(key)
        # Some providers only include the function name in the completed response.
        if (
            call is None
            or event.get("name", call.name) != call.name
            or json.loads(event["arguments"]) != call.arguments
        ):
            raise RuntimeError("Inconsistent realtime function calls")
    usage = response.get("usage") or {}
    return Response(tuple(calls), usage.get("input_tokens"), usage.get("output_tokens"))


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
            await self._ws.send(json.dumps(data, ensure_ascii=False))

    async def _receive(self):
        event = json.loads(await self._ws.recv())
        if event["type"] == "error":
            error = event.get("error") or {}
            # Provider messages may echo submitted data. Keep only the diagnostic code.
            raise RuntimeError(f"Realtime error: {error.get('code', 'unknown')}")
        return event

    async def _wait(self, kind):
        async with asyncio.timeout(self._timeout):
            while (await self._receive())["type"] != kind:
                pass

    @abstractmethod
    async def _start_input(self):
        """Begin an optional typed turn in the provider's input format."""

    @abstractmethod
    async def _continue_input(self, frames, speech):
        """Submit a media follow-up after all tool results have been sent."""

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
            if kind in ("response.text.delta", "response.output_text.delta"):
                streamed.add(part)
                yield event["delta"]
            elif kind in ("response.text.done", "response.output_text.done") and part not in streamed:
                yield event["text"]
            elif kind == "response.function_call_arguments.done":
                call_id = event["call_id"]
                if call_id in arguments:
                    raise RuntimeError("Duplicate function completion")
                arguments[call_id] = event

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
        self._state = "input"
        await self._continue_input(frames, speech)
