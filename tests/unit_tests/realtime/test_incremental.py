# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Drive the production Qwen adapter, Harness and panel protocol with in-memory WebSocket frames."""

import asyncio
import base64
import json
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.cli.realtime_config import profile_from_settings
from computer_use_agent.realtime import DashScopeRealtime

pytest.importorskip("openjiuwen")
pytest.importorskip("websockets.asyncio.client")

PCM = base64.b64encode(b"\x00\x10" * 1600).decode()


class Peer:
    def __init__(self, monkeypatch):
        self.incoming = asyncio.Queue()
        self.outgoing = []
        self.requests = asyncio.Queue()
        self.closed = False
        self.reply("session.created")
        monkeypatch.setenv("DASHSCOPE_API_KEY", "local")
        monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
        self.connect = AsyncMock(return_value=self)
        monkeypatch.setattr("websockets.asyncio.client.connect", self.connect)

    def reply(self, kind, **data):
        self.incoming.put_nowait(json.dumps(dict(type=kind, **data)))

    def complete(self, *calls):
        items = [
            {"type": "function_call", "name": name, "call_id": key, "arguments": json.dumps(args)}
            for name, key, args in calls
        ]
        self.reply("response.done", response={"status": "completed", "output": items})

    async def recv(self):
        return await self.incoming.get()

    async def close(self):
        self.closed = True

    async def send(self, data):
        item = json.loads(data)
        self.outgoing.append(item)
        if item["type"] == "session.update":
            self.reply("session.updated")
        elif item["type"] == "input_audio_buffer.commit":
            self.reply("input_audio_buffer.committed")
        elif item["type"] == "input_audio_buffer.clear":
            self.reply("input_audio_buffer.cleared")
        elif item["type"] == "response.create":
            self.requests.put_nowait(item)

    def visible_tools(self):
        latest = next(m["session"] for m in reversed(self.outgoing) if m.get("session", {}).get("tools"))
        return {tool["function"]["name"] for tool in latest["tools"]}

    def outputs(self):
        return {
            i["item"]["call_id"]: json.loads(i["item"]["output"])
            for i in self.outgoing
            if i["type"] == "conversation.item.create"
        }


def test_interleaved_ack_preserves_response(monkeypatch):
    async def run():
        peer = Peer(monkeypatch)
        async with DashScopeRealtime(workspace_id="fixture", api_key="local", timeout=1) as session:
            await session.push_audio(bytes(3200))
            peer.reply("response.text.delta", delta="kept")
            await session.commit()
            peer.complete()
            parts = [p async for p in session.response()]
            assert parts[0] == "kept"

    asyncio.run(run())


def test_incremental_config_and_provider_isolation():
    assert realtime.parse_args(["--task", "a", "--interaction-mode", "incremental"]).interaction_mode == "incremental"
    with pytest.raises(ValueError):
        profile_from_settings({"provider": "openai", "interaction_mode": "continuous"})


