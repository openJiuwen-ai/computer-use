# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Versioned cumulative dictation and ordering across the Agent's tool boundary."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from computer_use_agent.cli.live import _normal_command
from computer_use_agent.cli.panel_session import Session

from .test_panel_voice import answer, until


async def speech(panel, event, seq, version, text="", *, start=False, capture="a", utterance="u"):
    await _normal_command(
        panel,
        {
            "type": "speech",
            "id": "1",
            "event": event,
            "seq": seq,
            "version": version,
            "text": text,
            "start": start,
            "capture": capture,
            "utterance": utterance,
        },
    )


def host(*answers):
    queries = []

    async def stream(request):
        queries.append(request["query"])
        yield answer(answers[len(queries) - 1])

    return Session(SimpleNamespace(stream=stream), Mock()), queries


@pytest.mark.parametrize("result", ["WAIT", "DONE", "ASK 请选哪个？"])
def test_unchanged_final_wakes_only_wait_once(result):
    async def run():
        panel, calls = host(result, "DONE")
        await speech(panel, "update", 1, 1, "打开日历，", start=True)
        assert panel.worker
        await panel.worker
        assert panel.busy and "未定稿" in calls[0]
        assert all(args[0][1] for args in panel.publish.call_args_list)
        await speech(panel, "final", 2, 1, "打开日历。")
        await panel.worker
        assert not panel.busy
        panel.publish.assert_called_with("DONE" if result == "WAIT" else result, False)
        assert len(calls) == (2 if result == "WAIT" else 1)
        if result == "WAIT":
            assert "终稿" in calls[-1]
        count = panel.publish.call_count
        await speech(panel, "final", 2, 1, "打开日历。")
        await speech(panel, "update", 1, 1, "打开日历，", start=True)
        await panel.worker
        assert panel.publish.call_count == count

    asyncio.run(run())


def test_reopen_holds_final_until_followup_and_stale_version_cannot_return():
    async def run():
        panel, calls = host("WAIT", "WAIT", "DONE")
        await speech(panel, "update", 1, 1, "发给小王，", start=True)
        assert panel.worker
        await panel.worker
        await speech(panel, "hold", 2, 1)
        await speech(panel, "update", 3, 2, "发给小黄，")
        await panel.worker
        assert "小黄" in calls[1] and "小王" not in calls[1]
        await _normal_command(panel, {"type": "speech_gate", "id": "1", "capture": "b", "waiting": True})
        await speech(panel, "final", 4, 2, "发给小黄。")
        await asyncio.sleep(0)
        assert panel.busy and len(calls) == 2
        await speech(panel, "final", 1, 1, "别发了", capture="b", utterance="v")
        await panel.worker
        assert len(calls) == 3 and "别发了" in calls[-1] and "小王" not in calls[-1]
        assert not panel.busy

    asyncio.run(run())


def test_failed_recognition_preserves_progress_and_never_confirms():
    async def run():
        panel, calls = host("WAIT", "ASK 还要继续发送吗？")
        await speech(panel, "update", 1, 1, "发送给小王，", start=True)
        assert panel.worker
        await panel.worker
        await speech(panel, "failed", 2, 1)
        await panel.worker
        assert "识别失败" in calls[1] and "禁止" in calls[1]
        panel.publish.assert_called_with("ASK 还要继续发送吗？", False)
        assert not panel.busy

    asyncio.run(run())


def test_later_transcript_replaces_a_failed_phrase():
    async def run():
        panel, calls = host("WAIT", "ASK 还要继续发送吗？", "DONE")
        await speech(panel, "update", 1, 1, "发送给小王，", start=True)
        assert panel.worker
        await panel.worker
        await speech(panel, "failed", 2, 1)
        await panel.worker
        assert "识别失败" in calls[1]
        await speech(panel, "final", 3, 1, "发送给小王。")
        await panel.worker
        assert "发送给小王。" in calls[-1] and "识别失败" not in calls[-1]
        panel.publish.assert_called_with("DONE", False)
        assert not panel.busy

    asyncio.run(run())


