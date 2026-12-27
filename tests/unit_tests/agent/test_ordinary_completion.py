# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise completion review through the ordinary model and SDK session."""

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


def _run(task, replies, screens, *, panel=False, limit=20):
    requests = []
    trace = Trace(Mock())
    trace.log = Mock()
    device = Mock()
    views = iter(screens)
    device.observe.side_effect = displayed_read(lambda: SimpleNamespace(text=next(views), screenshot=b"frame"))
    device.execute.side_effect = lambda step: {"status": "dispatched", "target": f"Element {step.target.value}"}

    async def stream(messages, **kwargs):
        requests.append(messages)
        yield SimpleNamespace(content=replies[len(requests) - 1])

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(max_iterations=limit),
            executor=device,
            compact_panel=panel,
            trace=trace,
        ) as agent:
            return await Session(agent, Mock()).run(task)

    result = asyncio.run(run())
    checks = [data for (kind, data), _ in trace.log.record.call_args_list if kind == "completion_review"]
    return requests, device, result, checks


def test_progress_after_a_rejected_mixed_reply_resumes_without_another_read_or_replay():
    task = "筛选两项，记录到文档"
    progress = '"已记录第一项。现在返回列表找第二项。"'
    requests, device, _, checks = _run(
        task,
        ["click 4", progress + "\n\nclick(70)", progress, "click 8", "done"],
        ["第一项", "8 列表 70 关闭", "第二项"],
    )
    assert [call.args[0].target.value for call in device.execute.call_args_list] == [4, 8]
    assert device.observe.call_count == 3
    assert [e["round"] for e in checks] == [3]
    assert requests[3][-1].content[1:3] == requests[2][-1].content[1:3]
    assert "遗漏" in requests[3][-1].content[-1]["text"]
    assert "click(70)" not in str(requests[2:]) and "现在返回" not in str(requests[4])


@pytest.mark.parametrize("reply", ['"已打开列表。接下来检查其他项目。"', '"First item saved. I will check the rest."'])
def test_a_plan_is_not_a_terminal_answer_even_without_a_syntax_error(reply):
    requests, device, result, checks = _run(
        "打开列表并核对项目", ["click 4", reply, '"需要您提供项目编号。"'], ["项目列表"]
    )
    assert len(requests) == 3 and len(checks) == 1
    assert result == "需要您提供项目编号。"
    device.execute.assert_called_once()
    device.observe.assert_called_once()


@pytest.mark.parametrize(
    ("task", "action", "answer"),
    [
        ("查看标题和作者", "read", "下一步计划，张三"),
        ("打开目录，告诉我选中的项目", "click 4", "项目甲"),
        ("保存并退出", "click 4", "请问要保存到哪个目录？"),
        ("导出并分享", "click 4", "导出后无法继续，需要登录。"),
    ],
)
def test_terminal_information_and_clarification_stay_direct(task, action, answer):
    requests, _, result, checks = _run(task, [action, json.dumps(answer)], ["信息"])
    assert result == answer and len(requests) == 2 and not checks


def test_first_done_keeps_the_paired_view_and_resumes_only_the_missing_goal():
    task = "导出报表，关闭桌面提醒"
    requests, device, result, checks = _run(
        task,
        ["click 4", "done", "click 8", "uncheck[2]", "done"],
        ["导出成功，8 偏好设置", "2 [x] 桌面提醒", "2 [ ] 桌面提醒"],
    )
    assert len(requests) == 5
    assert [call.args[0].target.value for call in device.execute.call_args_list] == [4, 8, 2]
    assert device.observe.call_count == 3 and "取消勾选" in result
    assert [event["round"] for event in checks] == [2]
    review = requests[2]
    assert [m.content for m in review if m.role == "assistant"] == ["click 4"]
    assert review[0].content == requests[1][0].content
    previous = requests[1][-1].content
    assert review[-1].content[:-1] == previous
    assert json.loads(previous[0]["text"])["task"] == task
    assert previous[1]["text"] == "导出成功，8 偏好设置" and previous[2]["type"] == "image_url"
    hint = review[-1].content[-1]["text"]
    assert "逐项" in hint and "遗漏" in hint and "done" in hint
    assert "未要求" in hint and "收尾" in hint
    assert hint not in str(requests[3:]) and "导出成功" not in str(requests[3:])