def test_early_action_and_targeted_revision_during_tool(monkeypatch):
    from openjiuwen.core.foundation.tool.schema import ToolOutput

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer = Peer(monkeypatch)
        events, actions = [], []
        started, release = asyncio.Event(), asyncio.Event()

        async def call(self, name, inputs, *, before_dispatch=None):
            assert before_dispatch()
            actions.append(inputs["code"])
            if len(actions) == 1:
                started.set()
                await release.wait()
            return ToolOutput(success=True, data={"content": "done"})

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        stream = realtime_ui.Stream(events.append, profile=profile_from_settings({"interaction_mode": "incremental"}))

        async def emit(action, **extra):
            await stream.receive(dict(action=action, id="a", **extra))

        async with asyncio.timeout(10):
            await emit("start", kind="voice", execute=True, continuous=True)
            for _ in range(15):
                await emit("audio", pcm=PCM)
            await peer.requests.get()
            assert "finish_task" not in peer.visible_tools()
            peer.complete(*[("computer_use", key, {"code": key}) for key in ("launch", "origin", "cylinders")])
            await started.wait()
            for _ in range(15):
                await emit("audio", pcm=PCM)
            await peer.requests.get()
            assert peer.visible_tools() == {"update_intent"}
            peer.reply("response.text.delta", delta="调整产地")
            peer.complete(
                ("update_intent", "change", {"decision": "REVISE", "conflicts": ["origin"], "change": "改成德国"})
            )
            while "change" not in peer.outputs():
                await asyncio.sleep(0.001)
            assert any(e.get("text") == "调整产地" for e in events)
            assert peer.outputs()["change"]["retired"] == ["origin"]
            assert actions == ["launch"]
            await emit("finish")
            release.set()
            while "cylinders" not in peer.outputs():
                if not stream.busy:
                    pytest.fail(str(events))
                await asyncio.sleep(0.001)
            assert actions == ["launch", "cylinders"]
            assert peer.outputs()["launch"]["intent_updates"] == [{"decision": "REVISE", "change": "改成德国"}]
            assert peer.outputs()["origin"]["dispatched"] is False
            while stream.busy:
                if not peer.requests.empty():
                    await peer.requests.get()
                    peer.complete(
                        (
                            "finish_task",
                            "final" + str(len(peer.outgoing)),
                            {"status": "needs_input", "message": "确认？"},
                        )
                    )
                if any(e["type"] == "result" for e in events):
                    await emit("end_listening")
                await asyncio.sleep(0.005)
            assert events[-1]["type"] == "done"
            assert peer.visible_tools() == {"computer_use", "computer_use_reset", "finish_task"}
            assert sum(i.get("audio") == PCM for i in peer.outgoing) == 30
            assert peer.closed and peer.connect.await_count == 1

    asyncio.run(run())


def test_short_pause_long_audio_and_silence():
    from computer_use_agent.realtime.runtime import SpeechCuts

    cuts = SpeechCuts()
    pcm = base64.b64decode(PCM)
    assert [i for i in range(32) if cuts.append(pcm)] == [14, 29]
    assert [i for i in range(14) if cuts.append(bytes(3200))] == [2]


@pytest.mark.parametrize("mode", ["continuous", "incremental"])
def test_boundary_wait_finish_and_budget(monkeypatch, mode):
    async def run():
        peer = Peer(monkeypatch)
        events = []
        stream = realtime_ui.Stream(events.append, profile=profile_from_settings({"interaction_mode": mode}))

        async def emit(action, **extra):
            await stream.receive(dict(action=action, id="a", **extra))

        async with asyncio.timeout(8):
            await emit("start", kind="voice", execute=True)
            for _ in range(15):
                await emit("audio", pcm=PCM)
            if mode == "incremental":
                await peer.requests.get()
                peer.complete(("update_intent", "wait", {"decision": "WAIT"}))
                while "wait" not in peer.outputs():
                    await asyncio.sleep(0.001)
                for _ in range(15):
                    await emit("audio", pcm=PCM)
                await peer.requests.get()
                peer.complete(("finish_task", "stale", {"status": "answered", "message": "wrong"}))
                while "stale" not in peer.outputs():
                    await asyncio.sleep(0.001)
                assert peer.outputs()["stale"]["dispatched"] is False
                assert peer.outputs()["stale"]["reason"] == "speech_in_progress"
            else:
                while sum(i.get("audio") == PCM for i in peer.outgoing) < 15:
                    await asyncio.sleep(0.001)
                assert peer.requests.empty()
            await emit("finish")
            await peer.requests.get()
            peer.complete(("finish_task", "finish", {"status": "answered", "message": "ok"}))
            await stream.job
            assert events[-1]["text"] == "ok" and events[-1]["corrections"] == 0
            assert events[-1]["calls"] == 0

    asyncio.run(run())


