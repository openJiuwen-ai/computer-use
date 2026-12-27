# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.session.results import displayed_read

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent


def chunk(text):
    return SimpleNamespace(content=text, reasoning_content="click[99]")


def test_generation_and_device_make_progress_together():
    started = threading.Event()
    received = threading.Event()
    device = Mock()
    events = []
    requests = []

    def execute(step):
        started.set()
        if not received.wait(3):
            raise RuntimeError("reader stalled")
        return {"status": "dispatched"}

    def event(kind, data):
        if kind == "short_command":
            events.append(data["phase"])
            if events.count("delta") == 2:
                received.set()

    async def stream(messages, **kwargs):
        requests.append(messages[-1].content)
        if len(requests) > 1:
            yield chunk("done")
            return
        yield chunk("click[12]|")
        assert await asyncio.to_thread(started.wait, 3)
        yield chunk("key{Enter}")

    async def run():
        device.execute.side_effect = execute
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=2), executor=device, on_event=event
        ) as agent:
            result = await Session(agent, Mock()).run("操作")
            assert result == "按键已派发，效果未确认。"
        steps = [call.args[0] for call in device.execute.call_args_list]
        assert [(step.op, step.end) for step in steps] == [("click", "|"), ("key", "observe")]
        device.observe.assert_called_once()
        assert len(requests) == 2
        assert events.index("sdk_start") < events.index("generation_end")

    asyncio.run(run())


def test_buffered_runs_after_generation_and_observes_once_before_answer():
    events = []
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    replies = iter(["click[2]", '"已看见 A|B?!"'])

    async def stream(**kwargs):
        yield chunk(next(replies))

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(),
            executor=device,
            buffered=True,
            on_event=lambda kind, data: events.append(data.get("phase")),
        ) as agent:
            assert await Session(agent, Mock()).run("看一下") == "已看见 A|B?!"
        device.observe.assert_called_once()
        device.execute.assert_called_once()
        assert events.index("generation_end") < events.index("sdk_start")

    asyncio.run(run())


def test_next_decision_uses_the_latest_view_and_done_reports_the_correction():
    device = Mock()
    device.execute.side_effect = [{"status": "dispatched"}, {"status": "verified"}]
    views = iter(["选中小时", "选中分钟"])
    device.observe.side_effect = displayed_read(lambda: next(views))
    batches = []

    async def stream(messages, **kwargs):
        feedback = messages[-1].content
        if feedback == "选中分钟":
            yield chunk("click[147]")
            return
        metadata, view = feedback
        batches.append(json.loads(metadata["text"]))
        yield chunk({"选中小时": "key{Right}", "选中分钟": "done"}[view["text"]])

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=3), executor=device
        ) as agent:
            assert await Session(agent, Mock()).run("选中分钟") == "按键已确认。"
        assert batches == [
            {"task": "选中分钟", "receipts": [{"op": "click", "status": "dispatched"}]},
            {"task": "选中分钟", "receipts": [{"op": "key", "status": "verified"}]},
        ]
        assert [c.args[0].op for c in device.execute.call_args_list] == ["click", "key"]
        assert device.observe.call_count == 2

    asyncio.run(run())


def test_failure_stops_infinite_generation_and_drops_queued_commands():
    device = Mock()
    device.execute.side_effect = [ValueError("目标已失效"), {"status": "verified"}]
    closed = asyncio.Event()
    requests = []

    async def stream(messages, **kwargs):
        requests.append(messages[-1].content)
        if len(requests) > 1:
            assert closed.is_set()
            yield chunk("click[4]" if len(requests) == 2 else "done")
            return
        try:
            yield chunk("click[2]|click[3]|")
            await asyncio.Event().wait()
        finally:
            closed.set()

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=3), executor=device
        ) as agent:
            answer = await asyncio.wait_for(Session(agent, Mock()).run("操作"), 3)
            assert answer == "点击已确认。"
        assert len(requests) == 3
        failure = json.loads(requests[1])
        assert "目标已失效" in failure["error"]
        assert [r["op"] for r in failure["receipts"]] == ["click", "observe"]
        assert failure["receipts"][-1]["automatic"]
        assert [c.args[0].target.value for c in device.execute.call_args_list] == [2, 4]
        assert device.observe.call_count == 2

    asyncio.run(run())


