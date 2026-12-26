# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Panel speech is queued in order, never interpreted as cancellation or a new task."""

import asyncio
import base64
from types import SimpleNamespace

import pytest
from peer import Peer

from computer_use_agent.cli import realtime_ui
from computer_use_agent.realtime.control import PendingSpeech


async def speak(panel, key, *, pcm=b"ab", actions=("speech_start", "speech_audio", "speech_finish"), token="task"):
    for action in actions:
        await panel.receive({"id": token, "action": action, "utterance": key, "pcm": base64.b64encode(pcm).decode()})


def start(**values):
    return {"action": "start", "id": "task", "kind": "text", "text": "观察", "listening": True, **values}


def run(scenario):
    async def bounded():
        await asyncio.wait_for(scenario(), 8)

    asyncio.run(bounded())


async def end(panel):
    await panel.receive({"action": "end_listening", "id": "task"})


def speech_chunks(peer):
    chunks = (base64.b64decode(e["audio"]) for e in peer.outgoing if "audio" in e)
    return [chunk for chunk in chunks if chunk.strip(b"\0")]


@pytest.mark.usefixtures("panel_protocol")
def test_stop_phrase_only_appends_without_a_classification_request(monkeypatch):
    """The fixture marks an utterance as '停止'. The panel must never decide to cancel it."""
    events = []
    peer = Peer(monkeypatch)

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start())
        await peer.requests.get()
        marker = "停止".encode()
        await speak(panel, "x", pcm=marker)
        assert events[-1]["accepted"] and events[-1]["utterance"] == "x"
        while not speech_chunks(peer):
            await asyncio.sleep(0)
        assert peer.outgoing[0]["session"].get("tools")
        assert peer.requests.empty() and panel.busy and not peer.closed
        await end(panel)
        peer.complete()
        await peer.requests.get()
        peer.complete(("finish_task", "last", {"status": "answered", "message": "ok"}))
        await panel.job
        assert speech_chunks(peer) == [marker] and events[-1]["type"] == "done"
        assert peer.connect.await_count == 1 and panel.metrics.responses == 2

    run(scenario)


def test_change_during_tool_retires_only_conflicts_before_the_receipt(monkeypatch):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    calls, events = [], []
    started, release, cleaned = (asyncio.Event() for _ in range(3))
    peer = Peer(monkeypatch)

    async def tool(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        started.set()
        try:
            await release.wait()
            return SimpleNamespace(success=True, data={"content": "receipt"}, error=None)
        finally:
            cleaned.set()

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start(execute=True))
        await peer.requests.get()
        peer.complete(*[("computer_use", key, {"code": key}) for key in ("first", "second")])
        await started.wait()
        await speak(panel, "stale", token="obsolete")
        assert not any(e["type"] == "speech" for e in events)
        await speak(panel, "x")
        await peer.requests.get()
        assert peer.visible_tools() == {"update_intent"}
        assert not peer.outputs() and not cleaned.is_set() and panel.busy
        peer.complete(("update_intent", "change", {"decision": "REVISE", "conflicts": ["second"]}))
        while "change" not in peer.outputs():
            await asyncio.sleep(0)
        assert peer.outputs()["change"]["retired"] == ["second"]
        await end(panel)
        release.set()
        await peer.requests.get()
        peer.complete(("finish_task", "end", {"status": "needs_input", "message": "核对目标"}))
        await panel.job
        assert peer.closed and cleaned.is_set() and calls == ["first"]
        assert panel.metrics.responses == 3 and events[-1]["outcome"] == "needs_input"
        assert speech_chunks(peer) == [b"ab"]
        assert not peer.outputs()["second"]["dispatched"]
        assert peer.outputs()["first"]["content"] == "receipt"

    monkeypatch.setattr(ComputerUseToolkit, "call", tool)
    run(scenario)


@pytest.mark.parametrize("phase", ["speaking", "finished", "silence", "cancel"])
def test_follow_up_reuses_completed_turn_only_when_requested(monkeypatch, phase):
    pytest.importorskip("openjiuwen")
    reports = asyncio.Queue()
    peer = Peer(monkeypatch)

    def report(event):
        if event["type"] in ("result", "done", "error", "cancelled"):
            reports.put_nowait(event)

    async def scenario():
        panel = realtime_ui.Stream(report)
        await panel.receive(start(execute=True))
        await peer.requests.get()
        if phase == "speaking":
            await speak(panel, "x", actions=("speech_start", "speech_audio"))
        peer.complete(("finish_task", "first", {"status": "answered", "message": "答复0"}))
        if phase == "speaking":
            await speak(panel, "x", actions=("speech_finish",))
        else:
            result = await reports.get()
            assert result["type"] == "result" and result["text"] == "答复0"
            assert not peer.closed and panel.busy and peer.outputs()["first"]["success"]
        if phase == "cancel":
            await panel.receive({"action": "cancel", "id": "task"})
            assert peer.closed and (await reports.get())["type"] == "cancelled"
            return
        if phase == "finished":
            await speak(panel, "x")
        if phase != "silence":
            await peer.requests.get()
            assert peer.outputs()["first"]["success"] == (phase == "finished")
            peer.complete(("finish_task", "second", {"status": "answered", "message": "答复1"}))
            result = await reports.get()
            assert result["type"] == "result" and result["text"] == "答复1"
            await speak(panel, "x")
            assert speech_chunks(peer) == [b"ab"]
        await end(panel)
        await panel.job
        assert not panel.busy and peer.closed and not panel.metrics.actions
        assert peer.connect.await_count == 1 and (await reports.get())["type"] == "done"
        assert panel.metrics.responses == (1 if phase == "silence" else 2)

    run(scenario)