def test_streaming_on_followup_and_stop(monkeypatch):
    async def run():
        peer = Peer(monkeypatch)
        events = []
        stream = realtime_ui.Stream(events.append, profile=profile_from_settings({"interaction_mode": "incremental"}))

        async def emit(action, **fields):
            await stream.receive(dict(action=action, id="task", utterance="follow", **fields))

        async with asyncio.timeout(5):
            await emit("start", kind="text", text="look", continuous=True)
            await peer.requests.get()
            peer.complete()
            while not any(e["type"] == "result" for e in events):
                await asyncio.sleep(0.001)
            await emit("speech_start")
            for _ in range(15):
                await emit("speech_audio", pcm=PCM)
            await peer.requests.get()
            assert sum(i.get("audio") == PCM for i in peer.outgoing) == 15
            await emit("cancel")
            assert events[-1]["type"] == "cancelled"
            assert peer.closed

    asyncio.run(run())


def stream_fixture(monkeypatch):
    peer = Peer(monkeypatch)
    events = []
    profile = profile_from_settings({"interaction_mode": "incremental"})
    stream = realtime_ui.Stream(events.append, profile=profile)

    async def emit(action, **fields):
        await stream.receive({"action": action, "id": "turn", **fields})

    return peer, stream, emit, events


async def speak(emit):
    for _ in range(15):
        await emit("audio", pcm=PCM)


async def wait_output(peer, key):
    while key not in peer.outputs():
        await asyncio.sleep(0.001)
    return peer.outputs()[key]


def test_real_harness_mcp_and_final_receipt(monkeypatch):
    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        async with asyncio.timeout(20):
            await emit("start", kind="voice", execute=True)
            await speak(emit)
            await peer.requests.get()
            peer.complete(("computer_use", "math", {"code": "print(21 * 2)"}))
            await peer.requests.get()
            assert "42" in peer.outputs()["math"]["content"]
            peer.complete(("update_intent", "wait", {"decision": "WAIT"}))
            await wait_output(peer, "wait")
            await emit("finish")
            await peer.requests.get()
            peer.complete(("finish_task", "end", {"status": "needs_input", "message": "下一步？"}))
            await stream.job
            assert events[-1]["type"] == "done" and events[-1]["calls"] == 1
            assert peer.outputs()["end"]["success"]

    asyncio.run(run())


def test_revision_at_dispatch_boundary(monkeypatch):
    from mcp.types import CallToolResult, TextContent

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer, _stream, emit, events = stream_fixture(monkeypatch)
        ready, gate = asyncio.Event(), asyncio.Event()
        dispatched = []

        async def send(self, name, inputs, *, before_dispatch=None):
            ready.set()
            await gate.wait()
            if before_dispatch():
                dispatched.append(inputs["code"])
            return CallToolResult(
                isError=True,
                content=[TextContent(type="text", text="no input")],
                _meta={"computer-use": {"scriptDispatched": False}},
            )

        saved = ComputerUseToolkit._call_mcp

        async def call(self, *args, **kwargs):
            monkeypatch.setattr(type(self.connection), "call", send)
            return await saved(self, *args, **kwargs)

        monkeypatch.setattr(ComputerUseToolkit, "_call_mcp", call)
        async with asyncio.timeout(10):
            await emit("start", kind="voice", execute=True)
            await speak(emit)
            await peer.requests.get()
            peer.complete(("computer_use", "sub", {"code": "submit()"}))
            await ready.wait()
            await speak(emit)
            await peer.requests.get()
            peer.complete(("update_intent", "rev", {"decision": "REVISE", "conflicts": ["sub"]}))
            await wait_output(peer, "rev")
            gate.set()
            result = await wait_output(peer, "sub")
            await emit("cancel")
            assert not dispatched and events[-1]["calls"] == 0
            assert result["dispatched"] is False

    asyncio.run(run())