@pytest.mark.parametrize("prefix", ["", "click[8]|"])
def test_failed_input_replaces_the_previous_frame_even_if_no_key_was_sent(prefix):
    from computer_use import ComputerUseError

    device = Mock()
    error = ComputerUseError(
        {"effect": "none", "code": "input_unavailable", "target": "field", "detail": "keyboard focus changed"}
    )
    device.execute.side_effect = ([{"status": "dispatched"}] if prefix else []) + [error]
    frames = iter([("旧焦点", b"old"), ("新焦点", b"new")])

    @displayed_read
    def observe():
        text, screenshot = next(frames)
        return SimpleNamespace(text=text, screenshot=screenshot)

    device.observe.side_effect = observe
    requests = []
    replies = iter(["read", prefix + 'fill[19]"value"|click[20]', "done"])

    async def stream(messages, **kwargs):
        requests.append(tuple(messages))
        yield chunk(next(replies))

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            return await Session(agent, Mock()).run("填写输入框")

    result = asyncio.run(run())
    assert "keyboard focus changed" in result
    receipt, text, image = requests[-1][-1].content
    failure = json.loads(receipt["text"])
    assert "keyboard focus changed" in failure["error"]
    assert failure["receipts"][-2]["code"] == "input_unavailable"
    assert failure["receipts"][-1]["automatic"]
    assert text["text"] == "新焦点" and image["image_url"]["url"].endswith("bmV3")
    assert "旧焦点" not in str(requests[-1])
    assert device.observe.call_count == 2
    assert [c.args[0].op for c in device.execute.call_args_list] == (["click", "fill"] if prefix else ["fill"])


def test_failed_recovery_read_cannot_replace_the_failed_action_or_trigger_another_read():
    device = Mock()
    device.execute.side_effect = ValueError("焦点已改变")
    device.observe.side_effect = ValueError("无法读取窗口")
    requests = []

    async def stream(messages, **kwargs):
        requests.append(messages[-1].content)
        yield chunk('fill[19]"value"' if len(requests) == 1 else "done")

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            return await Session(agent, Mock()).run("填写输入框")

    result = asyncio.run(run())
    failure = json.loads(requests[-1])
    assert failure["error"] == "焦点已改变" and "焦点已改变" in result
    assert [row["error"] for row in failure["receipts"]] == ["焦点已改变", "无法读取窗口"]
    device.execute.assert_called_once()
    device.observe.assert_called_once()


@pytest.mark.parametrize("read_fails", [False, True])
@pytest.mark.parametrize("suffix", ["", '|memo"待保存"'])
def test_prose_after_dispatch_refreshes_once_without_replaying_the_previous_action(read_fails, suffix):
    device = Mock()
    device.execute.side_effect = [{"status": "dispatched", "target": "save"}, {"status": "saved", "saved": 1}]
    requests = []
    outputs = iter(["click[44]" + suffix, "等待保存完成", "仍在等待", "done"])

    @displayed_read
    def observe():
        if device.observe.call_count == 1:
            return SimpleNamespace(text="保存中", screenshot=b"pending")
        if read_fails:
            raise ValueError("观察失败")
        return SimpleNamespace(text="保存完成", screenshot=b"saved")

    device.observe.side_effect = observe

    async def stream(messages, **kwargs):
        requests.append(messages)
        yield chunk(next(outputs))

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            return await Session(agent, Mock()).run("保存文档")

    result = asyncio.run(run())
    assert [c.args[0].op for c in device.execute.call_args_list] == (["click", "memo"] if suffix else ["click"])
    assert device.observe.call_count == 2
    assert "保存中" in str(requests[1])
    latest = requests[2][-1].content
    failure = json.loads(latest if read_fails else latest[0]["text"])
    assert failure["error"] == "Expected a desktop action"
    assert len(failure["receipts"]) == 1 and failure["receipts"][0]["automatic"]
    assert requests[2][2].content == "click[44]" + suffix
    expected = [{"op": "click", "status": "dispatched", "target": "save"}]
    if suffix:
        expected.append({"op": "memo", "status": "saved", "saved": 1})
    assert json.loads(requests[2][3].content)["receipts"] == expected
    if read_fails:
        assert failure["receipts"][0]["error"] == "观察失败"
    else:
        assert "保存中" not in str(requests[2])
        assert latest[1]["text"] == "保存完成" and latest[2]["image_url"]["url"].endswith("c2F2ZWQ=")
        assert result == ("已在本次任务中暂存文字。" if suffix else "点击已派发，效果未确认。")
    second_error = json.loads(requests[3][-1].content)
    assert second_error["error"] and not second_error["receipts"]


