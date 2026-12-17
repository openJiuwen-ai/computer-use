# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Independent object writes may share their last observation, never an input or receipt."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import setup
from computer_use import ComputerUseError
from computer_use.native.contracts import Binding
from computer_use.session.events import listen_to_actions
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation import CapturedTextDocument, lazy_observation
from computer_use.session.observation_data import retain_observation_data
from computer_use.session.results import result_receipt


@pytest.fixture
def editor():
    controller, app = setup()
    controller.transport.retain_session = lambda _: nullcontext()
    controller.reader.directory.scoped_surfaces = AsyncMock(return_value=app._instance.directory)
    events = []
    receipts = []

    def element(number, key):
        member = WindowIdentity.of(app._instance.members[key])
        app._instance.refs[str(number)] = {
            "binding": Binding("session", member.instance, member.window, member.surface, f"field-{number}"),
            "window_identity": member,
            "scope_kind": "window",
            "container": False,
        }
        return app.element(number)

    def write(*args, **kwargs):
        events.append("input")
        return {"status": "dispatched", "target": f"field {len(receipts)}", "detail": "Sent once."}

    def read(*args, **kwargs):
        events.append("read")
        view = lazy_observation(CapturedTextDocument(f"Observed after {len(receipts)} inputs"))
        retain_observation_data(view, (), (), directory=app._instance.directory)
        return view

    controller.interfaces.read = AsyncMock(side_effect=read)
    controller.engine.execute = AsyncMock(side_effect=write)
    with listen_to_actions(receipts.append):
        yield SimpleNamespace(
            app=app,
            controller=controller,
            events=events,
            receipts=receipts,
            first=element(1, "a"),
            second=element(2, "a"),
            other=element(3, "b"),
        )


def test_default_keeps_each_observation(editor):
    one = editor.first.type_text("a")
    two = editor.second.click()
    assert editor.events == ["input", "read", "input", "read"]
    assert one.observation.text == "Observed after 1 inputs"
    assert two.observation.text == "Observed after 2 inputs"


def test_batch_returns_every_receipt_and_its_last_automatic_read(editor):
    with editor.app.batch() as batch:
        one = editor.first.type_text("a")
        two = editor.second.click()
        assert [result_receipt(r) for r in (one, two)] == editor.receipts
        assert one.observation_status == "not_requested"
        assert one.observation is None
    assert editor.events == ["input", "input", "read"]
    assert batch.last_result.observation.text == "Observed after 2 inputs"
    assert result_receipt(batch.last_result) is editor.receipts[-1] is result_receipt(two)
    assert len(editor.receipts) == 2


@pytest.mark.parametrize("fault", ["script", "invalid", "refused"])
def test_exception_returns_prefix_evidence_without_repeating_any_action(editor, fault):
    with pytest.raises((ValueError, ComputerUseError)), editor.app.batch() as batch:
        editor.first.type_text("a")
        editor.second.click()
        if fault == "script":
            raise ValueError("script stopped here")
        if fault == "invalid":
            editor.first.type_text(None)
        else:
            editor.controller.engine.execute.side_effect = ComputerUseError(
                {"code": "input_unavailable", "detail": "disabled", "effect": "none", "target": "button"},
            )
            editor.first.click()
    assert editor.events == ["input", "input", "read"]
    assert len(editor.receipts) == 2
    assert result_receipt(batch.last_result) is editor.receipts[-1]
    assert batch.last_result.observation.text == "Observed after 2 inputs"


def test_crossing_windows_and_explicit_reads_keep_their_position(editor):
    with editor.app.batch() as batch:
        editor.first.click()
        editor.other.click()
        editor.app.read()
        editor.second.click()
    assert editor.events == ["input", "read", "input", "read", "read", "input", "read"]
    assert batch.last_result.observation.text == "Observed after 3 inputs"
    assert len(editor.receipts) == 3


def test_use_result_inside_batch_finishes_only_that_read(editor):
    with editor.app.batch() as batch:
        first = editor.first.type_text("a")
        assert batch.last_result.observation.text == "Observed after 1 inputs"
        assert result_receipt(batch.last_result) is result_receipt(first)
        assert editor.events == ["input", "read"]
        editor.second.click()
    assert editor.events == ["input", "read", "input", "read"]
    assert batch.last_result.observation.text == "Observed after 2 inputs"


def test_read_failure_does_not_hide_script_failure_or_dispatched_receipt(editor):
    editor.controller.interfaces.read.side_effect = RuntimeError("observation unavailable")
    with pytest.raises(ValueError, match="intentional"), editor.app.batch() as batch:
        editor.first.click()
        raise ValueError("intentional")
    assert editor.events == ["input"]
    assert batch.last_result.observation_status == "unavailable"
    assert "observation unavailable" in batch.last_result.observation_error.detail
    assert result_receipt(batch.last_result) is editor.receipts[0]


def test_restarted_driver_cannot_answer_for_previous_action(editor):
    with editor.app.batch() as batch:
        editor.first.click()
        editor.controller.transport.session_identity = (2, "session")
    assert batch.last_result.observation_error.session_usable is False
    assert editor.events == ["input"]
    assert len(editor.receipts) == 1


