# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Late responses and tool limits must respect the live speech boundary."""

import asyncio
from base64 import b64decode
from unittest.mock import AsyncMock

import pytest
from test_incremental import PCM, Peer, speak, stream_fixture, wait_output

from computer_use_agent.cli import realtime_ui
from computer_use_agent.realtime.executor import ToolReply


async def follow_up(emit):
    await emit("speech_start", utterance="next")
    for _ in range(15):
        await emit("speech_audio", utterance="next", pcm=PCM)


@pytest.mark.parametrize("changed", [True, False])
def test_aborted_speech_restores_only_uncommitted_window_pixels(monkeypatch, changed):
    from manual.qwen_realtime import circle

    from computer_use_agent.realtime import DashScopeRealtime
    from computer_use_agent.realtime.metrics import RealtimeMetrics
    from computer_use_agent.realtime.runtime import RealtimeRuntime
    from computer_use_agent.realtime.vision import ActionVision, Frame, FrameSampler

    async def run():
        peer = Peer(monkeypatch)
        metrics = RealtimeMetrics()
        first = Frame(circle("red"), 1, (512, 384), (512, 384), 5, 8)
        latest = Frame(circle("blue"), 2, first.size, first.size, 5, 8) if changed else first
        source = AsyncMock()
        source.capture.side_effect = [first, latest]
        vision = ActionVision(FrameSampler(source, fps=0.1), on_sent=metrics.frame_sent)
        async with (
            asyncio.timeout(5),
            DashScopeRealtime(workspace_id="fixture", api_key="local", timeout=2) as session,
        ):
            runtime = RealtimeRuntime(session, "incremental", metrics, vision, None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "tool", {"code": "click()"}))
                call = (await runtime.next_decision()).calls[0]
                assert runtime.before_dispatch("tool")
                await runtime.commands.put(("start", True))
                await runtime.commands.put(("audio", b64decode(PCM)))
                if changed:
                    await runtime.commands.put(("frame", latest))
                await runtime.commands.put(("abort", None))
                await peer.requests.get()
                peer.complete(("update_intent", "wait", {"decision": "WAIT"}))
                await wait_output(peer, "wait")
                await runtime.result(call, ToolReply(True, "{}", {}))
                await peer.requests.get()

        sequence = [item["type"] for item in peer.outgoing]
        start = sequence.index("input_audio_buffer.clear") + 1
        after_clear = peer.outgoing[start:]
        images = [b64decode(item["image"]) for item in after_clear if "image" in item]
        assert images == ([latest.jpeg] if changed else [])
        if changed:
            events = [item["type"] for item in after_clear]
            assert events.index("input_image_buffer.append") < events.index("input_audio_buffer.commit")
            assert events.index("input_audio_buffer.commit") < events.index("response.create")
        assert sum(item.get("audio") == PCM for item in peer.outgoing) == 1
        assert metrics.frames == (3 if changed else 1) and metrics.tool_image_frames == 0

    asyncio.run(run())


def test_receipt_during_speech_does_not_shadow_media_or_repeat_pcm(monkeypatch):
    from computer_use_agent.realtime import DashScopeRealtime
    from computer_use_agent.realtime.metrics import RealtimeMetrics
    from computer_use_agent.realtime.runtime import RealtimeRuntime

    async def run():
        peer = Peer(monkeypatch)
        async with (
            asyncio.timeout(5),
            DashScopeRealtime(workspace_id="fixture", api_key="local", text="start", timeout=2) as session,
        ):
            runtime = RealtimeRuntime(session, "incremental", RealtimeMetrics(), None, None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "tool", {"code": "click()"}))
                call = (await runtime.next_decision()).calls[0]
                assert runtime.before_dispatch("tool")
                await runtime.commands.put(("start", True))
                await runtime.commands.put(("audio", b64decode(PCM)))
                await runtime.result(call, ToolReply(True, '{"result":{"success":true}}', {}))
                await peer.requests.get()
                await wait_output(peer, "tool")
                sequence = [item["type"] for item in peer.outgoing]
                assert "input_audio_buffer.clear" not in sequence
                assert sum(item.get("audio") == PCM for item in peer.outgoing) == 1
                assert sequence[-3:] == ["input_audio_buffer.commit", "response.create", "conversation.item.create"]
                await runtime.commands.put(("end", None))
                peer.complete(("computer_use", "premature", {"code": "repeat()"}))
                assert not (await wait_output(peer, "premature"))["dispatched"]
                await peer.requests.get()
                peer.complete(("finish_task", "done", {"status": "completed"}))
                assert (await runtime.next_decision()).calls[0].call_id == "done"
                assert list(peer.outputs()).count("tool") == 1

    asyncio.run(run())


