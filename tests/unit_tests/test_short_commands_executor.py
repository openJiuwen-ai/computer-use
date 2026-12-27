# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise command semantics against the synchronous SDK boundary, without a desktop."""

import asyncio
import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest
from compat_application_fixtures import directory, ref, setup, surface
from computer_use import App, ClickOption, Computer, ComputerUseError, Element
from computer_use.client.execution import execution_scope
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.native.contracts import Binding
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation import CapturedTextDocument, LazyObservation
from computer_use.session.observation_data import retain_observation_data
from computer_use.session.operations import cancellation_scope
from computer_use.session.results import display_read_results
from computer_use.short_commands import CommandSession
from computer_use.short_commands.executor import CommandExecutor
from computer_use.short_commands.protocol import Command, DataRef, Target


def action(status="dispatched", target="control"):
    return SimpleNamespace(status=status, target=target, detail="input dispatched", window_lifecycle="not_applicable")


def failure(code, effect="none"):
    return ComputerUseError({"code": code, "target": "control", "effect": effect, "detail": code})


def element():
    control = Mock(spec=Element)
    for method in ("click", "type_text", "paste", "press_key", "scroll"):
        getattr(control, method).return_value = action()
    control.read.return_value = SimpleNamespace(text="control")
    control.state_in.return_value = SimpleNamespace(expansion=None, toggle=None, selected=None)
    return control


@pytest.fixture
def sdk():
    computer, app, control = Mock(spec=Computer), Mock(spec=App), element()
    computer.app.return_value = app
    computer.read.return_value = SimpleNamespace(text="desktop", screenshot=None)
    app.element.return_value = control
    app.read.return_value = SimpleNamespace(text="tree", screenshot=None)
    for method in ("click", "type_text", "paste", "press_key", "scroll", "drag"):
        getattr(app, method).return_value = action()
    runner = CommandExecutor(computer, app="编辑器", window=3, view="tree")
    runner.observe()
    return runner, computer, app, control


def test_name_is_live_ref_is_bound_empty_brackets_reuse_and_no_target_follows_focus(sdk):
    runner, computer, app, first = sdk
    second = element()
    app.element.side_effect = [first, second]
    name = Target("name", "搜索")
    runner.execute(Command("fill", name, "天气|明天"))
    runner.execute(Command("type", value="!"))
    runner.execute(Command("key", Target("same"), "Enter"))
    receipt = runner.execute(Command("click", name))
    assert app.element.call_count == 2
    assert all(
        c.args == ("搜索",) and c.kwargs["fresh"] and c.kwargs["window"] == 3 for c in app.element.call_args_list
    )
    first.type_text.assert_called_once_with("天气|明天", replace=True)
    app.type_text.assert_called_once_with("!", window=3)
    first.press_key.assert_called_once_with("Enter")
    second.click.assert_called_once_with(observe=False)
    assert json.loads(json.dumps(receipt))["status"] == "dispatched"
    computer.type_text.assert_not_called()
    computer.click.assert_not_called()


def test_memo_binds_only_task_data_without_sending_input_or_disturbing_the_current_target(sdk):
    runner, computer, app, control = sdk
    session = CommandSession(runner)
    assert runner.bind_text("保留").index == 1
    text = '资料 | "甲"\nclick[99]'
    source = f"click[3]|memo{json.dumps(text, ensure_ascii=False)}|fill[]$2"
    rows = list(session.run(iter(source)))
    assert [row["op"] for row in rows] == ["click", "memo", "fill", "observe"]
    assert rows[1] == {"op": "memo", "ok": True, "index": 2, "status": "saved", "saved": 2}
    control.click.assert_called_once()
    control.type_text.assert_called_once_with(text, replace=True)
    assert app.read.call_count == 2
    computer.click.assert_not_called()
    session.reset()
    assert "Undefined task value" in next(session.run(["fill[3]$2"]))["error"]


@pytest.mark.parametrize("text", ['memo[4]"正文"', 'memo@w3"正文"', 'memo" "', 'memo"未闭合', "memo$1"])
def test_malformed_memo_does_not_save_or_release_suffix(sdk, text):
    runner, _, _, control = sdk
    rows = list(CommandSession(runner).run([text + "|click[3]"]))
    assert len(rows) == 1 and rows[0]["op"] == "protocol"
    assert runner.bind_text("未占用").index == 1
    control.click.assert_not_called()