def test_uncertain_second_input_owns_its_read_suffix(editor):
    error = ComputerUseError(
        {"code": "input_unavailable", "target": "button", "detail": "Interrupted", "effect": "possible"}
    )
    with pytest.raises(ComputerUseError) as caught, editor.app.batch() as batch:
        editor.first.type_text("a")
        editor.controller.engine.execute.side_effect = error
        editor.second.click()
    assert caught.value is error
    assert caught.value.observation is not None
    assert editor.events == ["input", "read"]
    assert len(editor.receipts) == 1
    assert batch.last_result.observation_status == "not_requested"


def test_only_explicitly_scoped_steps_share_a_read(editor):
    with editor.app.batch() as outer:
        editor.first.click()
        with editor.app.batch() as inner:
            editor.second.click()
        assert inner.last_result.observation.text == "Observed after 2 inputs"
        assert outer.last_result.observation.text == "Observed after 1 inputs"
    with editor.app.batch() as empty:
        pass
    assert empty.last_result is None
    assert editor.events == ["input", "read", "input", "read"]


def test_cancellation_never_replays_or_starts_a_new_read(editor):
    import asyncio

    with pytest.raises(asyncio.CancelledError), editor.app.batch() as batch:
        editor.first.click()
        raise asyncio.CancelledError
    assert len(editor.receipts) == 1
    assert editor.events == ["input"]
    assert batch.last_result.observation_status == "not_requested"
    assert editor.first.click().observation_status == "available"


def test_layout_watcher_stays_with_final_read_without_forcing_an_intermediate_capture(editor):
    baseline = {"application": "app", "session": "session", "token": "1"}

    def send(*args, **kwargs):
        editor.events.append("input")
        return {
            "status": "dispatched",
            "target": "Express",
            "detail": "Pressed once.",
            "observeWindowLayout": True,
            "appChangeInputBaseline": baseline,
            "appChangeBaseline": baseline,
        }

    editor.controller.engine.execute.side_effect = send
    with editor.app.batch() as batch:
        editor.first.click()
        editor.second.click()
    assert editor.events == ["input", "input", "read"]
    assert editor.controller.interfaces.read.call_args.kwargs["related"].changes.baseline is baseline
    assert batch.last_result.observation.text == "Observed after 2 inputs"


def test_late_receipt_display_error_cannot_relabel_a_previous_read(editor):
    def fail_second(receipt):
        if len(editor.receipts) == 2:
            raise RuntimeError("output limit")

    with (
        listen_to_actions(fail_second),
        pytest.raises(RuntimeError, match="output limit"),
        editor.app.batch() as batch,
    ):
        editor.first.type_text("a")
        editor.second.click()
    assert editor.events == ["input", "input"]
    assert result_receipt(batch.last_result) is editor.receipts[1]
    assert batch.last_result.observation_status == "not_requested"


def test_cancellation_after_acceptance_retains_newest_receipt_and_starts_no_read(editor):
    import asyncio

    def interrupt(*args, **kwargs):
        editor.events.append("input")
        error = asyncio.CancelledError()
        error.action_receipt = {"status": "dispatched", "target": "field 2", "detail": "Sent once."}
        raise error

    with pytest.raises(asyncio.CancelledError) as cancelled, editor.app.batch() as batch:
        editor.first.click()
        editor.controller.engine.execute.side_effect = interrupt
        editor.second.click()
    assert editor.events == ["input", "input"]
    assert len(editor.receipts) == 2
    assert result_receipt(batch.last_result) is cancelled.value.action_receipt
    assert editor.receipts[1] is cancelled.value.action_receipt
    assert editor.receipts[1]["scope_cleanup"] == "unknown"
    assert batch.last_result.observation_status == "not_requested"


def test_keyboard_interrupt_does_not_start_a_new_read(editor):
    with pytest.raises(KeyboardInterrupt), editor.app.batch() as batch:
        editor.first.click()
        raise KeyboardInterrupt
    assert editor.events == ["input"]
    assert result_receipt(batch.last_result) is editor.receipts[0]


@pytest.mark.parametrize("fails_to_read", [False, True])
def test_cleanup_failure_keeps_its_own_observation_and_reports_a_gap_only_once(editor, monkeypatch, fails_to_read):
    from computer_use.session import events

    def fail_cleanup(*args, **kwargs):
        editor.events.append("input")
        error = ComputerUseError(
            {"code": "input_unavailable", "target": "second", "detail": "Interrupted", "effect": "possible"},
        )
        error.action_receipt = {"status": "dispatched", "target": "field 2", "detail": "Sent once."}
        error.scope_cleanup = "unknown"
        raise error

    gaps = []
    monkeypatch.setattr(events, "action_observation_completed", gaps.append)
    if fails_to_read:
        editor.controller.interfaces.read.side_effect = RuntimeError("Window gone")
    with pytest.raises(ComputerUseError) as caught, editor.app.batch() as batch:
        editor.first.click()
        editor.controller.engine.execute.side_effect = fail_cleanup
        editor.second.click()

    error = caught.value
    assert editor.events == (["input", "input"] if fails_to_read else ["input", "input", "read"])
    assert result_receipt(batch.last_result) is error.action_receipt
    assert error.action_receipt["scope_cleanup"] == "unknown"
    assert batch.last_result.observation_status == error.observation_status
    assert batch.last_result.observation is error.observation
    assert batch.last_result.observation_error is error.observation_error
    assert gaps == ([error] if fails_to_read else [])


