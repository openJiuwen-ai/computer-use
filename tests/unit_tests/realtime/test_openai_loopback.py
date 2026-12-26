# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Drive the panel and real Harness against a local WebSocket. Stub only desktop dispatch."""

import asyncio
import json
from base64 import b64decode, b64encode
from types import SimpleNamespace

import pytest
from websockets.asyncio import client, server

from computer_use_agent.cli import live


def test_openai_panel_streams_executes_and_accepts_spoken_followup(tmp_path, monkeypatch):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "test-key")
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    profile = tmp_path / "realtime.json"
    profile.write_text('{"provider":"openai","model":"local-test"}', encoding="utf-8")
    original_connect = client.connect
    connections, calls, receipts, events = [], [], [], []
    streamed = asyncio.Event()
    pcm = b"\x00\x10" * 1600

    async def dispatch(self, name, inputs, *, before_dispatch):
        assert not self.config.allow_global_input and self.connection._turn.get() is not None
        assert before_dispatch()
        calls.append((name, inputs))
        return SimpleNamespace(success=True, data={"content": "42"}, error=None)

    monkeypatch.setattr(ComputerUseToolkit, "call", dispatch)

    async def handler(peer):
        async def receive(kind):
            data = json.loads(await peer.recv())
            assert data["type"] == kind
            if kind in {"session.update", "response.create"}:
                assert "update_intent" not in str(data)
                assert "Speech arrives in fragments" not in str(data)
            return data

        async def emit(kind, **fields):
            await peer.send(json.dumps({"type": kind, **fields}))

        async def call(key, name, **arguments):
            fields = {"call_id": key, "arguments": json.dumps(arguments)}
            await emit("response.function_call_arguments.done", **fields)
            item = {"type": "function_call", "name": name, **fields}
            await emit("response.done", response={"status": "completed", "output": [item]})

        async def receipt(key):
            item = (await receive("conversation.item.create"))["item"]
            assert item["type"] == "function_call_output" and item["call_id"] == key
            receipts.append(json.loads(item["output"]))

        assert peer.request.headers["Authorization"] == "Bearer test-key"
        await emit("session.created")
        config = (await receive("session.update"))["session"]
        assert {tool["name"] for tool in config["tools"]} == {"computer_use", "computer_use_reset", "inspect_region", "finish_task"}
        await emit("session.updated")
        message = (await receive("conversation.item.create"))["item"]
        assert message["content"] == [{"type": "input_text", "text": "calculate"}]
        await receive("response.create")
        await emit("response.output_text.delta", delta="checking")
        # The panel must receive the delta before the function call is complete.
        await asyncio.wait_for(streamed.wait(), 5)
        await call("one", "computer_use", code="print(42)")
        await receipt("one")
        await receive("response.create")
        await call("two", "finish_task", status="needs_input", message="Where next?")
        await receipt("two")
        # Pass the incremental audio threshold without a premature OpenAI commit.
        for _ in range(16):
            assert b64decode((await receive("input_audio_buffer.append"))["audio"]) == b"\x00\x10" * 2400
        await receive("input_audio_buffer.commit")
        await emit("input_audio_buffer.committed")
        await receive("response.create")
        await call("three", "finish_task", status="answered", message="42")
        await receipt("three")
        await peer.wait_closed()

    async def run():
        async with server.serve(handler, "127.0.0.1", 0) as listener:
            port = listener.sockets[0].getsockname()[1]

            def local(url, **kwargs):
                connections.append(url)
                return original_connect(f"ws://127.0.0.1:{port}", proxy=None, **kwargs)

            monkeypatch.setattr(client, "connect", local)
            reader = asyncio.StreamReader()

            def send(action, **fields):
                reader.feed_data(json.dumps({"action": action, "id": "job", **fields}).encode() + b"\n")

            def receive(line):
                event = json.loads(line)
                events.append(event)
                if event["type"] == "text" and event["text"] == "checking":
                    streamed.set()
                if event["type"] == "result":
                    if event["outcome"] == "needs_input":
                        send("speech_start", utterance="followup")
                        for _ in range(16):
                            send("speech_audio", utterance="followup", pcm=b64encode(pcm).decode())
                        send("speech_finish", utterance="followup")
                    else:
                        send("end_listening")
                if event["type"] in {"done", "error", "cancelled"}:
                    reader.feed_eof()

            send("start", kind="text", text="calculate", execute=True, listening=True)
            await asyncio.wait_for(live.serve(reader, receive, realtime_config=profile), 30)

    asyncio.run(run())
    assert connections == ["wss://api.openai.com/v1/realtime?model=local-test"]
    assert calls == [("computer_use", {"code": "print(42)"})]
    assert receipts[0] == {"success": True, "content": "42"}
    assert receipts[1] == {"success": True, "status": "needs_input"}
    assert receipts[2] == {"success": True, "status": "answered"}
    assert [item["text"] for item in events if item["type"] == "result"] == ["Where next?", "42"]
    assert events[-1]["type"] == "done" and events[-1]["outcome"] == "answered"
    assert "test-key" not in str(events)
