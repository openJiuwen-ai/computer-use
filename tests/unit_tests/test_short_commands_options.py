# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve a requested option against one live control, never a window-wide text match."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use import App, Computer, ComputerUseError, Element
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.native.contracts import Binding
from computer_use.session.observation import LazyObservation, observation_document
from computer_use.short_commands import CommandSession, executor
from computer_use.short_commands.executor import CommandExecutor
from computer_use.short_commands.protocol import Command, Target


def node(role, *children, value=None, bounds=None, **states):
    return {
        "role": role,
        "states": states,
        "control_value": {"value": value},
        "relations": {"children": {"targets": [str(child) for child in children]}},
        "geometry": {"bounds": dict(zip(("x", "y", "width", "height"), bounds, strict=True)) if bounds else {}},
    }


def tree(nodes):
    facts = {str(number): record for number, record in nodes.items()}
    capture = SimpleNamespace(
        session="session",
        surface="surface",
        source_tokens=tuple(facts),
        node_view=lambda token, fields: (
            {k: v for k, v in facts[token].items() if k in fields} if token in facts else None
        ),
    )
    snapshot = NativeSnapshot(capture, None, {token: token for token in facts})
    part = DisplayTree(
        SimpleNamespace(snapshot=snapshot, refs=tuple(facts)), ("session", "instance", "window", "surface")
    )
    return LazyObservation(DisplayDocument((part,)))


@pytest.fixture
def sdk():
    computer, app = Mock(spec=Computer), Mock(spec=App)
    computer.app.return_value = app
    controls = {}
    for number in range(1, 12):
        control = controls[number] = Mock(spec=Element)
        binding = Binding("session", "instance", "window", "surface", str(number))
        control.target = SimpleNamespace(_binding=binding)
        control.matches_binding.side_effect = binding.__eq__
        control.click.return_value = SimpleNamespace(status="dispatched", target=number, detail="sent")
        control.state_in.return_value = SimpleNamespace(selected=False)
    app.element.side_effect = lambda number, *, window: controls[number]
    executor = CommandExecutor(computer, app="editor", window=3, view="tree")
    return CommandSession(executor), app, controls


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    fake = SimpleNamespace(now=0.0)

    def advance(delay):
        fake.now += delay

    monkeypatch.setattr(executor, "time", SimpleNamespace(monotonic=lambda: fake.now, sleep=advance))
    return fake


def opened():
    return {
        1: {**node("menu_button", 2), "description": "不重复"},
        2: node("list", 3, 4),
        3: node("static_text", value="不重复"),
        4: {**node("static_text", value="每天"), "description": "每天"},
        5: node("list", 6),
        6: node("static_text", value="每天"),
    }


def test_select_uses_the_only_exact_option_below_the_target(sdk):
    task, app, controls = sdk
    app.read.return_value = tree(opened())
    receipt, observed = task.run(['select[1]"每天"'])
    assert observed["ok"] and receipt["target"] == 4 and receipt["status"] == "dispatched"
    assert receipt["label"] == "每天"
    controls[1].click.assert_not_called()
    controls[4].click.assert_called_once_with(observe=False)
    controls[6].click.assert_not_called()


@pytest.mark.parametrize(
    "record",
    [
        node("text_field", value="内容", editable=True),
        {**node("button", protected=True), "name": "内容"},
        {**node("password"), "name": "内容"},
        {**node("button"), "name": "未展示"},
        {**node("button"), "name": "内容" * 41},
        None,
    ],
)
def test_missing_or_private_label_does_not_change_click_dispatch(sdk, record):
    task, app, controls = sdk
    part = observation_document(tree({1: record})).parts[0]
    if record is None:
        part.prepared.snapshot.capture.node_view = Mock(side_effect=RuntimeError("unavailable"))
    app.read.return_value = LazyObservation(SimpleNamespace(parts=(part,), text="内容" * 41))
    task.executor.observe()
    receipt = task.execute(Command("click", Target("ref", 1)))
    assert receipt["ok"] and receipt["status"] == "dispatched" and "label" not in receipt
    controls[1].click.assert_called_once_with(observe=False)


def test_mismatch_reports_actual_options_without_clicking_or_following_the_chain(sdk):
    task, app, controls = sdk
    app.read.return_value = tree(opened())
    (failure,) = task.run(['select[1]"每天重复"|click[6]'])
    assert failure["code"] == "element_not_found" and failure["effect"] == "none"
    assert "不重复" in failure["detail"] and "每天" in failure["detail"]
    assert not any(control.click.called for control in controls.values())