@pytest.mark.parametrize("inspect", [False, True])
def test_late_foreground_cleanup_loss_keeps_accepted_receipt_and_captured_observation(editor, inspect):
    from computer_use.native.foreground_return import current_return

    def foreground_click(*args, **kwargs):
        owner = current_return.get()
        owner.operation = "deferred-foreground"
        owner.session = editor.controller.transport.session_identity
        editor.events.append("input")
        return {"status": "dispatched", "target": "foreground field", "detail": "Click sent."}

    editor.controller.transport.close = lambda: None
    editor.controller.port.finish_foreground_return = AsyncMock(
        side_effect=RuntimeError("Lost foreground acknowledgement"),
    )
    seen = []
    with pytest.raises(ComputerUseError) as caught, editor.app.batch() as batch:
        editor.first.click()
        editor.controller.engine.execute.side_effect = foreground_click
        # A receipt listener can inspect progress before the cleanup error
        # reaches the caller. It cannot consume the captured observation.
        with listen_to_actions(lambda _: seen.append(batch.last_result)) if inspect else nullcontext():
            editor.second.click()

    if inspect:
        assert len(seen) == 1 and seen[0].observation is caught.value.observation
    assert caught.value.scope_cleanup == "unknown"
    assert len(editor.receipts) == 2
    assert editor.events == ["input", "input", "read"]
    assert batch.last_result.observation is caught.value.observation
    assert batch.last_result.observation_status == "available"
    assert batch.last_result.target == caught.value.action_receipt["target"]
    assert result_receipt(batch.last_result) is editor.receipts[1]
    assert editor.receipts[1]["scope_cleanup"] == "unknown"
    assert caught.value.action_receipt["scope_cleanup"] == "unknown"


@pytest.mark.parametrize("refused", [False, True])
def test_cancel_during_error_exit_stops_before_script_recovery(editor, refused):
    import asyncio

    from computer_use.client.execution import ExecutionCancellation, execution_scope

    cancellation = ExecutionCancellation()

    async def interrupt(*args, **kwargs):
        editor.events.append("read")
        asyncio.get_running_loop().call_soon(cancellation.cancel)
        await asyncio.Future()

    editor.controller.interfaces.read.side_effect = interrupt
    original = (
        ComputerUseError({"code": "input_unavailable", "target": "field", "effect": "none", "detail": "Disabled"})
        if refused
        else ValueError("Script halted")
    )
    with execution_scope(editor.app._executor, cancellation), pytest.raises(asyncio.CancelledError) as stopped:
        try:
            with editor.app.batch() as group:
                first = editor.first.click()
                if refused:
                    editor.controller.engine.execute.side_effect = original
                    editor.second.click()
                raise original
        except Exception:
            editor.events.append("script resumed")
            raise
    assert stopped.value.__cause__ is original
    assert editor.events == ["input", "read"]
    assert len(editor.receipts) == 1
    assert result_receipt(group.last_result) is result_receipt(first)
    assert group.last_result.observation_status == "not_requested"


@pytest.mark.parametrize("shared_executor", [False, True])
@pytest.mark.parametrize("next_action", ["read", "write"])
def test_another_computer_cannot_move_a_pending_read_past_its_own_work(editor, shared_executor, next_action):
    from computer_use.client.execution import execution_scope

    scope = execution_scope(editor.app._executor) if shared_executor else nullcontext()
    with scope:
        controller, other = setup()
        assert (other._executor is editor.app._executor) is shared_executor
        controller.transport.retain_session = lambda _: nullcontext()
        controller.reader.directory.scoped_surfaces = AsyncMock(return_value=other._instance.directory)
        other._instance.refs.update(editor.app._instance.refs)
        field = other.element(1)

        def write(*args, **kwargs):
            editor.events.append("other input")
            return {"status": "dispatched", "target": "new document", "detail": "Sent once."}

        def read(*args, **kwargs):
            editor.events.append("other read")
            return lazy_observation(CapturedTextDocument("Other view"))

        controller.interfaces.read = AsyncMock(side_effect=read)
        controller.engine.execute = AsyncMock(side_effect=write)
        with editor.app.batch() as group:
            first = editor.first.click()
            if next_action == "read":
                other.read()
            else:
                field.click()
        expected = ["input", "read"]
        if next_action == "write":
            expected.append("other input")
        assert editor.events == [*expected, "other read"]
        assert result_receipt(group.last_result) is result_receipt(first)
        assert group.last_result.observation.text == "Observed after 1 inputs"


def test_batch_on_wrapped_app_keeps_original_binding(editor):
    from computer_use import App

    class Document(App):
        pass

    class Form(App):
        pass

    form = Form.from_app(Document.from_app(editor.app))
    first, second = form.element(1), form.element(2)
    with form.batch() as group:
        first.type_text("Hello")
        last = second.click()
    assert editor.events == ["input", "input", "read"]
    assert result_receipt(group.last_result) is result_receipt(last)
    assert group.last_result.observation.text == "Observed after 2 inputs"