def test_open_prefers_current_control_and_never_retries_a_possible_input(sdk):
    runner, computer, _, control = sdk
    control.click.side_effect = failure("element_not_found", "possible")
    with pytest.raises(ComputerUseError) as error:
        runner.execute(Command("open", Target("literal", "日历")))
    assert error.value.effect == "possible"
    control.click.assert_called_once()
    computer.list_apps.assert_not_called()


@pytest.mark.parametrize("code", ["ambiguous_target", "observation_incomplete", "permission_denied"])
def test_open_does_not_fall_through_after_an_inconclusive_lookup(sdk, code):
    runner, computer, app, _ = sdk
    app.element.side_effect = failure(code)
    with pytest.raises(ComputerUseError) as error:
        runner.execute(Command("open", Target("literal", "日历")))
    assert error.value.code == code
    computer.list_apps.assert_not_called()


def test_open_literal_uses_only_unique_catalogue_matches_after_a_real_miss(sdk):
    runner, computer, app, control = sdk
    app.element.side_effect = failure("element_not_found")
    calendar = SimpleNamespace(id=7, display_name="Calendar", aliases=("日历",), identifier="calendar")
    computer.list_apps.return_value = [calendar]
    runner.execute(Command("open", Target("literal", "日历")))
    assert app.element.call_args.kwargs["timeout_ms"] > 0
    computer.app.assert_called_with(7)
    app.read.assert_called_with(window=None, view="tree")
    control.click.assert_not_called()
    computer.list_apps.return_value = [calendar, SimpleNamespace(**{**vars(calendar), "id": 8})]
    with pytest.raises((ValueError, ComputerUseError)):
        runner.execute(Command("open", Target("literal", "日历")))
    computer.app.assert_called_with(7)


def test_window_catalogue_binds_its_exact_app_and_open_reads_without_global_activation(sdk):
    runner, computer, app, control = sdk
    row = SimpleNamespace(app_id=8, window_ref=5, title="订单")
    computer.list_windows.return_value = SimpleNamespace(windows=[row])
    runner.execute(Command("windows", Target("app", "浏览器")))
    runner.execute(Command("open", Target("window", 5)))
    computer.app.assert_called_with(8)
    app.read.assert_called_with(window=5, view="tree")
    runner.execute(Command("click", Target("ref", 0)))
    app.element.assert_called_with(0, window=5)
    control.click.assert_called_once_with(observe=False)
    runner.execute(Command("key", value="Tab", scope=Target("window", 3)))
    runner.execute(Command("key", value="Enter"))
    assert app.press_key.call_args_list == [call("Tab", window=3), call("Enter", window=5)]
    computer.show_window.assert_not_called()
    app.close_window.return_value = action()
    runner.execute(Command("close", Target("window", 5)))
    app.close_window.assert_called_once_with(5)


def test_saved_text_uses_every_page_verbatim_and_dies_with_the_task(sdk):
    runner, _, app, control = sdk
    control.read_text.side_effect = [
        SimpleNamespace(text="a|!", next="cursor", total=6),
        SimpleNamespace(text="😃$2", next=None, total=6),
    ]
    runner.execute(Command("read", Target("ref", 12), save=1))
    assert control.read_text.call_args.kwargs["cursor"] == "cursor"
    runner.execute(Command("fill", Target("ref", 13), DataRef(1)))
    control.type_text.assert_called_once_with("a|!😃$2", replace=True)
    runner.reset()
    with pytest.raises((ValueError, ComputerUseError)):
        runner.execute(Command("paste", value=DataRef(1)))
    with pytest.raises((ValueError, ComputerUseError)):
        runner.execute(Command("click", Target("same")))
    app.paste.assert_not_called()


def test_truncated_text_cannot_silently_replace_a_field(sdk):
    runner, _, _, control = sdk
    control.read_text.return_value = SimpleNamespace(text="ab", next=None, total=5)
    with pytest.raises((ValueError, ComputerUseError)):
        runner.execute(Command("read", Target("ref", 12), save=1))
    with pytest.raises((ValueError, ComputerUseError)):
        runner.execute(Command("fill", Target("ref", 13), DataRef(1)))
    control.type_text.assert_not_called()


