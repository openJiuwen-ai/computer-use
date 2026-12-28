# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Observe two real command scopes without a live desktop or model service."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.session.results import displayed_read

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.cli.panel_trace import Trace
from computer_use_agent.ordinary import DeepCommandAgent
from computer_use_agent.ordinary_display import CONTROL_HEADER

_TASK = "核对采样报告的份数，并把结果保存到文档"
_PAIR = ['open@"编辑器"', "open@4"]


def _tree(name, window, rows):
    return (
        CONTROL_HEADER + f'App: "{name}" (computer.app({window})).\nWindow {window}: (current); window={window}\n{rows}'
    )


_EDITOR = _tree("编辑器", 1, '751 text area (reports focus) Value: "采样报告\\n合计三份"')
_LIST = _tree("浏览器", 4, '832 link 采样报告, Value: ""\n833 button 减 | 834 text field Value: 3 | 835 button 加')


def _run(commands, screens, *, task=_TASK, panel=False):
    requests = []
    device = Mock()
    frames = iter(screens)
    trace = Trace(Mock())
    trace.log = Mock()

    @displayed_read
    def show():
        frame = next(frames)
        if isinstance(frame, tuple):
            return SimpleNamespace(text=frame[0], screenshot=frame[1])
        return SimpleNamespace(text=frame, screenshot=b"same")

    def execute(step):
        if step.op in ("open", "read"):
            show()
            return {"status": "observed", "observed": True, "target": str(step.target)}
        return {"status": "dispatched", "target": "field"}

    device.observe.side_effect = show
    device.execute.side_effect = execute

    async def stream(messages, **kwargs):
        requests.append(messages)
        yield SimpleNamespace(content=commands[len(requests) - 1])

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(max_iterations=len(commands) + 1),
            executor=device,
            compact_panel=panel,
            trace=trace,
        ) as agent:
            return await Session(agent, Mock()).run(task)

    result = asyncio.run(run())
    events = [(kind, data) for (kind, data), _ in trace.log.record.call_args_list]
    return requests, events, result, device


def _feedback(messages):
    return json.loads(messages[-1].content[0]["text"])


def test_readback_data_survives_switch_without_old_ids_other_windows_or_stale_values():
    hidden = "\nWindow 2: (not expanded); window=2\n912 static text Value: 采样报告隐私内容"
    updated = _EDITOR.replace("三份", "四份")
    calls, _, _, _ = _run(_PAIR * 2 + ['"待核实"'], [_EDITOR + hidden, _LIST, updated, _LIST])
    excerpt = str(_feedback(calls[2])["observed_elsewhere"])
    assert "编辑器" in excerpt and "合计三份" in excerpt
    assert "751" not in excerpt and "隐私" not in excerpt and "采样报告" not in calls[2][0].content
    other = str(_feedback(calls[3])["observed_elsewhere"])
    assert "采样报告" in other and "3" in other and "834" not in other
    assert "四份" in str(_feedback(calls[4])) and "三份" not in str(calls[4])
    assert "navigation_cycle" not in str(_feedback(calls[4]))


@pytest.mark.parametrize(("panel", "finish"), [(False, "done"), (True, "DONE")])
def test_two_read_only_passes_review_both_views_without_extra_observation_or_second_review(panel, finish):
    calls, events, _, device = _run(_PAIR * 2 + [finish], [_EDITOR, _LIST] * 2, panel=panel)
    assert len(calls) == 5 and device.execute.call_count == 4 and not device.observe.called
    assert [(data["reason"], data["round"]) for kind, data in events if kind == "completion_review"] == [
        ("navigation_cycle", 4)
    ]
    last = calls[-1][-1].content
    assert last[1]["text"] == _LIST and last[2]["type"] == "image_url"
    assert "三份" in last[0]["text"] and finish in last[-1]["text"] and "逐项" in last[-1]["text"]
    assert "open@" not in last[-1]["text"]
    assert [m.content for m in calls[-1] if m.role == "assistant"] == _PAIR


def test_real_work_after_navigation_review_keeps_writes_and_accepts_first_finish():
    calls, events, _, device = _run(_PAIR * 3 + ['paste"已核对"', "done"], [_EDITOR, _LIST] * 3 + [_EDITOR])
    assert [e["reason"] for k, e in events if k == "completion_review"] == ["navigation_cycle"]
    assert len(calls) == 8
    assert [call.args[0].op for call in device.execute.call_args_list] == ["open"] * 6 + ["paste"]
    assert "来回" in calls[6][-1].content[-1]["text"]
    assert "navigation_cycle" not in str(_feedback(calls[7]))
    assert any(m.content == 'paste"已核对"' for m in calls[-1])


