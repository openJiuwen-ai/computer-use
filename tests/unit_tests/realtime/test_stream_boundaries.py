# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Late responses and tool limits must respect the live speech boundary."""

import asyncio
from base64 import b64decode
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from peer import PCM, Peer, speak, stream_fixture, wait_output

from computer_use_agent.realtime.executor import ToolReply
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.runtime import Decision, RealtimeRuntime
from computer_use_agent.realtime.session import FunctionCall


async def follow_up(emit):
    await emit("speech_start", utterance="next")
    for _ in range(15):
        await emit("speech_audio", utterance="next", pcm=PCM)


@pytest.mark.parametrize("changed", [True, False])
def test_aborted_speech_restores_only_uncommitted_window_pixels(monkeypatch, changed):
    from manual.qwen_realtime import circle

    from computer_use_agent.realtime import DashScopeRealtime
    from computer_use_agent.realtime.vision import ActionVision, Frame, FrameSampler

    async def run():
        peer = Peer(monkeypatch)
        metrics = RealtimeMetrics()
        first = Frame(circle("red"), 1, (512, 384), (512, 384), 5, 8)
        latest = Frame(circle("blue"), 2, first.size, first.size, 5, 8) if changed else first
        source = AsyncMock()
        source.capture.side_effect = [first, latest]
        vision = ActionVision(FrameSampler(source, fps=0.1))
        async with (
            asyncio.timeout(5),
            DashScopeRealtime(workspace_id="fixture", api_key="local", timeout=2) as session,
        ):
            runtime = RealtimeRuntime(session, metrics, vision, None, str, str, execute=True)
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

    async def run():
        peer = Peer(monkeypatch)
        async with (
            asyncio.timeout(5),
            DashScopeRealtime(workspace_id="fixture", api_key="local", text="start", timeout=2) as session,
        ):
            runtime = RealtimeRuntime(session, RealtimeMetrics(), None, None, str, str, execute=True)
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
    pytest.importorskip("openjiuwen")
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
    pytest.importorskip("openjiuwen")
    from openjiuwen.core.foundation.tool.schema import ToolOutput

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch, max_calls=1 if limit == "tools" else 10)

        async def call(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            return ToolOutput(
                success=True, data={"content": "ok", "execution_progress": {"receipts": [{"status": "dispatched"}]}}
            )

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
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


@pytest.mark.parametrize("incremental", [False, True])
def test_new_speech_in_flight_respects_adapter_capabilities(incremental):
    async def run():
        session = SimpleNamespace(
            supports_incremental=incremental,
            push_audio=AsyncMock(),
            send_tool_result=AsyncMock(),
            clear_media=AsyncMock(),
        )
        runtime = RealtimeRuntime(session, RealtimeMetrics(), None, None, str, str, execute=True)
        runtime.pending["tool"] = Decision(1, 0, False, False, None, 0, 0)
        runtime.dispatched.add("tool")
        runtime._decide = AsyncMock()
        sender = asyncio.create_task(runtime._sender())
        try:
            await runtime.commands.put(("start", True))
            for _ in range(15):
                await runtime.commands.put(("audio", b"\x00\x10" * 1600))
            await asyncio.sleep(0)
            assert session.push_audio.await_count == 15
            assert runtime._decide.await_count == int(incremental)
            if not incremental:
                await runtime.commands.put(("end", None))
                await asyncio.sleep(0)
                runtime._decide.assert_not_awaited()
                call = FunctionCall("tool", "computer_use", {"code": "app.read()"})
                await runtime.result(call, ToolReply(True, "{}", {}))
                await asyncio.sleep(0)
                session.send_tool_result.assert_awaited_once_with("tool", "{}")
                session.clear_media.assert_not_awaited()
                runtime._decide.assert_awaited_once()
        finally:
            sender.cancel()
            with pytest.raises(asyncio.CancelledError):
                await sender

    asyncio.run(run())


def test_abort_cannot_clear_an_earlier_complete_phrase_while_model_is_busy():
    async def run():
        speech = SimpleNamespace(media=asyncio.Queue(), withdrawn={2}, starts=2)
        session = SimpleNamespace(supports_incremental=True, push_audio=AsyncMock(), clear_media=AsyncMock())
        runtime = RealtimeRuntime(session, RealtimeMetrics(), None, speech, str, str, execute=False)
        runtime.busy = True
        for event in (
            ("start", None),
            ("audio", b"ab"),
            ("end", None),
            ("start", None),
            ("audio", b"cd"),
            ("abort", None),
        ):
            speech.media.put_nowait(event)
        sender = asyncio.create_task(runtime._sender())
        source = asyncio.create_task(runtime._input(None, None))
        try:
            async with asyncio.timeout(2):
                while not session.push_audio.await_count:
                    await asyncio.sleep(0)
                await asyncio.sleep(0)
                session.push_audio.assert_awaited_once_with(b"ab")
                session.clear_media.assert_not_awaited()
        finally:
            for task in (sender, source):
                task.cancel()
            await asyncio.gather(sender, source, return_exceptions=True)

    asyncio.run(run())
