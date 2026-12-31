# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the DashScope WebSocket wire contract without a cloud account."""

import asyncio
import json
import tomllib
from base64 import b64decode
from io import BytesIO
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from computer_use_agent.realtime import DashScopeRealtime, FunctionCall, Response, ToolSpec, dashscope_realtime
from computer_use_agent.realtime.session import read_response


def event(kind, **kwargs):
    return json.dumps({"type": kind, **kwargs})


CALL = {"call_id": "id", "name": "lookup", "arguments": '{"x": 1}'}
ACK = event("input_audio_buffer.committed")
DONE = event("response.done", response={"id": "r", "status": "completed", "output": []})


def client(**options):
    return DashScopeRealtime(workspace_id="test-workspace", api_key="test-token", **options)


def test_provider_supports_decisions_during_active_speech():
    assert client().supports_incremental is True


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


def test_only_successfully_written_qwen_frames_trigger_the_upload_callback(socket):
    uploads = []

    async def run():
        async with client() as session:
            await session.stream_frame(image(), on_sent=lambda: uploads.append("first"))
            assert uploads == ["first"]
            await session.push_audio(bytes(32000))
            socket.send.side_effect = OSError("upload interrupted")
            with pytest.raises(OSError):
                await session.stream_frame(image(), on_sent=lambda: uploads.append("second"))

    asyncio.run(run())
    assert uploads == ["first"]


def test_media_tool_continuation_and_next_turn(socket):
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
            await session.decide()
            reply = await read_response(session, output.append, replies.append, set())
            (call,) = reply.calls
            await session.send_tool_result(call.call_id, await execute(call))
            await session.decide()
            await read_response(session, output.append, replies.append, set())
            with pytest.raises(RuntimeError, match="audio"):
                await session.push_frame(image())
            await session.push_audio(b"ef")
            await session.decide()
            await read_response(session, output.append, None, set())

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
                await session.decide()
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
            await session.decide()
            reply = await read_response(session, str, None, set())
            for call in reply.calls:
                await execute(call)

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
            await session.decide()
            await session.interrupt()
            await session.interrupt()
            await read_response(session, str, None, set())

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
            await session.decide()
            reply = await read_response(session, str, None, set())
            for call in reply.calls:
                await execute(call)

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
                await session.decide()
                reply = await read_response(session, str, None, set())
                (call,) = reply.calls
                await session.send_tool_result(call.call_id, await execute(call))
                await session.decide()
                await read_response(session, str, None, set())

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
            await session.decide()
            async for reply in session.response():
                assert reply.calls
            await session.send_tool_result("id", "ok")
            await session.stream_frame(image())
            await session.stream_frame(image())
            await session.decide()
            await read_response(session, str, None, set())

    asyncio.run(run())
    requests = sent(socket)
    kinds = [item["type"] for item in requests]
    assert kinds.count("response.create") == 2
    assert kinds[-2:] == ["input_audio_buffer.commit", "response.create"]
    start = kinds.index("conversation.item.create") + 1
    chunks = requests[start:-2]
    assert [item["type"] for item in chunks] == [
        "input_audio_buffer.append",
        "input_image_buffer.append",
        "input_audio_buffer.append",
        "input_image_buffer.append",
        "input_audio_buffer.append",
    ]
    assert [b64decode(item["audio"]) for item in chunks[::2]] == [bytes(3200), bytes(32000), bytes(32000)]
    assert [b64decode(item["image"]) for item in chunks[1::2]] == [image(), image()]


def test_nine_typed_screenshots_space_media_through_commit(socket, monkeypatch):
    clock = 0.0
    writes = []

    async def advance(seconds):
        nonlocal clock
        clock += seconds

    async def record(payload):
        writes.append((json.loads(payload)["type"], clock))

    monkeypatch.setattr(dashscope_realtime, "monotonic", lambda: clock)
    monkeypatch.setattr(dashscope_realtime, "sleep", advance)
    socket.send.side_effect = record

    async def run():
        async with client(text="inspect") as session:
            for index in range(9):
                call = {"type": "function_call", **CALL, "call_id": str(index)}
                output = [call] if index < 8 else []
                socket.events.extend([ACK, event("response.done", response={"status": "completed", "output": output})])
                await session.stream_frame(image())
                await session.decide()
                reply = await read_response(session, str, None, set())
                if reply.calls:
                    await session.send_tool_result(reply.calls[0].call_id, "ok")
            assert session.audio_bytes == 9 * 35200

    asyncio.run(run())
    media = [(kind, at) for kind, at in writes if kind.startswith("input_")]
    assert len(media) == 9 * 4
    for start in range(0, len(media), 4):
        end = start + 4
        kinds, times = zip(*media[start:end])
        assert kinds == (
            "input_audio_buffer.append",
            "input_image_buffer.append",
            "input_audio_buffer.append",
            "input_audio_buffer.commit",
        )
        assert [b - a for a, b in pairwise(times)] == pytest.approx([0.04] * 3)
    assert sum(kind == "response.create" for kind, _ in writes) == 9