@pytest.mark.parametrize("step", ["container", "key", "right", "paste", "app", "window"])
def test_last_result_is_the_last_app_write_even_with_its_own_read(editor, step):
    from computer_use import ClickOption

    if step == "app":
        editor.app._instance.input_context = WindowIdentity.of(editor.app._instance.members["a"])
        editor.app._instance.observed.add("a")
    if step == "container":
        # An AX group may accept a click but does not share automatic reads.
        editor.second._snapshot["container"] = True
    action = {
        "container": editor.second.click,
        "key": lambda: editor.second.press_key("Return"),
        "right": lambda: editor.second.click(ClickOption(button="right")),
        "paste": lambda: editor.second.paste("next"),
        "app": lambda: editor.app.press_key("Return"),
        "window": lambda: editor.app.press_key("Return", window=0),
    }[step]

    with editor.app.batch() as group:
        editor.first.type_text("a")
        last = action()
        assert group.last_result is last
    assert editor.events == ["input", "read", "input", "read"]
    assert group.last_result.observation.text == "Observed after 2 inputs"
    assert result_receipt(group.last_result) is editor.receipts[1]


def test_other_app_handle_never_owns_the_batch_result(editor):
    from computer_use.client.computer import App
    from computer_use.native.scopes import RunningApplication
    from computer_use.session.state import AppState

    state = AppState("editor", running=RunningApplication("editor", "Editor", "session"))
    other_app = App(editor.controller, {"selector": "editor", "_nativeState": state}, _internal=True)
    assert other_app._instance is editor.app._instance
    other = other_app.element(2)
    with editor.app.batch() as group:
        first = editor.first.click()
        other.click()
    assert editor.events == ["input", "read", "input", "read"]
    assert result_receipt(group.last_result) is result_receipt(first)
    assert group.last_result.observation.text == "Observed after 1 inputs"


def test_global_target_on_the_same_app_cannot_replace_the_batch_result(editor):
    from computer_use.client.computer import computer_for_controller

    # The Windows bound-click route delegates to the same controller, retaining global intent.
    editor.controller.transport.platform = "windows"
    editor.controller.transport.connect = AsyncMock(return_value={"session": "session"})
    computer = computer_for_controller(editor.controller)
    with editor.app.batch() as group:
        first = editor.first.click()
        computer.click(target=editor.second.target)
    assert editor.events == ["input", "read", "input", "read"]
    assert result_receipt(group.last_result) is result_receipt(first)
    assert group.last_result.observation.text == "Observed after 1 inputs"


def test_nonshared_action_accepted_before_cancellation_keeps_its_receipt(editor):
    import asyncio

    def cancelled(*args, **kwargs):
        editor.events.append("input")
        error = asyncio.CancelledError()
        error.action_receipt = {"status": "dispatched", "target": "second", "detail": "Sent once."}
        raise error

    with pytest.raises(asyncio.CancelledError) as caught, editor.app.batch() as group:
        editor.first.click()
        editor.controller.engine.execute.side_effect = cancelled
        editor.second.press_key("Return")
    assert editor.events == ["input", "read", "input"]
    assert result_receipt(group.last_result) is caught.value.action_receipt
    assert editor.receipts[1] is caught.value.action_receipt
    assert editor.receipts[1]["scope_cleanup"] == "unknown"
    assert group.last_result.observation_status == "not_requested"


@pytest.mark.parametrize(("platform", "view"), [("macos", "tree"), ("windows", "image")])
def test_deferred_read_does_not_borrow_the_next_visual_request(editor, platform, view):
    from computer_use.session.capture_options import visual_text_requested

    profiles = []
    editor.controller.transport.platform = platform
    editor.controller.transport.capabilities = ("nativeVisualText",)
    observe = editor.controller.interfaces.read.side_effect

    def read(*args, **kwargs):
        profiles.append((args[1], visual_text_requested()))
        return observe(*args, **kwargs)

    editor.controller.interfaces.read.side_effect = read
    with editor.app.batch() as group:
        first = editor.first.click()
        editor.app.read(view="image", visual="always")
    assert profiles == [(view, False), ("image", True)]
    assert result_receipt(group.last_result) is result_receipt(first)


def test_close_finishes_read_while_the_original_session_is_still_available(editor):
    from computer_use.client.computer import computer_for_controller

    computer = computer_for_controller(editor.controller)
    editor.controller.transport.close = lambda: editor.events.append("close")
    with editor.app.batch() as group:
        first = editor.first.click()
        computer.close()
    assert editor.events == ["input", "read", "close"]
    assert result_receipt(group.last_result) is result_receipt(first)
    assert group.last_result.observation.text == "Observed after 1 inputs"


def test_independent_script_does_not_replace_its_callers_receipt(editor):
    from computer_use.client.execution import ExecutionCancellation, execution_scope

    with editor.app.batch() as group:
        first = editor.first.click()
        with execution_scope(editor.app._executor, ExecutionCancellation()):
            second = editor.second.click()
    assert editor.events == ["input", "read", "input", "read"]
    assert result_receipt(group.last_result) is result_receipt(first)
    assert group.last_result.observation.text == "Observed after 1 inputs"
    assert second.observation.text == "Observed after 2 inputs"


