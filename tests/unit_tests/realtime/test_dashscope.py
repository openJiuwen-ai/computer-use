# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the manual WebSocket wire contract without a cloud account."""

import asyncio
import json
import tomllib
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from computer_use_agent.realtime import DashScopeRealtime, FunctionCall, Response, ToolSpec, run_response


def event(kind, **kwargs):
    return json.dumps({"type": kind, **kwargs})


CALL = {"call_id": "id", "name": "lookup", "arguments": '{"x": 1}'}
ACK = event("input_audio_buffer.committed")
DONE = event("response.done", response={"id": "r", "status": "completed", "output": []})


def client(**options):
    return DashScopeRealtime(workspace_id="test-workspace", api_key="test-token", **options)


@pytest.fixture
def socket(monkeypatch):
    ws = AsyncMock()
    connect = AsyncMock(return_value=ws)
    monkeypatch.setattr("websockets.asyncio.client.connect", connect)
    ws.connector = connect
    ws.events = [event("session.created"), event("session.updated")]

    async def receive():
        return ws.events.pop(0)

    ws.recv.side_effect = receive
    return ws


def sent(ws):
    return [json.loads(call.args[0]) for call in ws.send.await_args_list]


def image(fmt="JPEG"):
    buffer = BytesIO()
    Image.new("RGB", (16, 12)).save(buffer, fmt)
    return buffer.getvalue()


def test_manual_media_tool_continuation_and_next_turn(socket):
    tool = ToolSpec("lookup", "Find", {"type": "object"})
    socket.events.extend(
        [
            ACK,
            event("response.created", response={"id": "r"}),
            event("response.function_call_arguments.delta", delta='{"x":'),
            event("response.function_call_arguments.done", **CALL),
            event(
                "response.done",
                response={
                    "id": "r",
                    "status": "completed",
                    "output": [{"type": "function_call", **CALL}],
                    "usage": {"input_tokens": 10, "output_tokens": 2},
                },
            ),
            event("conversation.item.created"),
            event("response.text.delta", delta="ok"),
            event("response.text.done", text="ok"),
            DONE,
            ACK,
            event("response.text.done", text="second"),
            DONE,
        ]
    )
    execute = AsyncMock(return_value="found")
    replies, output = [], []

    async def run():
        async with client(tools=(tool,), instructions="Visual task") as session:
            await session.push_audio(b"ab")
            await session.push_frame(image())
            await session.push_audio(b"cd")
            await session.commit()
            await run_response(session, on_text=output.append, execute=execute, on_response=replies.append)
            with pytest.raises(RuntimeError, match="audio"):
                await session.push_frame(image())
            await session.push_audio(b"ef")
            await session.commit()
            await run_response(session, on_text=output.append)

    asyncio.run(run())
    assert output == ["ok", "second"]
    call = FunctionCall("id", "lookup", {"x": 1})
    assert replies == [Response((call,), 10, 2), Response()]
    execute.assert_awaited_once_with(call)
    socket.close.assert_awaited_once()
    url = socket.connector.await_args.args[0]
    assert (
        url == "wss://test-workspace.cn-beijing.maas.aliyuncs.com/api-ws/v1/realtime?model=qwen3.8-omni-flash-realtime"
    )
    assert socket.connector.await_args.kwargs["additional_headers"] == {"Authorization": "Bearer test-token"}
    requests = sent(socket)
    assert [item["type"] for item in requests] == [
        "session.update",
        "input_audio_buffer.append",
        "input_image_buffer.append",
        "input_audio_buffer.append",
        "input_audio_buffer.commit",
        "response.create",
        "conversation.item.create",
        "response.create",
        "input_audio_buffer.append",
        "input_audio_buffer.commit",
        "response.create",
    ]
    options = requests[0]["session"]
    assert options["turn_detection"] is None and options["modalities"] == ["text"]
    assert options["audio"]["input"]["format"]["sample_rate"] == 16000
    assert options["tools"][0]["function"]["name"] == "lookup"
    assert b64decode(requests[1]["audio"]) == b"ab"
    assert b64decode(requests[2]["image"]) == image()
    assert requests[6]["item"] == {"type": "function_call_output", "call_id": "id", "output": "found"}


