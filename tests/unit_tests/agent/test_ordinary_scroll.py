# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Repeated navigation uses the delivered viewport, without executing on a real desktop."""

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
from computer_use_agent.ordinary_feedback import new_window_title

_DOWN = "scroll(220,560) down 3"
_UP = "scroll(220,300) up 6"
_CYCLE = [_DOWN, _UP] * 3
_POSITIONS = [596, 0] * 3


def _run(commands, positions, task="导出报表并关闭提醒", *, actions_per_view=1):
    device = Mock()
    log = Trace(Mock())
    log.log = Mock()
    prompts = []
    views = iter(positions)
    outputs = iter([*commands, '"测试结束"'])

    @displayed_read
    def observe():
        value = next(views)
        if isinstance(value, tuple):
            value, note = value
        else:
            note = ""
        n = len(prompts)
        anon = f'Interface source {n}: "" (modal unknown, parent unknown, not expanded); window={n} (unclassified)\n'
        text = (
            CONTROL_HEADER
            + (anon if n % 3 == 0 else "")
            + 'Window 2: "" (current, reports input); window=2\n10 window\n'
            + f"  20 scroll bar Value: {value}\n  21 static text Value: 区域 {value} {note}"
        )
        return SimpleNamespace(text=text, screenshot=f"image{n}".encode())

    def execute(step):
        if step.op == "memo":
            return {"status": "saved", "saved": device.execute.call_count}
        target = "Window 2"
        if step.target and (step.target.kind == "ref" or (step.op == "scroll" and step.target.kind == "number")):
            target += f" / Element {step.target.value}"
        return {"status": "dispatched", "target": target}

    async def stream(messages, **kwargs):
        prompts.append(messages)
        yield SimpleNamespace(content=next(outputs))

    device.observe.side_effect = observe
    device.execute.side_effect = execute

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(), executor=device, trace=log
        ) as agent:
            return await Session(agent, Mock()).run(task)

    result = asyncio.run(run())
    sent = [c.args[0].op for c in device.execute.call_args_list if c.args[0].op != "memo"]
    assert len(sent) == device.observe.call_count * actions_per_view
    skipped = [data for (kind, data), _ in log.log.record.call_args_list if kind == "scroll_skipped"]
    return prompts, sent, skipped, result


def _feedback(prompt):
    return json.loads(prompt[-1].content[0]["text"])


def test_alternating_points_and_window_controls_use_repeated_viewports_and_compact_only_scroll_history():
    actions = ["click 9", _DOWN, _UP, "scroll[10] down 6", "scroll[20] up 5", _DOWN, _UP]
    requests, sent, _, _ = _run(actions, [0, *_POSITIONS])
    assert sent == ["click"] + ["scroll"] * 6
    assert "no_progress" not in _feedback(requests[4])
    assert "滚动" in _feedback(requests[5])["no_progress"]
    last = requests[-1]
    assert [m.content for m in last if m.role == "assistant"] == ["click 9", _UP]
    assert json.loads(last[3].content)["receipts"] == [{"op": "click", "status": "dispatched", "target": "Window 2"}]
    assert _feedback(last)["receipts"] == [{"op": "scroll", "status": "dispatched", "target": "Window 2"}]
    assert "连续滚动" in _feedback(last)["scroll_history"]
    assert "windows" in str(last[-1].content) and "read@w" in str(last[-1].content)
    assert "区域 0" in last[-1].content[1]["text"] and "区域 596" not in str(last)
    assert sum(b["type"] == "image_url" for b in last[-1].content) == 1


def test_proven_repetition_is_not_dispatched_or_added_to_history_and_model_can_change_route():
    requests, sent, skipped, result = _run([*_CYCLE, _DOWN + "|click 99", "click 8"], [*_POSITIONS, 12, 34])
    assert sent == ["scroll"] * 6 + ["click"]
    assert [event["round"] for event in skipped] == [7]
    assert "未派发" in str(requests[7][-1].content)
    assert "区域 0" in str(requests[7][-1].content)
    assert "click 99" not in str(requests[-1]) and "未派发" not in str(requests[-1][-1].content)
    assert "click 8" in str(requests[-1]) and result == "测试结束"


def test_memos_do_not_reset_scroll_evidence_or_disappear_when_scroll_history_is_compacted():
    commands = [f'memo"记录{i}"|{_DOWN}' for i in range(1, 5)]
    requests, sent, skipped, _ = _run(commands + ["click 8"], [0] * 5)
    assert sent == ["scroll"] * 3 + ["click"]
    assert [event["round"] for event in skipped] == [4]
    assert "未派发" in str(requests[4][-1].content) and "区域 0" in str(requests[4])
    assert _feedback(requests[4])["receipts"] == [{"op": "memo", "status": "saved", "saved": 7}]
    assert [m.content for m in requests[-1] if m.role == "assistant"] == [*commands[:3], 'memo"记录4"', "click 8"]