def test_stream_binds_once_and_does_not_replay_the_completed_text(sdk):
    runner, _, app, control = sdk
    target = Target("name", "正文")
    runner.execute(Command("type_part", target, "一"))
    assert control.type_text.call_count == 1
    app.element.return_value = other = element()
    runner.execute(Command("type_part", target, "😃|二"))
    runner.execute(Command("type_end", target))
    runner.execute(Command("key", Target("same"), "Enter"))
    assert [c.args[0] for c in control.type_text.call_args_list] == ["一", "😃|二"]
    control.press_key.assert_called_once_with("Enter")
    runner.execute(Command("type_part", target, "三"))
    other.type_text.assert_called_once()
    assert app.element.call_count == 2


def test_points_remain_bound_to_the_original_image_and_drag_uses_retained_endpoints(sdk):
    runner, computer, app, _ = sdk
    start, end = object(), object()
    app.point.side_effect = [start, end]
    runner.execute(Command("click", Target("point", (2, 3))))
    runner.observe()
    runner.execute(Command("right", Target("last_point")))
    app.click.assert_called_with(ClickOption(button="right"), at=start, window=3, observe=False)
    runner.execute(Command("drag", Target("last_point"), Target("point", (4, 5))))
    app.drag.assert_called_once_with(start, end, window=3)
    assert app.point.call_args_list == [call((2, 3), window=3), call((4, 5), window=3)]
    computer.click.assert_not_called()
    computer.drag.assert_not_called()


@pytest.mark.parametrize(
    "op, toggle, selected", [("check", "on", None), ("uncheck", "off", None), ("select", None, True)]
)
def test_stateful_operations_do_not_reverse_satisfied_controls(sdk, op, toggle, selected):
    runner, _, _, control = sdk
    control.state_in.return_value = SimpleNamespace(toggle=toggle, selected=selected)
    result = runner.execute(Command(op, Target("ref", 9)))
    assert result["status"] == "verified"
    control.click.assert_not_called()


def test_check_requires_toggle_evidence_and_dispatches_only_once(sdk):
    runner, _, _, control = sdk
    with pytest.raises((ValueError, ComputerUseError)):
        runner.execute(Command("check", Target("ref", 9)))
    control.click.assert_not_called()
    control.state_in.return_value = SimpleNamespace(toggle="off")
    result = runner.execute(Command("check", Target("ref", 9)))
    assert result["status"] == "dispatched"
    control.click.assert_called_once_with(observe=False)


def test_waiting_for_a_name_uses_bounded_fresh_lookup_and_never_clicks(sdk):
    runner, _, app, control = sdk
    runner.execute(Command("wait", Target("name", "已完成")))
    lookup = app.element.call_args
    assert lookup.args == ("已完成",) and lookup.kwargs["fresh"]
    assert 0 < lookup.kwargs.get("timeout_ms", 3000) <= 10000
    control.click.assert_not_called()
    app.element.side_effect = failure("element_not_found")
    with pytest.raises(ComputerUseError):
        runner.execute(Command("wait", Target("name", "已完成")))


def test_no_lazy_observation_for_a_dispatched_action(sdk):
    runner, _, _, control = sdk
    control.click.return_value = SimpleNamespace(status="dispatched", detail="sent", target="field")
    assert runner.execute(Command("click", Target("ref", 0), end="observe"))["status"] == "dispatched"


def test_batch_end_observes_the_last_action_window_without_rebinding_the_task(sdk):
    runner, _, app, _ = sdk
    runner.execute(Command("key", value="Tab", scope=Target("window", 5), end="observe"))
    runner.observe()
    app.read.assert_called_with(window=5, view="tree")
    runner.execute(Command("key", value="Return"))
    app.press_key.assert_called_with("Return", window=3)


def test_url_uses_address_bar_only_and_never_a_global_key(sdk):
    runner, computer, app, field = sdk
    url = "https://example.com/a?b=2"
    result = runner.execute(Command("open", Target("url", url)))
    path = app.element.call_args.args[0]
    assert path[0] == {"role": "toolbar"} and path[1]["name"]
    assert app.element.call_args.kwargs["window"] == 3
    field.type_text.assert_called_once_with(url, replace=True)
    field.press_key.assert_called_once_with("Enter")
    assert result["status"] == "dispatched"
    computer.press_key.assert_not_called()
    app.press_key.assert_not_called()


