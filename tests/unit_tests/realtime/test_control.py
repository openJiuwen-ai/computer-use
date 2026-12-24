# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Panel speech is queued in order, never interpreted as cancellation or a new task."""

import asyncio
import base64
import json
from types import SimpleNamespace

import pytest

from computer_use_agent.cli import realtime_ui
from computer_use_agent.realtime import FunctionCall, Response


async def speak(panel, key, *, pcm=b"ab", actions=("speech_start", "speech_audio", "speech_finish"), token="task"):
    for action in actions:
        await panel.receive({"id": token, "action": action, "utterance": key, "pcm": base64.b64encode(pcm).decode()})


def start(**values):
    return {"action": "start", "id": "task", "kind": "text", "text": "观察", "continuous": True, **values}


def run(scenario):
    async def bounded():
        await asyncio.wait_for(scenario(), 8)

    asyncio.run(bounded())


class Session:
    def __init__(self, responses):
        self.responses = responses
        self.sent = []
        self.audio = []
        self.closed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        self.closed = True

    async def push_audio(self, chunk):
        self.audio.append(chunk)

    async def commit(self):
        pass

    async def response(self):
        yield await self.responses()

    async def submit_results(self, results, *, speech=()):
        self.sent.append((results, speech))

    async def interrupt(self):
        pass


def test_stop_phrase_only_appends_without_a_classification_request(monkeypatch):
    """The fixture marks an utterance as '停止'. The panel must never decide to cancel it."""

    events, connections = [], []
    started, release = asyncio.Event(), asyncio.Event()

    async def plan():
        started.set()
        await release.wait()
        return Response()

    main = Session(plan)

    def connect(**options):
        connections.append(options)
        return main

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start())
        await started.wait()
        marker = "停止".encode()
        await speak(panel, "x", pcm=marker)
        await asyncio.sleep(0)
        assert len(connections) == 1 and not connections[0]["tools"]
        assert events[-1]["accepted"] and events[-1]["utterance"] == "x"
        assert panel.busy and not main.closed and not main.sent
        await panel.receive({"action": "end_listening", "id": "task"})
        release.set()
        await panel.job
        assert main.sent == [({}, (marker,))] and events[-1]["type"] == "done"
        assert panel.metrics.responses == 2

    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", connect)

    run(scenario)


def test_append_during_tool_waits_for_receipt_and_skips_stale_batch(monkeypatch):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    calls, events = [], []
    started, release, cleaned = (asyncio.Event() for _ in range(3))

    async def tool(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        started.set()
        try:
            await release.wait()
            return SimpleNamespace(success=True, data={"content": "receipt"}, error=None)
        finally:
            cleaned.set()

    async def plan():
        if not calls:
            return Response(tuple(FunctionCall(x, "computer_use", {"code": x}) for x in ("first", "second")))
        return Response((FunctionCall("end", "finish_task", {"status": "needs_input", "message": "核对目标"}),))

    main = Session(plan)

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start(execute=True))
        await started.wait()
        await speak(panel, "stale", token="obsolete")
        await speak(panel, "partial", actions=("speech_start", "speech_audio", "speech_abort"))
        assert not any(e["type"] == "speech" for e in events)
        await speak(panel, "x")
        assert not main.sent and not cleaned.is_set() and panel.busy
        await panel.receive({"action": "end_listening", "id": "task"})
        release.set()
        await panel.job
        assert main.closed and cleaned.is_set() and calls == ["first"]
        assert panel.metrics.responses == 2 and events[-1]["outcome"] == "needs_input"
        ((outputs, speech),) = main.sent
        assert speech == (b"ab",)
        assert not json.loads(outputs["second"])["dispatched"]
        assert json.loads(outputs["first"])["result"]["content"] == "receipt"

    monkeypatch.setattr(ComputerUseToolkit, "call", tool)
    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", lambda **kwargs: main)
    run(scenario)


@pytest.mark.parametrize("phase", ["speaking", "finished", "silence", "cancel"])
def test_follow_up_reuses_completed_turn_only_when_requested(monkeypatch, phase):
    reports = asyncio.Queue()
    waiting, finish = asyncio.Event(), asyncio.Event()

    async def plan():
        if not main.sent:
            waiting.set()
            await finish.wait()
        i = len(main.sent)
        call = FunctionCall("final" + str(i), "finish_task", {"status": "answered", "message": f"答复{i}"})
        return Response((call,))

    main = Session(plan)

    def report(event):
        if event["type"] in ("result", "done", "error", "cancelled"):
            reports.put_nowait(event)

    async def scenario():
        panel = realtime_ui.Stream(report)
        await panel.receive(start(execute=True))
        await waiting.wait()
        if phase == "speaking":
            await speak(panel, "x", actions=("speech_start", "speech_audio"))
        finish.set()
        result = await reports.get()
        assert result["type"] == "result" and result["text"] == "答复0"
        assert not main.closed and panel.busy and not main.sent
        if phase == "cancel":
            await panel.receive({"action": "cancel", "id": "task"})
            assert main.closed and not main.sent and (await reports.get())["type"] == "cancelled"
            return
        if phase == "speaking":
            await speak(panel, "x", actions=("speech_finish",))
        elif phase == "finished":
            await speak(panel, "x")
        if phase != "silence":
            result = await reports.get()
            assert result["type"] == "result" and result["text"] == "答复1"
            await speak(panel, "x")
            ((results, audio),) = main.sent
            assert list(results) == ["final0"] and json.loads(results["final0"])["success"] and audio == (b"ab",)
        await panel.receive({"action": "end_listening", "id": "task"})
        await panel.job
        assert not panel.busy and main.closed and not panel.metrics.actions
        assert (await reports.get())["type"] == "done"
        assert panel.metrics.responses == (1 if phase == "silence" else 2)

    pytest.importorskip("openjiuwen")
    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", lambda **kw: main)
    run(scenario)


