# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Natural Qwen decisions, with optional visual refresh after a tool result."""

import asyncio
from base64 import b64decode
from unittest.mock import AsyncMock

import pytest
from manual.qwen_realtime import circle
from peer import PCM, Peer, stream_fixture, wait_output

from computer_use_agent.live.vision import ActionVision, Frame, FrameSampler
from computer_use_agent.realtime import DashScopeRealtime, ToolSpec
from computer_use_agent.realtime.executor import ToolReply
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.runtime import RealtimeRuntime


def client():
    tool = ToolSpec("computer_use", "Read", {"type": "object"})
    return DashScopeRealtime(workspace_id="fixture", api_key="local", text="original task", tools=(tool,), timeout=2)


def test_twelve_media_turns_on_one_connection_close_each_receipt_before_new_input(monkeypatch):
    peer = Peer(monkeypatch)
    metrics = RealtimeMetrics()
    visible = []
    vision = changing_vision(13)

    async def run():
        async with asyncio.timeout(8), client() as session:
            runtime = RealtimeRuntime(session, metrics, vision, None, str, visible.append, execute=True)
            async with runtime.running(None, None):
                for i in range(12):
                    await peer.requests.get()
                    assert "computer_use" in peer.visible_tools()
                    assert "original task" in next(
                        item["session"]["instructions"] for item in reversed(peer.outgoing) if "session" in item
                    )
                    peer.complete(("computer_use", str(i), {}), usage={"input_tokens": 10, "output_tokens": 1})
                    (call,) = (await runtime.next_decision()).calls
                    assert runtime.before_dispatch(call.call_id)
                    await runtime.result(call, ToolReply(True, "{}", {}))
                await peer.requests.get()
                peer.complete(("finish_task", "done", {}), usage={"input_tokens": 10, "output_tokens": 1})
                assert (await runtime.next_decision()).calls[0].call_id == "done"

    asyncio.run(run())
    assert peer.connect.await_count == 1 and peer.closed
    assert len(peer.continuations) == 12 and not visible
    assert list(peer.outputs()) == [str(i) for i in range(12)]
    assert metrics.receipt_continuations == 12 and metrics.responses == 25 and metrics.frames == 13
    assert (metrics.input_tokens, metrics.output_tokens) == (370, 37)
    assert metrics.continuations_with_calls == 0
    for i, item in enumerate(peer.outgoing):
        if item["type"] == "conversation.item.create":
            assert peer.outgoing[i + 1] in peer.continuations
            assert peer.outgoing[i + 2]["type"] == "input_audio_buffer.append"


@pytest.mark.parametrize("stop", [True, False])
def test_followup_after_finish_does_not_ask_the_old_task_to_continue(monkeypatch, panel_protocol, stop):
    peer, stream, emit, events = stream_fixture(monkeypatch)

    async def run():
        async with asyncio.timeout(6):
            await emit("start", kind="text", text="look", listening=True)
            await peer.requests.get()
            peer.complete(("finish_task", "first", {"status": "answered", "message": "first"}))
            await wait_output(peer, "first")
            await emit("speech_start", utterance="next")
            await emit("speech_audio", utterance="next", pcm=PCM)
            await emit("speech_finish", utterance="next")
            await peer.requests.get()
            assert len(peer.continuations) == 1
            assert sum(item.get("audio") == PCM for item in peer.outgoing) == 1
            if stop:
                await emit("cancel")
                assert events[-1]["type"] == "cancelled"
                return
            peer.complete(("finish_task", "second", {"status": "answered", "message": "second"}))
            await wait_output(peer, "second")
            await emit("end_listening")
            await stream.job
            assert events[-1]["text"] == "second"

    asyncio.run(run())
    assert peer.closed


