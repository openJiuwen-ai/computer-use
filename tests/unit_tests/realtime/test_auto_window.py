# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise window following through the real panel bridge and streaming sender."""

import asyncio
import base64
import json
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.cli.realtime_config import profile_from_settings
from computer_use_agent.live.vision import Frame, window_frame

PRIVATE = "private-window-title"


def start(**fields):
    return {
        "action": "start",
        "kind": "text",
        "id": "a",
        "text": "查看目标窗口",
        "execute": True,
        "autoWindow": True,
        "frontApp": "Editor",
        "frontTitle": PRIVATE,
    } | fields


def test_panel_scope_cannot_widen_a_pinned_or_observation_request():
    options = realtime_ui.options
    assert options(start()).auto_window
    assert not options(start(execute=False)).auto_window
    assert not options(start(app="Calendar", window="Schedule")).auto_window
    assert not options(start(autoWindow="true")).auto_window
    assert not options(start()).allow_global_input


def test_initial_window_then_only_sdk_observed_target(monkeypatch, tmp_path):
    pytest.importorskip("openjiuwen")

    from manual.qwen_realtime import circle
    from openjiuwen.core.foundation.tool.schema import ToolOutput
    from peer import Peer

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer = Peer(monkeypatch)
        events = []
        samples = []
        first = Frame(circle("blue"), 1, (512, 384), (512, 384), 20, 21)
        second = Frame(circle("red"), 2, (512, 384), (512, 384), 31, 34)

        async def capture(self, *, final=False):
            if not samples:
                assert not peer.connect.called, "The foreground window may disappear while connecting"
            samples.append(self.window._app_name)
            return {"Editor": first, "Calendar": second}[self.window._app_name]

        async def call(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            raw = {}
            if inputs["code"] == "read()":
                raw["observedWindow"] = {"app": "Calendar", "title": "Schedule", "appId": 3, "windowRef": 9}
            return ToolOutput(
                success=True,
                data={
                    "content": 'Window 8, App: "Unrelated" (window scope); computer.app(2).read(window=8).',
                    "mcp_result": {"_meta": {"computer-use": raw}},
                },
            )

        monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
        monkeypatch.setattr(realtime.WindowSource, "pin", AsyncMock())
        monkeypatch.setattr(realtime.WindowSource, "capture", capture)
        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        session = realtime_ui.Stream(events.append, profile=profile_from_settings({}))
        async with asyncio.timeout(10):
            await session.receive(start())
            await peer.requests.get()
            assert samples == ["Editor"]
            assert "inspect_region" in peer.visible_tools()
            peer.complete(("computer_use", "fake", {"code": "print()"}))
            await peer.requests.get()
            assert set(samples) == {"Editor"}
            peer.complete(("computer_use", "switch", {"code": "read()"}))
            await peer.requests.get()
            assert samples[-1] == "Calendar"
            assert "Schedule" not in str(peer.outputs())
            assert [base64.b64decode(m["image"]) for m in peer.outgoing if "image" in m] == [first.jpeg, second.jpeg]
            assert [e["frames"] for e in events if e["type"] == "vision" and e["state"] == "sent"] == [1, 2]
            peer.complete(
                ("finish_task", "done", {"status": "completed", "message": "完整", "evidence": "FRAME: 红色"})
            )
            await session.job
        assert peer.connect.await_count == 1 and events[-1]["outcome"] == "completed"
        (record,) = (tmp_path / "realtime").glob("session-*.jsonl")
        assert PRIVATE not in record.read_text() and "Calendar" not in record.read_text()
        row = json.loads(record.read_text())
        assert row["frames_sent"] == 2 and row["vision_mode"] == "auto" and row["outcome"] == "completed"

    asyncio.run(run())


def test_initial_capture_failure_is_visible_and_cannot_claim_frame(monkeypatch, tmp_path):
    pytest.importorskip("openjiuwen")
    from peer import Peer

    async def run():
        peer = Peer(monkeypatch)
        events = []
        monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
        monkeypatch.setattr(realtime.WindowSource, "pin", AsyncMock())
        monkeypatch.setattr(realtime.WindowSource, "capture", AsyncMock(side_effect=RuntimeError(PRIVATE)))
        session = realtime_ui.Stream(events.append, profile=profile_from_settings({}))
        async with asyncio.timeout(8):
            await session.receive(start())
            await peer.requests.get()
            assert "inspect_region" not in peer.visible_tools()
            assert any(e["type"] == "vision" and e["state"] == "unavailable" for e in events)
            peer.complete(("finish_task", "end", {"status": "blocked", "message": "无法识别"}))
            await session.job
        assert events[-1]["frames"] == 0 and PRIVATE not in str(events)
        (record,) = (tmp_path / "realtime").glob("session-*.jsonl")
        assert PRIVATE not in record.read_text()
        assert json.loads(record.read_text())["last_vision_error"] == "capture_failed"

    asyncio.run(run())


def test_task_failure_and_cancellation_report_are_separate_from_model_text(monkeypatch):
    async def run(args, metrics, **options):
        metrics.failure_detail = "第 1 步读取应用列表失败，未操作桌面。"
        metrics.outcome = "blocked"
        return "原始答复"

    async def scenario():
        events = []
        monkeypatch.setattr(realtime_ui.realtime, "run_turn", run)
        bridge = realtime_ui.Stream(events.append)
        await bridge.receive(start())
        await bridge.job
        assert events[-1]["text"] == "原始答复"
        assert "读取应用列表失败" in events[-1]["detail"]

    asyncio.run(scenario())


def test_follow_can_recover_if_navigation_renames_a_window_before_its_first_frame(monkeypatch):
    from computer_use_agent.live.follow import FollowingVision

    async def run():
        metrics = realtime.RealtimeMetrics()
        following = FollowingVision(None, 1, metrics, "", "")
        target = {"app": "Browser", "title": "Landing", "appId": 0, "windowRef": 0}
        following.follow({"observedWindow": target})

        async def capture(self, *, final=False):
            if self.window._title == "Landing":
                raise RuntimeError("title changed before first capture")
            return Frame(b"page", 3, (1, 1), (1, 1), 21, 50)

        monkeypatch.setattr(realtime.WindowSource, "capture", capture)
        assert await following.capture() is None
        following.follow({"observedWindow": dict(target, title="Details")})
        frame = await following.capture()
        assert frame and frame.jpeg == b"page"
        following.reference = frame
        following.follow({"observedWindow": None})
        assert following.reference is None and not following.current(frame)
        assert await following.capture() is None

    asyncio.run(run())


def test_slow_frame_from_previous_window_cannot_follow_a_new_observation(monkeypatch):
    from computer_use_agent.live.follow import FollowingVision

    async def run():
        waiting, release = asyncio.Event(), asyncio.Event()
        following = FollowingVision(None, 1, realtime.RealtimeMetrics(), "Editor", "Draft")

        async def capture(self, *, final=False):
            waiting.set()
            await release.wait()
            return Frame(b"old", 2, (1, 1), (1, 1), 31, 50)

        monkeypatch.setattr(realtime.WindowSource, "capture", capture)
        sample = asyncio.create_task(following.capture())
        await waiting.wait()
        following.follow({"observedWindow": {"app": "Mail", "title": "Message", "appId": 2, "windowRef": 0}})
        release.set()
        assert await sample is None
        assert following.reference is None and not following.final_observed

    asyncio.run(run())


def test_only_fresh_matching_receipt_can_replace_failed_live_capture(monkeypatch):
    from manual.qwen_realtime import circle

    from computer_use_agent.live.follow import FollowingVision

    async def run():
        metrics = realtime.RealtimeMetrics()
        metrics.vision_mode = "auto"
        vision = FollowingVision(None, 1, metrics, "", "")
        row = {"app": "Browser", "title": "Tab", "appId": 3, "windowRef": 4}
        raw = circle("green")
        missing = RuntimeError("The selected window did not provide a screenshot")
        monkeypatch.setattr(realtime.WindowSource, "capture", AsyncMock(side_effect=missing))
        vision.follow({"observedWindow": row, "fallbackPixels": raw})
        assert await vision.capture() is None  # A periodic sample cannot consume the receipt.
        frame = await vision.sample_final(force=True)
        assert frame.origin == "fallback" and frame.same_image(
            window_frame(raw, 0, *frame.binding, epoch=frame.epoch, origin=frame.origin)
        )
        assert vision.current(frame)
        session = AsyncMock()
        session.stream_frame.side_effect = lambda jpeg, *, on_sent: on_sent()
        runtime = realtime.RealtimeRuntime(session, metrics, vision, None, str, str, execute=True)
        await runtime._stream_frame(frame.jpeg, frame=frame, final=True)
        assert metrics.vision_summary()["frames_by_source"] == {"fallback": 1}
        assert metrics.last_vision_error == "missing_window_image"
        await vision.capture()
        assert vision.reference is frame
        vision.follow({"observedWindow": row})
        assert await vision.sample_final(force=True) is None
        assert vision.reference is None
        vision.follow({"observedWindow": row, "fallbackPixels": raw})
        vision.follow({"observedWindow": dict(row, windowRef=7)})
        assert await vision.sample_final(force=True) is None
        assert not vision.current(frame)
        vision.follow({"observedWindow": row, "fallbackPixels": b"bad"})
        assert await vision.sample_final(force=True) is None
        assert metrics.vision_summary()["capture_failures"][-1]["stage"] == "fallback"
        vision.follow({"observedWindow": row, "fallbackPixels": raw})
        vision.follow({}, reset=True)
        assert await vision.sample_final(force=True) is None

    asyncio.run(run())


def test_live_frame_preferred_and_receipt_not_reused_on_later_failure(monkeypatch):
    from computer_use_agent.live.follow import FollowingVision

    async def run():
        metrics = realtime.RealtimeMetrics()
        vision = FollowingVision(None, 1, metrics, "", "")
        row = {"app": "Editor", "title": "Report", "appId": 1, "windowRef": 4}
        fresh = Frame(b"fresh", 1, (1, 1), (1, 1), 8, 7)
        monkeypatch.setattr(realtime.WindowSource, "capture", AsyncMock(side_effect=[fresh, PermissionError(PRIVATE)]))
        vision.follow({"observedWindow": row, "fallbackPixels": b"not needed"})
        live = await vision.sample_final(force=True)
        assert live.origin == "live" and live.jpeg == fresh.jpeg
        vision.follow({})
        assert await vision.sample_final(force=True) is None
        assert metrics.last_vision_error == "permission_required"

    asyncio.run(run())


def test_follow_uses_sdk_catalogue_title_when_accessibility_label_differs(monkeypatch):
    from computer_use_agent.live.follow import FollowingVision

    async def run():
        titles = []

        async def capture(self, *, final=False):
            titles.append(self.window._title)
            return Frame(b"image", 1, (1, 1), (1, 1), 5, 7)

        monkeypatch.setattr(realtime.WindowSource, "capture", capture)
        vision = FollowingVision(None, 1, realtime.RealtimeMetrics(), "", "")
        row = {"app": "Editor", "title": "Plan – Editor (work)", "appId": 6, "windowRef": 0}
        vision.follow({"observedWindow": dict(row, catalogueTitle="Plan")})
        assert await vision.capture()
        assert titles == ["Plan"]
        vision.follow({"observedWindow": dict(row, windowRef=2, title="", catalogueTitle="")})
        assert await vision.capture() is None
        assert titles == ["Plan"]

    asyncio.run(run())


def test_bridge_keeps_only_a_complete_foreground_identity_pair():
    args = realtime_ui.options(start(frontWindow=38, frontPid=22))
    assert (args.front_pid, args.front_window) == (22, 38)
    for bad in ({"frontWindow": 38}, {"frontPid": True, "frontWindow": 38}, {"frontPid": 22, "frontWindow": -3}):
        with pytest.raises(ValueError):
            realtime_ui.options(start(**bad))
    args = realtime_ui.options(start(frontApp="", frontTitle="", frontFailure="panel_foreground"))
    assert args.front_failure == "panel_foreground"


def test_metrics_signal_recovery_only_once_after_actual_upload():
    from computer_use_agent.realtime.metrics import RealtimeMetrics

    metrics = RealtimeMetrics()
    events = []
    metrics.vision_mode = "auto"
    metrics.on_vision = lambda _, **kwargs: events.append(kwargs)
    metrics.capture_failed("pin", "window_list_unavailable")
    metrics.vision_status("unavailable")
    metrics.vision_status("waiting")
    assert events[0]["reason"] == "window_list_unavailable"
    assert not any(event.get("recovered") for event in events)
    metrics.frame_sent(source="fallback")
    metrics.frame_sent()
    assert events[-2]["recovered"] and events[-2]["source"] == "fallback"
    assert not events[-1].get("recovered")
    assert metrics.vision_summary()["vision_recoveries"] == 1
    assert metrics.vision_summary()["initial_vision_error"] == "window_list_unavailable"