def test_url_without_address_bar_or_after_a_failed_submit_is_never_replayed(sdk):
    runner, computer, app, field = sdk
    url = Command("open", Target("url", "https://example.org/"))
    app.element.side_effect = failure("element_not_found")
    with pytest.raises(ComputerUseError) as exc:
        runner.execute(url)
    assert exc.value.code == "unsupported_operation"
    field.type_text.assert_not_called()
    app.element.side_effect = None
    field.press_key.side_effect = failure("stale_target")
    with pytest.raises(ComputerUseError) as exc:
        runner.execute(url)
    assert exc.value.effect == "partial" and exc.value.action_receipt["status"] == "dispatched"
    field.type_text.assert_called_once()
    computer.type_text.assert_not_called()


def test_time_wait_is_interruptible(sdk):
    runner, *_ = sdk
    with cancellation_scope(lambda: True), pytest.raises(asyncio.CancelledError):
        runner.execute(Command("wait", value=1000))
    assert runner.execute(Command("wait", value=0))["status"] == "waited"


def test_desktop_requires_both_explicit_permission_and_an_observed_screenshot():
    computer = Mock(spec=Computer)
    computer.click.return_value = action()
    computer.read.return_value = SimpleNamespace(text="desktop", screenshot=b"png")
    command = Command("click", Target("point", (2, 3)))
    denied = CommandExecutor(computer)
    denied.observe()
    with pytest.raises(ComputerUseError, match="permission"):
        denied.execute(command)
    allowed = CommandExecutor(computer, allow_global_input=True)
    with pytest.raises(ComputerUseError, match="screenshot"):
        allowed.execute(command)
    computer.click.assert_not_called()
    allowed.observe()
    allowed.execute(command)
    computer.click.assert_called_once_with(target=computer.point.return_value)
    with pytest.raises(ComputerUseError):
        allowed.execute(Command("type", value="No global typing"))
    computer.type_text.assert_not_called()


def test_desktop_published_instances_resolve_the_exact_window_and_foreground(sdk):
    _, computer, app, field = sdk
    desktop = {
        "frontmost": {"selector": "main", "name": "编辑器"},
        "windows": [{"selector": "other", "app": "邮件"}],
    }
    part = DisplayText("desktop", (desktop, {"main": 0, "other": 1}, {"0": 7}))
    computer.read.return_value = LazyObservation(DisplayDocument((part,)))
    runner = CommandExecutor(computer)
    runner.observe()
    runner.execute(Command("open", Target("literal", "日历")))
    field.click.assert_called_once_with(observe=False)
    computer.list_apps.assert_not_called()
    runner.execute(Command("open", Target("window", 7)))
    app.read.assert_called_with(window=7, view="both")
    assert call(0) in computer.app.call_args_list and call(1) in computer.app.call_args_list


@pytest.mark.parametrize("op", ["open", "type"])
def test_first_bare_command_uses_a_scoped_foreground_without_exposing_a_hidden_desktop_image(sdk, op):
    _, computer, app, field = sdk
    desktop = {"frontmost": {"selector": "editor", "name": "编辑器"}, "windows": []}
    part = DisplayText("desktop", (desktop, {"editor": 1}, {}))
    computer.read.return_value = LazyObservation(DisplayDocument((part,)), b"png")
    runner = CommandExecutor(computer, allow_global_input=True)
    if op == "open":
        runner.execute(Command("open", Target("literal", "日历")))
        field.click.assert_called_once_with(observe=False)
        computer.list_apps.assert_not_called()
    else:
        runner.execute(Command("type", value="测试"))
        app.type_text.assert_called_once_with("测试", window=None)
    app.read.assert_called_with(view="tree", window=None)
    computer.type_text.assert_not_called()
    computer.read.assert_called_once()
    with pytest.raises(ComputerUseError, match="screenshot"):
        runner.execute(Command("click", Target("point", (12, 42))))


def test_an_explicit_initial_window_never_queries_the_desktop(sdk):
    runner, computer, _, field = sdk
    runner.execute(Command("open", Target("literal", "日历")))
    field.click.assert_called_once_with(observe=False)
    runner.execute(Command("type", value="一"))
    computer.read.assert_not_called()