def test_media_waits_for_inflight_review_without_losing_the_revision(monkeypatch):
    peer = Peer(monkeypatch)
    first, second = b"ab", b"cd"

    def speech():
        return [b64decode(item["audio"]) for item in peer.outgoing if "audio" in item][1:]

    async def run():
        async with asyncio.timeout(5), client() as session:
            runtime = RealtimeRuntime(session, RealtimeMetrics(), None, None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "action", {}))
                (call,) = (await runtime.next_decision()).calls
                assert runtime.before_dispatch(call.call_id)
                await runtime.commands.put(("start", True))
                await runtime.commands.put(("audio", first))
                await runtime.result(call, ToolReply(True, "{}", {}))
                await peer.requests.get()
                await wait_output(peer, "action")
                await runtime.commands.put(("audio", second))
                await asyncio.sleep(0)
                assert speech() == [first]
                peer.complete(("update_intent", "rev", {"decision": "REVISE", "change": "new target"}))
                await peer.requests.get()
                assert (await wait_output(peer, "rev"))["accepted"]
                assert speech() == [first, second]
                assert len(peer.continuations) == 1 and peer.connect.await_count == 1 and runtime.revision == 1

    asyncio.run(run())


def test_tool_only_continuation_cannot_admit_audio_while_still_responding(monkeypatch):
    peer = Peer(monkeypatch)

    async def run():
        async with asyncio.timeout(5), client() as session:
            runtime = RealtimeRuntime(session, RealtimeMetrics(), None, None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "action", {}))
                (call,) = (await runtime.next_decision()).calls
                assert runtime.before_dispatch(call.call_id)
                await runtime.result(call, ToolReply(True, "{}", {}))
                await peer.requests.get()
                await runtime.commands.put(("start", True))
                await runtime.commands.put(("audio", b64decode(PCM)))
                await asyncio.sleep(0)
                assert not any(m.get("audio") == PCM for m in peer.outgoing)
                peer.complete(("computer_use", "next", {}))
                assert (await runtime.next_decision()).calls[0].call_id == "next"
                assert sum(m.get("audio") == PCM for m in peer.outgoing) == 1

    asyncio.run(run())


def changing_vision(count=3):
    source = AsyncMock()
    source.capture.side_effect = [
        Frame(circle(("red", "blue", "green")[i % 3]), i, (512, 384), (512, 384), 1, 1) for i in range(count)
    ]
    return ActionVision(FrameSampler(source), continuous=False)


@pytest.mark.parametrize("end", ["stop", "incomplete", "refresh"])
def test_staged_image_waits_for_completed_response_and_is_cancellable(monkeypatch, end):
    peer = Peer(monkeypatch)
    pending = asyncio.Event()
    peer.on_continuation = pending.set
    visible = []
    metrics = RealtimeMetrics()

    async def run():
        async with asyncio.timeout(4), client() as session:
            runtime = RealtimeRuntime(session, metrics, changing_vision(), None, str, visible.append, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "a", {}))
                (call,) = (await runtime.next_decision()).calls
                assert runtime.before_dispatch("a")
                await runtime.result(call, ToolReply(True, "{}", {}))
                await pending.wait()
                assert "computer_use" in peer.visible_tools()
                peer.reply("response.text.delta", delta="Need the image")
                await asyncio.sleep(0)
                assert metrics.frames == 1
                if end == "stop":
                    return
                peer.reply("response.done", response={"status": "incomplete" if end == "incomplete" else "completed"})
                await peer.requests.get()
                assert metrics.frames == 2

    if end == "incomplete":
        with pytest.raises(RuntimeError, match="Realtime model server"):
            asyncio.run(run())
    else:
        asyncio.run(run())
    assert not visible and peer.closed and metrics.frames == 1 + (end == "refresh")
    assert list(peer.outputs()) == ["a"]


@pytest.mark.parametrize(
    "stale",
    [
        ("finish_task", "too_early", {"status": "completed", "evidence": "FRAME: already done"}),
        ("computer_use", "too_early", {"commands": "click_xy 40 20"}),
    ],
)
def test_unsent_frame_cannot_supply_evidence_or_pixel_coordinates(monkeypatch, stale):
    peer = Peer(monkeypatch)
    metrics = RealtimeMetrics()
    metrics.vision_mode = "desktop"
    peer.on_continuation = lambda: peer.complete(stale)

    async def run():
        async with asyncio.timeout(4), client() as session:
            runtime = RealtimeRuntime(session, metrics, changing_vision(), None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "action", {}))
                (call,) = (await runtime.next_decision()).calls
                assert runtime.before_dispatch(call.call_id)
                await runtime.result(call, ToolReply(True, "{}", {}))
                await peer.requests.get()
                assert not peer.outputs()["too_early"]["dispatched"]
                assert runtime.vision.final_observed and metrics.frames == 2
                peer.complete(("finish_task", "final", {}))
                assert (await runtime.next_decision()).calls[0].call_id == "final"

    asyncio.run(run())
    assert len(peer.continuations) == 1 and not metrics.corrections


