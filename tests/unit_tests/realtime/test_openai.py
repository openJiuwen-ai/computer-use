# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""OpenAI Realtime GA wire contract. No provider or microphone access."""

import asyncio
import json
import struct
from base64 import b64decode
from io import BytesIO
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.openai_realtime import OpenAIRealtime
from computer_use_agent.realtime.runtime import RealtimeRuntime
from computer_use_agent.realtime.session import FunctionCall, Response, ToolSpec
from computer_use_agent.realtime.vision import ActionVision, Frame


@pytest.fixture
def socket(monkeypatch):
    ws = AsyncMock()
    ws.connect = AsyncMock(return_value=ws)
    monkeypatch.setattr("websockets.asyncio.client.connect", ws.connect)
    ws.events = [{"type": "session.created"}, {"type": "session.updated"}]
    ws.recv.side_effect = lambda: json.dumps(ws.events.pop(0))
    return ws


def sent(socket):
    return [json.loads(call.args[0]) for call in socket.send.await_args_list]


def done(*items):
    return {"type": "response.done", "response": {"status": "completed", "output": list(items)}}


def _frame(number):
    image = BytesIO()
    Image.new("RGB", (4, 3), (30 * number, 0, 0)).save(image, "JPEG")
    return Frame(image.getvalue(), number, (4, 3), (4, 3), 1, 2)


@pytest.mark.parametrize(
    "count,boundary,fail,expected",
    [(5, "end", False, [1, 2, 3, 4]), (2, "abort", False, [1]), (2, "end", True, [0])],
)
def test_runtime_counts_only_delivered_images(socket, count, boundary, fail, expected):
    frames = [_frame(i) for i in range(count)]
    uploaded = []
    incoming = asyncio.Queue()
    metrics = RealtimeMetrics()
    metrics.vision_mode = "pinned"

    async def send(message):
        event = json.loads(message)
        if event["type"] == "response.create":
            incoming.put_nowait(json.dumps(done()))
        elif event["type"] == "conversation.item.create":
            if fail and uploaded:
                raise OSError("image upload interrupted")
            part = event["item"]["content"][0]
            assert part["type"] == "input_image"
            uploaded.append(b64decode(part["image_url"].split(",")[1]))

    async def waiting_audio():
        # Drive the command queue directly so sampling frequency cannot influence eviction.
        yield await asyncio.Future()

    async def run():
        async with asyncio.timeout(2), OpenAIRealtime(api_key="test-key") as session:
            socket.recv.side_effect = incoming.get
            socket.send.side_effect = send
            vision = ActionVision(None)
            runtime = RealtimeRuntime(session, metrics, vision, None, str, str, execute=False)
            async with runtime.running(waiting_audio(), None):
                runtime.commands.put_nowait(("start", None))
                for frame in frames:
                    runtime.commands.put_nowait(("frame", frame))
                runtime.commands.put_nowait((boundary, None))
                await runtime.next_decision()
                assert runtime.reference is frames[-1]

    if fail:
        with pytest.raises(OSError, match="upload interrupted"):
            asyncio.run(run())
    else:
        asyncio.run(run())
    assert uploaded == [frames[i].jpeg for i in expected]
    assert metrics.frames == len(uploaded)
    assert metrics.last_capture == frames[expected[-1]].captured_at


def test_streaming_keeps_audio_live_but_waits_for_tool_receipts_to_request_decisions(socket):
    item = {"type": "function_call", "name": "lookup", "call_id": "one", "arguments": "{}"}
    socket.events.extend([done(item), {"type": "input_audio_buffer.committed"}, done()])
    image = BytesIO()
    Image.new("RGB", (4, 3)).save(image, "JPEG")

    async def run():
        async with OpenAIRealtime(api_key="test-key", text="start") as session:
            assert session.supports_incremental is False
            await session.decide()
            async for reply in session.response():
                assert reply.calls[0].call_id == "one"
            await session.push_audio(bytes(3200))
            await session.stream_frame(image.getvalue())
            with pytest.raises(RuntimeError, match="pending"):
                await session.decide()
            await session.send_tool_result("one", "ok")
            await session.decide()
            assert [part async for part in session.response()] == [Response()]
            assert session.audio_bytes == 3200

    asyncio.run(run())
    events = sent(socket)
    assert [event["type"] for event in events[3:]] == [
        "input_audio_buffer.append",
        "conversation.item.create",
        "conversation.item.create",
        "input_audio_buffer.commit",
        "response.create",
    ]
    assert events[4]["item"]["type"] == "function_call_output"
    assert events[5]["item"]["content"][0]["type"] == "input_image"
    assert "update_intent" not in str(events)