def test_stream_on_current_focus_is_pinned_and_an_interruption_releases_it(sdk):
    runner, _, app, field = sdk
    capture = SimpleNamespace(focused_element="editor", control_states=lambda _: {"focused": True})
    snapshot = SimpleNamespace(aliases={"editor": "0"}, capture=capture)
    tree = DisplayTree(SimpleNamespace(snapshot=snapshot))
    app.read.return_value = LazyObservation(DisplayDocument((tree,)))
    runner.execute(Command("type_part", value="a"))
    app.element.return_value = other = element()
    runner.execute(Command("type_part", value="b"))
    runner.abort_stream()
    runner.execute(Command("type_part", value="c"))
    assert [c.args[0] for c in field.type_text.call_args_list] == ["a", "b"]
    other.type_text.assert_called_once_with("c")
    assert app.element.call_args_list == [call(0, window=3)] * 2


def test_failed_stream_releases_without_undo_or_blind_replay(sdk):
    runner, _, app, field = sdk
    name = Target("name", "正文")
    field.type_text.side_effect = [action(), failure("input_unavailable", "partial")]
    runner.execute(Command("type_part", name, "a"))
    with pytest.raises(ComputerUseError):
        runner.execute(Command("type_part", name, "b"))
    app.element.return_value = other = element()
    runner.execute(Command("type_part", name, "c"))
    assert field.type_text.call_count == 2
    other.type_text.assert_called_once_with("c")


def test_explicit_app_open_reopens_a_confirmed_windowless_application_but_read_does_not(sdk):
    runner, _, app, _ = sdk
    directory = {"rootDiscoveryComplete": True, "surfaces": []}
    header = SimpleNamespace(windows=(), directory=directory)
    part = DisplayText("interface_header", (header,))
    observation = LazyObservation(DisplayDocument((part,)))
    app.read.side_effect = [observation, observation, SimpleNamespace(text="new window")]
    app.reopen.return_value = action()
    target = Target("app", "邮件")
    runner.execute(Command("read", scope=target))
    app.reopen.assert_not_called()
    result = runner.execute(Command("open", target))
    app.reopen.assert_called_once()
    assert result["status"] == "dispatched" and result["observed"]


@pytest.mark.parametrize(
    "catalogue,expected",
    [(directory(focus=None), True), (directory(partial=True), False), (directory(surface("a")), False), (None, False)],
)
def test_open_from_apps_uses_retained_window_roots_even_for_a_headerless_menu(sdk, catalogue, expected):
    runner, computer, app, _ = sdk
    computer.list_apps.return_value = [SimpleNamespace(id=2, display_name="编辑器")]
    # Application menus have no interface_header. Displayed words alone are not lifecycle evidence.
    menu = LazyObservation(DisplayDocument.join(("No working window is bound; this is the application menu only.",)))
    retain_observation_data(menu, (), (), directory=catalogue)
    app.read.return_value = menu
    app.reopen.return_value = action()
    runner.execute(Command("apps"))
    target = Target("app", 2)
    runner.execute(Command("read", scope=target))
    app.reopen.assert_not_called()
    result = runner.execute(Command("open", target))
    assert result["status"] == ("dispatched" if expected else "observed")
    # The immediate follow-up can still be menu-only. Do not dispatch twice.
    assert app.reopen.call_count == int(expected)


@pytest.mark.parametrize("op", ["read", "wait", "check", "uncheck", "select", "fill"])
def test_point_does_not_carry_unrelated_element_capabilities(sdk, op):
    runner, _, app, _ = sdk
    with pytest.raises(ComputerUseError):
        runner.execute(Command(op, Target("point", (0, 5))))
    app.type_text.assert_not_called()