def test_stalled_dropdown_keeps_navigation_local_until_the_options_close():
    def dropdown(start):
        rows = "\n".join(f"\t\t\t\t{i} Description: 项目{i}" for i in range(start, start + 12))
        # The native editor can continue to report focus while its popup receives navigation.
        return (
            0,
            "\n\t11 text field (reports focus) 名称\n\t12 menu button 类别, Description: 项目36\n"
            "\t\t22 list\n\t\t\tElements [static text]:\n" + rows,
        )

    commands = ["click 12", *(["scroll[12] up"] * 4), "key{PageUp}", "click 25", _DOWN, _DOWN]
    requests, sent, skipped, _ = _run(
        commands, [dropdown(30)] * 4 + [dropdown(24), 0, 500, 500], task="选中项目25并关闭提醒"
    )
    assert sent == ["click", "scroll", "scroll", "scroll", "key", "click", "scroll", "scroll"]
    assert [event["round"] for event in skipped] == [5]
    for turn in (3, 4, 5):
        current = requests[turn]
        assert "下拉" in _feedback(current)["no_progress"]
        assert "换区域" not in current[0].content
        assert "windows" not in current[0].content
        assert "windows" not in str(current[-1].content) and "偏好设置" not in str(current[-1].content)
        assert "回读" in current[-1].content[-1]["text"]
    assert "未派发" in requests[5][-1].content[-1]["text"]
    assert "25 Description: 项目25" in requests[6][-1].content[1]["text"]
    assert "no_progress" not in _feedback(requests[6])
    assert "key{PageUp}" not in requests[7][0].content
    assert "windows" in requests[-1][-1].content[-1]["text"]


@pytest.mark.parametrize("alternative", ["scroll(220,560) down 0.5", "scroll(40,50) down 3", "scroll[88] down 3"])
def test_new_step_or_region_is_still_available_after_warning(alternative):
    requests, sent, skipped, _ = _run([*_CYCLE, alternative], [*_POSITIONS, 125])
    assert len(sent) == 7 and not skipped
    assert "no_progress" not in _feedback(requests[-1])


def test_same_direction_can_reach_a_third_screen_after_oscillation():
    requests, sent, skipped, _ = _run([*_CYCLE[1:], _DOWN, _DOWN], [0, 596, 0, 596, 0, 596, 721])
    assert len(sent) == 7 and not skipped
    assert "区域 721" in str(requests[-1][-1].content)
    assert "no_progress" not in _feedback(requests[-1])


def test_known_transition_stays_known_across_window_bar_and_point_changes():
    actions = [_DOWN, _UP, "scroll[10] down 5", _UP, "scroll[20] down 3", _UP, "scroll[10] down 5"]
    _, sent, skipped, _ = _run(actions, [*_POSITIONS, 596])
    assert len(sent) == 6 and len(skipped) == 1


def test_bare_and_bracketed_scroll_share_viewport_history_and_repeat_checks():
    bare, bracketed = "scroll 20 down 2", "scroll[20] down 2"
    requests, sent, skipped, _ = _run([bracketed, bare, bracketed, bare + "|click 9", "scroll 20 down 1"], [0] * 5)
    assert [event["round"] for event in skipped] == [4]
    assert sent == ["scroll"] * 4
    assert "连续滚动" in _feedback(requests[2])["scroll_history"]
    assert [m.content for m in requests[2] if m.role == "assistant"] == [bare]
    assert "click 9" not in str(requests[-1])


def test_reversing_into_an_unchanged_edge_cannot_restart_the_same_loop():
    commands = [*_CYCLE, _DOWN, _UP, _DOWN, "scroll(220,560) down 0.25", _DOWN]
    requests, sent, skipped, _ = _run(commands, [*_POSITIONS, 0, 120, 600, 600, 600])
    assert [event["round"] for event in skipped] == [7, 9]
    assert sent == ["scroll"] * 9
    assert "no_progress" not in _feedback(requests[-1])


def test_no_history_folding_across_unrelated_targets():
    requests, sent, _, _ = _run(["scroll[88] down", *_CYCLE], [123, *_POSITIONS])
    assert len(sent) == 7
    assert "scroll[88] down" in [m.content for m in requests[-1] if m.role == "assistant"]
    assert "连续滚动" in _feedback(requests[-1])["scroll_history"]
    assert json.loads(requests[-1][3].content)["receipts"] == [
        {"op": "scroll", "status": "dispatched", "target": "Window 2 / Element 88"}
    ]