def test_bad_inputs_are_not_sent(socket):
    async def run():
        async with client() as session:
            with pytest.raises(RuntimeError):
                await session.commit()
            with pytest.raises(ValueError):
                await session.push_audio(b"x")
            await session.push_audio(b"ab")
            for data in (image("PNG"), bytes(192 * 1024 + 1)):
                with pytest.raises(ValueError):
                    await session.push_frame(data)

    asyncio.run(run())
    assert len(sent(socket)) == 2


@pytest.mark.parametrize(
    "ending",
    [
        event("response.done", response={"status": "failed"}),
        event("response.done", response={"status": "cancelled"}),
        event("error", error={"code": "bad", "message": "test-token"}),
    ],
)
def test_incomplete_tool_call_never_dispatched(socket, ending):
    socket.events.extend([ACK, event("response.function_call_arguments.done", **CALL), ending])
    execute = AsyncMock()

    async def run():
        async with client() as session:
            await session.push_audio(b"ab")
            await session.commit()
            await run_response(session, on_text=str, execute=execute)

    with pytest.raises(RuntimeError) as error:
        asyncio.run(run())
    assert "test-token" not in str(error.value)
    execute.assert_not_called()
    socket.close.assert_awaited_once()


def test_interrupt_race_discards_even_a_completed_response(socket):
    socket.events.extend([ACK, event("response.function_call_arguments.done", **CALL), DONE])

    async def run():
        async with client() as session:
            await session.push_audio(b"ab")
            await session.commit()
            await session.interrupt()
            await session.interrupt()
            await run_response(session, on_text=str)

    with pytest.raises(RuntimeError, match="cancelled"):
        asyncio.run(run())
    assert sum(item["type"] == "response.cancel" for item in sent(socket)) == 1


def test_handshake_timeout_closes_connection(socket):
    async def stall():
        await asyncio.Event().wait()

    socket.recv.side_effect = stall
    with pytest.raises(TimeoutError):
        asyncio.run(client(timeout=0.01).__aenter__())
    socket.close.assert_awaited_once()


def test_workspace_cannot_redirect_credentials():
    with pytest.raises(ValueError):
        DashScopeRealtime(workspace_id="host.invalid/", api_key="key")


@pytest.mark.parametrize("replace", [False, True])
def test_no_action_from_superseded_or_discarded_arguments(socket, replace):
    socket.events.extend(
        [
            ACK,
            event("response.created", response={"id": "a"}),
            event("response.function_call_arguments.done", response_id="a", **CALL),
        ]
    )
    if replace:
        socket.events.append(event("response.created", response={"id": "b"}))
    socket.events.extend(
        [event("response.done", response={"id": "b" if replace else "a", "status": "completed", "output": []}), DONE]
    )
    execute = AsyncMock(return_value="unreachable")

    async def run():
        async with client() as session:
            await session.push_audio(b"ab")
            await session.commit()
            await run_response(session, on_text=str, execute=execute)

    with pytest.raises(RuntimeError, match="Inconsistent|Unrelated"):
        asyncio.run(run())
    execute.assert_not_called()


def test_cannot_replay_call_id_in_next_turn(socket):
    for resp in ("a", "b"):
        socket.events.extend(
            [
                ACK,
                event("response.created", response={"id": resp}),
                event(
                    "response.done",
                    response={"id": resp, "status": "completed", "output": [{"type": "function_call", **CALL}]},
                ),
                DONE,
            ]
        )
    execute = AsyncMock(return_value="ok")

    async def run():
        async with client() as session:
            for _ in range(2):
                await session.push_audio(b"ab")
                await session.commit()
                await run_response(session, on_text=str, execute=execute)

    with pytest.raises(RuntimeError, match="repeated"):
        asyncio.run(run())
    execute.assert_awaited_once()