def test_synthetic_sdk_chain_stops_before_the_first_foreign_window_without_replaying_the_prefix():
    """Keep real SDK binding, validation and dispatch. Replace only the driver and physical desktop."""
    controller, app = setup()
    controller.transport.retain_session = lambda _: nullcontext()
    controller.reader.directory.scoped_surfaces = AsyncMock(return_value=app._instance.directory)
    controller.interfaces.read = AsyncMock(return_value=LazyObservation(CapturedTextDocument("fields")))
    controller.engine.execute = AsyncMock(return_value={"status": "dispatched", "target": "field", "detail": "sent"})
    for number, key in enumerate(("a", "a", "b")):
        identity = WindowIdentity.of(app._instance.members[key])
        app._instance.refs[str(number)] = {
            "binding": Binding("session", identity.instance, identity.window, identity.surface, f"field-{number}"),
            "window_identity": identity,
            "scope_kind": "window",
            "container": False,
        }
    computer = Mock(spec=Computer)
    computer.app.return_value = app
    runner = CommandExecutor(computer, app="editor", window=ref(app, "a"), view="tree")
    task = CommandSession(runner)
    with execution_scope(app._executor), display_read_results(lambda _value: None):
        (observed,) = task.run(["read"])
        assert observed["ok"]
        rows = list(task.run(['fill[0]"42"|key[]{Enter}|click[0]|click[1]|click[2]|click[1]']))
    assert [row["ok"] for row in rows] == [True, True, True, True, False]
    assert rows[-1]["code"] == "stale_target" and rows[-1]["effect"] == "none"
    assert [(item.args[0].kind, item.args[1].node) for item in controller.engine.execute.await_args_list] == [
        ("replace", "field-0"),
        ("key", "field-0"),
        ("click", "field-0"),
        ("click", "field-1"),
    ]


@pytest.mark.parametrize("read_op", ["read", "key"])
def test_reference_and_pixel_addresses_use_the_last_visible_window_even_after_a_scoped_action(sdk, read_op):
    runner, _, app, _ = sdk
    app.read.return_value = SimpleNamespace(text="different window", screenshot=b"second")
    runner.execute(
        Command(read_op, scope=Target("window", 5), value="Tab" if read_op == "key" else None, end="observe")
    )
    if read_op == "key":
        runner.observe()
    runner.execute(Command("click", Target("ref", 0)))
    app.element.assert_called_with(0, window=5)
    runner.execute(Command("click", Target("point", (4, 6))))
    app.point.assert_called_with((4, 6), window=5)
    runner.execute(Command("key", value="Tab"))
    app.press_key.assert_called_with("Tab", window=3)


@pytest.mark.parametrize(
    "source,stage",
    [
        ('fill@w5[19]"text"', "input"),
        ('fill@w5[19]"text"', "lookup"),
        ('read@w5|fill[19]"text"', "input"),
        ('read@w5|fill[19]"text"', "lookup"),
        ('click@w5[19]|fill[]"text"', "input"),
        ("click@w5[19]|click[1,2]", "syntax"),
    ],
)
def test_failure_feedback_reads_the_affected_window_once_without_rebinding_keyboard_focus(sdk, source, stage):
    runner, _, app, control = sdk
    if stage == "input":
        control.type_text.side_effect = failure("input_unavailable")
    elif stage == "lookup":
        app.element.side_effect = failure("stale_target")
    task = CommandSession(runner)
    *_, error = task.run([source])
    assert not error["ok"]
    # The ordinary client requests a single fresh observation after the failed chain.
    app.read.reset_mock()
    assert task.execute(Command("observe"))["ok"]
    app.read.assert_called_once_with(view="tree", window=5)
    assert task.execute(Command("key", value="Tab", end="observe"))["ok"]
    app.press_key.assert_called_once_with("Tab", window=3)
    assert task.execute(Command("observe"))["ok"]
    app.read.assert_called_with(view="tree", window=3)


def test_desktop_click_can_change_keyboard_owner_without_replacing_the_displayed_image():
    def screen(name, ref_id):
        desktop = {"frontmost": {"selector": name, "name": name}, "windows": []}
        part = DisplayText("desktop", (desktop, {name: ref_id}, {}))
        return LazyObservation(DisplayDocument((part,)), b"png")

    first, second = Mock(spec=App), Mock(spec=App)
    for owner in (first, second):
        owner.read.return_value = SimpleNamespace(text="app")
        owner.type_text.return_value = action()
    computer = Mock(spec=Computer)
    computer.app.side_effect = {0: first, 1: second}.__getitem__
    computer.read.side_effect = [screen("first", 0), screen("second", 1)]
    computer.click.return_value = action()
    runner = CommandExecutor(computer, allow_global_input=True)
    runner.observe()
    runner.execute(Command("click", Target("point", (3, 5))))
    runner.execute(Command("type", value="new owner"))
    first.type_text.assert_not_called()
    second.type_text.assert_called_once_with("new owner", window=None)
    runner.execute(Command("click", Target("point", (12, 9))))
    computer.point.assert_called_once_with((3, 5))
    computer.point.return_value.at.assert_called_once_with((12, 9))
    computer.click.assert_called_with(target=computer.point.return_value.at.return_value)


