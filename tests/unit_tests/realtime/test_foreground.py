# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Realtime transport driving the same short commands and offline screen as the serial agent."""

import asyncio
import json
from base64 import b64decode
from dataclasses import replace
from io import BytesIO
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use import ComputerUseError
from peer import PCM, Peer, speak, stream_fixture, wait_output
from PIL import Image

from computer_use_agent.async_agent import agent
from computer_use_agent.async_agent.tests.fixtures_async import Screen
from computer_use_agent.cli import realtime
from computer_use_agent.live.vision import MODEL_IMAGE
from computer_use_agent.realtime.foreground import _progress, _wire_jpeg


class DesktopReads(Screen):
    """Simulate the ordered, on-demand SDK cursor, including incomplete samples."""

    def __init__(self, *reads):
        super().__init__()
        self.reads = iter(reads)
        self.attempts = 0

    def observe(self, *, after):
        self.attempts += 1
        result = next(self.reads, None)
        if isinstance(result, Exception):
            raise result
        view = super().observe(after=after)
        if isinstance(result, dict):
            self.frames[-1] = replace(view, text=result["tree"], _state=json.dumps(result))
        elif result == "missing_image":
            self.frames[-1] = replace(view, image=None)
        elif result == "invalid_image":
            state = json.dumps({"tree": "", "accessibility": "unavailable"})
            self.frames[-1] = replace(view, image=replace(view.image, jpeg=b"PRIVATE"), text="", _state=state)
        return self.frames[-1]


def run_desktop(monkeypatch, tmp_path, screen, *commands):
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=screen))
    monkeypatch.setattr("sys.platform", "darwin")

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        stream.input_mode = "foreground"
        stream.allow_global_input = True
        calls = [("computer_use", str(i), {"commands": command}) for i, command in enumerate(commands)]
        calls.append(("finish_task", "end", {"status": "completed", "message": "完成", "evidence": "FRAME: 已显示"}))
        peer.on_request = lambda: peer.complete(calls.pop(0))
        async with asyncio.timeout(5):
            await emit("start", kind="text", text="PRIVATE")
            await stream.job
        return events[-1], peer.outputs()

    event, outputs = asyncio.run(run())
    (path,) = (tmp_path / "logs" / "realtime").glob("*.jsonl")
    raw = path.read_text()
    assert "PRIVATE" not in raw + str(event)
    return event, outputs, json.loads(raw)


def test_macos_uses_current_image_during_explicit_ax_gap_and_recovers(monkeypatch, tmp_path):
    gap = {"tree": "", "accessibility": "unavailable"}
    screen = DesktopReads(gap, gap, None)
    event, outputs, record = run_desktop(monkeypatch, tmp_path, screen, "click_xy 3 5", "key enter")
    assert event["type"] == "done" and event["outcome"] == "completed"
    assert outputs["0"]["observation"] == gap
    assert outputs["1"]["observation"]["tree"] == screen.tree
    assert record["frames_sent"] == 3 and screen.sent == ["click_xy 3 5", "key enter"]


@pytest.mark.parametrize("failure", [RuntimeError("PRIVATE"), {"tree": ""}, "missing_image"])
def test_retry_only_the_observation_and_keep_each_receipt_once(monkeypatch, tmp_path, failure):
    screen = DesktopReads(None, failure, {"tree": "0 window Fresh"})
    event, outputs, record = run_desktop(monkeypatch, tmp_path, screen, "key tab\nkey enter")
    assert event["type"] == "done" and screen.attempts == 3
    assert screen.sent == ["key tab", "key enter"]
    assert [r["status"] for r in outputs["0"]["receipts"]] == ["dispatched", "dispatched"]
    assert outputs["0"]["observation"]["tree"] == "0 window Fresh"
    assert record["capture_failures_total"] == record["vision_recoveries"] == 1


def test_menu_resample_retries_without_repeating_the_input(monkeypatch, tmp_path):
    monkeypatch.setattr("computer_use_agent.async_agent.device.MENU_SETTLE_MS", 200)
    menu = {"tree": "1 menu item Open"}
    screen = DesktopReads(menu, menu, RuntimeError("PRIVATE"), {"tree": "0 window Editor"})
    event, outputs, record = run_desktop(monkeypatch, tmp_path, screen, "key enter")
    assert event["type"] == "done" and screen.sent == ["key enter"]
    assert outputs["0"]["observation"]["tree"] == "0 window Editor"
    assert record["vision_recoveries"] == 1


def test_sdk_permission_failure_after_partial_batch_is_not_retried(monkeypatch, tmp_path):
    error = RuntimeError("PRIVATE")
    error.__cause__ = ComputerUseError(
        {"code": "permission_required", "target": "PRIVATE", "detail": "PRIVATE", "effect": "none"}
    )
    screen = DesktopReads(None, error)
    event, outputs, record = run_desktop(monkeypatch, tmp_path, screen, "key tab\nbad_command\nkey enter")
    assert not outputs and screen.attempts == 2 and screen.sent == ["key tab"]
    assert "权限不足" in event["text"] and "已派发" in event["text"] and "按键已派发" in event["detail"]
    assert record["reason"] == "permission_required" and record["dispatch_count"] == 1