@pytest.mark.parametrize(("task", "end"), [("保存并关闭文档", "DONE"), ("Save the file and exit", "done")])
def test_concurrent_goals_can_already_be_satisfied_by_one_action(task, end):
    requests, device, _, checks = _run(task, ["click 4", end, end], ["文档已保存并关闭"], panel=end == "DONE")
    assert len(requests) == 3 and len(checks) == 1
    assert end in requests[-1][-1].content[-1]["text"]
    device.observe.assert_called_once()
    device.execute.assert_called_once()


def test_scroll_cycle_keeps_review_relevant_after_a_different_action():
    requests, device, result, checks = _run(
        "核对配置",
        ["scroll[6] down", "scroll[6] up"] * 2 + ["click 3", "done", '"未找到目标"'],
        ["底部", "顶部", "底部", "顶部", "已退出"],
    )
    assert len(requests) == 7 and result == "未找到目标" and len(checks) == 1
    assert "no_progress" in requests[4][-1].content[0]["text"]
    assert "no_progress" not in requests[5][-1].content[0]["text"]
    assert device.execute.call_count == device.observe.call_count == 5


@pytest.mark.parametrize(
    ("task", "end", "panel"),
    [
        ("保存文件", "done", False),
        ("搜索“导出文件，然后打印”", "done", False),
        ('查找 "Bread and butter"', "done", False),
        ("导出并分享", '"尚未分享"', False),
        ("保存并退出", '"DONE"', True),
        ("保存并退出", "UNVERIFIED", True),
        ("保存并退出", "BLOCKED", True),
        ("保存并退出", "ASK 要保存到哪里", True),
        ("保存并退出", "WAIT", True),
    ],
)
def test_single_goals_and_other_terminal_replies_do_not_trigger_review(task, end, panel):
    requests, device, _, checks = _run(task, ["click 4", end], ["下一页"], panel=panel)
    assert len(requests) == 2 and not checks
    device.execute.assert_called_once()
    device.observe.assert_called_once()


def test_review_respects_iteration_limit_and_never_upgrades_a_dispatch():
    requests, _, result, checks = _run("保存并退出", ["click 4", "done"], ["窗口已关闭"], limit=2)
    assert len(requests) == 2 and not checks
    assert result == "点击已派发，效果未确认。"


def test_independent_goals_have_a_window_route_before_any_loop_or_finish():
    requests, _, _, _ = _run("导出报表，关闭桌面提醒", ["read", '"受阻"'], ["报表"])
    prompt = requests[1][0].content
    assert "windows" in prompt and "open@w" in prompt and "独立" in prompt
    assert "重复提交" in prompt and "已关闭" not in prompt
    assert "报表" not in prompt and "桌面提醒" not in prompt
    single, _, _, _ = _run("导出报表", ["read", '"受阻"'], ["报表"])
    assert "独立" not in single[1][0].content


def test_a_transient_notice_survives_a_window_change_as_data_only():
    from computer_use_agent.ordinary_display import CONTROL_HEADER

    notice = "App notice (AX event, observed after input) 报表已导出"
    view = CONTROL_HEADER + "7 window\n8 button 提交\n" + notice
    requests, _, _, _ = _run("导出报表，关闭桌面提醒", ["click 8", "click 7", "done", "done"], [view, "设置"])
    assert str(requests[1]).count("报表已导出") == 1
    for request in requests[2:]:
        row = json.loads(request[3].content)
        assert row["observed_notices"] == ["报表已导出"]
        assert row["receipts"] == [{"op": "click", "status": "dispatched", "target": "Element 8"}]
        assert "报表已导出" not in request[0].content
        assert "8 button" not in str(request)
    requests, _, _, _ = _run("查看文件", ["read", "read", "done"], [notice, "其他内容"])
    assert "报表已导出" not in str(requests[-1])


def test_a_requested_already_off_switch_is_kept_when_checking_another_window():
    from computer_use_agent.ordinary_display import CONTROL_HEADER

    before = CONTROL_HEADER + "9 window\n10 [ ] check box 桌面提醒\n11 [x] check box 其他设置"
    requests, _, _, _ = _run("关闭桌面提醒并核对导出结果", ["read", "read", "done", "done"], [before, "导出结果"])
    history = json.loads(requests[-1][3].content)
    assert history["observed_toggle"] == {"label": "桌面提醒", "checked": False}
    assert json.loads(requests[1][-1].content[0]["text"])["observed_toggle"] == history["observed_toggle"]
    assert "[ ]" in requests[1][0].content and "不要再次点击" in requests[1][0].content
    assert "其他设置" not in str(requests[-1])