@pytest.mark.parametrize("cancelled", [False, True])
@pytest.mark.parametrize("copied", [False, True])
def test_suspended_generator_cannot_send_a_deferred_read_into_the_next_script(editor, cancelled, copied):
    import asyncio
    from contextvars import copy_context

    from computer_use.client.execution import ExecutionCancellation, execution_scope

    def steps():
        with editor.app.batch() as group:
            first = editor.first.click()
            yield group, first

    def execute():
        with execution_scope(editor.app._executor, ExecutionCancellation()):
            captured.append(copy_context().run(next, script) if copied else next(script))
            if cancelled:
                raise asyncio.CancelledError

    captured = []
    script = steps()

    async def run():
        # Each call to to_thread has a separate context, as in two tool requests.
        with pytest.raises(asyncio.CancelledError) if cancelled else nullcontext():
            await asyncio.to_thread(execute)
        previous = tuple(editor.events)
        second = await asyncio.to_thread(editor.second.click)
        await asyncio.to_thread(next, script, None)
        return previous, second

    previous, second = asyncio.run(run())
    assert previous == (("input",) if cancelled else ("input", "read"))
    assert editor.events == [*previous, "input", "read"]
    group, first = captured[0]
    assert result_receipt(group.last_result) is result_receipt(first)
    if cancelled:
        assert group.last_result.observation is None
    else:
        assert group.last_result.observation.text == "Observed after 1 inputs"
    assert second.observation.text == "Observed after 2 inputs"


@pytest.mark.parametrize("stop", ["host", "keyboard", "task"])
def test_generator_close_during_cancellation_does_not_start_a_read(editor, stop):
    import asyncio

    from computer_use.client.execution import ExecutionCancellation, execution_scope

    def steps():
        with editor.app.batch() as group:
            yield group, editor.first.click()

    cancellation = ExecutionCancellation()
    with execution_scope(editor.app._executor, cancellation):
        pending = steps()
        group, first = next(pending)
        if stop == "host":
            cancellation.cancel()
            pending.close()
        else:
            reason = KeyboardInterrupt if stop == "keyboard" else asyncio.CancelledError
            with pytest.raises(reason):
                try:
                    raise reason
                finally:
                    pending.close()
    assert editor.events == ["input"]
    assert result_receipt(group.last_result) is result_receipt(first)
    assert group.last_result.observation_status == "not_requested"


def test_worker_can_participate_in_its_callers_explicit_batch(editor):
    import asyncio

    async def run():
        with editor.app.batch() as group:
            await asyncio.to_thread(editor.first.click)
            second = await asyncio.to_thread(editor.second.click)
        assert result_receipt(group.last_result) is result_receipt(second)

    asyncio.run(run())
    assert editor.events == ["input", "input", "read"]


def test_explicit_text_checks_use_new_facts_while_cursors_keep_their_capture(editor, monkeypatch):
    from computer_use.interaction.read.acquisition.reader import CapturedField
    from computer_use.interaction.read.element.agent import AgentElementReadPipeline

    async def collect(self, owner, snapshot, *, max_nodes, text_page):
        assert max_nodes == 1 and text_page
        editor.events.append("text")
        status = f"Saved #{len(editor.receipts)}"
        return None, {"text": CapturedField("session", value=status)}

    monkeypatch.setattr(AgentElementReadPipeline, "collect", collect)
    with editor.app.batch() as group:
        editor.first.click()
        prefix = editor.second.read_text(length=5)
        assert prefix.text == "Saved"
        editor.first.click()
        assert editor.second.read_text(cursor=prefix.next).text == " #1"
        assert editor.second.read_text().text == "Saved #2"
    assert editor.events == ["input", "read", "text", "input", "read", "text"]
    assert group.last_result.observation.text == "Observed after 2 inputs"


def test_decorated_function_uses_an_independent_batch_per_invocation(editor):
    @editor.app.batch()
    def edit():
        editor.first.click()
        editor.second.click()

    edit()
    edit()
    assert editor.events == ["input", "input", "read"] * 2
    assert len(editor.receipts) == 4


@pytest.mark.parametrize("boundary", ["write", "read", "close", "parent", "script"])
def test_suspended_child_batch_finishes_before_the_callers_next_boundary(editor, boundary):
    import asyncio

    from computer_use.client.computer import computer_for_controller
    from computer_use.client.execution import execution_scope

    def steps():
        with editor.app.batch() as group:
            yield group, editor.first.click()

    async def child():
        return next(script)

    script = steps()
    with execution_scope(editor.app._executor):
        with editor.app.batch() if boundary == "parent" else nullcontext():
            group, first = asyncio.run(child())
            if boundary == "write":
                editor.second.click()
            elif boundary == "read":
                editor.app.read()
            elif boundary == "close":
                editor.controller.transport.close = lambda: editor.events.append("close")
                computer_for_controller(editor.controller).close()
        if boundary == "parent":
            assert editor.events == ["input", "read"]
    expected = {"read": ["read"], "write": ["input", "read"], "close": ["close"]}.get(boundary, [])
    assert editor.events == ["input", "read", *expected]
    assert result_receipt(group.last_result) is result_receipt(first)
    assert group.last_result.observation.text == "Observed after 1 inputs"
    script.close()