def test_tool_output_precedes_visual_input_and_one_confirmed_continuation(socket):
    socket.events.extend(
        [
            ACK,
            event("response.done", response={"status": "completed", "output": [{"type": "function_call", **CALL}]}),
            event("conversation.item.created"),
            ACK,
            DONE,
        ]
    )

    async def run():
        async with client() as session:
            await session.push_audio(bytes(3200))
            await session.commit()
            async for reply in session.response():
                assert reply.calls
            await session.submit_results({"id": "ok"}, frames=(image(), image()))
            await run_response(session, on_text=str)

    asyncio.run(run())
    requests = sent(socket)
    kinds = [item["type"] for item in requests]
    assert kinds.count("response.create") == 2
    assert kinds[-2:] == ["input_audio_buffer.commit", "response.create"]
    start = kinds.index("conversation.item.create") + 1
    chunks = requests[start:-2]
    offsets = []
    size = 0
    for item in chunks:
        if item["type"] == "input_audio_buffer.append":
            audio = b64decode(item["audio"])
            assert audio == bytes(3200)
            size += len(audio)
        else:
            assert item["type"] == "input_image_buffer.append" and b64decode(item["image"]) == image()
            offsets.append(size)
    assert len(offsets) == 2 and offsets[0] > 0 and offsets[1] - offsets[0] >= 32000
    assert size - offsets[-1] >= 32000


def test_realtime_installs_async_socks_support():
    project = tomllib.loads((Path(__file__).resolve().parents[3] / "pyproject.toml").read_text(encoding="utf-8"))
    runtime = project["project"]["optional-dependencies"]["realtime"]
    tests = project["dependency-groups"]["test"]
    assert any(dep.startswith("python-socks[asyncio]") and dep in tests for dep in runtime)


def test_realtime_uses_system_socks_proxy(monkeypatch):
    from python_socks.async_.asyncio import Proxy

    # Exercise websockets' SOCKS path but stop before opening a network connection.
    connect = AsyncMock(side_effect=OSError("proxy probe"))
    monkeypatch.setattr("websockets.asyncio.client.get_proxy", lambda _: "socks5h://127.0.0.1:1080")
    monkeypatch.setattr(Proxy, "connect", connect)

    async def run():
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "create_connection", AsyncMock(side_effect=AssertionError("unexpected network I/O")))
        with pytest.raises(OSError, match="proxy probe"):
            async with client():
                pytest.fail("Unexpected real connection")

    asyncio.run(run())
    assert connect.await_count == 1
    assert connect.await_args.args[:2] == ("test-workspace.cn-beijing.maas.aliyuncs.com", 443)


def test_reprompt_uses_existing_session_without_replaying_input_or_overwriting_the_task(socket):
    socket.events.extend([ACK, DONE, event("session.updated"), ACK, DONE, event("session.updated"), ACK, DONE])

    async def run():
        async with client(instructions="original goal") as session:
            await session.push_audio(b"ab")
            await session.commit()
            await run_response(session, on_text=str)
            for reminder in ("first check", "second check"):
                await session.reprompt(reminder)
                await run_response(session, on_text=str)

    asyncio.run(run())
    messages = sent(socket)
    for offset, reminder in ((4, "first check"), (8, "second check")):
        stop = offset + 4
        update, sound, commit, request = messages[offset:stop]
        assert update["type"] == "session.update"
        assert update["session"] == {"instructions": "original goal\n" + reminder}
        assert sound["type"] == "input_audio_buffer.append" and b64decode(sound["audio"]) == bytes(3200)
        assert commit["type"] == "input_audio_buffer.commit"
        assert request["type"] == "response.create"


def test_reprompt_never_consumes_inflight_audio_or_bypasses_pending_tool(socket):
    socket.events.extend(
        [ACK, event("response.done", response={"status": "completed", "output": [{"type": "function_call", **CALL}]})]
    )

    async def run():
        async with client() as session:
            await session.push_audio(b"ab")
            with pytest.raises(RuntimeError):
                await session.reprompt("invalid")
            await session.commit()
            async for _ in session.response():
                pass
            with pytest.raises(RuntimeError):
                await session.reprompt("invalid")

    asyncio.run(run())
    assert sum(msg["type"] == "session.update" for msg in sent(socket)) == 1


def test_typed_input_uses_dashscope_instructions_and_audio_primer(socket):
    socket.events.extend([ACK, DONE])

    async def run():
        async with client(instructions="Answer briefly", text="Question") as session:
            await session.push_frame(image())
            await session.commit()
            await run_response(session, on_text=str)

    asyncio.run(run())
    requests = sent(socket)
    assert requests[0]["session"]["instructions"] == "Answer briefly\nUser task (typed, no speech): Question"
    assert b64decode(requests[1]["audio"]) == bytes(3200)
    assert requests[2]["type"] == "input_image_buffer.append"
