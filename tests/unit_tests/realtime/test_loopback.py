# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise a real asyncio socket locally with a simulated Model Studio server."""

import asyncio
import json

import pytest
from websockets.asyncio import client, server

from computer_use_agent.realtime import DashScopeRealtime
from computer_use_agent.realtime.session import read_response


def test_loopback_text_delta(monkeypatch):
    connect = client.connect
    events = []

    async def handler(peer):
        async def receive():
            data = json.loads(await peer.recv())
            events.append(data["type"])
            return data

        async def send(kind, **kwargs):
            await peer.send(json.dumps({"type": kind, **kwargs}))

        assert peer.request.headers["Authorization"] == "Bearer test-key"
        await send("session.created")
        await receive()
        await send("session.updated")
        await receive()
        await receive()
        await send("input_audio_buffer.committed")
        await receive()
        await send("response.created", response={"id": "r1"})
        await send("response.text.delta", delta="received", response_id="r1")
        await send("response.done", response={"id": "r1", "status": "completed", "output": []})
        await peer.wait_closed()

    async def run():
        async with server.serve(handler, "127.0.0.1", 0) as listener:
            port = listener.sockets[0].getsockname()[1]

            def local(_url, **kwargs):
                return connect(f"ws://127.0.0.1:{port}", proxy=None, **kwargs)

            monkeypatch.setattr(client, "connect", local)
            async with DashScopeRealtime(workspace_id="fixture", api_key="test-key", timeout=2) as session:
                await session.push_audio(bytes(3200))
                await session.decide()
                output = []
                await read_response(session, output.append, None, set())
                assert output == ["received"]

    asyncio.run(run())
    assert events == ["session.update", "input_audio_buffer.append", "input_audio_buffer.commit", "response.create"]


def test_panel_voice_through_harness_and_local_mcp(monkeypatch):
    """Drive the panel wire protocol without microphone access or native desktop actions."""
    import base64

    pytest.importorskip("openjiuwen")
    from computer_use_agent.cli import live

    connect = client.connect
    pcm = base64.b64encode(bytes(3200)).decode("ascii")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "local-test")
    receipts = []
    completed = []

    async def handler(peer):
        async def receive(kind):
            data = json.loads(await peer.recv())
            assert data["type"] == kind
            return data

        async def send(kind, **data):
            await peer.send(json.dumps({"type": kind, **data}))

        async def respond(name, key, args):
            await receive("response.create")
            item = {"type": "function_call", "call_id": key, "name": name, "arguments": json.dumps(args)}
            await send("response.done", response={"status": "completed", "output": [item]})

        await send("session.created")
        config = await receive("session.update")
        assert "output tool calls only" in config["session"]["instructions"]
        tools = {spec["function"]["name"] for spec in config["session"]["tools"]}
        assert tools == {"computer_use", "computer_use_reset", "inspect_region", "finish_task", "update_intent"}
        await send("session.updated")
        assert (await receive("input_audio_buffer.append"))["audio"] == pcm
        complete = (await receive("session.update"))["session"]
        assert {spec["function"]["name"] for spec in complete["tools"]} == tools - {"update_intent", "inspect_region"}
        await send("session.updated")
        await receive("input_audio_buffer.commit")
        await send("input_audio_buffer.committed")
        await respond("computer_use", "first", {"code": "print(21 * 2)"})
        item = (await receive("conversation.item.create"))["item"]
        assert item["call_id"] == "first"
        receipts.append(json.loads(item["output"]))
        await respond("finish_task", "end", {"status": "needs_input", "message": "Which window?"})
        item = (await receive("conversation.item.create"))["item"]
        assert item["call_id"] == "end"
        completed.append(json.loads(item["output"]))
        # The same session and tools remain active. An empty completed reply suffices.
        await receive("response.create")
        await send("response.created", response={"id": "receipt"})
        await send("response.done", response={"id": "receipt", "status": "completed", "output": []})
        assert (await receive("input_audio_buffer.append"))["audio"] == pcm
        await receive("input_audio_buffer.commit")
        await send("input_audio_buffer.committed")
        await respond("finish_task", "answer", {"status": "answered", "message": "The calculation was 42."})
        item = (await receive("conversation.item.create"))["item"]
        assert item["call_id"] == "answer"
        completed.append(json.loads(item["output"]))
        await peer.wait_closed()

    async def run():
        async with server.serve(handler, "127.0.0.1", 0) as listener:
            port = listener.sockets[0].getsockname()[1]

            def local(_url, **kwargs):
                return connect(f"ws://127.0.0.1:{port}", proxy=None, **kwargs)

            monkeypatch.setattr(client, "connect", local)
            reader = asyncio.StreamReader()
            events = []

            def send(action, **values):
                reader.feed_data(json.dumps({"id": "job", "action": action, **values}).encode() + b"\n")

            def receive(line):
                event = json.loads(line)
                events.append(event)
                if event["type"] == "ready":
                    send("audio", pcm=pcm)
                    send("finish")
                if event["type"] == "result":
                    if event["outcome"] == "needs_input":
                        for action in ("speech_start", "speech_audio", "speech_finish"):
                            send(action, utterance="extra", pcm=pcm)
                    else:
                        send("end_listening")
                if event["type"] in ("done", "error", "cancelled"):
                    reader.feed_eof()

            send("start", kind="voice", execute=True, listening=True)
            await asyncio.wait_for(live.serve(reader, receive), 30)
            assert [e["text"] for e in events if e["type"] == "result"] == ["Which window?", "The calculation was 42."]
            assert completed == [{"success": True, "status": "needs_input"}, {"success": True, "status": "answered"}]
            assert events[-1].get("outcome") == "answered", events
            assert events[-1]["text"] == "The calculation was 42."
            assert events[-1]["calls"] == 1 and len(receipts) == 1
            assert receipts[0]["success"] and "42" in receipts[0]["content"]

    asyncio.run(run())