def test_open_a_closed_menu_once_and_preserve_its_receipt_if_option_missing(sdk):
    task, app, controls = sdk
    app.read.side_effect = [tree({1: node("menu_button", expanded="collapsed")}), tree(opened())]
    (failure,) = task.run(['select[1]"每周"'])
    assert failure["effect"] == "partial" and failure["action_receipt"]["target"] == 1
    controls[1].click.assert_called_once_with(observe=False)
    controls[4].click.assert_not_called()


@pytest.mark.parametrize("partial", [True, False])
def test_an_opening_receipt_survives_both_option_dispatch_and_late_errors(sdk, partial):
    task, app, controls = sdk
    closed = tree({1: node("combo_box", expanded="collapsed")})
    app.read.side_effect = [closed, tree(opened()), closed, closed]
    if partial:
        error = ComputerUseError(
            {"code": "execution_unknown", "target": "control", "effect": "possible", "detail": "lost"}
        )
        error.action_receipt = {"target": 4, "status": "dispatched", "detail": "sent"}
        controls[4].click.side_effect = error
    receipt, *_ = task.run(['select[1]"每天"'])
    assert receipt["ok"] is not partial
    if partial:
        assert receipt["effect"] == "partial" and receipt["code"] == "execution_unknown"
        receipt = receipt["action_receipt"]
    assert receipt["target"] == 4 and receipt["opening"]["target"] == 1
    controls[1].click.assert_called_once_with(observe=False)
    controls[4].click.assert_called_once_with(observe=False)


def test_do_not_open_a_closed_combo_box_that_already_displays_the_requested_value(sdk):
    task, app, controls = sdk
    app.read.return_value = tree({1: node("combo_box", value="常规", editable=False, expanded="collapsed")})
    result, _ = task.run(['select[1]"常规"'])
    assert result["status"] == "verified"
    controls[1].click.assert_not_called()


@pytest.mark.parametrize("field", ["session", "instance", "root_window", "surface", "node"])
def test_select_cannot_substitute_a_same_numbered_control_from_a_different_capture(sdk, field):
    task, app, controls = sdk
    controls[1].target._binding = replace(controls[1].target._binding, **{field: "unrelated"})
    app.read.return_value = tree(opened())
    (failure,) = task.run(['select[1]"每天"'])
    assert failure["code"] == "stale_target" and failure["effect"] == "none"
    assert not any(control.click.called for control in controls.values())


def test_do_not_toggle_the_just_clicked_opener_while_its_menu_loads(sdk):
    task, app, controls = sdk
    closed = tree({1: node("menu_button")})
    app.read.side_effect = [closed, tree(opened()), closed, closed]
    first, selected, _ = task.run(['click[1]|select[]"每天"'])
    assert first["target"] == 1 and selected["target"] == 4
    controls[1].click.assert_called_once_with(observe=False)


@pytest.mark.parametrize(
    "opening,elapsed,expected",
    [("automatic", 0, 0.62), ("previous", 0.42, 0.62), ("previous", 0.8, 0.8), ("already_open", 0, 0)],
)
def test_only_recently_opened_lists_need_the_remaining_settle_time(sdk, clock, opening, elapsed, expected):
    task, app, controls = sdk
    sent_at = []

    def dispatch(**kwargs):
        sent_at.append(clock.now)
        return controls[4].click.return_value

    controls[4].click.side_effect = dispatch
    state = tree(opened())
    if opening == "automatic":
        closed = tree({1: node("menu_button", expanded="collapsed")})
        app.read.side_effect = lambda **kwargs: state if controls[1].click.called else closed
    else:
        app.read.return_value = state
    if opening == "previous":
        list(task.run(["click[1]"]))
        assert clock.now == 0
        clock.now += elapsed
    selected, _ = task.run(['select[1]"每天"'])
    assert selected["status"] == "dispatched"
    assert sent_at == pytest.approx([expected])


@pytest.mark.parametrize("changed", ["closed", "selected", "value", "unavailable", "never"])
def test_feedback_waits_for_a_change_but_never_promotes_or_replays_a_dispatch(sdk, clock, changed):
    task, app, controls = sdk
    initial = tree(opened())
    after = opened()
    if changed == "closed":
        after = {1: node("menu_button", expanded="collapsed")}
    elif changed == "selected":
        after[4]["states"]["selected"] = True
    elif changed == "value":
        after[1]["description"] = "每天"
    final = tree(after)
    samples = []

    def observe(**kwargs):
        if not controls[4].click.called:
            return initial
        samples.append(clock.now)
        if changed == "unavailable" and len(samples) == 1:
            raise ComputerUseError({"code": "stale_target", "target": "tree", "effect": "none", "detail": "gone"})
        return initial if len(samples) == 1 else final

    app.read.side_effect = observe
    selected, observed = task.run(['select[1]"每天"'])
    assert selected["status"] == "dispatched" and observed["ok"]
    expected_polls = {"never": 3, "unavailable": 1}.get(changed, 2)
    assert len(samples) == expected_polls + 1  # private samples, followed by the public observation
    assert 0 < samples[0] <= samples[-1] <= 0.30
    controls[4].click.assert_called_once_with(observe=False)