@pytest.mark.parametrize("next_step", ["result", "failure", "write", "cancel", "cancel_write", "cancel_read", "close"])
def test_batch_joins_an_in_flight_observation_only_once(editor, monkeypatch, next_step):
    import asyncio
    import threading

    from computer_use.client.computer import computer_for_controller

    executor = editor.app._executor
    started = threading.Event()
    resume_caller = threading.Event()
    release = asyncio.Event()
    capture = editor.controller.interfaces.read.side_effect
    original_run = executor.run

    async def held_read(*args, **kwargs):
        if not started.is_set():
            started.set()
            await asyncio.wait_for(release.wait(), timeout=3)
            if next_step == "failure":
                raise RuntimeError("provider unavailable")
            if next_step == "cancel_read":
                raise asyncio.CancelledError
        return capture(*args, **kwargs)

    def read_on_worker(factory):
        result = original_run(factory)
        # The worker thread may resume after another caller completed an input.
        assert resume_caller.wait(3)
        return result

    def competing_call(factory):
        # Once the second SDK call reaches the same session, let the first
        # capture complete. No polling interval determines the ordering.
        async def invoke():
            loop = asyncio.get_running_loop()
            if next_step in ("cancel", "cancel_write"):
                loop.call_soon(asyncio.current_task().cancel)
            loop.call_soon(release.set)
            return await factory()

        return original_run(invoke)

    editor.controller.interfaces.read.side_effect = held_read
    computer = computer_for_controller(editor.controller)
    editor.controller.transport.close = lambda: editor.events.append("close")

    async def run():
        with editor.app.batch() as group:
            first = editor.first.click()
            with monkeypatch.context() as patch:
                patch.setattr(executor, "run", read_on_worker)
                owner = asyncio.create_task(asyncio.to_thread(lambda: group.last_result))
                assert await asyncio.to_thread(started.wait, 2)
            try:
                with monkeypatch.context() as patch:
                    patch.setattr(executor, "run", competing_call)
                    if next_step == "write":
                        second = editor.second.click()
                    elif next_step == "close":
                        computer.close()
                    elif next_step in ("cancel", "cancel_write"):
                        with pytest.raises(asyncio.CancelledError):
                            if next_step == "cancel_write":
                                editor.second.click()
                            else:
                                _ = group.last_result
                    else:
                        observed = group.last_result
            finally:
                resume_caller.set()
                if not executor.loop.is_closed():
                    executor.loop.call_soon_threadsafe(release.set)
                if next_step == "cancel_read":
                    with pytest.raises(asyncio.CancelledError):
                        await owner
                    joined = observed
                else:
                    joined = await owner
            assert result_receipt(joined) is result_receipt(first)
            if next_step in ("result", "failure"):
                assert observed is joined
            if next_step == "cancel_read":
                assert joined is first and joined.observation_status == "not_requested"
            elif next_step == "failure":
                assert joined.observation_status == "unavailable"
                assert "provider unavailable" in joined.observation_error.detail
            else:
                assert joined.observation.text == "Observed after 1 inputs"
        if next_step == "write":
            assert result_receipt(group.last_result) is result_receipt(second)
            assert group.last_result.observation.text == "Observed after 2 inputs"
        else:
            assert group.last_result is joined

    asyncio.run(run())
    assert editor.controller.interfaces.read.await_count == (2 if next_step == "write" else 1)
    assert editor.events.count("input") == (2 if next_step == "write" else 1)
    if next_step == "close":
        assert editor.events == ["input", "read", "close"]


def test_batch_observation_callback_cannot_wait_for_itself_across_caller_loops(editor):
    import asyncio

    capture = editor.controller.interfaces.read.side_effect
    nested = []

    async def read(*args, **kwargs):
        nested.append(group.last_result)
        nested.append(await asyncio.wait_for(asyncio.to_thread(lambda: group.last_result), timeout=2))
        return capture(*args, **kwargs)

    editor.controller.interfaces.read.side_effect = read
    with editor.app.batch() as group:
        for index in (1, 2):
            first = asyncio.run(asyncio.to_thread(editor.first.click))
            result = asyncio.run(asyncio.to_thread(lambda: group.last_result))
            assert result.observation.text == f"Observed after {index} inputs"
            assert nested[-2] is nested[-1] is first
    assert editor.events == ["input", "read", "input", "read"]


def test_fixed_app_insert_can_share_the_following_independent_element_read(editor):
    with editor.app.batch() as group:
        first = editor.app.type_text("湖", window=0)
        saved = editor.second.click()
    assert editor.events == ["input", "input", "read"]
    assert first.observation_status == "not_requested" and first.observation is None
    assert [result_receipt(first), result_receipt(saved)] == editor.receipts
    assert result_receipt(group.last_result) is editor.receipts[1]
    assert group.last_result.observation.text == "Observed after 2 inputs"


@pytest.mark.parametrize("boundary", ["immediate", "implicit", "read", "previous", "other", "failed"])
def test_window_insert_still_publishes_dependent_reads_and_failure_evidence(editor, boundary):
    from compat_application_fixtures import ref

    app = editor.app
    window = ref(app, "a")
    if boundary == "immediate":
        result = app.type_text("湖", window=window)
        assert editor.events == ["input", "read"]
        assert result.observation.text == "Observed after 1 inputs"
        return
    if boundary == "implicit":
        app._instance.input_context = WindowIdentity.of(app._instance.members["a"])
        app._instance.observed.add("a")
        window = None
    with app.batch() as group:
        if boundary == "previous":
            editor.first.click()
        result = app.type_text("湖", window=window)
        if boundary == "implicit":
            assert result.observation.text == "Observed after 1 inputs"
        if boundary == "read":
            assert group.last_result.observation.text == "Observed after 1 inputs"
        if boundary == "failed":
            editor.controller.engine.execute.side_effect = ComputerUseError(
                {"code": "input_unavailable", "detail": "disabled", "effect": "none", "target": "button"},
            )
            with pytest.raises(ComputerUseError):
                editor.second.click()
        elif boundary != "previous":
            (editor.other if boundary == "other" else editor.second).click()
    if boundary == "failed":
        assert editor.events == ["input", "read"]
        assert result_receipt(group.last_result) is result_receipt(result)
    else:
        assert editor.events == ["input", "read", "input", "read"]
    assert result_receipt(group.last_result) is editor.receipts[-1]