def test_unchanged_escape_does_not_erase_a_loop_but_changed_content_allows_navigation():
    requests, sent, skipped, _ = _run([*_CYCLE, "key{Escape}", _DOWN, "click 7", _DOWN], [*_POSITIONS, 0, 1, 2, 3])
    assert len(skipped) == 1 and sent == ["scroll"] * 6 + ["key", "click", "scroll"]
    assert "no_progress" not in _feedback(requests[-1])


def test_user_requested_scroll_sequence_and_changed_content_do_not_get_suppressed():
    _, sent, skipped, _ = _run([*_CYCLE, _DOWN], [*_POSITIONS, 596], task="来回滚动四次")
    assert len(sent) == 7 and not skipped
    _, sent, skipped, _ = _run([*_CYCLE, _DOWN], [*_POSITIONS[:-1], (0, "新增控件"), 596])
    assert len(sent) == 7 and not skipped


def test_mixed_scroll_distances_do_not_prove_a_uniform_repeat():
    first = "scroll(220,560) down 1"
    mixed = first + "|" + _DOWN
    _, sent, skipped, _ = _run([mixed] * 3 + [first + "*2"], [596] * 4, actions_per_view=2)
    assert len(sent) == 8 and not skipped


def test_scroll_followed_by_explicit_plain_read_uses_the_same_evidence_without_extra_observations():
    requests, sent, skipped, _ = _run([_DOWN + "|read"] * 4, [596] * 4)
    assert "滚动" in _feedback(requests[2])["no_progress"]
    assert sent == ["scroll"] * 3 and len(skipped) == 1


def test_observed_titles_accept_plain_labels_but_exclude_unchanged_or_ambiguous_content():
    decision = SimpleNamespace(actions=[SimpleNamespace(op="click")])

    def view(title):
        return [{"text": CONTROL_HEADER + f"4 window (reports focus) {title}"}]

    plain = view("导出成功")
    assert new_window_title(decision, (), plain) == "导出成功"
    assert new_window_title(decision, plain, plain) is None
    assert new_window_title(decision, (), view('"已导出, 1 项"')) == "已导出, 1 项"
    assert new_window_title(decision, (), view("文件, Value: 旧内容")) is None
    assert new_window_title(decision, (), view("标题" * 40)) is None
    assert new_window_title(decision, (), view('首页\n6 window (reports focus) "已导出"')) is None


def test_a_model_that_only_reissues_the_same_blocked_move_finishes_with_an_honest_partial_result():
    requests, sent, skipped, result = _run(_CYCLE + [_DOWN] * 12, _POSITIONS + [596] * 12)
    assert len(requests) < 12 and sent == ["scroll"] * 6
    assert len(skipped) == 3 and "滚动" in result and "未完成" in result


def test_replanning_retains_a_short_observed_title_and_guides_the_next_window_choice():
    requests = []
    device = Mock()
    script = iter(
        [
            "click 7",
            "click 9",
            "scroll[10] down",
            "scroll[10] up",
            "scroll[10] down",
            "scroll[10] up",
            "windows",
            "open@w3",
            '"已找到"',
        ]
    )
    title = '17 window (reports focus) "导出成功"'
    screens = iter([title + "\n18 static text 旧内容不可操作", "原表单", "下部", "上部", "下部", "上部"])

    @displayed_read
    def display(text):
        return SimpleNamespace(text=text, screenshot=None)

    device.observe.side_effect = lambda: display(CONTROL_HEADER + next(screens))

    def execute(step):
        if step.op in ("windows", "open"):
            display("窗口列表（按编号）\n@w2 原表单\n@w3 偏好" if step.op == "windows" else "偏好设置")
            return {"status": "observed", "observed": True}
        return {"status": "dispatched", "target": "Window 1"}

    device.execute.side_effect = execute

    async def stream(messages, **kwargs):
        requests.append(messages)
        yield SimpleNamespace(content=next(script))

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            await Session(agent, Mock()).run("导出报表并关闭提醒")

    asyncio.run(run())
    chosen = requests[-2]
    previous = json.loads(chosen[3].content)
    assert previous["observed_window_title"] == "导出成功"
    assert previous["receipts"] == [{"op": "click", "status": "dispatched", "target": "Window 1"}]
    assert "导出成功" not in chosen[0].content
    assert "旧内容不可操作" not in str(chosen) and "17 window" not in str(chosen)
    assert "未完成" in chosen[-1].content[-1]["text"] and "open@w" in chosen[-1].content[-1]["text"]
    assert "未完成" not in str(requests[-1][-1].content)
    assert device.observe.call_count == 6
