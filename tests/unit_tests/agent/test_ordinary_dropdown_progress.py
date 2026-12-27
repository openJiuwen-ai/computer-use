# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Reopened selectors get fresh option numbers even when their visible range resets."""

import pytest

from computer_use_agent.ordinary_display import CONTROL_HEADER

from .test_ordinary_progress import _hint, _run


def _view(serial, start=None, *, selected=25, ref=17, window=2, highlight=None):
    selector = f"{ref} menu button 类别, Description: 项目{selected}"
    text = CONTROL_HEADER + f'Window {window}: "" (current, reports input); window={window}\n'
    if start is None:
        return text + "\tRow 2 (column unknown): " + selector, None
    text += f"\t{selector}\n\t\t{serial} list\n\t\t\tElements [static text]:\n"
    for offset in range(1, 11):
        value = start + offset - 1
        state = " (selected)" if value == highlight else ""
        text += f"\t\t\t\t{serial + offset} Description: 项目{value}{state}\n"
    return text + f"Window bounds of element 7 (reported geometry): intersect edge: {serial + 10}.", None


def test_reopening_reset_range_after_keyboard_navigation_warns_without_blocking_new_progress():
    commands = ["click 17", "key{Up}*2", "key{Up}*2", "click[17]", "click[", "click[17]", "key{Up}*2"]
    views = [_view(i * 20, start) for i, start in enumerate([20, 18, 16, None, None, 20, 18], start=1)]
    calls = _run(commands, views, executed=9)
    assert not any(_hint(call) for call in calls[:5])
    hint = _hint(calls[5])
    assert hint and "下拉" in hint and "范围" in hint and "保持展开" in hint
    assert "项目" not in hint
    assert calls[5][-1].content[1]["text"] == views[5][0]
    assert not _hint(calls[6])


def test_navigation_loop_compares_options_and_highlight_independently_of_temporary_numbers():
    commands = ["key{PageUp}", "key{PageDown}"] * 2 + ["key{PageUp}", "key{PageUp}"]
    views = [_view(i * 20, start) for i, start in enumerate([10, 20, 10, 20], start=1)]
    views.extend([_view(100, 10, highlight=15), _view(120, 10, highlight=16)])
    hints = [_hint(call) for call in _run(commands, views)]
    assert not any(hints[:2])
    assert hints[3] and "下拉" in hints[3] and "高亮" in hints[3]
    assert not any(hints[4:])


@pytest.mark.parametrize("change", [{"selected": 26}, {"start": 19}, {"ref": 19}, {"window": 3}])
def test_different_selector_value_range_or_window_is_not_a_reset(change):
    actions = ["click 17", "click 17", f"click {change.get('ref', 17)}"]
    final = _view(90, **{"start": 20, **change})
    assert not any(_hint(call) for call in _run(actions, [_view(30, 20), _view(60), final]))


@pytest.mark.parametrize("action", ["click 12", "key[12]{Up}"])
def test_another_control_is_independent_of_the_visible_dropdown(action):
    views = [(_view(i, 20)[0] + f"\n\t12 incrementor Value: {i}", None) for i in (30, 60)]
    assert not any(_hint(call) for call in _run([action, action], views))


def test_dismissing_with_escape_and_reopening_the_original_range_gets_a_local_hint():
    actions = ["click 17", "key{PageDown}", "key{Escape}", "click 17"]
    calls = _run(actions, [_view(20, 20), _view(40, 30), _view(60), _view(80, 20)])
    assert "保持展开" in (_hint(calls[-1]) or "")
