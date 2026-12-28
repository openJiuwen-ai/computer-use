# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise progress feedback without sending any action to a real application."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.interaction.read.presentation.document import DisplayTree
from computer_use.session.observation import CapturedTextDocument, bind_observation_presentation, lazy_observation
from computer_use.session.results import displayed_read

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent
from computer_use_agent.ordinary_display import CONTROL_HEADER


def _run(actions, views, targets=None, *, executed=None):
    calls = []
    device = Mock()
    outputs = iter([*actions, "done"])
    state = iter(views)
    target = iter(targets) if targets else None

    @displayed_read
    def observe():
        result = next(state)
        if not isinstance(result, tuple):
            return result
        text, pixels = result
        return SimpleNamespace(text=text, screenshot=pixels)

    device.observe.side_effect = observe
    device.execute.side_effect = lambda step: {
        "status": "dispatched",
        "target": next(target) if target else "Window 2",
        "detail": "本轮完整回执",
    }

    async def stream(*, messages, **kwargs):
        calls.append(tuple(messages))
        yield SimpleNamespace(content=next(outputs))

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=len(actions) + 1), executor=device
        ) as agent:
            await Session(agent, Mock()).run("把时长改为一小时")

    asyncio.run(run())
    assert len(calls) == len(actions) + 1
    assert device.observe.call_count == len(views)
    if executed is None:
        executed = sum(a.count("|") + 1 for a in actions)
    assert device.execute.call_count == executed
    return calls[1:]


def _hint(messages):
    return json.loads(messages[-1].content[0]["text"]).get("no_progress")


_EDIT = 'click[148]|key{End}|type[148]"2025/12/30"|key{Enter}'


def _form(serial, date="2026/12/27", selection="27", *, start=8, window=4, protected=False):
    # Only the delivered presentation contains the form. Both the directory and another field change.
    text = (
        f'Interface source {serial}: "" (not expanded); window={serial} (unclassified)\n'
        f"147 开始: 148 步进器 (text-input) 开始日期, Selected text: {selection}, Document text: {date}"
        f" | 151 计数器, Value: {serial}"
    )
    node = {
        "text": {"content": date, "selected_text": selection, "selections": [{"start": start, "end": start + 2}]},
        "states": {"protected": protected},
    }
    capture = SimpleNamespace(node_view=lambda token, fields: node if token == "editor" else None)
    snapshot = SimpleNamespace(refs={"148": "editor"}, capture=capture, surface="surface", session="session")
    tree = DisplayTree(SimpleNamespace(refs=("148",), snapshot=snapshot), scope=("session", "app", window))
    observation = lazy_observation(CapturedTextDocument("原始窗口"))
    bind_observation_presentation(observation, SimpleNamespace(parts=(tree,), text=text), str(serial).encode())
    return observation


def test_repeating_mixed_date_edit_reports_displayed_value_and_selection_despite_unrelated_changes():
    calls = _run([_EDIT] * 3, [_form(6), _form(8), _form(9, "2026/12/28", "28")])
    assert not _hint(calls[0])
    warning = _hint(calls[1])
    assert warning and "148" in warning and "2026/12/27" in warning and "选中" in warning
    assert "2025/12/30" not in warning
    assert "no_progress" in calls[1][0].content and "输入" in calls[1][0].content
    assert "no_progress" not in str(calls[2])


@pytest.mark.parametrize(
    "change",
    [
        {"date": "2026/11/27"},
        {"selection": "12"},
        {"start": 5},
        {"window": 5},
    ],
)
def test_target_progress_or_different_identity_clears_warning(change):
    calls = _run([_EDIT] * 3, [_form(6), _form(8), _form(9, **change)])
    assert _hint(calls[1]) and not _hint(calls[2])


