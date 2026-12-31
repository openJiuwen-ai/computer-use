# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Realtime transport driving the same short commands and offline screen as the serial agent."""

import asyncio
from base64 import b64decode
from dataclasses import replace
from io import BytesIO
from unittest.mock import Mock

import pytest
from peer import PCM, Peer, speak, stream_fixture, wait_output
from PIL import Image

from computer_use_agent.async_agent import agent
from computer_use_agent.async_agent.tests.fixtures_async import Screen
from computer_use_agent.cli import realtime
from computer_use_agent.live.vision import MODEL_IMAGE
from computer_use_agent.realtime.foreground import _wire_jpeg


@pytest.mark.parametrize("voice", [False, True])
@pytest.mark.parametrize("provider", ["dashscope", "openai"])
def test_foreground_uses_short_commands_and_observes_the_result(monkeypatch, voice, provider):
    peer = Peer(monkeypatch)
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "local")
    screen = Screen()
    factory = Mock(return_value=screen)
    monkeypatch.setattr(agent, "Runtime", factory)
    metrics = realtime.RealtimeMetrics()

    async def audio():
        yield b"\x00\x10" * 16000

    async def run():
        source = ["--audio", "-"] if voice else ["--task", "帮我打开 VS Code"]
        args = realtime.parse_args([*source, "--provider", provider, "--mode", "execute", "--allow-global-input"])
        args.input_mode = "foreground"
        async with asyncio.timeout(8):
            job = asyncio.create_task(realtime.run_turn(args, metrics, audio_chunks=audio() if voice else None))
            await peer.requests.get()
            session = next(item["session"] for item in peer.outgoing if item["type"] == "session.update")
            functions = [t.get("function", t) for t in session["tools"]]
            tools = {tool["name"]: tool for tool in functions}
            assert set(tools["computer_use"]["parameters"]["properties"]) == {"commands"}
            assert "computer_use_reset" not in tools
            assert 'open "应用名"' in session["instructions"]
            assert "不要调用工具" not in session["instructions"]
            assert "browser_action" not in session["instructions"]
            assert len(screen.frames) == 1
            screen.tree = "0 window Visual Studio Code"
            peer.complete(("computer_use", "open", {"commands": 'open "Visual Studio Code"'}))
            await peer.requests.get()
            assert screen.sent == ['open "Visual Studio Code"']
            assert len(screen.frames) == 2
            result = peer.outputs()["open"]
            assert result["success"] and result["observation"]["tree"] == screen.tree
            peer.complete(
                (
                    "finish_task",
                    "done",
                    {
                        "status": "completed",
                        "evidence": screen.tree,
                        "message": "已打开",
                    },
                )
            )
            return await job

    assert "已打开" in asyncio.run(run())
    assert metrics.outcome == "completed" and metrics.tool_image_frames == 1
    assert factory.call_args.args == ("hybrid",) and factory.call_args.kwargs["activate_controls"]
    assert screen.closed and peer.closed
    if voice:
        audio = [b64decode(item["audio"]) for item in peer.outgoing if item["type"] == "input_audio_buffer.append"]
        assert b"\x00\x10" * 16000 in b"".join(audio)


def test_spoken_right_click_is_not_repeated_under_an_alias(monkeypatch):
    screen = Screen()
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=screen))

    async def run():
        peer, stream, emit, _ = stream_fixture(monkeypatch)
        stream.input_mode = "foreground"
        stream.allow_global_input = True
        async with asyncio.timeout(8):
            await emit("start", kind="voice", execute=True)
            await speak(emit)
            await peer.requests.get()
            peer.complete(("computer_use", "early", {"commands": "click_xy 40 10 button=right"}))
            await peer.requests.get()
            peer.complete(("update_intent", "wait", {"decision": "WAIT"}))
            await wait_output(peer, "wait")
            await emit("finish")
            await peer.requests.get()
            peer.complete(("computer_use", "final", {"commands": "right_click_xy 40 10"}))
            result = await wait_output(peer, "final")
            await emit("cancel")
            assert screen.sent == ["right_click_xy 40 10"]
            assert result["dispatched"] is False

    asyncio.run(run())


