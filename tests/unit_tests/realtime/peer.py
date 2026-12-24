# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""In-memory WebSocket peer for the real DashScope protocol, including observation-only clients."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest


class Peer:
    def __init__(self, monkeypatch):
        pytest.importorskip("websockets.asyncio.client")
        self.on_request = None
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

    def complete(self, *calls):
        items = [
            {"type": "function_call", "name": name, "call_id": key, "arguments": json.dumps(args)}
            for name, key, args in calls
        ]
        self.reply("response.done", response={"status": "completed", "output": items})

    async def recv(self):
        event = await self.incoming.get()
        if isinstance(event, BaseException):
            raise event
        return event

    async def close(self):
        self.closed = True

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
            self.requests.put_nowait(item)
            if self.on_request:
                self.on_request()

    def visible_tools(self):
        latest = next(m["session"] for m in reversed(self.outgoing) if m.get("session", {}).get("tools"))
        return {tool["function"]["name"] for tool in latest["tools"]}

    def outputs(self):
        return {
            i["item"]["call_id"]: json.loads(i["item"]["output"])
            for i in self.outgoing
            if i["type"] == "conversation.item.create" and i["item"].get("type") == "function_call_output"
        }
