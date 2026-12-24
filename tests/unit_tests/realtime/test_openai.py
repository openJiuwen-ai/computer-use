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

from computer_use_agent.realtime.openai_realtime import OpenAIRealtime
from computer_use_agent.realtime.session import FunctionCall, Response, ToolSpec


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
            await session.commit()
            assert [part async for part in session.response()] == ["result", Response()]
            await session.reprompt("verify")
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
                await session.commit()
            with pytest.raises(ValueError):
                await session.push_audio(b"x")
            await session.push_audio(struct.pack("<h", 0))
            await session.push_frame(jpeg)
            await session.push_audio(struct.pack("<3h", 300, 600, 900))
            await session.commit()
            assert [part async for part in session.response()] == [Response((FunctionCall("id", "lookup", {"x": 1}),))]
            await session.submit_results({"id": "ok"}, frames=(jpeg,))
            assert [part async for part in session.response()] == [Response()]
            await session.submit_results({}, speech=(bytes(3200),))
            assert [part async for part in session.response()] == [Response()]

    asyncio.run(run())
    socket.connect.assert_awaited_once()
    events = sent(socket)
    assert [ev["type"] for ev in events] == [
        "session.update",
        "input_audio_buffer.append",
        "conversation.item.create",
        "input_audio_buffer.append",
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
    assert events[2]["item"] == events[7]["item"]
    part = events[2]["item"]["content"][0]
    assert part["type"] == "input_image" and part["image_url"].startswith("data:image/jpeg;base64,")
    assert b64decode(part["image_url"].split(",")[1]) == jpeg
    pcm = b64decode(events[1]["audio"]) + b64decode(events[3]["audio"])
    assert struct.unpack("<6h", pcm) == (0, 100, 300, 500, 700, 900)
    assert b64decode(events[9]["audio"]) == bytes(4800)


@pytest.mark.parametrize("key", ["", "   ", "do-not-echo\nheader"])
def test_invalid_key_rejected_before_dial(socket, key):
    with pytest.raises(ValueError) as exc:
        OpenAIRealtime(api_key=key)
    assert "do-not-echo" not in str(exc.value)
    socket.connect.assert_not_called()