def test_app_window_insert_routed_to_its_delivered_child_keeps_own_read(editor):
    from compat_application_fixtures import directory, surface
    from computer_use.interaction.query.instances.scope import adopt
    from computer_use.session.interfaces import DeliveredWindowContext, LookupContext

    facts = directory(surface("a"), surface("b"), surface("modal", parent="a"))
    adopt(editor.controller, editor.app, facts)
    editor.controller.reader.directory.scoped_surfaces.return_value = facts
    root, _, child = map(WindowIdentity.of, facts["surfaces"])
    original = editor.controller.interfaces.read.side_effect

    def read(*args, **kwargs):
        if len(editor.receipts) == 1:
            # The click opened a child. Its observation selects the next receiver.
            editor.app._instance.window_contexts[root] = DeliveredWindowContext(child, LookupContext(child), 1)
        return original(*args, **kwargs)

    editor.controller.interfaces.read.side_effect = read
    with editor.app.batch() as group:
        editor.first.click()
        assert editor.events == ["input"]
        inserted = editor.app.type_text("湖", window=0)
        assert editor.controller.engine.execute.call_args.args[1].root_window == "modal"
        assert inserted.observation.text == "Observed after 2 inputs"
        editor.second.click()
    assert editor.events == ["input", "read", "input", "read", "input", "read"]
    assert result_receipt(group.last_result) is editor.receipts[2]


@pytest.mark.parametrize("window", [None, 0])
def test_inline_number_and_saved_state_keep_a_single_read_until_explicit_confirmation(editor, native_read, window):
    from compat_read_fixtures import element, scalar, snapshot

    async def capture(binding, **options):
        editor.events.append("check")
        checked = bool(editor.receipts)
        root = element(binding.node, "AXCheckBox", "Express confirmed #7314" if checked else "Express")
        root["properties"].append({"key": ["macos.ax", "AXValue"], "value": scalar(int(checked))})
        return snapshot(binding, nodes=[root])

    editor.controller.reader.reader.read = capture
    initial = editor.second.read()
    with editor.app.batch() as group:
        first = editor.app.element(1, window=window).type_text("Lake", replace=True)
        checkbox = editor.app.element(2, window=window)
        assert checkbox.state_in(initial).toggle == "off"
        second = checkbox.click()
        current = checkbox.read(until_text="confirmed #7314", timeout_ms=500)

    assert editor.events == ["check", "input", "input", "read", "check"]
    assert [result_receipt(first), result_receipt(second)] == editor.receipts
    assert result_receipt(group.last_result) is result_receipt(second)
    assert group.last_result.observation.text == "Observed after 2 inputs"
    assert checkbox.state_in(initial).toggle == "off" and checkbox.state_in(current).toggle == "on"
    with pytest.raises(ComputerUseError):
        editor.other.state_in(current)


@pytest.mark.parametrize("selector", ["name", "foreign", "unknown", "wrong_window", "retired"])
def test_only_retained_local_numbers_can_cross_the_pending_read(editor, selector):
    from computer_use.native.contracts import Knowledge
    from computer_use.session.interfaces import WindowEvidence, WindowLifetime

    with editor.app.batch() as group:
        first = editor.first.click()
        if selector == "name":
            async def lookup(*args, **kwargs):
                editor.events.append("lookup")
                return editor.second._snapshot

            editor.controller.interfaces.element = lookup
            editor.app.element("Express")
        elif selector == "foreign":
            editor.app.element(3)
        elif selector == "unknown":
            with pytest.raises(ComputerUseError):
                editor.app.element(999)
        elif selector == "wrong_window":
            with pytest.raises(ComputerUseError):
                editor.app.element(2, window=1)
        else:
            identity = editor.second._snapshot["window_identity"]
            editor.app._instance.evidence[identity] = WindowEvidence(identity, Knowledge.NO, WindowLifetime.RETIRED)
            editor.app.element(2)
        assert editor.events == ["input", "read"] + (["lookup"] if selector == "name" else [])
    assert result_receipt(group.last_result) is result_receipt(first)


