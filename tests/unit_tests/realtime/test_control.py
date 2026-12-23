# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Follow-up speech is advisory until Omni returns a completed control call."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.realtime import FunctionCall, Response
from computer_use_agent.realtime.control import _decision


def control(action):
    return FunctionCall("v", "voice_control", {"action": action})


@pytest.mark.parametrize(
    "calls",
    [
        (),
        (control("stop"), control("ignore")),
        (control("other"),),
        (FunctionCall("v", "computer_use", {"action": "stop"}),),
        (FunctionCall("v", "voice_control", {"action": "stop", "code": "replay()"}),),
    ],
)
def test_control_requires_one_exact_call(calls):
    with pytest.raises(ValueError):
        _decision(Response(calls))


async def speak(panel, token="task", end="speech_finish"):
    for action in ("speech_start", "speech_audio", end):
        await panel.receive({"id": token, "action": action, "pcm": "YWI="})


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


@pytest.mark.parametrize("action", ["ignore", "progress", "append", "correct", "stop", "timeout", "invalid"])
def test_voice_control_during_tool(monkeypatch, action):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    calls, events = [], []
    started, hearing, decide, decided, release, cleaned = (asyncio.Event() for _ in range(6))

    async def tool(self, name, inputs):
        calls.append(inputs["code"])
        started.set()
        try:
            await release.wait()
            return SimpleNamespace(success=True, data={"content": "receipt"}, error=None)
        finally:
            cleaned.set()

    async def classify():
        hearing.set()
        await decide.wait()
        if action == "timeout":
            raise TimeoutError("private provider details")
        return Response((control(action),), 12, 3)

    async def plan():
        if not calls:
            return Response(tuple(FunctionCall(x, "computer_use", {"code": x}) for x in ("first", "second")))
        return Response((FunctionCall("end", "finish_task", {"status": "needs_input", "message": "核对目标"}),))

    main, side = Session(plan), Session(classify)

    def connect(**options):
        if options["tools"][0].name == "voice_control":
            assert len(options["tools"]) == 1 and "原始任务" not in options["instructions"]
            return side
        return main

    def report(event):
        events.append(event)
        if event["type"] == "speech":
            decided.set()

    async def scenario():
        panel = realtime_ui.Panel(report)
        await panel.receive({"action": "start", "id": "task", "kind": "text", "text": "原始任务", "execute": True})
        await started.wait()
        await speak(panel, token="obsolete")
        await speak(panel)
        await hearing.wait()
        assert not cleaned.is_set() and not panel.job.done()
        decide.set()
        await decided.wait()
        if action in ("correct", "stop"):
            await cleaned.wait()
        else:
            assert not cleaned.is_set()
        release.set()
        await panel.job
        assert panel.metrics.responses >= 2 or action in ("stop", "timeout")
        assert main.closed and side.closed and side.audio == [b"ab"]

    monkeypatch.setattr(ComputerUseToolkit, "call", tool)
    monkeypatch.setattr(realtime, "DashScopeRealtime", connect)

    async def run():
        await asyncio.wait_for(scenario(), 8)

    asyncio.run(run())
    (notice,) = [event for event in events if event["type"] == "speech"]
    assert notice["decision"] == ("error" if action in ("invalid", "timeout") else action)
    assert "private" not in notice["text"]
    if action == "progress":
        assert "执行中" in notice["text"] and "1 次" in notice["text"]
    if action == "stop":
        assert events[-1]["type"] == "cancelled" and calls == ["first"] and not main.sent
        return
    assert events[-1]["outcome"] == "needs_input"
    ((outputs, speech),) = main.sent
    if action in ("correct", "append"):
        assert calls == ["first"] and speech == (b"ab",)
        assert not json.loads(outputs["second"])["dispatched"]
        if action == "correct":
            assert json.loads(outputs["first"])["dispatched"]
        else:
            assert json.loads(outputs["first"])["result"]["content"] == "receipt"
    else:
        assert calls == ["first", "second"] and not speech


@pytest.mark.parametrize("end", ["cancel", "complete", "abort"])
def test_late_control_result_cannot_stop_or_restart_task(monkeypatch, end):
    events = []
    ready, judging, release = (asyncio.Event() for _ in range(3))

    async def late_stop():
        judging.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            # Model result races with teardown.
            return Response((control("stop"),))

    async def run_turn(args, metrics, **kwargs):
        ready.set()
        await release.wait()

    side = Session(late_stop)
    monkeypatch.setattr(realtime, "run_turn", run_turn)
    monkeypatch.setattr(realtime, "DashScopeRealtime", lambda **kwargs: side)

    async def run():
        panel = realtime_ui.Panel(events.append)
        await panel.receive({"action": "start", "kind": "text", "text": "原任务", "id": "task"})
        await ready.wait()
        if end == "abort":
            await speak(panel, end="speech_abort")
            await asyncio.sleep(0)
            assert not judging.is_set() and not panel.job.done()
        else:
            await speak(panel)
            await asyncio.wait_for(judging.wait(), 2)
        if end == "cancel":
            await panel.receive({"action": "cancel", "id": "task"})
        release.set()
        if end != "cancel":
            await panel.job
        assert [e["type"] for e in events] == ["cancelled" if end == "cancel" else "done"]
        assert side.closed or end == "abort"
        await panel.receive({"action": "start", "kind": "text", "text": "新任务", "id": "next"})
        await speak(panel, token="task")
        await panel.job
        assert events[-1]["type"] == "done" and events[-1]["id"] == "next"

    asyncio.run(run())


def test_correction_supersedes_finish_and_requires_fresh_evidence(monkeypatch):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    events = []
    waiting, approved = asyncio.Event(), asyncio.Event()
    calls = []

    async def read(self, name, inputs):
        calls.append(inputs["code"])
        raw = {"content": [{"text": "旧结果"}], "_meta": {"computer-use": {"readback": [[0, 0, 3]]}}}
        return SimpleNamespace(success=True, data={"content": "旧结果", "mcp_result": raw}, error=None)

    async def classify():
        return Response((control("correct"),))

    async def plan():
        index = len(main.sent)
        if not index:
            return Response((FunctionCall("read", "computer_use", {"code": "read()"}),))
        if index == 1:
            waiting.set()
            await approved.wait()
        if index <= 2:
            return Response(
                (
                    FunctionCall(
                        str(index), "finish_task", {"status": "completed", "message": "完成", "evidence": "旧结果"}
                    ),
                )
            )
        return Response((FunctionCall("end", "finish_task", {"status": "needs_input", "message": "请补充"}),))

    def report(event):
        events.append(event)
        if event.get("decision") == "correct":
            approved.set()

    main, side = Session(plan), Session(classify)
    monkeypatch.setattr(ComputerUseToolkit, "call", read)
    monkeypatch.setattr(
        realtime, "DashScopeRealtime", lambda **kw: side if kw["tools"][0].name == "voice_control" else main
    )

    async def scenario():
        panel = realtime_ui.Panel(report)
        await panel.receive({"action": "start", "id": "task", "kind": "text", "text": "原任务", "execute": True})
        await asyncio.wait_for(waiting.wait(), 5)
        await speak(panel)
        await asyncio.wait_for(panel.job, 5)

    asyncio.run(scenario())
    assert calls == ["read()"]
    assert main.sent[1][1] == (b"ab",) and not json.loads(main.sent[1][0]["1"])["dispatched"]
    assert "rejected" in json.loads(main.sent[2][0]["2"])["error"]
    assert events[-1]["outcome"] == "needs_input"