def test_hold_blocks_tool_before_dispatch_and_resume_does_not_replan():
    from computer_use_agent.dispatch import ToolDispatch

    async def run(correct):
        ready, release = asyncio.Event(), asyncio.Event()
        calls, dispatched = [], []

        async def execute(name, inputs, *, dispatch):
            assert dispatch()
            dispatched.append(name)
            return SimpleNamespace(data={})

        async def stream(request):
            calls.append(request)
            if len(calls) == 1:
                ready.set()
                await release.wait()
                await ToolDispatch().run(execute, "old", {})
            yield answer("DONE")

        panel = Session(SimpleNamespace(stream=stream), Mock())
        await speech(panel, "update", 1, 1, "查小王，", start=True)
        assert panel.worker
        await until(ready.is_set)
        await speech(panel, "hold", 2, 1)
        release.set()
        await asyncio.sleep(0)
        assert not dispatched
        if correct:
            await speech(panel, "update", 3, 2, "查小黄，")
        else:
            await speech(panel, "resume", 3, 1)
        await asyncio.wait_for(panel.worker, 2)
        assert dispatched == ([] if correct else ["old"])
        assert len(calls) == 1 + int(correct)
        panel.submit(None)
        await panel.worker
        assert not panel.busy

    asyncio.run(run(True))
    asyncio.run(run(False))


def test_first_text_only_arrives_after_user_reopened_mic():
    async def run():
        panel, calls = host("DONE")
        await _normal_command(
            panel,
            {
                "type": "speech",
                "id": "1",
                "start": True,
                "guards": ["b"],
                "capture": "a",
                "utterance": "u",
                "version": 1,
                "seq": 1,
                "event": "final",
                "text": "发给小黄",
            },
        )
        await panel.worker
        assert panel.busy and not calls
        await speech(panel, "final", 1, 1, "等一下，别发", capture="b", utterance="v")
        await panel.worker
        assert len(calls) == 1 and calls[0].index("发给小黄") < calls[0].index("别发")

    asyncio.run(run())


@pytest.mark.parametrize("background", [False, True])
def test_actual_harness_corrects_during_tool_and_preserves_receipts(model_server, tmp_path, monkeypatch, background):
    from mcp.types import CallToolResult, TextContent

    from computer_use_agent import AgentConfig
    from computer_use_agent.cli import live

    from .conftest import answer as model_answer
    from .conftest import tool_call

    batch = tool_call("open_app()")
    batch["tool_calls"].append({**tool_call("old_recipient()")["tool_calls"][0], "id": "old"})
    server = model_server([batch, model_answer("WAIT"), tool_call("send_to_corrected()"), model_answer("DONE")])
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    monkeypatch.delenv("COMPUTER_USE_MACOS_PASSIVE_WINDOW", raising=False)
    monkeypatch.setattr(live, "build", lambda *a, **k: (server.model(), AgentConfig(workspace=str(tmp_path))))
    started, release = asyncio.Event(), asyncio.Event()
    actions, events = [], []

    async def call(name, inputs, *, before_dispatch):
        assert before_dispatch()
        actions.append(inputs["code"])
        if len(actions) == 1:
            started.set()
            await release.wait()
        return CallToolResult(content=[TextContent(type="text", text="已打开窗口 #37")])

    async def run():
        settings = {"model": "test-model", "api_base": server.api_base, "api_key": "test-key"}
        async with live._ordinary(settings, events.append, background=background) as panel:
            panel.agent.toolkit.connection.call = call
            await speech(panel, "update", 1, 1, "发给小王，", start=True)
            assert panel.worker is not None
            await asyncio.wait_for(started.wait(), 8)
            await speech(panel, "hold", 2, 1)
            release.set()
            await speech(panel, "update", 3, 2, "发给小黄，")
            await asyncio.wait_for(panel.worker, 8)
            assert panel.busy and actions == ["open_app()"]
            assert not any(e.get("busy") is False for e in events)
            await speech(panel, "final", 4, 2, "发给小黄。")
            await asyncio.wait_for(panel.worker, 8)
            assert actions == ["open_app()", "send_to_corrected()"]
            assert not panel.busy and not events[-1]["text"]

    asyncio.run(run())
    requests = [r for r in server.requests if r.get("tools")]
    assert len(requests) == 4
    for request in requests[1:]:
        current = [m["content"] for m in request["messages"] if "[computer-use task state]" in str(m["content"])]
        assert current and "小黄" in str(current) and "小王" not in str(current)
        assert "已打开窗口 #37" in str(request["messages"])
    assert "终稿" in str([m for m in requests[2]["messages"] if m["role"] == "user"])