@pytest.mark.parametrize("conflict", ["selected", "duplicate", "disabled", "stale"])
def test_selected_ambiguous_disabled_or_rebound_options_are_never_clicked(sdk, conflict):
    task, app, controls = sdk
    nodes = opened()
    if conflict == "selected":
        nodes[4]["states"]["selected"] = True
    elif conflict == "duplicate":
        nodes[3]["name"] = "每天"
    elif conflict == "disabled":
        nodes[4]["states"]["enabled"] = False
    else:
        controls[4].matches_binding.return_value = False
        controls[4].matches_binding.side_effect = None
    app.read.return_value = tree(nodes)
    result, *_ = task.run(['select[1]"每天"'])
    if conflict == "selected":
        assert result["ok"] and result["status"] == "verified"
    else:
        expected = {"duplicate": "ambiguous_target", "disabled": "input_unavailable", "stale": "stale_target"}
        assert result["code"] == expected[conflict] and result["effect"] == "none"
    assert not any(control.click.called for control in controls.values())


def detached():
    return {
        1: node("text_field", value="30分钟", bounds=(615, 322, 310, 20), enabled=False),
        2: node("button", bounds=(931, 324, 16, 16), enabled=True),
        3: node("list", 4, 5, bounds=(610, 356, 338, 196)),
        4: node("static_text", value="30分钟"),
        5: node("static_text", value="1小时"),
    }


@pytest.mark.parametrize("wait,expected", [("", 0.25), ("wait 400|", 0.4)])
def test_only_the_just_clicked_adjacent_button_links_a_disabled_field_to_a_detached_list(sdk, clock, wait, expected):
    task, app, controls = sdk
    app.read.return_value = tree(detached())
    sent_at = []

    def dispatch(**kwargs):
        sent_at.append(clock.now)
        return controls[5].click.return_value

    controls[5].click.side_effect = dispatch
    before, *_, selected, observed = task.run([f'click[2]|{wait}select[1]"1小时"'])
    assert sent_at == pytest.approx([expected])
    assert before["target"] == 2 and selected["target"] == 5 and observed["ok"]
    controls[1].click.assert_not_called()
    controls[2].click.assert_called_once_with(observe=False)
    controls[5].click.assert_called_once_with(observe=False)


@pytest.mark.parametrize("conflict", ["no_click", "different_window", "unrelated_list", "two_lists", "wrong_button"])
def test_detached_list_requires_corresponding_evidence(sdk, conflict):
    task, app, controls = sdk
    nodes = detached()
    if conflict == "different_window":
        controls[2].target._binding = replace(controls[2].target._binding, surface="other")
        controls[2].matches_binding.side_effect = controls[2].target._binding.__eq__
    elif conflict == "unrelated_list":
        nodes[3] = node("list", 4, 5, bounds=(610, 856, 338, 196))
    elif conflict == "two_lists":
        nodes[6] = node("list", 7, bounds=(610, 356, 338, 196))
        nodes[7] = node("static_text", value="30分钟")
    elif conflict == "wrong_button":
        nodes[2] = node("button", bounds=(931, 444, 16, 16))
    app.read.return_value = tree(nodes)
    prefix = "" if conflict == "no_click" else "click[2]|"
    *_, failure = task.run([prefix + 'select[1]"1小时"'])
    assert failure["ok"] is False and failure["effect"] == "none"
    controls[1].click.assert_not_called()
    controls[5].click.assert_not_called()


@pytest.mark.parametrize("kind,reads", [("disabled", 2), ("busy", 2), ("unchanged", 3), ("other", 1), ("ready", 1)])
def test_feedback_waits_only_for_the_clicked_transition_and_never_repeats_input(sdk, clock, kind, reads):
    from computer_use.session.results import display_read_results, displayed_read

    task, app, controls = sdk
    pending = tree(
        {
            1: node("button", enabled=kind not in {"disabled", "unchanged"}, busy=kind == "busy"),
            2: node("button", enabled=False),
        }
    )
    settled = tree({3: node("static_text", value="complete")})
    frames = [pending, pending, pending] if kind == "unchanged" else [pending, settled]
    samples = iter(frames)
    app.read.side_effect = displayed_read(lambda **kwargs: next(samples))
    published = []
    with display_read_results(published.append):
        click, observation = task.run(["click[1]"])
    assert app.read.call_count == reads
    controls[1].click.assert_called_once_with(observe=False)
    assert click["status"] == "dispatched" and observation["status"] == "observed"
    assert published == [frames[reads - 1]]
    assert clock.now <= 0.6