@pytest.mark.parametrize("action", ['fill 148 "文本"', 'key{Ctrl+a}|type"文本"', _EDIT, "click[148]|key{Up}"])
def test_text_only_fallback_ignores_temporary_source_numbers_without_rewriting_view(action):
    views = [
        (
            (
                f'{CONTROL_HEADER}Interface source {ref}: "" (not expanded); window={ref} (unclassified)'
                "\n148 文本栏 Value: 不变"
            ),
            str(ref).encode(),
        )
        for ref in (6, 8)
    ]
    calls = _run([action] * 2, views)
    assert _hint(calls[1])
    assert calls[1][-1].content[1]["text"] == views[1][0]


def test_distinct_intent_does_not_trigger_even_when_edit_result_is_identical():
    calls = _run([_EDIT, _EDIT.replace("End", "Home"), _EDIT.replace("2025", "2026")], [_form(6)] * 3)
    assert not any(_hint(turn) for turn in calls)


def test_protected_values_do_not_get_quoted_in_feedback():
    calls = _run(['fill 148 "x"'] * 2, [_form(6, protected=True)] * 2)
    assert _hint(calls[1]) and "2026/12/27" not in _hint(calls[1])


def test_popup_reopening_with_new_ids_does_not_hide_the_same_wrong_coordinate_result():
    actions = ["click(340, 350)", "click[153]", "click(340,350)", "click 153", "click 337"]
    original = CONTROL_HEADER + "152 时长 2小时 | 153 展开"
    states = [original, original + "\n329 1小时", original, original + "\n337 1小时", "时长 1小时"]
    calls = _run(actions, [(state, f"frame{i}".encode()) for i, state in enumerate(states)])
    assert not _hint(calls[0]) and not _hint(calls[1])
    for i in (2, 3):
        hint = _hint(calls[i])
        assert "340,350" in hint and "核对" in hint and "改用" in hint
    assert not _hint(calls[-1])
    assert "no_progress" not in str(calls[-1])
    assert "329 1小时" not in str(calls[3]) and "337 1小时" in str(calls[3])
    assert "本轮完整回执" not in str(calls[3])
    assert json.loads(calls[3][3].content)["receipts"] == [
        {"op": "click", "status": "dispatched", "target": "Window 2"}
    ]
    assert [m.content for m in calls[3][2::2]] == actions[:4]


def test_batch_repetition_uses_end_result_and_does_not_block_explicit_clicks():
    calls = _run(["click 4|click 5"] * 2, [("列表未变化", None)] * 2)
    assert not _hint(calls[0]) and _hint(calls[1])


@pytest.mark.parametrize("changed", [False, True])
def test_unexecuted_syntax_errors_preserve_prior_click_only_if_refresh_is_unchanged(changed):
    actions = ["click[", "click(60,20)", "click[", "click[", "click(60,20)"]
    views = [("预览", b"one"), ("预览", b"two" if changed else b"one"), ("预览", b"one")]
    calls = _run(actions, views, executed=2)
    assert not any("no_progress" in str(call) for call in calls[:-1])
    assert bool(_hint(calls[-1])) is not changed


def test_syntax_refresh_preserves_edit_evidence_without_comparing_field_to_screen():
    calls = _run([_EDIT, "click[", _EDIT], [_form(6), _form(6), _form(8)], executed=8)
    warning = _hint(calls[-1])
    assert warning and "2026/12/27" in warning


def test_existing_warning_survives_rejected_replies_until_the_view_changes():
    actions = ["click 4", "click 4", "click[", "click[", "click 4"]
    calls = _run(actions, [("甲", None)] * 3 + [("乙", None)], executed=3)
    assert ["no_progress" in messages[0].content for messages in calls] == [False, True, True, True, False]


def test_malformed_suffix_after_dispatch_resets_prior_click_evidence():
    calls = _run(["click 4", "click 4|click[", "click 4"], [("原内容", None)] * 3, executed=3)
    assert not any("no_progress" in str(call) for call in calls)