def test_discard_uncommitted_speech_resets_the_resampler_without_synthetic_audio(socket):
    socket.events.extend([{"type": "input_audio_buffer.cleared"}, {"type": "input_audio_buffer.committed"}, done()])

    async def run():
        async with OpenAIRealtime(api_key="test-key") as session:
            await session.push_audio(struct.pack("<h", 900))
            image = BytesIO()
            Image.new("RGB", (4, 3)).save(image, "JPEG")
            await session.stream_frame(image.getvalue())
            await session.clear_media()
            await session.push_audio(bytes(3200))
            await session.decide()
            assert [part async for part in session.response()] == [Response()]
            assert session.audio_bytes == 3202

    asyncio.run(run())
    events = sent(socket)
    assert events[2]["type"] == "input_audio_buffer.clear"
    assert b64decode(events[3]["audio"]) == bytes(4800)
    assert not any(item["type"] == "conversation.item.create" for item in events)


def test_typed_task_and_single_response_correction_never_insert_fake_audio(socket):
    socket.events.extend(
        [
            {"type": "response.output_text.delta", "delta": "result"},
            {"type": "response.output_text.done", "text": "result"},
            done(),
            {"type": "response.output_text.done", "text": "checked"},
            done(),
        ]
    )

    async def run():
        async with OpenAIRealtime(api_key="test-key", instructions="rules", text="hello", model="my-model") as session:
            await session.decide()
            assert [part async for part in session.response()] == ["result", Response()]
            await session.decide("verify")
            assert [part async for part in session.response()] == ["checked", Response()]

    asyncio.run(run())
    socket.close.assert_awaited_once()
    assert socket.connect.await_args.args == ("wss://api.openai.com/v1/realtime?model=my-model",)
    assert socket.connect.await_args.kwargs["additional_headers"] == {"Authorization": "Bearer test-key"}
    update, task, first, reminder = sent(socket)
    assert update["type"] == "session.update"
    options = update["session"]
    assert options["type"] == "realtime" and options["output_modalities"] == ["text"]
    assert options["audio"]["input"] == {"format": {"type": "audio/pcm", "rate": 24000}, "turn_detection": None}
    assert options["instructions"] == "rules" and not options.get("tools")
    assert task["type"] == "conversation.item.create"
    assert task["item"] == {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hello"}]}
    assert first["type"] == reminder["type"] == "response.create"
    assert reminder["response"]["instructions"] == "rules\nverify"


def test_audio_frames_tools_and_followup_use_one_connection(socket):
    tool = ToolSpec("lookup", "find", {"type": "object"})
    image = BytesIO()
    Image.new("RGB", (4, 3)).save(image, "JPEG")
    jpeg = image.getvalue()
    ack = {"type": "input_audio_buffer.committed"}
    args = {"call_id": "id", "arguments": '{"x":1}'}
    socket.events.extend(
        [
            ack,
            {"type": "response.function_call_arguments.done", **args},
            done({"type": "function_call", "name": "lookup", **args}),
            done(),
            ack,
            done(),
        ]
    )

    async def run():
        async with OpenAIRealtime(api_key="test-key", tools=(tool,)) as session:
            with pytest.raises(RuntimeError):
                await session.decide()
            with pytest.raises(ValueError):
                await session.push_audio(b"x")
            await session.push_audio(struct.pack("<h", 0))
            await session.stream_frame(jpeg)
            await session.push_audio(struct.pack("<3h", 300, 600, 900))
            await session.decide()
            assert [part async for part in session.response()] == [Response((FunctionCall("id", "lookup", {"x": 1}),))]
            await session.send_tool_result("id", "ok")
            await session.stream_frame(jpeg)
            await session.decide()
            assert [part async for part in session.response()] == [Response()]
            await session.push_audio(bytes(3200))
            await session.decide()
            assert [part async for part in session.response()] == [Response()]

    asyncio.run(run())
    socket.connect.assert_awaited_once()
    events = sent(socket)
    assert [ev["type"] for ev in events] == [
        "session.update",
        "input_audio_buffer.append",
        "input_audio_buffer.append",
        "conversation.item.create",
        "input_audio_buffer.commit",
        "response.create",
        "conversation.item.create",
        "conversation.item.create",
        "response.create",
        "input_audio_buffer.append",
        "input_audio_buffer.commit",
        "response.create",
    ]
    assert events[0]["session"]["tools"] == [
        {"type": "function", "name": "lookup", "description": "find", "parameters": {"type": "object"}}
    ]
    assert events[6]["item"] == {"type": "function_call_output", "call_id": "id", "output": "ok"}
    assert events[3]["item"] == events[7]["item"]
    part = events[3]["item"]["content"][0]
    assert part["type"] == "input_image" and part["image_url"].startswith("data:image/jpeg;base64,")
    assert b64decode(part["image_url"].split(",")[1]) == jpeg
    pcm = b64decode(events[1]["audio"]) + b64decode(events[2]["audio"])
    assert struct.unpack("<6h", pcm) == (0, 100, 300, 500, 700, 900)
    assert b64decode(events[9]["audio"]) == bytes(4800)


@pytest.mark.parametrize("key", ["", "   ", "do-not-echo\nheader"])
def test_invalid_key_rejected_before_dial(socket, key):
    with pytest.raises(ValueError) as exc:
        OpenAIRealtime(api_key=key)
    assert "do-not-echo" not in str(exc.value)
    socket.connect.assert_not_called()