def test_bound_input_and_saved_text_use_distinct_task_slots(sdk):
    runner, _, _, control = sdk
    control.read_text.return_value = SimpleNamespace(total=2, text="原值", next=None)
    runner.execute(Command("read", Target("ref", 5), save=1))
    user_text = 'x"|click[99]!\n$1'
    ref = runner.bind_text(user_text)
    assert ref == DataRef(2)
    runner.execute(Command("fill", Target("ref", 6), value=ref))
    runner.execute(Command("fill", Target("ref", 7), value=DataRef(1)))
    assert control.type_text.call_args_list == [call(user_text, replace=True), call("原值", replace=True)]
    control.click.assert_not_called()
    runner.reset()
    with pytest.raises(ComputerUseError, match="Undefined task value"):
        runner.execute(Command("fill", Target("ref", 6), value=ref))


def _one_receipt(task, source):
    (receipt,) = task.run([source])
    return receipt


def _control_view(*numbers):
    tree = DisplayTree(SimpleNamespace(refs=tuple(map(str, numbers))))
    return LazyObservation(DisplayDocument((tree,)))


def test_bare_scroll_resolves_published_controls_only_and_stops_at_catalogues(sdk):
    runner, computer, app, control = sdk
    task = CommandSession(runner)
    app.read.return_value = _control_view(0, 17)
    rows = list(task.run(["read|scroll 1", "7 left 0.5*2|scroll 1 down 2|click[0]"]))
    assert [row["op"] for row in rows if row["ok"]] == ["read", "scroll", "scroll"]
    assert rows[-1]["code"] == "stale_target"
    app.element.assert_called_with(17, window=3)
    assert control.scroll.call_args_list == [call("left", pages=0.5)] * 2
    computer.list_apps.return_value = [SimpleNamespace(id=17, display_name="编辑器")]
    computer.list_windows.return_value = SimpleNamespace(windows=[SimpleNamespace(app_id=17, window_ref=17)])
    for catalogue in ("apps", "windows"):
        assert _one_receipt(task, catalogue)["ok"]
        error = _one_receipt(task, "scroll 17 down 2|click[0]")
        assert error["op"] == "scroll" and error["target"] == "catalogue" and error["effect"] == "none"
    assert control.scroll.call_count == 2
    control.click.assert_not_called()
    app.scroll.assert_not_called()
    computer.scroll.assert_not_called()


def test_bare_app_id_is_not_an_ordinal_or_a_hidden_foreground_control(sdk):
    _, computer, app, field = sdk
    computer.list_apps.return_value = [SimpleNamespace(id=i, display_name="日历") for i in (13, 5)]
    task = CommandSession(CommandExecutor(computer))
    assert _one_receipt(task, "apps")["ok"]
    for text in ("open[5]", "click 5", 'fill 5 "x"', "read 5>$1", "open 1"):
        (error,) = task.run([text])
        assert not error["ok"] and error["effect"] == "none"
        if text == "open[5]":
            assert "open@5" in error["error"]
    computer.read.assert_not_called()
    app.element.assert_not_called()
    app.read.return_value = _control_view(5, 147)
    rows = list(task.run(["open ", "5|click 147|", 'fill 5 "测试"']))
    assert [r["op"] for r in rows if r["ok"]] == ["open", "click", "fill", "observe"]
    computer.app.assert_called_with(5)
    assert app.element.call_args_list == [call(147, window=None), call(5, window=None)]
    field.type_text.assert_called_once_with("测试", replace=True)
    field.click.assert_called_once_with(observe=False)


def test_private_lookup_does_not_publish_new_control_numbers_or_consume_an_app_id(sdk):
    _, computer, app, field = sdk
    desktop = {"frontmost": {"selector": "panel", "name": "panel"}, "windows": []}
    part = DisplayText("desktop", (desktop, {"panel": 1}, {}))
    computer.read.return_value = LazyObservation(DisplayDocument((part,)), b"png")
    computer.list_apps.return_value = [SimpleNamespace(id=5, display_name="日历")]
    app.read.return_value = _control_view(5)
    app.element.side_effect = failure("element_not_found")
    task = CommandSession(CommandExecutor(computer))
    assert _one_receipt(task, "apps")["ok"]
    assert not _one_receipt(task, 'click["日历"]')["ok"]
    app.element.side_effect = None
    assert not _one_receipt(task, "read[5]")["ok"]
    assert _one_receipt(task, "open 5")["ok"]
    computer.app.assert_called_with(5)
    field.read.assert_not_called()
    field.click.assert_not_called()