@pytest.mark.parametrize("prior", ["read", "verified", "interrupted"])
def test_no_extra_refresh_for_read_only_verified_or_transport_failures(prior):
    device = Mock()
    device.execute.return_value = {"status": "verified" if prior == "verified" else "dispatched"}
    requests = []

    async def stream(messages, **kwargs):
        requests.append(messages[-1].content)
        if len(requests) == 1:
            yield chunk("read" if prior == "read" else "click[44]")
        elif len(requests) == 2:
            yield SimpleNamespace(content="等待保存完成", finish_reason="length" if prior == "interrupted" else "stop")
        else:
            yield chunk("done")

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            return await Session(agent, Mock()).run("保存文档")

    asyncio.run(run())
    assert json.loads(requests[-1])["error"]
    device.observe.assert_called_once()


def test_panel_question_is_a_control_line_even_with_command_punctuation():
    async def stream(**kwargs):
        for delta in ("AS", "K A|B? ", "click[4]!"):
            yield chunk(delta)

    async def run():
        device = Mock()
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=1), executor=device, compact_panel=True
        ) as agent:
            assert await Session(agent, Mock()).run("确认") == "ASK A|B? click[4]!"
            device.execute.assert_not_called()

    asyncio.run(run())


def test_panel_supersedes_queued_action_and_keeps_first_receipt():
    from .test_voice_versions import speech

    async def run():
        started, release = threading.Event(), threading.Event()
        calls = []
        reminder = []
        events = []
        device = Mock()

        def execute(command):
            if command.target.value == 1:
                started.set()
                assert release.wait(5)
            return {"status": "dispatched", "target": f"#{command.target.value}"}

        async def stream(messages, **kwargs):
            calls.append(str(messages))
            if len(calls) > 1:
                reminder.append(messages[-1].content)
            yield chunk(("click[1]|click[2]", "WAIT", "click[3]", "UNVERIFIED")[len(calls) - 1])

        device.execute.side_effect = execute
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(), executor=device, compact_panel=True
        ) as agent:
            panel = Session(agent, lambda *args: events.append(args), stream_text=False)
            await speech(panel, "update", 1, 1, "打开小王", start=True)
            assert await asyncio.to_thread(started.wait, 3)
            await speech(panel, "hold", 2, 1)
            release.set()
            await speech(panel, "update", 3, 2, "打开小黄")
            await asyncio.wait_for(panel.worker, 5)
            assert panel.busy and len(calls) == 2
            await speech(panel, "final", 4, 2, "打开小黄")
            await panel.worker
            assert [c.args[0].target.value for c in device.execute.call_args_list] == [1, 3]
            device.observe.assert_called_once()
            assert len(calls) == 4
            assert all("#1" in m and "小黄" in m and "小王" not in m for m in calls[1:])
            assert all("小黄" in json.loads(body)["task"] for body in reminder)
            assert events[-1] == ("UNVERIFIED", False)
            await panel.close()

    asyncio.run(run())


def test_cancelled_model_cannot_leave_the_device_waiting_for_eof():
    async def stream(**kwargs):
        yield chunk("click[1]|")
        raise asyncio.CancelledError

    async def run():
        device = Mock()
        device.execute.return_value = {"status": "dispatched"}
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            try:
                await asyncio.wait_for(Session(agent, Mock()).run("操作"), 0.5)
            except asyncio.CancelledError:
                pass
            else:
                raise AssertionError("expected cancellation")

    asyncio.run(run())