def test_waiter_rechecks_guard_when_two_captures_overlap():
    from computer_use_agent.cli.panel_input import SpeechInput

    async def run():
        inputs = SpeechInput()
        inputs.gate("a", True)
        waiter = asyncio.create_task(inputs.wait_ready())
        await asyncio.sleep(0)
        inputs.gate("a", False)
        inputs.gate("b", True)
        await asyncio.sleep(0)
        assert not waiter.done()
        inputs.gate("b", False)
        await waiter

    asyncio.run(run())


def test_failed_interjection_does_not_authorize_previous_send():
    async def run():
        panel, calls = host("WAIT", "ASK 是否继续发送？")
        await speech(panel, "update", 1, 1, "发给小王，", start=True)
        await panel.worker
        await _normal_command(panel, {"type": "speech_gate", "id": "1", "capture": "b", "waiting": True})
        await speech(panel, "final", 2, 1, "发给小王。")
        await speech(panel, "failed", 1, 0, capture="b")
        await panel.worker
        assert "暂停此前" in calls[-1]
        assert not panel.busy

    asyncio.run(run())


def test_wait_after_reading_final_requests_input_without_looping():
    async def run():
        panel, calls = host("WAIT", "WAIT")
        await speech(panel, "update", 1, 1, "打开，", start=True)
        await panel.worker
        await speech(panel, "final", 2, 1, "打开。")
        await panel.worker
        assert len(calls) == 2 and not panel.busy
        assert panel.publish.call_args.args[0].startswith("ASK ")

    asyncio.run(run())


def test_provisional_question_is_discarded_on_correction():
    async def run():
        panel, calls = host("ASK 要发给小王吗？", "DONE")
        panel.stream_text = False
        await speech(panel, "update", 1, 1, "发给小王，", start=True)
        await panel.worker
        await speech(panel, "final", 2, 2, "发给小黄。")
        await panel.worker
        assert len(calls) == 2 and "小王" not in calls[-1] and "小黄" in calls[-1]
        assert "小王" not in str(panel.publish.call_args_list)

    asyncio.run(run())


def test_release_continues_until_the_model_returns_done():
    async def run():
        queries = []

        async def stream(request):
            queries.append(request["query"])
            yield answer("文件已新建，保存还没有完成。" if len(queries) == 1 else "DONE")

        panel = Session(SimpleNamespace(stream=stream), Mock(), stream_text=False, require_completion=True)
        panel.submit("新建文件并保存")
        await panel.worker
        assert len(queries) == 2 and "没有结束任务" in queries[1]
        panel.publish.assert_called_with("DONE", False)
        assert not panel.busy

    asyncio.run(run())


def test_release_stops_continuing_after_repeated_incomplete_replies():
    async def run():
        queries = []

        async def stream(request):
            queries.append(request["query"])
            yield answer("还在处理。")

        panel = Session(SimpleNamespace(stream=stream), Mock(), stream_text=False, require_completion=True)
        panel.submit("新建文件并保存")
        await panel.worker
        assert len(queries) == 5
        panel.publish.assert_called_with("还在处理。", False)
        assert not panel.busy

    asyncio.run(run())


def test_control_requires_a_complete_terminal_answer():
    async def run():
        async def stream(request):
            yield SimpleNamespace(type="llm_output", payload={"content": "ASK 打开哪一份？"})

        panel = Session(SimpleNamespace(stream=stream), Mock(), stream_text=False)
        panel.submit("打开文件")
        await panel.worker
        assert panel.unconfirmed
        assert "ASK" not in str(panel.publish.call_args_list)

    asyncio.run(run())


def test_reopen_between_confirmation_and_waiting_model_resume():
    async def run():
        panel, calls = host("WAIT", "DONE")
        await speech(panel, "update", 1, 1, "发给小王，", start=True)
        await panel.worker
        await speech(panel, "final", 2, 1, "发给小王。")
        # Both frames are in the same pipe read. No worker tick between them.
        await _normal_command(panel, {"type": "speech_gate", "id": "1", "capture": "b", "waiting": True})
        await panel.worker
        assert panel.busy and len(calls) == 1
        await speech(panel, "final", 1, 1, "先别发", capture="b")
        await panel.worker
        assert len(calls) == 2 and "先别发" in calls[-1] and not panel.busy

    asyncio.run(run())