def test_revisiting_two_documents_with_fresh_control_ids_points_to_the_remaining_output():
    from computer_use_agent.ordinary_display import CONTROL_HEADER

    def document(ref, name):
        header = CONTROL_HEADER + "Window 1: (current, reports input); window=1\n"
        return header + f"{ref} window Name: {name}, Document: /{name}"

    views = [document(ref, name) for ref, name in enumerate("甲乙甲乙甲丙", 10)]
    commands = ["read", "click 11", "click 12", "click 13", "click 14", "click 15"]
    requests, _, _, _ = _run("对比资料，写入文档", commands + ["done", "done"], views)
    assert "反复" not in str(requests[3][-1].content)
    assert "反复" in requests[5][-1].content[-1]["text"]
    assert "open@" in requests[5][-1].content[-1]["text"]
    assert "反复" not in str(requests[6][-1].content)


def test_repeated_navigation_feedback_survives_alternating_reads_and_clears_on_new_evidence():
    screens = ["首页", "侧栏", "首页", "侧栏", "首页", "偏好"]
    actions = ["click 7", "read", "click 8", "read", "click 9", "click 10"]
    requests, device, _, _ = _run("导出报表并检查设置", actions + ["done", "done"], screens)
    assert "反复查看" not in str(requests[4][-1].content)
    assert "反复查看" in requests[5][-1].content[-1]["text"]
    assert "windows" in requests[5][-1].content[-1]["text"]
    assert "反复查看" not in str(requests[6:])
    assert device.observe.call_count == 6 and device.execute.call_count == 4


@pytest.mark.parametrize(
    ("after", "expected"),
    [
        ("42 [ ] check box 桌面提醒", False),
        ("42 [x] check box 桌面提醒", True),
        ("42 [ ] check box 其他项目", None),
        ("43 [ ] check box 桌面提醒", None),
    ],
)
def test_check_state_history_uses_observed_value_for_the_same_control_only(after, expected):
    from computer_use_agent.ordinary_display import CONTROL_HEADER

    first = CONTROL_HEADER + "42 [x] check box 桌面提醒"
    views = [first, CONTROL_HEADER + after, "新窗口"]
    requests, _, _, _ = _run("关闭桌面提醒并导出", ["click 3", "uncheck[42]", "click 9", "done", "done"], views)
    prior = json.loads(requests[-1][5].content)
    assert prior["receipts"] == [{"op": "uncheck", "status": "dispatched", "target": "Element 42"}]
    if expected is None:
        assert "observed_toggle" not in prior
    else:
        assert prior["observed_toggle"] == {"label": "桌面提醒", "checked": expected}
        assert json.loads(requests[2][-1].content[0]["text"])["observed_toggle"] == prior["observed_toggle"]
    assert "42 [" not in str(requests[-1])


def _revisit_panel(commands, screens):
    from computer_use_agent.ordinary_display import CONTROL_HEADER

    requests, events = [], []
    device = Mock()
    views = iter(screens)
    trace = Trace(lambda _: None)
    trace.log = SimpleNamespace(record=lambda kind, data: events.append((kind, data)))
    device.observe.side_effect = displayed_read(
        lambda: SimpleNamespace(text=CONTROL_HEADER + next(views), screenshot=None)
    )

    def execute(step):
        if step.op == "memo":
            return {"status": "saved", "saved": 8}
        return {"status": "dispatched", "label": {24: "上传", 70: "返回"}.get(step.target.value, "其他")}

    device.execute.side_effect = execute

    async def stream(messages, **kwargs):
        requests.append(messages)
        yield SimpleNamespace(content=commands[len(requests) - 1])

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(), executor=device, trace=trace
        ) as agent:
            return await Session(agent, Mock()).run("上传文件并检查设置")

    result = asyncio.run(run())
    sent = [c.args[0].target.value for c in device.execute.call_args_list if c.args[0].op != "memo"]
    return requests, events, sent, result