def test_cancel_during_input_reports_native_progress_and_discards_pending():
    from computer_use.session.operations import host_cancelled

    started = threading.Event()
    events = []

    def execute(step):
        started.set()
        while not host_cancelled():
            threading.Event().wait(0.01)
        error = asyncio.CancelledError()
        error.input_failure = ValueError("已输入前半句")
        error.input_failure.effect = "partial"
        raise error

    async def stream(**kwargs):
        yield chunk('type[4]~"半句"|click[3]')

    async def run():
        device = Mock()
        device.execute.side_effect = execute
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(),
            executor=device,
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            panel = Session(agent, Mock())
            panel.submit("输入")
            assert await asyncio.to_thread(started.wait, 3)
            panel.submit(None)
            await asyncio.wait_for(panel.worker, 3)
            device.execute.assert_called_once()
            assert any(
                kind == "tool_cancelled" and data.get("receipt", {}).get("effect") == "partial" for kind, data in events
            )
            await panel.close()

    asyncio.run(run())


def test_captured_text_loses_native_binding_only_on_delivery_to_model():
    from copy import deepcopy

    from computer_use.session.observation import CapturedObservationText

    from computer_use_agent.ordinary_stream import _display

    observation = SimpleNamespace(screenshot=None)
    observation.text = CapturedObservationText("界面", observation)
    blocks = []
    _display(blocks, observation)
    assert deepcopy(blocks) == [{"type": "text", "text": "界面"}]
    assert observation.text.observation is observation


def test_panel_trace_separates_generation_and_completion_and_tracks_inputs():
    from computer_use_agent.cli.panel_trace import Trace

    signals = []
    started = threading.Event()
    release = threading.Event()

    def report(event):
        signals.append(event)
        if event["kind"] == "output":
            release.set()

    async def stream(**kwargs):
        if release.is_set():
            yield chunk("DONE")
            return
        yield chunk("click[8]|")
        assert await asyncio.to_thread(started.wait, 2)
        yield chunk("key{Enter}")

    def execute(step):
        started.set()
        release.wait(1)
        return {"status": "verified"}

    async def run():
        device = Mock()
        device.execute.side_effect = execute
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(),
            executor=device,
            compact_panel=True,
            trace=Trace(report),
        ) as agent:
            assert await Session(agent, Mock()).run("操作") == "DONE"
        kinds = [s["kind"] for s in signals]
        assert kinds.index("tool_start") < kinds.index("output") < kinds.index("result")
        calls = [s for s in signals if s["kind"] == "call"]
        assert [s["name"] for s in calls] == ["click", "key", "observe"]
        ids = [s["callId"] for s in calls]
        assert len(set(ids)) == 3 and all(ids)
        assert [s["callId"] for s in signals if s["kind"] == "result"] == ids
        assert all(s["round"] == 1 for s in signals if s["callId"])
        assert [(s["round"], s["text"]) for s in signals if s["kind"] == "output"] == [
            (1, "click[8]|key{Enter}"),
            (2, "DONE"),
        ]

    asyncio.run(run())


def test_compaction_isolated_from_decisions_and_keeps_latest_turn():
    from unittest.mock import AsyncMock

    async def stream(**kwargs):
        yield chunk('"完成"')

    async def run():
        device = Mock()
        model = SimpleNamespace(stream=stream, invoke=AsyncMock(return_value=chunk("click[88]")))
        async with DeepCommandAgent(model, config=AgentConfig(), executor=device) as agent:
            panel = Session(agent, Mock())
            for text in ("第一轮", "第二轮", "第三轮"):
                assert await panel.run(text) == "完成"
            await agent.compact(conversation_id=panel.conversation)
            model.invoke.assert_awaited_once()
            assert "click[88]" in str(agent.history) and "第三轮" in str(agent.history)
            device.execute.assert_not_called()

    asyncio.run(run())