def test_live_numbers_use_published_subtree_and_keep_saved_reads_out_of_view(sdk):
    runner, _, app, field = sdk
    app.read.return_value = _control_view(0, 8, 71)
    field.read_text.return_value = SimpleNamespace(text="文本", total=2, next=None)
    field.read.return_value = _control_view(7)
    task = CommandSession(runner)
    rows = list(task.run(["read|open 0|read 8>$1|fill 71 $1|read 8"]))
    assert [r["op"] for r in rows if r["ok"]] == ["read", "open", "read", "fill", "read"]
    field.type_text.assert_called_once_with("文本", replace=True)
    assert not _one_receipt(task, "click 71")["ok"]
    published = []
    with display_read_results(published.append):
        assert [r["op"] for r in task.run(["click 7"]) if r["ok"]] == ["click", "observe"]
    assert published == [app.read.return_value]
    app.element.assert_called_with(7, window=3)
    assert _one_receipt(task, "done")["ok"]
    assert not _one_receipt(task, "click 7")["ok"]


@pytest.mark.parametrize("op", ["open", "read"])
def test_window_number_uses_only_the_current_catalogue_and_read_preserves_keyboard_scope(sdk, op):
    runner, computer, app, _ = sdk
    computer.list_windows.return_value = SimpleNamespace(windows=[SimpleNamespace(app_id=17, window_ref=0)])
    app.read.return_value = _control_view(5)
    task = CommandSession(runner)
    assert _one_receipt(task, 'windows@"浏览器"')["ok"]
    assert not _one_receipt(task, "open 3")["ok"]
    rows = list(task.run([f"{op} 0|click 5|key{{Tab}}"]))
    assert [r["op"] for r in rows if r["ok"]] == [op, "click", "key", "observe"]
    computer.app.assert_called_with(17)
    assert app.read.call_args_list[-2] == call(window=0, view="tree")
    app.element.assert_called_with(5, window=0)
    app.press_key.assert_called_with("Tab", window=0 if op == "open" else 3)


def test_bare_numbers_follow_desktop_delivery_and_explicit_app_keeps_its_id(sdk):
    _, computer, app, _ = sdk
    desktop = {"frontmost": None, "windows": [{"selector": "A", "app": "编辑器"}]}
    part = DisplayText("desktop", (desktop, {"A": 8}, {"0": 2}))
    computer.read.return_value = LazyObservation(DisplayDocument((part,)), b"png")
    task = CommandSession(CommandExecutor(computer))
    rows = list(task.run(["read|open 2"]))
    assert all(r["ok"] for r in rows)
    computer.app.assert_called_with(8)
    app.read.assert_called_with(view="both", window=2)
    assert _one_receipt(task, "read@8")["ok"]
    app.read.assert_called_with(view="both", window=None)
    task.reset()
    part = DisplayText("template", ("{0} {1!r} ({2}); computer.app({0})", 9, "日历", "running"))
    computer.read.return_value = LazyObservation(DisplayDocument((part,)))
    assert list(task.run(["read|read 9"]))[-1]["ok"]
    computer.app.assert_called_with(9)


def test_numbered_window_lookup_limits_close_to_the_requested_instance(sdk):
    runner, computer, app, _ = sdk
    computer.list_apps.return_value = [SimpleNamespace(id=i, display_name="日历") for i in (0, 5)]
    computer.list_windows.return_value = SimpleNamespace(
        windows=[SimpleNamespace(app_id=i, window_ref=i + 10) for i in (0, 5)], stop_reasons=()
    )
    task = CommandSession(runner)
    with display_read_results(lambda _: None):
        rows = list(task.run(["apps|windows@0"]))
        assert all(r["ok"] for r in rows)
        computer.list_windows.assert_called_with(app_name="日历")
        assert not _one_receipt(task, "open 15")["ok"]
        app.close_window.return_value = action()
        assert [r["op"] for r in task.run(["close@0"]) if r["ok"]] == ["close", "observe"]
        app.close_window.assert_called_once_with(10)