def test_real_speech_reduces_padding_without_rounding_or_extra_delay(socket, monkeypatch):
    clock = 0.0
    sleep = AsyncMock()
    monkeypatch.setattr(dashscope_realtime, "monotonic", lambda: clock)
    monkeypatch.setattr(dashscope_realtime, "sleep", sleep)
    socket.events.append(ACK)
    speech = b"ab" * 4250

    async def run():
        nonlocal clock
        async with client() as session:
            await session.push_audio(b"cd")
            await session.stream_frame(image())
            await session.push_audio(speech)
            sleep.assert_not_awaited()
            clock += 0.5
            await session.decide()
            sleep.assert_awaited_once()

    asyncio.run(run())
    chunks = [b64decode(item["audio"]) for item in sent(socket) if "audio" in item]
    assert chunks == [b"cd", speech, bytes(32000 - len(speech))]


def test_stop_while_waiting_after_image_never_sends_padding_or_commit(socket, monkeypatch):
    monkeypatch.setattr(dashscope_realtime, "monotonic", lambda: 1.0)
    monkeypatch.setattr(dashscope_realtime, "sleep", AsyncMock(side_effect=asyncio.CancelledError))

    async def run():
        async with client() as session:
            await session.push_audio(b"ab")
            await session.stream_frame(image())
            with pytest.raises(asyncio.CancelledError):
                await session.decide()

    asyncio.run(run())
    assert [item["type"] for item in sent(socket)] == [
        "session.update",
        "input_audio_buffer.append",
        "input_image_buffer.append",
    ]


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


def test_guidance_uses_existing_session_without_replaying_input_or_overwriting_the_task(socket):
    socket.events.extend([ACK, DONE, event("session.updated"), DONE, event("session.updated"), DONE])

    async def run():
        async with client(instructions="original goal") as session:
            await session.push_audio(b"ab")
            await session.decide()
            await read_response(session, str, None, set())
            for reminder in ("first check", "second check"):
                await session.decide(reminder)
                await read_response(session, str, None, set())

    asyncio.run(run())
    messages = sent(socket)
    for offset, reminder in ((4, "first check"), (6, "second check")):
        update, request = messages[offset], messages[offset + 1]
        assert update["type"] == "session.update"
        assert update["session"] == {"instructions": "original goal\n" + reminder}
        assert request["type"] == "response.create"


def test_decision_rejects_a_second_active_response_and_unmatched_tool_output(socket):
    socket.events.extend(
        [ACK, event("response.done", response={"status": "completed", "output": [{"type": "function_call", **CALL}]})]
    )

    async def run():
        async with client() as session:
            await session.push_audio(b"ab")
            await session.decide()
            with pytest.raises(RuntimeError):
                await session.decide("invalid")
            await read_response(session, str, None, set())
            with pytest.raises(ValueError):
                await session.send_tool_result("unmatched", "bad")
            await session.send_tool_result("id", "ok")
            with pytest.raises(ValueError):
                await session.send_tool_result("id", "bad")

    asyncio.run(run())
    assert [event["item"]["output"] for event in sent(socket) if "item" in event] == ["ok"]


def test_typed_input_uses_dashscope_instructions_and_audio_primer(socket):
    socket.events.extend([ACK, DONE])

    async def run():
        async with client(instructions="Answer briefly", text="Question") as session:
            await session.push_frame(image())
            await session.decide()
            await read_response(session, str, None, set())

    asyncio.run(run())
    requests = sent(socket)
    assert requests[0]["session"]["instructions"] == "Answer briefly\nUser task (typed, no speech): Question"
    assert b64decode(requests[1]["audio"]) == bytes(3200)
    assert requests[2]["type"] == "input_image_buffer.append"


@pytest.mark.parametrize("typed", [True, False])
def test_offline_probe_uses_one_confirmed_call_and_no_desktop(monkeypatch, typed):
    from manual import qwen_realtime
    from peer import Peer

    peer = Peer(monkeypatch)
    requests = []

    def answer():
        requests.append(len(peer.outgoing))
        if len(requests) == 1:
            arguments = {} if typed else {"first": "red", "second": "blue"}
            peer.complete(("advance" if typed else "report_colors", "probe", arguments))
        else:
            result = json.dumps({"initial": "red", "middle": "purple", "final": "green"}) if typed else "OK-47"
            peer.reply("response.text.delta", delta=result)
            peer.complete()

    peer.on_request = answer
    if typed:
        asyncio.run(qwen_realtime.check_text())
    else:

        async def no_pacing(_delay):
            return None

        monkeypatch.setattr(qwen_realtime.asyncio, "sleep", no_pacing)
        wav = SimpleNamespace(getnframes=lambda: 51200, readframes=lambda count: bytes(2 * count))
        asyncio.run(qwen_realtime.check(wav))
    assert len(requests) == 2 and peer.closed
    assert peer.outputs() == {"probe": {"completed": True} if typed else {"receipt": "OK-47"}}
    assert sum(item["type"] == "input_image_buffer.append" for item in peer.outgoing) == (3 if typed else 2)