def test_scene_change_before_second_input_does_not_turn_a_read_failure_into_a_tool_error(monkeypatch, tmp_path):
    screen = DesktopReads(None, RuntimeError("PRIVATE"), TimeoutError("PRIVATE"))
    monkeypatch.setattr("computer_use_agent.realtime.foreground.Device.wait_scene", AsyncMock(return_value=True))
    event, outputs, record = run_desktop(monkeypatch, tmp_path, screen, "key tab\nkey enter")
    assert screen.sent == ["key tab"] and not outputs
    assert record["failure_kind"] == "observation_failed" and record["dispatch_count"] == 1
    assert "按键已派发" in event["detail"] and "未能读取桌面" in event["detail"]
    assert "桌面工具返回错误" not in event["detail"]


@pytest.mark.parametrize("success", [True, None])
def test_skipped_command_is_not_a_failed_receipt(success):
    progress = _progress([{"status": "not sent", "effect": "none"}], 0, success=success)
    assert not progress["isError"] and "failure" not in progress
    assert not progress["receipts"] and progress["dispatchCount"] == 0


@pytest.mark.parametrize("effect", ["none", "partial", "possible"])
def test_skipped_command_does_not_hide_an_actual_failure(effect):
    skipped = {"status": "not sent", "effect": "none"}
    error = {"status": "error", "code": "input_unavailable", "effect": effect}
    progress = _progress([skipped, error], 0)
    assert progress["isError"] and progress["failure"] == {"code": "input_unavailable", "effect": effect}


@pytest.mark.parametrize("command, sent", [("key enter", True), ("bad_command", False)])
def test_exhausted_read_keeps_actual_dispatch_and_redacts_error(monkeypatch, tmp_path, command, sent):
    screen = DesktopReads(None, RuntimeError("PRIVATE"), TimeoutError("PRIVATE"))
    event, outputs, record = run_desktop(monkeypatch, tmp_path, screen, command)
    assert event["type"] == "error" and "读取桌面超时" in event["text"]
    assert ("已派发" in event["text"]) == sent
    assert ("按键已派发" in event["detail"]) == sent and "尚未收到回执" not in event["detail"]
    assert screen.attempts == 3 and screen.sent == ([command] if sent else [])
    assert not outputs and record["responses"] == 1
    assert record["stage"] == "capture" and record["reason"] == "timeout"
    assert record["failure_kind"] == "observation_failed" and record["capture_failures_total"] == 2
    assert record["dispatch_count"] == int(sent)


@pytest.mark.parametrize(
    "first, reason, notice",
    [
        ({"tree": ""}, "missing_tree", "无障碍"),
        ("missing_image", "missing_desktop_image", "截图"),
        ("invalid_image", "missing_desktop_image", "截图"),
    ],
)
def test_incomplete_initial_frame_does_not_start_a_decision(monkeypatch, tmp_path, first, reason, notice):
    screen = DesktopReads(first)
    event, outputs, record = run_desktop(monkeypatch, tmp_path, screen)
    assert event["type"] == "error" and notice in event["text"] and "已派发" not in event["text"]
    assert not outputs and not screen.sent and screen.attempts == 1
    assert record["reason"] == record["initial_vision_error"] == reason and not record["responses"]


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
    assert len(peer.continuations) == (1 if provider == "dashscope" else 0)
    assert metrics.responses == 2 + len(peer.continuations) and len(metrics.actions) == 1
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
    metrics = realtime.RealtimeMetrics()
    peer = Peer(monkeypatch)
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=screen))

    async def run():
        nonlocal loop
        loop = asyncio.get_running_loop()
        args = realtime.parse_args(["--task", "打开应用", "--mode", "execute", "--allow-global-input"])
        args.input_mode = "foreground"
        async with asyncio.timeout(6):
            job = asyncio.create_task(realtime.run_turn(args, metrics))
            await peer.requests.get()
            peer.complete(("computer_use", "start", {"commands": 'open "Editor"\nkey enter'}))
            await entered.wait()
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job

    loop = None
    asyncio.run(run())
    assert screen.sent == ['open "Editor"'] and screen.closed and peer.closed
    assert metrics.failure_kind == "user_stopped" and "已派发" in metrics.failure_detail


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


@pytest.mark.parametrize("voice", [False, True])
def test_receipt_can_continue_with_an_action_then_finish_from_fresh_readback(monkeypatch, voice):
    screen = Screen()
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=screen))
    peer = Peer(monkeypatch)
    metrics = realtime.RealtimeMetrics()
    calls = [
        ("computer_use", "open", {"commands": 'open "Editor"'}),
        ("computer_use", "next", {"commands": "key tab"}),
        ("finish_task", "done", {"status": "completed", "message": "完成", "evidence": "Focused"}),
    ]

    def respond():
        screen.tree = "0 window Editor" if len(calls) == 3 else "1 text Focused"
        peer.complete(calls.pop(0))

    peer.on_request = peer.on_continuation = respond

    async def audio():
        yield b"\x00\x10" * 16000

    async def run():
        source = ["--audio", "-"] if voice else ["--task", "操作编辑器"]
        args = realtime.parse_args([*source, "--mode", "execute", "--allow-global-input"])
        args.input_mode = "foreground"
        async with asyncio.timeout(6):
            return await realtime.run_turn(args, metrics, audio_chunks=audio() if voice else None)

    assert "完成" in asyncio.run(run())
    assert metrics.outcome == "completed" and metrics.corrections == 0
    assert screen.sent == ['open "Editor"', "key tab"]
    assert list(peer.outputs()) == ["open", "next", "done"]
    assert peer.outputs()["next"]["success"] and peer.outputs()["done"]["success"]
    assert metrics.responses == 3 and len(metrics.actions) == 2
    assert all(m.get("session", {}).get("tools") != [] for m in peer.outgoing)
    assert peer.connect.await_count == 1