@pytest.mark.parametrize("revise", [False, True])
def test_withdrawn_fragment_cannot_act_or_revise(monkeypatch, revise):
    from openjiuwen.core.foundation.tool.schema import ToolOutput

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        started, release = asyncio.Event(), asyncio.Event()
        actions = []

        async def call(self, name, inputs, *, before_dispatch):
            if before_dispatch():
                actions.append(inputs["code"])
                started.set()
                await release.wait()
            return ToolOutput(success=True, data={"content": "ok"})

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        async with asyncio.timeout(8):
            await emit("start", kind="text", text="look", continuous=True, execute=True)
            await peer.requests.get()
            if revise:
                peer.complete(
                    ("computer_use", "one", {"code": "launch()"}), ("computer_use", "two", {"code": "next()"})
                )
                await started.wait()
            else:
                peer.complete(("finish_task", "done", {"status": "answered", "message": "ok"}))
                while not any(e["type"] == "result" for e in events):
                    await asyncio.sleep(0.001)
            await follow_up(emit)
            await peer.requests.get()
            await emit("speech_abort", utterance="next")
            if revise:
                peer.complete(("update_intent", "stale", {"decision": "REVISE", "conflicts": ["two"]}))
            else:
                release.set()
                peer.complete(("computer_use", "stale", {"code": "submit()"}))
            result = await wait_output(peer, "stale")
            if revise:
                release.set()
                await wait_output(peer, "two")
            await emit("cancel")
            assert actions == (["launch()", "next()"] if revise else [])
            assert result["dispatched"] is False
            assert not any(event["event"] == "revision" for event in stream.metrics.timeline)

    asyncio.run(run())


@pytest.mark.parametrize("limit", ["tools", "corrections"])
def test_partial_limits_wait_for_sentence_end(monkeypatch, limit):
    from openjiuwen.core.foundation.tool.schema import ToolOutput

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        options = realtime_ui.options

        def limited(*args, **kwargs):
            result = options(*args, **kwargs)
            result.max_calls = 1 if limit == "tools" else 10
            return result

        async def call(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            return ToolOutput(
                success=True, data={"content": "ok", "execution_progress": {"receipts": [{"status": "dispatched"}]}}
            )

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        monkeypatch.setattr(realtime_ui, "options", limited)
        async with asyncio.timeout(8):
            await emit("start", kind="voice", execute=True)
            await speak(emit)
            await peer.requests.get()
            peer.complete(("computer_use", "first", {"code": "submit()"}))
            if limit == "corrections":
                for i in range(2):
                    await peer.requests.get()
                    peer.complete(("computer_use", f"repeat{i}", {"code": "submit()"}))
            await peer.requests.get()
            peer.complete(("computer_use", "limit", {"code": "submit()"}))
            assert (await wait_output(peer, "limit"))["dispatched"] is False
            assert stream.busy and peer.requests.empty()
            await emit("audio", pcm=PCM)
            await emit("finish")
            await peer.requests.get()
            peer.complete(("finish_task", "end", {"status": "needs_input", "message": "核对结果"}))
            await stream.job
            assert events[-1]["outcome"] == "needs_input" and events[-1]["calls"] == 1
            assert sum(item.get("audio") == PCM for item in peer.outgoing) == 16

    asyncio.run(run())