@pytest.mark.usefixtures("panel_protocol")
def test_panel_appends_in_order_and_ignores_stale_or_incomplete_phrases(monkeypatch):
    peer = Peer(monkeypatch)
    events = []

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start(listening=False))
        await peer.requests.get()
        await speak(panel, "disabled")
        await panel.receive({"action": "monitor_on", "id": "task"})
        await speak(panel, "x", actions=("speech_start", "speech_audio"))
        await speak(panel, "other", actions=("speech_finish",))
        await speak(panel, "x", actions=("speech_audio", "speech_finish"))
        await speak(panel, "x")
        await speak(panel, "y", pcm=b"cd")
        await speak(panel, "partial", pcm=b"ef", actions=("speech_start", "speech_audio"))
        await end(panel)
        await speak(panel, "partial", actions=("speech_finish",))
        while not speech_chunks(peer):
            await asyncio.sleep(0)
        peer.on_request = peer.complete
        peer.complete()
        await panel.job
        assert peer.closed and not panel.metrics.actions
        assert events[-1]["type"] == "done" and events[-1]["calls"] == 0
        assert [e["utterance"] for e in events if e["type"] == "speech"] == ["x", "y"]
        committed, pending = [], []
        for item in peer.outgoing:
            if "audio" in item:
                pending.append(base64.b64decode(item["audio"]))
            elif item["type"] == "input_audio_buffer.commit":
                committed.extend(chunk for chunk in pending if any(chunk))
                pending.clear()
            elif item["type"] == "input_audio_buffer.clear":
                assert pending == [b"ef"] and committed == [b"ab", b"ab", b"cd"]
                pending.clear()
        assert not pending and committed == [b"ab", b"ab", b"cd"]
        assert speech_chunks(peer) == [*committed, b"ef"]

    run(scenario)


def test_rejected_phrases_abort_and_do_not_block_the_next_utterance():
    events = []
    pending = PendingSpeech(None, lambda kind, **data: events.append(data), monitoring=True)

    def phrase(key, pcm):
        pending.receive({"action": "speech_start", "utterance": key})
        if pcm:
            pending.receive({"action": "speech_audio", "utterance": key, "pcm": base64.b64encode(pcm)})
        pending.receive({"action": "speech_finish", "utterance": key})

    phrase("empty", b"")
    phrase("odd", b"x")
    phrase("long", bytes(62 * 32_000))
    for i in range(5):
        phrase(str(i), b"ab")
    assert [e["utterance"] for e in events if not e["accepted"]] == ["empty", "odd", "long"]
    assert pending.withdrawn == {1, 2, 3}
    media = []
    while not pending.media.empty():
        media.append(pending.media.get_nowait())
    assert media == [("start", None), ("abort", None)] * 3 + [("start", None), ("audio", b"ab"), ("end", None)] * 5


@pytest.mark.parametrize("timing", ["before_finish", "after_finish"])
def test_append_requires_its_own_state_evidence(monkeypatch, timing):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    calls = []
    reports = asyncio.Queue()
    peer = Peer(monkeypatch)

    async def read(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        raw = {"content": [{"text": "已保存"}], "_meta": {"computer-use": {"readback": [[0, 0, 3]]}}}
        return SimpleNamespace(success=True, data={"content": "已保存", "mcp_result": raw}, error=None)

    def report(event):
        if event["type"] in ("result", "done", "error"):
            reports.put_nowait(event)

    async def scenario():
        panel = realtime_ui.Stream(report)
        await panel.receive(start(execute=True))
        await peer.requests.get()
        peer.complete(("computer_use", "read", {"code": "read()"}))
        await peer.requests.get()
        prompt = {"status": "completed", "message": "完成", "evidence": "已保存"}
        if timing == "before_finish":
            await speak(panel, "next")
            peer.complete(("update_intent", "change", {"decision": "REVISE", "change": "改存到另一个位置"}))
        else:
            peer.complete(("finish_task", "first", prompt))
            assert (await reports.get())["outcome"] == "completed"
            await speak(panel, "next")
        await peer.requests.get()
        peer.complete(("finish_task", "stale", prompt))
        await peer.requests.get()
        assert "rejected" in peer.outputs()["stale"]["error"]
        peer.complete(("finish_task", "last", {"status": "needs_input", "message": "待核实"}))
        assert (await reports.get())["outcome"] == "needs_input"
        await end(panel)
        await panel.job
        assert calls == ["read()"] and panel.metrics.corrections == 1

    monkeypatch.setattr(ComputerUseToolkit, "call", read)
    run(scenario)


def test_manual_cancel_preempts_queued_speech_and_joins_in_flight_cleanup(monkeypatch):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    events, calls = [], []
    started, cleaned = asyncio.Event(), asyncio.Event()
    peer = Peer(monkeypatch)

    async def tool(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            cleaned.set()

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start(execute=True))
        await peer.requests.get()
        peer.complete(*[("computer_use", key, {"code": key}) for key in ("one", "two")])
        await started.wait()
        await speak(panel, "queued")
        assert events[-1]["accepted"] and not cleaned.is_set()
        await panel.receive({"action": "cancel", "id": "task"})
        await speak(panel, "late")
        assert calls == ["one"] and not peer.outputs()
        assert cleaned.is_set() and peer.closed and not panel.busy
        assert events[-1]["type"] == "cancelled" and events[-1]["calls"] == 1

    monkeypatch.setattr(ComputerUseToolkit, "call", tool)
    run(scenario)