@pytest.mark.parametrize(
    ("actions", "views", "targets"),
    [
        (["click 4", "click 4"], [("值 1", None), ("值 2", None)], None),
        (["click 4", "click 7"], [("视图", None)] * 2, None),
        (["click 4", "click 4"], [("视图", None)] * 2, ["Window 1", "Window 2"]),
        (["click(1,2)"] * 2, [("Image only", b"one"), ("Image only", b"two")], None),
        (["key{Right}"] * 2, [("内容", None)] * 2, None),
        (["click 4", "key{Right}", "click 4"], [("内容", None)] * 3, None),
    ],
)
def test_changes_or_unrelated_steps_do_not_get_a_cycle_warning(actions, views, targets):
    assert not any(_hint(messages) for messages in _run(actions, views, targets))


def test_multiple_displays_within_one_operation_keep_the_final_pair_even_if_text_only():
    @displayed_read
    def display(text, pixels):
        return SimpleNamespace(text=text, screenshot=pixels)

    def execute(_):
        display("无可用窗口", b"old")
        display("当前窗口", None)
        return {"status": "observed", "observed": True}

    device = Mock()
    device.execute.side_effect = execute
    calls = []

    async def stream(*, messages, **kwargs):
        calls.append(tuple(messages))
        yield SimpleNamespace(content='open@"编辑器"' if len(calls) == 1 else "done")

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            await Session(agent, Mock()).run("进入编辑器")

    asyncio.run(run())
    assert calls[-1][-1].content[1:] == [{"type": "text", "text": "当前窗口"}]
    device.observe.assert_not_called()


def test_a_changed_selection_is_progress_even_if_the_popup_always_looks_the_same():
    actions = ["click 1", "click(80,60)", "click 1", "click(80,60)", "click 1", "click(80,30)"]
    views = [(value, None) for value in ("菜单", "值 C", "菜单", "值 C", "菜单", "值 B")]
    calls = _run(actions, views)
    assert _hint(calls[3]) and "80,60" in _hint(calls[4])
    assert not _hint(calls[5])


def test_different_result_at_the_same_point_clears_the_cycle_warning():
    actions = ["click 1", "click(80,60)"] * 3
    views = [(value, None) for value in ("菜单", "值 C", "菜单", "值 C", "菜单", "值 B")]
    calls = _run(actions, views)
    assert "80,60" in _hint(calls[3])
    assert "80,60" in _hint(calls[4])
    assert not _hint(calls[5])


@pytest.mark.parametrize("effect,refreshed", [("none", "9 选项 B"), ("none", "菜单已关闭"), ("possible", "9 选项 B")])
def test_click_error_keeps_the_warning_only_when_no_input_or_view_change_occurred(effect, refreshed):
    actions = ["click(90,60)", "click[4]", "click(90,60)", "click[4]", "click[9]", "click(90,30)", "done"]
    views = iter(["值 C", "8 选项 B", "值 C", "9 选项 B", refreshed, "值 B"])
    device = Mock()
    error = ValueError("无法命中")
    error.effect = effect
    device.execute.side_effect = [{"status": "dispatched"}] * 4 + [error, {"status": "dispatched"}]
    device.observe.side_effect = displayed_read(lambda: next(views))
    calls = []

    async def stream(*, messages, **kwargs):
        calls.append(tuple(messages))
        yield SimpleNamespace(content=actions[len(calls) - 1])

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            await Session(agent, Mock()).run("更改选项")

    asyncio.run(run())
    current, view = calls[5][-1].content
    feedback = json.loads(current["text"])
    assert feedback["receipts"][0]["effect"] == effect
    assert ("90,60" in feedback.get("no_progress", "")) == (effect == "none" and refreshed == "9 选项 B")
    assert "no_progress" not in str(calls[6])
    assert view["text"] == refreshed
    assert device.observe.call_count == 6