def test_observe_appends_in_order_and_ignores_stale_or_incomplete_phrases(monkeypatch):
    waiting, release = asyncio.Event(), asyncio.Event()
    events = []

    async def answer():
        waiting.set()
        await release.wait()
        return Response()

    main = Session(answer)

    def connect(**kwargs):
        assert not kwargs["tools"]
        return main

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start(continuous=False))
        await waiting.wait()
        await speak(panel, "disabled")
        await panel.receive({"action": "monitor_on", "id": "task"})
        await speak(panel, "x", actions=("speech_start", "speech_audio"))
        await speak(panel, "other", actions=("speech_finish",))
        await speak(panel, "x", actions=("speech_audio", "speech_finish"))
        await speak(panel, "x")
        await speak(panel, "y", pcm=b"cd")
        await speak(panel, "partial", actions=("speech_start", "speech_audio"))
        await panel.receive({"action": "end_listening", "id": "task"})
        await speak(panel, "partial", actions=("speech_finish",))
        release.set()
        await panel.job
        assert main.closed and not panel.metrics.actions and panel.metrics.responses == 3
        assert events[-1]["type"] == "done" and events[-1]["calls"] == 0
        assert [e["utterance"] for e in events if e["type"] == "speech"] == ["x", "y"]
        assert main.sent == [({}, (b"ab", b"ab")), ({}, (b"cd",))]

    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", connect)
    run(scenario)


def test_rejected_phrases_never_dispatch_partial_audio(monkeypatch):
    started, release = asyncio.Event(), asyncio.Event()
    events = []

    async def answer():
        started.set()
        await release.wait()
        return Response()

    main = Session(answer)

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start())
        await started.wait()
        await speak(panel, "empty", actions=("speech_start", "speech_finish"))
        await speak(panel, "odd", pcm=b"x")
        await speak(panel, "long", pcm=bytes(62 * 32_000))
        for i in range(5):
            await speak(panel, str(i))
        rejected = [e["utterance"] for e in events if e.get("accepted") is False]
        assert rejected == ["empty", "odd", "long", "4"]
        await panel.receive({"action": "end_listening", "id": "task"})
        release.set()
        await panel.job
        assert len(main.sent) == 4 and all(speech == (b"ab",) for _, speech in main.sent)

    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", lambda **kw: main)
    run(scenario)


@pytest.mark.parametrize("timing", ["before_finish", "after_finish"])
def test_append_requires_its_own_state_evidence(monkeypatch, timing):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    calls = []
    reports = asyncio.Queue()
    waiting, proceed = asyncio.Event(), asyncio.Event()

    async def read(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        raw = {"content": [{"text": "已保存"}], "_meta": {"computer-use": {"readback": [[0, 0, 3]]}}}
        return SimpleNamespace(success=True, data={"content": "已保存", "mcp_result": raw}, error=None)

    async def plan():
        n = len(main.sent)
        if not calls:
            return Response((FunctionCall("read", "computer_use", {"code": "read()"}),))
        if n == 1 and timing == "before_finish":
            waiting.set()
            await proceed.wait()
        prompt = {"status": "completed", "message": "完成", "evidence": "已保存"}
        if n > 2:
            prompt = {"status": "needs_input", "message": "待核实"}
        return Response((FunctionCall(f"end-{n}", "finish_task", prompt),))

    main = Session(plan)

    def report(event):
        if event["type"] in ("result", "done", "error"):
            reports.put_nowait(event)

    async def scenario():
        panel = realtime_ui.Stream(report)
        await panel.receive(start(execute=True))
        if timing == "before_finish":
            await waiting.wait()
        else:
            assert (await reports.get())["outcome"] == "completed"
        await speak(panel, "next")
        proceed.set()
        assert (await reports.get())["outcome"] == "needs_input"
        await panel.receive({"action": "end_listening", "id": "task"})
        await panel.job
        assert calls == ["read()"] and panel.metrics.corrections == 1
        assert json.loads(main.sent[1][0]["end-1"])["success"] == (timing == "after_finish")
        assert "rejected" in main.sent[2][0]["end-2"]

    monkeypatch.setattr(ComputerUseToolkit, "call", read)
    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", lambda **kw: main)
    run(scenario)


def test_manual_cancel_preempts_queued_speech_and_joins_in_flight_cleanup(monkeypatch):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    events, calls = [], []
    started, cleaned = asyncio.Event(), asyncio.Event()

    async def tool(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            cleaned.set()

    async def plan():
        return Response(tuple(FunctionCall(x, "computer_use", {"code": x}) for x in ("one", "two")))

    main = Session(plan)

    async def scenario():
        panel = realtime_ui.Stream(events.append)
        await panel.receive(start(execute=True))
        await started.wait()
        await speak(panel, "queued")
        assert events[-1]["accepted"] and not cleaned.is_set()
        await panel.receive({"action": "cancel", "id": "task"})
        await speak(panel, "late")
        assert calls == ["one"] and not main.sent
        assert cleaned.is_set() and main.closed and not panel.busy
        assert events[-1]["type"] == "cancelled" and events[-1]["calls"] == 1

    monkeypatch.setattr(ComputerUseToolkit, "call", tool)
    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", lambda **kw: main)
    run(scenario)