def test_batch_continues_once_after_all_real_results_and_accepts_more_calls(monkeypatch):
    peer = Peer(monkeypatch)
    metrics = RealtimeMetrics()

    def more():
        assert list(peer.outputs()) == ["a", "b"]
        peer.complete(("computer_use", "c", {}), ("computer_use", "d", {}))

    peer.on_continuation = more

    async def run():
        async with asyncio.timeout(4), client() as session:
            runtime = RealtimeRuntime(session, metrics, changing_vision(), None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "a", {}), ("computer_use", "b", {}))
                for call in (await runtime.next_decision()).calls:
                    assert runtime.before_dispatch(call.call_id)
                    await runtime.result(call, ToolReply(True, "{}", {}))
                assert [c.call_id for c in (await runtime.next_decision()).calls] == ["c", "d"]
                await runtime.settle({"c": "{}", "d": "{}"})

    asyncio.run(run())
    assert len(peer.continuations) == 1 and metrics.continuations_with_calls == 1
    assert list(peer.outputs()) == ["a", "b", "c", "d"] and metrics.frames == 1


def test_last_failed_capture_invalidates_earlier_batch_frame(monkeypatch):
    peer = Peer(monkeypatch)
    metrics = RealtimeMetrics()
    source = AsyncMock()
    source.capture.side_effect = [
        Frame(circle("red"), 1, (512, 384), (512, 384), 1, 1),
        Frame(circle("blue"), 2, (512, 384), (512, 384), 1, 1),
        None,
    ]
    vision = ActionVision(FrameSampler(source), continuous=False)

    async def run():
        async with asyncio.timeout(4), client() as session:
            runtime = RealtimeRuntime(session, metrics, vision, None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "a", {}), ("computer_use", "b", {}))
                for call in (await runtime.next_decision()).calls:
                    assert runtime.before_dispatch(call.call_id)
                    await runtime.result(call, ToolReply(True, "{}", {}))
                await peer.requests.get()
                assert not vision.final_observed and metrics.frames == 1
                assert not peer.continuations and list(peer.outputs()) == ["a", "b"]

    asyncio.run(run())


def test_wait_during_speech_keeps_the_pending_frame_for_sentence_end(monkeypatch):
    peer = Peer(monkeypatch)
    metrics = RealtimeMetrics()
    metrics.vision_mode = "desktop"

    def respond():
        if len(peer.continuations) == 1:
            peer.complete(("update_intent", "wait", {"decision": "WAIT"}))
        else:
            pytest.fail("Sentence end must restore the normal tool set")

    peer.on_continuation = respond

    release = asyncio.Event()

    async def audio():
        yield b64decode(PCM) * 15
        await release.wait()

    async def run():
        async with asyncio.timeout(4), client() as session:
            runtime = RealtimeRuntime(session, metrics, changing_vision(), None, str, str, execute=True)
            async with runtime.running(audio(), None):
                await peer.requests.get()
                peer.complete(("computer_use", "a", {}))
                (call,) = (await runtime.next_decision()).calls
                assert runtime.before_dispatch(call.call_id)
                await runtime.result(call, ToolReply(True, "{}", {}))
                assert (await wait_output(peer, "wait"))["accepted"]
                release.set()
                await peer.requests.get()
                assert "update_intent" not in peer.visible_tools()
                peer.complete(("computer_use", "stale", {"commands": "click_xy 40 10"}))
                await peer.requests.get()
                assert metrics.frames == 2 and runtime.vision.final_observed
                assert not peer.outputs()["stale"]["dispatched"]

    asyncio.run(run())