@pytest.mark.usefixtures("panel_protocol")
def test_panel_followup_keeps_execution_session(monkeypatch):
    from computer_use_agent.cli import realtime_ui

    connect = client.connect
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "local-test")
    sessions = []
    speaking = asyncio.Event()
    approved = asyncio.Event()

    async def handler(peer):
        async def receive(kind):
            data = json.loads(await peer.recv())
            assert data["type"] == kind
            return data

        async def send(kind, **fields):
            await peer.send(json.dumps({"type": kind, **fields}))

        async def turn(*, first=False):
            audio = (await receive("input_audio_buffer.append"))["audio"]
            if first:
                assert "tools" in (await receive("session.update"))["session"]
                await send("session.updated")
            await receive("input_audio_buffer.commit")
            await send("input_audio_buffer.committed")
            await receive("response.create")
            return audio

        await send("session.created")
        config = (await receive("session.update"))["session"]
        await send("session.updated")
        sessions.append(await turn(first=True))
        assert "tools" in config
        speaking.set()
        await approved.wait()
        await send("response.done", response={"status": "completed", "output": []})
        assert await turn() == "Y2Q="
        await send("response.text.delta", delta="新的答复")
        final = {
            "type": "function_call",
            "call_id": "ok",
            "name": "finish_task",
            "arguments": json.dumps({"status": "answered", "message": "新的答复"}),
        }
        await send("response.done", response={"status": "completed", "output": [final]})
        await peer.wait_closed()

    async def scenario():
        async with server.serve(handler, "127.0.0.1", 0) as listener:
            port = listener.sockets[0].getsockname()[1]

            def local(_url, **kwargs):
                return connect(f"ws://127.0.0.1:{port}", proxy=None, **kwargs)

            monkeypatch.setattr(client, "connect", local)
            events = []

            def report(event):
                events.append(event)
                if event.get("accepted") is True:
                    approved.set()

            panel = realtime_ui.Stream(report)
            await panel.receive({"action": "start", "id": "one", "kind": "voice", "listening": True})
            await panel.receive({"action": "audio", "id": "one", "pcm": "YWI="})
            await panel.receive({"action": "finish", "id": "one"})
            await speaking.wait()
            for action in ("speech_start", "speech_audio", "speech_finish"):
                await panel.receive({"action": action, "id": "one", "utterance": "u1", "pcm": "Y2Q="})
            await panel.receive({"action": "end_listening", "id": "one"})
            await panel.job
            assert events[-1]["type"] == "done" and {e["id"] for e in events} == {"one"}
            assert [e["text"] for e in events if e["type"] == "text"] == ["新的答复"]

    async def run():
        await asyncio.wait_for(scenario(), 8)

    asyncio.run(run())
    assert sessions == ["YWI="]