def test_preview_is_local_metadata_and_never_an_action(monkeypatch):
    from contextlib import asynccontextmanager

    async def run():
        device = Mock()
        emitted = asyncio.Event()
        closed = asyncio.Event()
        agent_events = []

        @asynccontextmanager
        async def preview(computer):
            assert computer is device.computer

            async def snapshot(*, current, metadata):
                assert current and metadata
                return {"available": True, "contentVersion": "click[7]", "sequence": 1, "generation": 2}

            try:
                yield SimpleNamespace(snapshot=snapshot)
            finally:
                closed.set()

        def event(kind, data):
            agent_events.append(kind)
            if kind == "preview_changed":
                emitted.set()

        async def stream(**kwargs):
            await asyncio.wait_for(emitted.wait(), 0.5)
            yield chunk('"完成"')

        monkeypatch.setattr("computer_use_mcp.preview.window_preview", preview)
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(continuous_observation=True),
            executor=device,
            on_event=event,
        ) as agent:
            assert await Session(agent, Mock()).run("测试") == "完成"
            assert closed.is_set() and agent_events.count("preview_changed") == 1
            device.execute.assert_not_called()

    asyncio.run(run())


def test_panel_distinguishes_blocked_from_uncertain_input_after_an_observation():
    async def run():
        for effect, expected in (("none", "BLOCKED"), ("partial", "UNVERIFIED"), ("possible", "UNVERIFIED")):
            replies = iter(["read", "click[4]", expected])
            requests = []

            async def stream(messages, replies=replies, requests=requests, **kwargs):
                requests.append(messages[-1].content)
                yield chunk(next(replies))

            device = Mock()
            error = ValueError("target lost")
            error.effect = effect
            device.execute.side_effect = error
            async with DeepCommandAgent(
                SimpleNamespace(stream=stream), config=AgentConfig(), executor=device, compact_panel=True
            ) as agent:
                assert await Session(agent, Mock()).run("操作") == expected
            assert len(requests) == 3
            failed, observed = json.loads(requests[-1])["receipts"]
            assert failed["effect"] == effect and observed["automatic"]
            device.execute.assert_called_once()
            assert device.observe.call_count == 2

    asyncio.run(run())


def test_short_context_keeps_current_instruction_and_commands_while_dropping_old_frames():
    async def run():
        requests = []

        async def stream(messages, **kwargs):
            requests.append(str(messages))
            yield chunk(("read", "click[8]", '"完成"')[len(requests) - 1])

        device = Mock()
        content = iter(["过期树" + "图" * 8000, "最新树"])

        @displayed_read
        def observe():
            return next(content)

        device.observe = observe
        device.execute.return_value = {"status": "dispatched"}
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(context_window=2000), executor=device
        ) as agent:
            assert await Session(agent, Mock()).run("查找当天订单") == "完成"
        assert "过期树" in requests[1] and "过期树" not in requests[2]
        assert all(item in requests[2] for item in ("查找当天订单", "最新树", "click[8]"))
        assert "receipts" in requests[2] and "dispatched" in requests[2]

    asyncio.run(run())


@pytest.mark.parametrize("suffix", ["click[7", "click[7]?", "click[7]!", "done", '"已完成"'])
def test_invalid_suffix_can_be_corrected_without_replaying_the_dispatched_prefix(suffix):
    async def run():
        device = Mock()
        frames = iter(["仅第一项已选中", "两项均已选中"])
        device.observe.side_effect = displayed_read(lambda: next(frames))
        device.execute.side_effect = [
            {"status": "dispatched", "target": "element 3"},
            {"status": "verified", "target": "element 7"},
        ]
        requests = []
        replies = iter(["click[3]|" + suffix, "click[7]", '"已完成"'])

        async def stream(messages, **kwargs):
            requests.append(messages[-1].content)
            yield chunk(next(replies))

        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            assert await Session(agent, Mock()).run("按顺序点击两项，查看结果") == "已完成"
        receipt, view = requests[1]
        failure = json.loads(receipt["text"])
        assert failure["error"] and "element 3" in receipt["text"] and "dispatched" in receipt["text"]
        assert view["text"] == "仅第一项已选中"
        assert [call.args[0].target.value for call in device.execute.call_args_list] == [3, 7]
        assert device.observe.call_count == 2

    asyncio.run(run())