_UPLOAD = "1 window (reports focus) 上传列表\n24 button 上传\n25 button 帮助"
_NOTICE = "69 window (reports focus) 连接中断\n71 static text 暂时无法取得结果\n70 button 返回"


def test_repeat_after_dialog_requires_review_before_replaying_the_same_input_and_suffix():
    commands = ["read", "click 24", "click 70", "open[24]|click 25", '"已发送请求，结果尚未确认"']
    requests, events, sent, result = _revisit_panel(commands, [_UPLOAD, _NOTICE, _UPLOAD, "后续"])
    assert sent == [24, 70]
    assert "尚未确认" in result
    assert any(k == "repeat_review" and d["effect"] == "none" for k, d in events)
    latest = requests[-1][-1].content
    assert "未派发" in latest[-1]["text"] and "连接中断" in str(latest)
    assert "连接中断" not in requests[-1][0].content and "click 25" not in str(requests[-1])
    assert len([k for k, _ in events if k == "call"]) == 5


def test_saved_prefix_survives_review_of_a_repeated_button_without_executing_its_suffix():
    memo = 'memo"第一个文件|结果待核实"'
    commands = ["read", "click 24", "click 70", memo + "|open[24]|click 25", '"尚未确认"']
    requests, events, sent, _ = _revisit_panel(commands, [_UPLOAD, _NOTICE, _UPLOAD, "后续"])
    assert sent == [24, 70] and any(k == "repeat_review" for k, _ in events)
    latest = requests[-1]
    assert latest[-2].content == memo and "click 25" not in str(latest)
    assert json.loads(latest[-1].content[0]["text"])["receipts"] == [{"op": "memo", "status": "saved", "saved": 8}]
    assert "上传列表" in str(latest) and "连接中断" in str(latest[-1].content)
    assert "未派发" in latest[-1].content[-1]["text"]


def test_repeat_review_allows_a_deliberate_retry_and_does_not_follow_a_changed_form():
    commands = ["read", "click 24", "click 70", "click 24", "click 24", '"结束"']
    _, events, sent, _ = _revisit_panel(commands, [_UPLOAD, _NOTICE, _UPLOAD, _NOTICE, "后续"])
    assert sent == [24, 70, 24]
    assert sum(k == "repeat_review" for k, _ in events) == 1
    _, events, sent, _ = _revisit_panel(
        commands[:4] + ['"结束"'], [_UPLOAD, _NOTICE, _UPLOAD + "\n26 static text 不同的文件", _NOTICE]
    )
    assert sent == [24, 70, 24]
    assert not any(k == "repeat_review" for k, _ in events)


def test_a_different_decision_after_review_does_not_authorize_replay_later():
    commands = ["read", "click 24", "click 70", "open 24", "read", "click[24]", '"未能确认"']
    _, events, sent, _ = _revisit_panel(commands, [_UPLOAD, _NOTICE, _UPLOAD, _UPLOAD, _NOTICE])
    assert sent == [24, 70]
    assert sum(k == "repeat_review" for k, _ in events) == 2


@pytest.mark.parametrize("claim", ["两项任务均已完成。", "已全部完成。", "Both tasks are complete."])
def test_explicit_all_done_claim_cannot_skip_a_missing_switch_after_a_dialog_closed(claim):
    requests, device, _, checks = _run(
        "导出列表并关闭通知",
        ["click 5", "click 7", json.dumps(claim), "click 8", "uncheck[9]", "done"],
        ["导出成功，7 button 关闭", "8 button 偏好设置", "9 [x] check box 通知", "9 [ ] check box 通知"],
    )
    assert len(checks) == 1 and checks[0]["round"] == 3
    assert [call.args[0].target.value for call in device.execute.call_args_list] == [5, 7, 8, 9]
    assert "开关" in str(requests[3][-1].content) and claim not in str(requests[3])
    assert device.observe.call_count == 4


@pytest.mark.parametrize(
    "answer", ["两个项目的状态栏分别为「已全部完成」和「排队中」。", "都已完成吗？", "已完成导出，剩余操作受阻。"]
)
def test_information_questions_and_partial_outcomes_do_not_claim_full_completion(answer):
    requests, _, result, checks = _run("导出列表并关闭通知", ["click 5", json.dumps(answer)], ["界面"])
    assert result == answer and len(requests) == 2 and not checks