def test_no_progress_guidance_is_in_the_system_message_only_until_the_view_changes():
    calls = _run(["click 4", "click 4", "click 8"], [("甲", None), ("甲", None), ("乙", None)])
    assert ["no_progress" in messages[0].content for messages in calls] == [False, True, False]


def _scroll_views(positions):
    return [
        (
            f"{CONTROL_HEADER}Window 2\n12 scroll bar Value: {position}\n13 Value: 第 {position} 行",
            f"frame-{index}".encode(),
        )
        for index, position in enumerate(positions)
    ]


def test_scroll_cycle_compares_delivered_views_despite_step_size_and_pixel_changes():
    actions = [f"scroll[12] {step}" for step in ("down 3", "up 10", "down 5", "up 9", "down 0.5")]
    calls = _run(actions, _scroll_views([596, 0, 596, 0, 200]))
    assert not any(_hint(turn) for turn in calls[:3])  # One look back is not a cycle.
    warning = _hint(calls[3])
    assert warning and "滚动" in warning and "入口" in warning
    assert "no_progress" not in str(calls[4])


def test_repeated_scroll_at_boundary_warns_without_blocking_further_input():
    actions = ["scroll[12] down", "scroll[12] down 4", "scroll[12] up"]
    calls = _run(actions, _scroll_views([100, 100, 0]))
    assert not _hint(calls[0]) and not _hint(calls[2])
    assert "滚动" in (_hint(calls[1]) or "")


def test_anonymous_directory_window_renumbering_does_not_hide_a_scroll_cycle():
    views = []
    for ref, (content, image) in enumerate(_scroll_views([60, 0, 60, 0]), start=20):
        entry = f'Interface source {ref}: "" (modal unknown, parent unknown, not expanded); window={ref} (unclassified)'
        views.append((content + "\n" + entry, image))
    calls = _run(["scroll[12] down", "scroll[12] up"] * 2, views)
    assert _hint(calls[-1])
    assert calls[-1][-1].content[1]["text"] == views[-1][0]


def test_horizontal_scroll_identifies_longer_cycles_over_the_same_views():
    actions = [f"scroll(30,40) {step}" for step in ("right", "right", "left", "left")] * 2
    calls = _run(actions, _scroll_views([1, 2, 1, 0] * 2))
    assert not any(_hint(turn) for turn in calls[:-1])
    assert "滚动" in (_hint(calls[-1]) or "")


def test_scroll_batch_counts_only_the_final_view_and_only_for_a_consistent_move():
    actions = [
        "scroll[12] down|scroll[12] up",
        "scroll[12] down|scroll[13] down",
        "scroll[12] down|click 5",
        "scroll[12] down*2",
        "scroll[12] down 2",
    ]
    calls = _run(actions, _scroll_views([100] * len(actions)), executed=9)
    assert not any(_hint(turn) for turn in calls[:-1])
    assert "滚动" in (_hint(calls[-1]) or "")


@pytest.mark.parametrize(
    ("actions", "targets"),
    [
        (["scroll[12] down", "scroll[13] up"] * 2, None),
        (["scroll down", "scroll up"] * 2, ["Window 1", "Window 2"] * 2),
        (["scroll[12] down", "scroll[12] left"] * 2, None),
        (["scroll[12] down", "click 5"] * 2, None),
    ],
)
def test_other_scroll_targets_or_non_scroll_steps_break_the_cycle(actions, targets):
    calls = _run(actions, _scroll_views([100, 0] * 2), targets)
    assert not any(_hint(turn) for turn in calls)


def test_new_content_at_same_scroll_position_and_different_image_only_views_are_progress():
    views = _scroll_views([10, 0, 10, 0])
    views[-1] = (views[-1][0] + "\n17 Value: 新项目", b"updated")
    actions = ["scroll[12] down", "scroll[12] up"] * 2
    assert not any(_hint(turn) for turn in _run(actions, views))
    assert not any(_hint(turn) for turn in _run(actions, [("Image only", image) for _, image in views]))