@pytest.mark.parametrize("task", [_TASK, "核对采样报告"])
def test_unanswered_repeated_review_is_bounded_and_does_not_claim_success(task):
    calls, events, result, device = _run(_PAIR * 7 + ['"结束"'], [_EDITOR, _LIST] * 7, task=task)
    assert len(calls) == device.execute.call_count == 10
    assert "未确认" in result and "已完成" not in result
    assert any(kind == "navigation_stopped" for kind, _ in events)


@pytest.mark.parametrize("change", ["content", "images", "explicit", "different_windows", "input"])
def test_read_only_limit_does_not_apply_to_new_evidence_or_requested_repetitions(change):
    task = _TASK
    commands = _PAIR * 6
    frames = [_EDITOR, _LIST] * 6
    if change == "content":
        frames = [f"{frame}\n995 static text Value: {i}" for i, frame in enumerate(frames)]
    if change == "images":
        frames = [(frame, str(i).encode()) for i, frame in enumerate(frames)]
    if change == "explicit":
        task = "反复切换两个应用，核对采样报告直到更新"
    if change == "different_windows":
        frames = [_tree("编辑器", i, "813 static text Value: 采样报告") for i in range(12)]
    if change == "input":
        commands[1::2] = ["click 3"] * 6
    calls, events, result, _ = _run(commands + ['"待核实"'], frames, task=task)
    assert len(calls) == 13 and result == "待核实"
    assert not any(kind == "navigation_stopped" for kind, _ in events)
    if change != "images":
        assert not any(kind == "completion_review" for kind, _ in events)
        assert len([m for m in calls[-1] if m.role == "assistant"]) == 12


def test_unexecuted_syntax_errors_preserve_the_cycle_without_folding_any_additional_history():
    calls, events, result, device = _run(
        ["click 7"] + _PAIR * 2 + ["<invalid>"] + _PAIR * 3 + ['"待核实"'], [_LIST] + [_EDITOR, _LIST] * 5
    )
    assert "未确认" in result and len(calls) == 12
    assert device.execute.call_count == 11
    assert [m.content for m in calls[6] if m.role == "assistant"] == ["click 7", *_PAIR]
    assert "repair" in _feedback(calls[6]) and "navigation_cycle" not in _feedback(calls[6])
    assert _feedback(calls[7])["navigation_cycle"] == 5
    assert [k for k, _ in events].count("navigation_stopped") == 1


def test_progress_reply_after_repeated_reads_still_requires_a_final_answer():
    calls, _, result, _ = _run(_PAIR * 2 + ['"接下来检查其他项目。"', '"有一项需要核实"'], [_EDITOR, _LIST] * 2)
    assert len(calls) == 6 and result == "有一项需要核实"


def test_other_window_evidence_survives_next_edit_only_in_current_feedback():
    frames = [_EDITOR, _LIST, _LIST.replace("Value: 3", "Value: 4")]
    requests, _, _, _ = _run(_PAIR + ["click 835", "done"], frames, task="核对采样报告")
    for request in requests[2:]:
        assert "合计三份" in str(_feedback(request)["observed_elsewhere"])
        assert "合计三份" not in str(request[:-1])


def test_preventing_duplicates_and_quoted_text_do_not_request_repeated_checks():
    query = "核对采样报告，填写“持续监测”，不要重复创建"
    calls, events, _, _ = _run(_PAIR * 2 + ["done"], [_EDITOR, _LIST] * 2, task=query)
    assert len(calls) == 5
    assert [e["reason"] for k, e in events if k == "completion_review"] == ["navigation_cycle"]


def test_single_scoped_windows_compare_published_id_and_title_without_leaking_the_read_selector():
    def single(n, title):
        return (
            CONTROL_HEADER + f'Window {n}: "{title}", App: "编辑器" (window scope); computer.app(2).read(window={n}).\n'
            f"Tree: full\n{30 + n} static text Value: 采样报告第{n}份"
        )

    commands = ["read@w1", "read@w2"] * 2 + ["done"]
    views = [single(1, "同名窗口"), single(2, "同名窗口")] * 2
    calls, _, _, _ = _run(commands, views)
    assert len(calls) == 5
    assert _feedback(calls[4])["observed_elsewhere"] == [{"app": "编辑器", "excerpt": "采样报告第1份"}]
