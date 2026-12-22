# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise a real asyncio socket locally with a simulated Model Studio server."""

import asyncio
import json

from websockets.asyncio import client, server

from computer_use_agent.realtime import DashScopeRealtime, run_response


def test_loopback_manual_response(monkeypatch):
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
                await session.commit()
                output = []
                await run_response(session, on_text=output.append)
                assert output == ["received"]

    asyncio.run(run())
    assert events == ["session.update", "input_audio_buffer.append", "input_audio_buffer.commit", "response.create"]


def test_panel_voice_through_harness_and_local_mcp(monkeypatch):
    """Drive the panel wire protocol without microphone access or native desktop actions."""
    import base64

    import pytest

    pytest.importorskip("openjiuwen")
    from computer_use_agent.cli import realtime_ui

    connect = client.connect
    pcm = base64.b64encode(bytes(3200)).decode("ascii")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "local-test")
    receipts = []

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
        assert {spec["function"]["name"] for spec in config["session"]["tools"]} == {
            "computer_use",
            "computer_use_reset",
            "finish_task",
        }
        await send("session.updated")
        assert (await receive("input_audio_buffer.append"))["audio"] == pcm
        await receive("input_audio_buffer.commit")
        await send("input_audio_buffer.committed")
        await respond("computer_use", "first", {"code": "print(21 * 2)"})
        item = (await receive("conversation.item.create"))["item"]
        assert item["call_id"] == "first"
        receipts.append(json.loads(item["output"]))
        await respond("finish_task", "end", {"status": "needs_input", "message": "Which window?"})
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
                if event["type"] in ("done", "error", "cancelled"):
                    reader.feed_eof()

            send("start", kind="voice", execute=True)
            await asyncio.wait_for(realtime_ui.serve(reader, receive), 30)
            assert events[-1].get("outcome") == "needs_input", events
            assert events[-1]["text"] == "Which window?"
            assert events[-1]["calls"] == 1 and len(receipts) == 1
            assert receipts[0]["success"] and "42" in receipts[0]["content"]

    asyncio.run(run())
