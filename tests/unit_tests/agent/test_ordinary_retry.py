# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Repeat only when the last screen or the ability to dispatch may have changed."""

import json
from datetime import UTC

import pytest

from computer_use_agent.ordinary_display import CONTROL_HEADER

from .test_ordinary_batch_feedback import _dispatched, _run

_TREE = CONTROL_HEADER + "App: Editor\nWindow 2: (current, reports input); window=2\n8 link 详情\n9 button 下一页"


def _fail(step, effect="none", code="observation_incomplete"):
    if step.op == "memo":
        return {"status": "saved", "saved": 3}
    if step.target.value != 8:
        return _dispatched(step)
    error = ValueError("original element has no usable frame")
    error.code, error.effect, error.target = code, effect, "Window 2 / Element 8"
    raise error


def test_same_unavailable_target_is_refreshed_before_replanning_without_repeating_or_running_suffix():
    frames = iter([_TREE, _TREE, _TREE, _TREE + "\n10 button 新内容", _TREE, _TREE])
    replies = ["read", "click[8]", "click 8", "click[8]|click 9", "click 8", "click 9", "done"]
    calls, results = _run(replies, _fail, lambda: next(frames))
    assert [r["ok"] for r in results if r["op"] == "click"] == [False, False, False, True]
    assert len([m for m in calls[3] if m.role == "assistant" and m.content.startswith("click")]) == 1
    prior = json.loads(calls[3][-1].content[0]["text"])
    assert prior["receipts"][0]["effect"] == "none" and prior["failed_attempts"] == 2
    assert "坐标" in prior["no_progress"]
    assert "未派发" in str(calls[4][-1].content) and "新内容" in str(calls[4][-1].content)
    assert "click[8]|click 9" not in str(calls[4])
    assert "failed_attempts" not in str(calls[5][-1].content)


def test_saved_data_survives_a_deferred_click_and_can_change_route():
    calls, results = _run(
        ["read", "click 8", "click 8", 'memo"资料"|click[8]|click 9', "click 9", "done"], _fail, _TREE
    )
    assert [r["op"] for r in results if r["op"] != "observe"] == ["click", "click", "memo", "click"]
    assert calls[4][-2].content == 'memo"资料"'
    assert '"saved": 3' in str(calls[4][-1].content)


@pytest.mark.parametrize("change", ["changed", "unknown", "delivered", "potential", "other_error"])
def test_no_defer_on_change_or_when_dispatch_is_uncertain(change):
    screens = iter([_TREE + str(i) if change == "changed" else _TREE for i in range(4)])

    def attempt(step):
        if change == "delivered":
            return _dispatched(step)
        if change == "unknown":
            raise ValueError("unknown failure")
        return _fail(
            step,
            "possible" if change == "potential" else "none",
            "timeout" if change == "other_error" else "observation_incomplete",
        )

    _, results = _run(["read", "click 8", "click 8", "click 8", "done"], attempt, lambda: next(screens))
    assert len([r for r in results if r["op"] == "click"]) == 3


def test_cycle_in_main_window_survives_changing_out_of_scope_sources_and_ids():
    from .test_ordinary_completion import _run as task

    def frame(n):
        return (
            CONTROL_HEADER
            + f'App: Editor\nInterface source {n}: "extra" (outside read scope); window={n}\n'
            + f"Window 2: (current, reports input); window=2\n{n + 30} button 选项{n % 2}\n"
            + f'Interface source {n + 10}: "popup" (outside read scope); window={n + 10}'
        )

    requests, _, _, _ = task(
        "打开选项并导出", [f"click {n}" for n in range(9)] + ["done", "done"], [frame(i) for i in range(9)]
    )
    assert any("反复查看" in str(m[-1].content) for m in requests[5:9])
    assert "选项0" in str(requests[9]) and "source 18:" in str(requests[9])


def test_reopening_equivalent_forms_with_fresh_ids_prompts_for_field_evidence_without_blocking():
    def execute(step):
        return {"status": "dispatched", "label": "添加" if step.op == "click" else "名称"}

    actions = []
    frames = []
    for n in range(3):
        actions.extend(["click 2", f'fill[{n + 12}]"资料"', "key{Tab}", "read"])
        frames.extend([_TREE + f"\n{n + 12} text field 名称, Value: 资料\n20 text field 日期, Value: 默认"] * 4)
    actions.append("done")
    calls, results = _run(actions, execute, iter(frames).__next__)
    assert [r["op"] for r in results].count("fill") == 3
    assert "反复填写" in str(calls[10][-1].content)
    assert "反复填写" not in str(calls[6][-1].content)


def test_long_list_recommends_selection_by_exact_label_before_manual_navigation():
    from computer_use_agent.ordinary_prompt import command_hints

    options = "".join(f"\n    {i} Description: 项目{i}" for i in range(11, 22))
    text = f"  5 menu button 类型\n   10 list{options}"
    hint = command_hints("填写表单", [], view_text=text)
    assert "select[" in hint and hint.index("select[") < hint.index("key{PageUp}")


