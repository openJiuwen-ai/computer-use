# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""In-memory WebSocket peer for the real DashScope protocol, including observation-only clients."""

import asyncio
import base64
import json
from unittest.mock import AsyncMock

import pytest

PCM = base64.b64encode(b"\x00\x10" * 1600).decode()


class Peer:
    def __init__(self, monkeypatch):
        pytest.importorskip("websockets.asyncio.client")
        from computer_use_agent.realtime import DashScopeRealtime

        # The wire format intentionally has no flag distinguishing a continuation
        # from an ordinary decision. Observe the real request without rewriting it.
        original = DashScopeRealtime.continue_receipts

        async def continuing(session):
            self._continuing = True
            try:
                await original(session)
            finally:
                self._continuing = False

        monkeypatch.setattr(DashScopeRealtime, "continue_receipts", continuing)
        self.on_request = None
        self.on_continuation = self.request_image
        self.continuations = []
        self._continuing = False
        self.incoming = asyncio.Queue()
        self.outgoing = []
        self.requests = asyncio.Queue()
        self.closed = False
        self.reply("session.created")
        monkeypatch.setenv("DASHSCOPE_API_KEY", "local")
        monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
        self.connect = AsyncMock(return_value=self)
        monkeypatch.setattr("websockets.asyncio.client.connect", self.connect)

    def reply(self, kind, **data):
        self.incoming.put_nowait(json.dumps(dict(type=kind, **data)))

    def complete(self, *calls, usage=None):
        items = [
            {"type": "function_call", "name": name, "call_id": key, "arguments": json.dumps(args)}
            for name, key, args in calls
        ]
        response = {"status": "completed", "output": items}
        if usage is not None:
            response["usage"] = usage
        self.reply("response.done", response=response)

    async def recv(self):
        event = await self.incoming.get()
        if isinstance(event, BaseException):
            raise event
        return event

    async def close(self):
        self.closed = True

    def request_image(self):
        self.reply("response.text.delta", delta="Waiting for image")
        self.complete(usage={"input_tokens": 20, "output_tokens": 2})

    async def send(self, data):
        item = json.loads(data)
        self.outgoing.append(item)
        if item["type"] == "session.update":
            self.reply("session.updated")
        elif item["type"] == "input_audio_buffer.commit":
            self.reply("input_audio_buffer.committed")
        elif item["type"] == "input_audio_buffer.clear":
            self.reply("input_audio_buffer.cleared")
        elif item["type"] == "response.create":
            if self._continuing:
                self.continuations.append(item)
                self.on_continuation()
                return
            self.requests.put_nowait(item)
            if self.on_request:
                self.on_request()

    def visible_tools(self):
        latest = next(m["session"] for m in reversed(self.outgoing) if "tools" in m.get("session", {}))
        return {tool["function"]["name"] for tool in latest["tools"]}

    def outputs(self):
        return {
            i["item"]["call_id"]: json.loads(i["item"]["output"])
            for i in self.outgoing
            if i["type"] == "conversation.item.create" and i["item"].get("type") == "function_call_output"
        }


def stream_fixture(monkeypatch, **settings):
    from computer_use_agent.cli import realtime_ui
    from computer_use_agent.cli.realtime_config import profile_from_settings

    peer = Peer(monkeypatch)
    events = []
    profile = profile_from_settings(settings)
    stream = realtime_ui.Stream(events.append, profile=profile)

    async def emit(action, **fields):
        await stream.receive({"action": action, "id": "turn", **fields})

    return peer, stream, emit, events


async def speak(emit):
    for _ in range(15):
        await emit("audio", pcm=PCM)


async def wait_output(peer, key):
    while key not in peer.outputs():
        await asyncio.sleep(0.001)
    return peer.outputs()[key]