def test_new_image_narration_gets_one_decision_request_without_resending(monkeypatch):
    peer = Peer(monkeypatch)
    metrics = RealtimeMetrics()

    async def run():
        async with asyncio.timeout(4), client() as session:
            runtime = RealtimeRuntime(session, metrics, changing_vision(), None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "a", {}))
                (call,) = (await runtime.next_decision()).calls
                assert runtime.before_dispatch(call.call_id)
                await runtime.result(call, ToolReply(True, "{}", {}))
                await peer.requests.get()
                peer.reply("response.text.delta", delta="The new image is blue")
                peer.complete()
                for _ in range(30):
                    await asyncio.sleep(0)
                    if not peer.requests.empty() or not runtime.decisions.empty():
                        break
                assert runtime.decisions.empty() and not peer.requests.empty()
                await peer.requests.get()
                assert metrics.frames == 2 and list(peer.outputs()) == ["a"]
                peer.reply("response.text.delta", delta="Still text")
                peer.complete()
                assert not (await runtime.next_decision()).calls and peer.requests.empty()

    asyncio.run(run())


@pytest.mark.parametrize("text", ["", "A normal reply"])
def test_continuation_keeps_tools_and_instructions_and_only_waits_for_done(monkeypatch, text):
    peer = Peer(monkeypatch)
    pending = asyncio.Event()
    peer.on_continuation = pending.set
    visible = []

    async def run():
        async with asyncio.timeout(4), client() as session:
            runtime = RealtimeRuntime(
                session, RealtimeMetrics(), changing_vision(), None, str, visible.append, execute=True
            )
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "a", {}))
                (call,) = (await runtime.next_decision()).calls
                assert runtime.before_dispatch(call.call_id)
                await runtime.result(call, ToolReply(True, "{}", {}))
                await pending.wait()
                assert [e["type"] for e in peer.outgoing[-2:]] == ["conversation.item.create", "response.create"]
                assert "computer_use" in peer.visible_tools()
                peer.reply("response.created", response={"id": "same"})
                if text:
                    peer.reply("response.text.done", response_id="same", text=text)
                peer.reply("response.done", response={"id": "same", "status": "completed", "output": []})
                await peer.requests.get()
                assert sum("image" in e for e in peer.outgoing) == 2
                assert len(peer.continuations) == 1 and not visible

    asyncio.run(run())


def test_late_calls_on_settled_turn_never_run_or_consume_the_followup(monkeypatch, panel_protocol):
    peer, stream, emit, events = stream_fixture(monkeypatch)
    peer.on_continuation = lambda: peer.complete(
        ("computer_use", "late", {"commands": "key enter"}), ("finish_task", "old", {})
    )

    async def run():
        async with asyncio.timeout(5):
            await emit("start", kind="text", text="look", listening=True)
            await peer.requests.get()
            peer.complete(("finish_task", "first", {"status": "answered", "message": "first"}))
            await wait_output(peer, "first")
            await emit("speech_start", utterance="next")
            await emit("speech_audio", utterance="next", pcm=PCM)
            await emit("speech_finish", utterance="next")
            await peer.requests.get()
            assert all(not peer.outputs()[key]["dispatched"] for key in ("late", "old"))
            assert sum(item.get("audio") == PCM for item in peer.outgoing) == 1
            peer.complete(("finish_task", "second", {"status": "answered", "message": "second"}))
            await wait_output(peer, "second")
            await emit("end_listening")
            await stream.job

    asyncio.run(run())
    assert events[-1]["text"] == "second" and not stream.metrics.actions
    assert len(peer.continuations) == 1 and peer.connect.await_count == 1


def test_newer_periodic_frame_is_not_followed_by_an_older_staged_frame(monkeypatch):
    peer = Peer(monkeypatch)
    pending = asyncio.Event()
    peer.on_continuation = pending.set
    newer = Frame(circle("green"), 3, (512, 384), (512, 384), 1, 1)

    async def run():
        async with asyncio.timeout(4), client() as session:
            runtime = RealtimeRuntime(session, RealtimeMetrics(), changing_vision(), None, str, str, execute=True)
            async with runtime.running(None, None):
                await peer.requests.get()
                peer.complete(("computer_use", "a", {}))
                (call,) = (await runtime.next_decision()).calls
                assert runtime.before_dispatch(call.call_id)
                await runtime.result(call, ToolReply(True, "{}", {}))
                await pending.wait()
                await runtime.commands.put(("start", True))
                await runtime.commands.put(("audio", b64decode(PCM)))
                await runtime.commands.put(("frame", newer))
                peer.complete()
                await peer.requests.get()
                assert runtime.vision.reference is newer and runtime.metrics.frames == 2
                assert sum(item.get("audio") == PCM for item in peer.outgoing) == 1

    asyncio.run(run())
