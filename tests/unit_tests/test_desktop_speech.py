# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Drive real foreground decisions and dispatch with an offline model and a synthetic screen."""

import asyncio
import json
import threading
import time
from pathlib import Path

import httpx
import pytest
from computer_use.realtime_interface import Observation, Receipt

from computer_use_agent.async_agent.tests.fixtures_async import Screen, stream
from computer_use_agent.cli.async_session import AsyncSession


@pytest.fixture
def foreground(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("CUA_SCREEN_IMAGES", "inline")
    for os_name in ("MACOS", "WINDOWS"):
        monkeypatch.delenv(f"COMPUTER_USE_{os_name}_PASSIVE_WINDOW", raising=False)

    def create(reply, screen):
        def connect(*_):
            return httpx.AsyncClient(transport=httpx.MockTransport(reply))

        monkeypatch.setattr("computer_use_agent.async_agent.agent.client", connect)
        events = []
        panel = AsyncSession(events.append, "deepseek", "offline")
        panel.agent._runtime = lambda *a, **kw: screen
        return panel, events

    return create


async def say(panel, kind, seq, version, text="", **extra):
    await panel.receive(
        dict(
            type="speech",
            id="1",
            capture="c",
            utterance="u",
            event=kind,
            seq=seq,
            version=version,
            text=text,
            start=seq == 1,
            **extra,
        )
    )


def test_stop_and_immediate_resubmit_while_waiting_for_another_capture(foreground):
    async def run():
        calls = []

        def reply(request):
            calls.append(json.loads(request.content)["messages"])
            return stream("done 新任务完成")

        panel, events = foreground(reply, Screen())
        try:
            await say(panel, "update", 1, 1, "旧任务，", guards=["opening"])
            await asyncio.sleep(0)
            assert panel.inputs.held and not calls
            panel.submit(None)
            panel.submit("新任务")
            await asyncio.wait_for(panel.worker, 2)
            assert len(calls) == 1 and "新任务" in str(calls[0][-1]) and "旧任务" not in str(calls)
            assert events[-1]["id"] == "3" and events[-1]["text"] == "新任务完成"
        finally:
            await panel.close()

    asyncio.run(run())


def test_correction_stops_only_the_unsent_remainder_of_a_batch(foreground):
    async def run():
        calls, screen = [], Screen()
        issued, release = threading.Event(), threading.Event()
        execute = screen.execute

        def delayed(line, **kwargs):
            receipt = execute(line, **kwargs)
            issued.set()
            release.wait(3)
            return receipt

        def reply(request):
            calls.append(json.loads(request.content)["messages"])
            return stream("key a\nkey b" if len(calls) == 1 else "done 已核对")

        screen.execute = delayed
        panel, events = foreground(reply, screen)
        try:
            await say(panel, "update", 1, 1, "输入 a 再输入 b，")
            assert panel.worker is not None
            assert await asyncio.to_thread(issued.wait, 2)
            assert screen.sent == ["key a"]
            await say(panel, "hold", 2, 1)
            release.set()
            await say(panel, "update", 3, 2, "只输入 a，")
            await say(panel, "final", 4, 2, "只输入 a。")
            await asyncio.wait_for(panel.worker, 3)
            assert screen.sent == ["key a"] and len(calls) == 2
            assert "未定稿" in str(calls[0][-1])
            current = str(calls[1][-1])
            assert "只输入 a" in current and "替代第1版" in current and "dispatched" in current
            assert "not sent" in current and events[-1]["text"] == "已核对"
        finally:
            release.set()
            await panel.close()

    asyncio.run(run())


def test_correction_during_browser_handoff_preserves_the_last_page(foreground):
    async def run():
        calls, actions, screen = [], [], Screen()
        waiting, release = threading.Event(), threading.Event()
        replies = iter([
            'browser_action {"kind":"snapshot"}',
            'browser_action {"kind":"navigate","url":"https://private.example"}',
            "done 已保留原页",
        ])

        def reply(request):
            calls.append(json.loads(request.content)["messages"])
            return stream(next(replies))

        async def browser(raw):
            actions.append(json.loads(raw))
            return {"status": "ok", "value": "原页"}, ""

        def acquire(cancelled):
            if actions:
                waiting.set()
                release.wait(3)

        screen.wait_for_input = acquire
        panel, events = foreground(reply, screen)
        panel.agent.web.call = browser
        try:
            await say(panel, "update", 1, 1, "看完当前网页再打开下一页，")
            assert await asyncio.to_thread(waiting.wait, 2)
            await say(panel, "final", 2, 2, "只看当前网页。")
            release.set()
            await asyncio.wait_for(panel.worker, 3)
            assert actions == [{"kind": "snapshot"}]
            assert "browser_action" in calls[0][0]["content"]
            current = str(calls[-1][-1])
            assert "只看当前网页" in current and "原页" in current and "not sent" in current
            assert "private.example" not in current and "private.example" not in str(events)
        finally:
            release.set()
            await panel.close()

    asyncio.run(run())


@pytest.mark.parametrize("correct", [False, True])
def test_hold_blocks_dispatch_and_same_final_does_not_repeat_work(foreground, correct):
    async def run():
        calls, screen = [], Screen()
        started, finish = asyncio.Event(), asyncio.Event()

        async def reply(request):
            calls.append(json.loads(request.content)["messages"])
            if len(calls) == 1:
                started.set()
                await finish.wait()
                return stream("key a")
            return stream("done 完成")

        panel, events = foreground(reply, screen)
        try:
            await say(panel, "update", 1, 1, "按 a，")
            assert panel.worker is not None
            await asyncio.wait_for(started.wait(), 2)
            await say(panel, "hold", 2, 1)
            finish.set()
            await asyncio.sleep(0.05)
            assert not screen.sent and len(calls) == 1
            if correct:
                await say(panel, "update", 3, 2, "查日期，")
                await say(panel, "update", 4, 1, "过期版本")
            else:
                await say(panel, "resume", 3, 1)
            async with asyncio.timeout(2):
                while len(calls) < 2:
                    await asyncio.sleep(0.005)
            assert panel.busy and not any(e.get("busy") is False for e in events)
            await say(panel, "final", 5, 2 if correct else 1, "查日期。" if correct else "按 a。")
            await asyncio.wait_for(panel.worker, 2)
            assert len(calls) == 2 and screen.sent == ([] if correct else ["key a"])
            if correct:
                assert "查日期" in str(calls[1][-1]) and "过期版本" not in str(calls)
            assert events[-1]["outcome"] == "answered" and not panel.busy
        finally:
            finish.set()
            await panel.close()

    asyncio.run(run())


def test_initial_guard_and_wait_for_final_do_not_lose_followup(foreground):
    async def run():
        calls, screen = [], Screen()
        waiting = asyncio.Event()

        def reply(request):
            calls.append(json.loads(request.content)["messages"])
            waiting.set()
            return stream("WAIT" if len(calls) == 1 else "done 收到")

        panel, events = foreground(reply, screen)
        try:
            await say(panel, "update", 1, 1, "打开窗口，", guards=["new"])
            assert panel.busy
            await asyncio.sleep(0.03)
            assert not calls
            await panel.receive({"type": "speech_gate", "id": "1", "capture": "new", "waiting": False})
            await asyncio.wait_for(waiting.wait(), 2)
            await asyncio.sleep(0.03)
            assert len(calls) == 1 and panel.busy
            await say(panel, "final", 2, 1, "打开窗口。")
            await asyncio.wait_for(panel.worker, 2)
            assert len(calls) == 2 and "终稿" in str(calls[1][-1]) and not screen.sent
            assert events[-1]["text"] == "收到"
        finally:
            await panel.close()

    asyncio.run(run())


def test_correction_during_label_binding_does_not_request_focus(foreground, monkeypatch):
    async def run():
        screen, calls = Screen(), []
        entered, resume = threading.Event(), threading.Event()

        def resolve(_view, _label):
            entered.set()
            resume.wait(3)
            return 2

        def reply(request):
            calls.append(request)
            return stream('click "West"' if len(calls) == 1 else "done 已取消点击")

        monkeypatch.setattr(Observation, "resolve_label", resolve)
        panel, events = foreground(reply, screen)
        try:
            await say(panel, "update", 1, 1, "点击 West，")
            assert await asyncio.to_thread(entered.wait, 2)
            await say(panel, "final", 2, 2, "不要点击。")
            resume.set()
            await asyncio.wait_for(panel.worker, 3)
            assert not any(event.get("phase") == "acting" for event in events)
            assert not screen.sent and events[-1]["text"] == "已取消点击"
        finally:
            resume.set()
            await panel.close()

    asyncio.run(run())


@pytest.mark.parametrize("resume_unchanged", [False, True])
def test_changed_instruction_during_focus_handoff_reaches_the_sdk_cancel_check(foreground, resume_unchanged):
    async def run():
        screen, calls = Screen(), []
        entered, resume = threading.Event(), threading.Event()
        left_handoff, prepared = threading.Event(), threading.Event()
        execute = screen.execute

        def handoff(line, *, frame, cancel):
            if not entered.is_set():
                entered.set()
                resume.wait(3)
                if cancel.is_set():
                    left_handoff.set()
                    prepared.wait(3)
                if cancel.is_set():
                    now = time.monotonic_ns()
                    return Receipt(line, frame.id, now, None, now, "error", "not sent", effect="none")
            return execute(line, frame=frame, cancel=cancel)

        latest = "key a" if resume_unchanged else "key b"

        def reply(request):
            calls.append(request)
            return stream(["key a", latest, "done 已处理"][len(calls) - 1])

        screen.execute = handoff
        panel, events = foreground(reply, screen)
        try:
            await say(panel, "update", 1, 1, "按 a，")
            assert await asyncio.to_thread(entered.wait, 2)
            if resume_unchanged:
                await say(panel, "hold", 2, 1)
            else:
                await say(panel, "final", 2, 2, "按 b。")
            resume.set()
            assert await asyncio.to_thread(left_handoff.wait, 2)
            if resume_unchanged:
                await say(panel, "final", 3, 1, "按 a。")
            prepared.set()
            await asyncio.wait_for(panel.worker, 3)
            assert screen.sent == [latest] and events[-1]["text"] == "已处理"
        finally:
            resume.set()
            prepared.set()
            await panel.close()

    asyncio.run(run())


@pytest.mark.parametrize("before_first", [False, True])
def test_stop_releases_voice_wait_and_a_new_task_can_start(foreground, before_first):
    async def run():
        model_called = asyncio.Event()

        def reply(_request):
            model_called.set()
            return stream("WAIT" if panel.revision == 1 else "done 新任务")

        panel, events = foreground(reply, Screen())
        try:
            await say(panel, "update", 1, 1, "打开窗口，", guards=["new"] if before_first else [])
            if before_first:
                await asyncio.sleep(0)
                assert not model_called.is_set()
            else:
                await asyncio.wait_for(model_called.wait(), 2)
            panel.submit(None)
            await asyncio.wait_for(panel.worker, 2)
            assert events[-1]["outcome"] == "stopped"
            await say(panel, "final", 2, 1, "打开窗口。")
            panel.agent._runtime = lambda *a, **kw: Screen()
            panel.submit("新任务")
            await asyncio.wait_for(panel.worker, 2)
            assert events[-1]["text"] == "新任务"
        finally:
            await panel.close()

    asyncio.run(run())