def test_early_form_submit_does_not_repeat_after_readback(monkeypatch):
    from openjiuwen.core.foundation.tool.schema import ToolOutput

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer, _stream, emit, _events = stream_fixture(monkeypatch)
        submitted = []

        async def call(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            submitted.append(inputs["code"])
            return ToolOutput(
                success=True,
                data={
                    "content": "sent",
                    "execution_progress": {"receipts": [{"status": "dispatched"}]},
                    "mcp_result": {"_meta": {"computer-use": {"readback": [[0, 0, 4]]}}, "content": [{"text": "sent"}]},
                },
            )

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        async with asyncio.timeout(10):
            await emit("start", kind="voice", execute=True)
            await speak(emit)
            await peer.requests.get()
            peer.complete(("computer_use", "sub", {"code": "submit()"}))
            await peer.requests.get()
            peer.complete(("update_intent", "wait", {"decision": "WAIT"}))
            await wait_output(peer, "wait")
            await emit("finish")
            await peer.requests.get()
            peer.complete(("computer_use", "replay", {"code": "submit()"}))
            result = await wait_output(peer, "replay")
            await emit("cancel")
            assert submitted == ["submit()"] and result["dispatched"] is False

    asyncio.run(run())


def test_ack_during_response_is_not_consumed_as_text(monkeypatch):
    async def run():
        peer = Peer(monkeypatch)
        async with (
            DashScopeRealtime(workspace_id="fixture", api_key="local", timeout=0.4) as session,
            asyncio.TaskGroup() as group,
        ):
            reader = session.start_reader(group)
            await session.push_audio(bytes(3200))
            await session.decide("partial")

            async def read():
                return [part async for part in session.response()]

            response = group.create_task(read())
            await asyncio.sleep(0)
            await session.push_audio(bytes(3200))
            peer.reply("response.text.delta", delta="remaining")
            peer.complete()
            await session.clear_media()
            assert (await response)[0] == "remaining"
            reader.cancel()

    asyncio.run(run())


def test_disconnect_while_executing_stops_pending_batch(monkeypatch):
    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        started = asyncio.Event()
        actions = []

        async def call(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            actions.append(inputs["code"])
            started.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        async with asyncio.timeout(5):
            await emit("start", kind="voice", execute=True)
            await speak(emit)
            await peer.requests.get()
            peer.complete(*[("computer_use", k, {"code": k}) for k in ("first", "second")])
            await started.wait()
            peer.reply("error", error={"code": "closed", "message": "secret"})
            await stream.job
            assert events[-1]["type"] == "error" and events[-1]["calls"] == 1
            assert "secret" not in str(events)
            assert actions == ["first"] and peer.closed and peer.connect.await_count == 1

    asyncio.run(run())


@pytest.mark.parametrize("changed", [True, False])
def test_watch_during_action_then_force_frame_after_receipt(monkeypatch, changed):
    from time import monotonic

    from manual.qwen_realtime import circle
    from openjiuwen.core.foundation.tool.schema import ToolOutput

    from computer_use_agent import ComputerUseToolkit
    from computer_use_agent.realtime.vision import Frame

    async def run():
        peer = Peer(monkeypatch)
        started, release = asyncio.Event(), asyncio.Event()
        frames = []

        async def capture(self):
            color = "blue" if changed and started.is_set() else "red"
            frame = Frame(circle(color), monotonic(), (512, 384), (512, 384), 5, 8)
            frames.append(frame)
            return frame

        async def check(self, reference):
            assert reference is frames[0]

        async def call(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            started.set()
            await release.wait()
            return ToolOutput(success=True, data={"content": "ok"})

        monkeypatch.setattr(realtime.WindowSource, "capture", capture)
        monkeypatch.setattr(realtime.WindowSource, "check_target", check)
        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        args = realtime.parse_args(
            [
                "--task",
                "目标",
                "--app",
                "fixture",
                "--window",
                "fixture",
                "--fps",
                "20",
                "--interaction-mode",
                "continuous",
                "--mode",
                "execute",
            ]
        )
        async with asyncio.timeout(8):
            metrics = realtime.RealtimeMetrics()
            job = asyncio.create_task(realtime.run_turn(args, metrics))
            await peer.requests.get()
            peer.complete(("computer_use", "tool", {"code": "click()"}))
            await started.wait()
            while changed and metrics.frames < 2:
                await asyncio.sleep(0.002)
            assert "tool" not in peer.outputs()
            release.set()
            await peer.requests.get()
            peer.complete(
                ("finish_task", "done", {"status": "completed", "message": "完成", "evidence": "FRAME: 蓝色圆圈"})
            )
            assert "蓝色圆圈" in await job
            sequence = [item["type"] for item in peer.outgoing]
            images = [i for i, t in enumerate(sequence) if t == "input_image_buffer.append"]
            if changed:
                assert len(images) == 3
                cleared = sequence.index("input_audio_buffer.clear")
                assert images[1] < cleared < sequence.index("conversation.item.create") < images[2]
            else:
                assert "input_audio_buffer.clear" not in sequence
                assert len(images) == 1 and len(frames) >= 2
            assert metrics.tool_image_frames == int(changed)
            setup = next(e["session"] for e in peer.outgoing if e["type"] == "session.update")
            assert len(json.dumps(setup, ensure_ascii=False)) < 7000
            assert "fixture" in setup["instructions"] and "no global" in setup["instructions"].lower()
            assert "task" not in peer.outputs()["tool"]
            assert metrics.outcome == "completed"

    asyncio.run(run())


def test_coalesced_cuts_and_complete_wait(monkeypatch):
    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        async with asyncio.timeout(8):
            await emit("start", kind="voice", execute=True)
            await speak(emit)
            await peer.requests.get()
            await speak(emit)
            await speak(emit)
            await emit("finish")
            while not any(e["event"] == "end" for e in stream.metrics.timeline):
                await asyncio.sleep(0.002)
            assert peer.requests.empty()
            peer.complete(("update_intent", "more", {"decision": "EXTEND"}))
            await peer.requests.get()
            peer.complete(("update_intent", "wait", {"decision": "WAIT"}))
            while stream.busy and peer.requests.empty():
                await asyncio.sleep(0.002)
            assert not peer.requests.empty(), "a stale WAIT discarded the full utterance"
            await peer.requests.get()
            assert peer.outputs()["wait"]["speech_complete"] and "update_intent" not in peer.visible_tools()
            peer.complete(("update_intent", "again", {"decision": "WAIT"}))
            await stream.job
            assert events[-1]["outcome"] == "needs_input"
            assert stream.metrics.responses == 3 and stream.metrics.corrections == 0 and not stream.metrics.actions

    asyncio.run(run())


def test_initial_window_capture_cannot_hold_back_audio(monkeypatch):
    from time import monotonic

    from manual.qwen_realtime import circle

    from computer_use_agent.realtime.vision import Frame

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        started, release = asyncio.Event(), asyncio.Event()

        async def capture(self):
            started.set()
            await release.wait()
            return Frame(circle("red"), monotonic(), (512, 384), (512, 384), 5, 8)

        monkeypatch.setattr(realtime.WindowSource, "capture", capture)
        async with asyncio.timeout(5):
            await emit("start", kind="voice", app="demo", window="demo")
            await speak(emit)
            await started.wait()
            await emit("finish")
            for _ in range(50):
                if sum(m.get("audio") == PCM for m in peer.outgoing) == 15:
                    break
                await asyncio.sleep(0.002)
            assert sum(m.get("audio") == PCM for m in peer.outgoing) == 15
            assert peer.requests.empty()
            release.set()
            await peer.requests.get()
            assert any(m["type"] == "input_image_buffer.append" for m in peer.outgoing)
            peer.complete()
            await stream.job
            assert events[-1]["type"] == "done"

    asyncio.run(run())


def test_zoom_is_from_committed_share_only_and_cannot_replace_the_full_reference(monkeypatch):
    from io import BytesIO
    from time import monotonic

    from openjiuwen.core.foundation.tool.schema import ToolOutput
    from PIL import Image

    from computer_use_agent import ComputerUseToolkit
    from computer_use_agent.realtime.vision import Frame, encode_jpeg

    async def run():
        peer = Peer(monkeypatch)
        pixels = Image.new("RGB", (2560, 1440), "red")
        pixels.paste("blue", (1280, 0, 2560, 720))
        source = BytesIO()
        pixels.save(source, format="PNG")
        original = source.getvalue()
        full = Frame(encode_jpeg(original), monotonic(), pixels.size, (1920, 1080), 5, 8, source=original)
        monkeypatch.setattr(realtime.WindowSource, "capture", AsyncMock(return_value=full))
        check = AsyncMock()
        monkeypatch.setattr(realtime.WindowSource, "check_target", check)

        async def call(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            assert inputs["code"] == "read()"
            return ToolOutput(success=True, data={"content": "ok"})

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        args = realtime.parse_args(
            [
                "--task",
                "核对标题",
                "--app",
                "Editor",
                "--window",
                "Draft",
                "--interaction-mode",
                "incremental",
                "--mode",
                "execute",
            ]
        )
        metrics = realtime.RealtimeMetrics()
        async with asyncio.timeout(8):
            job = asyncio.create_task(realtime.run_turn(args, metrics))
            await peer.requests.get()
            assert "inspect_region" in peer.visible_tools()
            peer.complete(("inspect_region", "zoom", {"box": [500, 0, 1000, 500]}))
            await peer.requests.get()
            assert peer.outputs()["zoom"]["success"] and not metrics.actions
            images = [base64.b64decode(m["image"]) for m in peer.outgoing if "image" in m]
            assert len(images) == 2 and images[0] == full.jpeg
            with Image.open(BytesIO(images[1])) as detail:
                assert detail.size == (1280, 720) and detail.getpixel((30, 30))[2] > 240
            peer.complete(("inspect_region", "bad", {"box": [-1, 0, 1, 500]}))
            await peer.requests.get()
            assert not peer.outputs()["bad"]["success"]
            assert "inspect_region" not in peer.visible_tools()
            peer.complete(("computer_use", "read", {"code": "read()"}))
            await peer.requests.get()
            check.assert_awaited_once_with(full)
            assert len(metrics.actions) == 1 and metrics.frames == 2
            assert "inspect_region" in peer.visible_tools()
            peer.complete(
                ("finish_task", "done", {"status": "completed", "message": "完成", "evidence": "FRAME: 蓝色"})
            )
            assert "蓝色" in await job
            assert peer.connect.await_count == 1

    asyncio.run(run())


def test_zoom_does_not_dispatch_mixed_actions_or_consume_unshared_images(monkeypatch):
    async def run():
        peer = Peer(monkeypatch)
        args = realtime.parse_args(["--task", "读标题", "--mode", "execute", "--interaction-mode", "incremental"])
        metrics = realtime.RealtimeMetrics()
        async with asyncio.timeout(8):
            job = asyncio.create_task(realtime.run_turn(args, metrics))
            await peer.requests.get()
            assert "inspect_region" not in peer.visible_tools()
            peer.complete(
                ("inspect_region", "unshared", {"box": [1, 2, 3, 4]}),
                ("computer_use", "mixed", {"code": "should_never_run()"}),
            )
            await peer.requests.get()
            assert not metrics.actions and not metrics.frames
            assert all(not peer.outputs()[key]["dispatched"] for key in ("unshared", "mixed"))
            assert "shared" in peer.outputs()["unshared"]["error"].lower()
            peer.complete(("finish_task", "done", {"status": "needs_input", "message": "请选择目标。"}))
            assert "请选择目标" in await job

    asyncio.run(run())