def test_deferred_failure_recommends_a_keyboard_alternative_after_the_latest_view():
    calls, _ = _run(["read", "click 8", "click 8", "click 8", "click 9", "done"], _fail, _TREE)
    for n in (3, 4):
        message = calls[n][-1].content
        assert message[-2]["text"] == _TREE and "键盘" in message[-1]["text"]
    assert "键盘" not in str(calls[5][-1].content)


def test_point_defer_expires_when_only_the_attached_screenshot_changes():
    from types import SimpleNamespace

    from computer_use.short_commands import Command, Target

    from computer_use_agent.ordinary_feedback import FailedInput

    def view(frame):
        return [{"type": "text", "text": _TREE}, {"type": "image_url", "image_url": {"url": frame}}]

    command = Command("click", Target("point", (14, 20)))
    rows = [{"ok": False, "code": "input_unavailable", "effect": "none"}]
    failed = SimpleNamespace(
        first_command=command, failure_deferred=False, error=True, desktop_receipts=rows, receipts=rows
    )
    failures = FailedInput()
    for _ in range(2):
        failures.record(failed, view("before"), [], {})
    assert failures.repeats(command, view("before"))
    assert not failures.repeats(command, view("after"))
    failures.record(SimpleNamespace(failure_deferred=True), view("after"), [], {})
    assert failures.count == failures.skipped == 0


def test_an_open_menu_failure_ignores_background_refresh_but_tracks_selection_and_target():
    def frame(n, selected=5, label="蓝色"):
        rows = "\n".join(
            f"  {i} menu item{' (selected)' if i == selected else ''} {s}"
            for i, s in enumerate(["默认", "红色", "绿色", label], 5)
        )
        header = _TREE.split("8 link")[0].replace("Window 2:", f'Interface source {n}: "" (not expanded)\nWindow 2:')
        return header + f"1 container Value: {n}\n2 pop up button 选择\n 3 menu\n{rows}"

    screens = iter([frame(0), frame(1), frame(2), frame(3, 6), frame(4, 6), frame(5, 6, "黄色")])
    calls, results = _run(
        ["read", "click 8", "click 8", "click 8", "click 8", "click 8", "done"],
        lambda step: _fail(step, code="input_unavailable"),
        screens.__next__,
    )
    assert "key{Down}*3" in str(calls[2][-1].content)
    assert "key{Down}*3" in str(calls[3][-1].content)
    assert "未派发" in str(calls[4][-1].content) and "6 menu item (selected)" in str(calls[4][-1].content)
    assert "key{Down}*2" in str(calls[5][-1].content)
    assert "key{Down}*2" not in str(calls[6][-1].content)
    assert len([r for r in results if r["op"] == "click"]) == 4


@pytest.mark.parametrize("middle", ["6 menu item (disabled) 禁用", "6 menu item (selected) 多选", "6 button 其他"])
def test_no_suggested_distance_for_unclear_menu_navigation(middle):
    tree = _TREE.split("8 link")[0] + f"4 menu\n 5 menu item (selected) 默认\n {middle}\n 8 menu item 亮色"
    calls, _ = _run(["read", "click 8", "done"], lambda step: _fail(step, code="input_unavailable"), tree)
    assert "key{Down}" not in str(calls[2][-1].content)


def test_focused_datetime_without_visible_stepper_suggests_keys_despite_background_ticks():
    def frame(n):
        return (
            _TREE
            + "\n20 日期时间（本机时区）2027-04-11 08:00:00+08:00"
            + f"\n3 container Value: {n}"
            + "\n20 unknown (reports focus) Value: 2027-04-11T00:00:00+00:00"
        )

    calls, results = _run(["read", "click 20", "click 20", "done"], _dispatched, iter(map(frame, range(3))).__next__)
    assert "分段" in calls[1][0].content
    assert "key{Up}" in str(calls[3][-1].content) and "焦点" in str(calls[3][-1].content)
    assert len([r for r in results if r["op"] == "click"]) == 2


@pytest.mark.parametrize("change", ["live_clock", "edited_datetime", "container_value", "clock_target"])
def test_a_background_container_clock_does_not_clear_an_unrelated_failed_button(change):
    from datetime import datetime, timedelta

    now = datetime.now(UTC)
    if change == "container_value":
        now -= timedelta(days=2)
    role = "unknown" if change == "edited_datetime" else "container"
    number = 8 if change == "clock_target" else 2
    tree = _TREE.replace("8 link 详情", "") if number == 8 else _TREE
    frames = iter(
        tree + f"\n{number} {role} 随时间变化, Value: {(now + timedelta(milliseconds=i)).isoformat()}, Contains [3]"
        for i in range(4)
    )
    calls, results = _run(["read", "click 8", "click 8", "click 8", "done"], _fail, frames.__next__)
    assert len([r for r in results if r["op"] == "click"]) == (2 if change == "live_clock" else 3)
    assert now.strftime("%Y-%m-%d") in str(calls[3][-1].content)