def test_foreground_reuses_window_handles_and_rejects_receipts_as_evidence(monkeypatch):
    class Windows(Screen):
        def execute(self, request, **kwargs):
            result = super().execute(request, **kwargs)
            if request == "list_windows":
                rows = [{"appRef": "@app:2", "windows": [{"ref": "@window:7", "title": "Draft"}]}]
                return replace(result, feedback={"result": rows}, dispatch_ns=None, status="read")
            return result

    screen = Windows()
    peer = Peer(monkeypatch)
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=screen))
    metrics = realtime.RealtimeMetrics()

    async def run():
        args = realtime.parse_args(["--task", "切换到 Draft", "--mode", "execute", "--allow-global-input"])
        args.input_mode = "foreground"
        args.auto_window = True
        async with asyncio.timeout(8):
            job = asyncio.create_task(realtime.run_turn(args, metrics))
            await peer.requests.get()
            peer.complete(("computer_use", "wrong", {"code": "print(42)"}))
            await peer.requests.get()
            assert not peer.outputs()["wrong"]["dispatched"] and not screen.sent
            peer.complete(("computer_use", "list", {"commands": "list_windows"}))
            await peer.requests.get()
            rows = peer.outputs()["list"]["receipts"][0]["result"]
            assert rows[0]["windows"][0]["ref"] == "W1"
            screen.tree = "0 window Draft"
            peer.complete(("computer_use", "switch", {"commands": "open W1"}))
            await peer.requests.get()
            assert screen.sent == ["list_windows", 'open "@window:7"']
            peer.complete(("finish_task", "bad", {"status": "completed", "evidence": "open W1", "message": "OK"}))
            await peer.requests.get()
            assert not peer.outputs()["bad"]["success"]
            peer.complete(("finish_task", "done", {"status": "completed", "evidence": "FRAME: Draft", "message": "OK"}))
            await job

    asyncio.run(run())
    assert metrics.outcome == "completed" and metrics.corrections == 2
    assert any(row["event"] == "input_receipt" for row in metrics.timeline)


def test_foreground_cancel_stops_unsubmitted_commands_and_closes_device(monkeypatch):
    entered = asyncio.Event()

    class Busy(Screen):
        def execute(self, request, *, frame, cancel):
            result = super().execute(request, frame=frame, cancel=cancel)
            loop.call_soon_threadsafe(entered.set)
            assert cancel.wait(timeout=3)
            return result

    screen = Busy()
    peer = Peer(monkeypatch)
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=screen))

    async def run():
        nonlocal loop
        loop = asyncio.get_running_loop()
        args = realtime.parse_args(["--task", "打开应用", "--mode", "execute", "--allow-global-input"])
        args.input_mode = "foreground"
        async with asyncio.timeout(6):
            job = asyncio.create_task(realtime.run_turn(args, realtime.RealtimeMetrics()))
            await peer.requests.get()
            peer.complete(("computer_use", "start", {"commands": 'open "Editor"\nkey enter'}))
            await entered.wait()
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job

    loop = None
    asyncio.run(run())
    assert screen.sent == ['open "Editor"'] and screen.closed and peer.closed


def test_spoken_followup_uses_a_fresh_desktop_observation(monkeypatch):
    screen = Screen()
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=screen))

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        stream.input_mode = "foreground"
        stream.allow_global_input = True
        async with asyncio.timeout(5):
            await emit("start", kind="text", text="帮我打开编辑器", listening=True)
            await peer.requests.get()
            peer.complete(("finish_task", "ask", {"status": "needs_input", "message": "哪一个？"}))
            while not any(event["type"] == "result" for event in events):
                await asyncio.sleep(0.001)
            screen.tree = "0 window Changed"
            await emit("speech_start", utterance="follow")
            await emit("speech_audio", utterance="follow", pcm=PCM)
            await emit("speech_finish", utterance="follow")
            await peer.requests.get()
            assert screen.frames[-1].state()["tree"] == screen.tree
            assert len(screen.frames) == 2
            await emit("cancel")
            assert peer.closed and screen.closed

    asyncio.run(run())


def test_foreground_image_budget_preserves_device_pixels():
    image = Image.effect_noise((1080, 900), 110).convert("RGB")
    raw = BytesIO()
    image.save(raw, "JPEG", quality=90)
    encoded = _wire_jpeg(raw.getvalue())
    assert len(encoded) <= MODEL_IMAGE.max_bytes < raw.tell()
    with Image.open(BytesIO(encoded)) as decoded:
        assert decoded.size == image.size