@pytest.mark.parametrize("phase", ["read", "reply", "queue", "results", "cancel", "refused"])
def test_a_batch_step_that_published_a_read_still_owns_its_input(editor, monkeypatch, phase):
    import asyncio
    import threading

    executor = editor.app._executor
    original = executor.run
    dispatch = editor.controller.engine.execute.side_effect
    capture = editor.controller.interfaces.read.side_effect
    reached, resume = threading.Event(), threading.Event()
    release = asyncio.Event()
    reads = []
    at_reply = phase in ("reply", "results")

    async def hold():
        reached.set()
        await asyncio.wait_for(release.wait(), timeout=3)

    async def read(*args, **kwargs):
        reads.append(kwargs["related"].original_window.window)
        if not at_reply and len(reads) == 1:
            await hold()
        return capture(*args, **kwargs)

    async def send(intent, target, **kwargs):
        if at_reply and len(editor.receipts) == 1:
            await hold()
        # Allow other queued workers to run before the native reply.
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        if phase == "refused" and target == editor.other._snapshot["binding"]:
            raise ComputerUseError({"code": "input_unavailable", "target": "b", "effect": "none", "detail": "Disabled"})
        return dispatch(intent, target, **kwargs)

    def worker(queued=None):
        def run(factory):
            async def invoke():
                if queued is not None:
                    queued.set()
                else:
                    if phase == "cancel":
                        asyncio.get_running_loop().call_soon(asyncio.current_task().cancel)
                    asyncio.get_running_loop().call_soon(release.set)
                async with asyncio.timeout(4):
                    return await factory()

            result = original(invoke)
            if queued is not None:
                # The next input may have already completed by the time our
                # caller sees a result from this specific observation.
                assert resume.wait(3)
            return result

        return run

    editor.controller.interfaces.read.side_effect = read
    editor.controller.engine.execute.side_effect = send

    async def run():
        with editor.app.batch() as group:
            editor.first.click()
            target = editor.second if phase == "results" else editor.other
            tasks = [asyncio.create_task(asyncio.to_thread(target.click))]
            assert await asyncio.to_thread(reached.wait, 2)
            try:
                with monkeypatch.context() as patch:
                    for _ in range({"queue": 1, "results": 2}.get(phase, 0)):
                        queued = threading.Event()
                        patch.setattr(executor, "run", worker(queued))
                        call = editor.other.click if phase == "queue" else lambda: group.last_result
                        task = asyncio.create_task(asyncio.to_thread(call))
                        # A result that returned without entering the executor also counts.
                        task.add_done_callback(lambda _, signal=queued: signal.set())
                        tasks.append(task)
                        assert await asyncio.to_thread(queued.wait, 2)
                    patch.setattr(executor, "run", worker())
                    with pytest.raises(asyncio.CancelledError) if phase == "cancel" else nullcontext():
                        editor.second.click()
            finally:
                resume.set()
                executor.loop.call_soon_threadsafe(release.set)
                results = await asyncio.gather(*tasks, return_exceptions=True)
        if phase == "refused":
            assert isinstance(results[0], ComputerUseError)
        else:
            assert not any(isinstance(r, BaseException) for r in results), results
            assert result_receipt(results[0]) is editor.receipts[1]
        if phase == "queue":
            assert result_receipt(results[1]) is editor.receipts[2]
        if phase == "results":
            assert results[1] is results[2] and result_receipt(results[1]) is editor.receipts[1]
            assert results[1].observation_status == "available"
        assert result_receipt(group.last_result) is editor.receipts[-1]
        assert len(editor.receipts) == {"queue": 4, "cancel": 2, "refused": 2}.get(phase, 3)
        expected = {"cancel": ["a", "b"], "refused": ["a", "a"], "results": ["a", "a"]}
        assert reads == expected.get(phase, ["a", "b", "a"])

    asyncio.run(run())


@pytest.mark.parametrize("step", ["other_handle", "window", "display_error", "cancelled"])
def test_in_flight_write_keeps_its_app_when_the_batch_exits(editor, step):
    import asyncio
    import threading

    from computer_use.client.computer import App
    from computer_use.native.scopes import RunningApplication
    from computer_use.session.state import AppState

    dispatched = threading.Event()
    release = asyncio.Event()
    send = editor.controller.engine.execute.side_effect

    async def delayed_reply(*args, **kwargs):
        receipt = send(*args, **kwargs)
        dispatched.set()
        await asyncio.wait_for(release.wait(), timeout=3)
        return receipt

    def present(receipt):
        if step == "display_error":
            raise RuntimeError("output limit")
        if step == "cancelled":
            raise asyncio.CancelledError

    state = AppState("editor", running=RunningApplication("editor", "Editor", "session"))
    other = App(editor.controller, {"selector": "editor", "_nativeState": state}, _internal=True)
    other_element = other.element(2)

    async def run():
        with editor.app.batch() as group:
            first = editor.first.click()
            editor.controller.engine.execute.side_effect = delayed_reply
            with listen_to_actions(present):
                call = other_element.click if step == "other_handle" else lambda: editor.app.type_text("a", window=0)
                worker = asyncio.create_task(asyncio.to_thread(call))
                assert await asyncio.to_thread(dispatched.wait, 2)
        # Only the native reply is late. The worker has already sent the input.
        editor.app._executor.loop.call_soon_threadsafe(release.set)
        failure = {"display_error": RuntimeError, "cancelled": asyncio.CancelledError}.get(step)
        with pytest.raises(failure) if failure else nullcontext():
            await worker
        assert len(editor.receipts) == 2
        expected = result_receipt(first) if step == "other_handle" else editor.receipts[1]
        assert result_receipt(group.last_result) is expected
        assert editor.events == ["input", "read", "input"] + ([] if failure else ["read"])

    asyncio.run(run())
