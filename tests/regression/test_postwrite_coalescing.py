# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Independent object writes may share their last observation, never an input or receipt."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from compat_application_fixtures import setup
from computer_use import ComputerUseError
from computer_use.client.execution import execution_scope
from computer_use.interaction.write.request import observation as write_observation
from computer_use.native.contracts import Binding
from computer_use.session.events import listen_to_actions
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation import CapturedTextDocument, lazy_observation
from computer_use.session.observation_data import retain_observation_data
from computer_use.session.results import result_receipt


def test_cleanup_loss_is_not_swallowed_by_an_unrelated_exception_handler(monkeypatch):
    from computer_use.interaction.agent.observations import _Script, observation_scope

    def failed_release(self):
        raise RuntimeError("unconfirmed click return")

    monkeypatch.setattr(_Script, "close", failed_release)
    try:
        raise ValueError("caught outside the script")
    except ValueError:
        with pytest.raises(RuntimeError, match="unconfirmed click return"), observation_scope():
            pass
    with pytest.raises(ValueError, match="actual script failure") as error, observation_scope():
        raise ValueError("actual script failure")
    assert any("unconfirmed click return" in note for note in error.value.__notes__)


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


def test_no_public_batch_interface(editor):
    assert not hasattr(editor.app, "batch")


@pytest.mark.parametrize("mode", ["bound", "windows", "legacy", "other-platform"])
def test_native_retained_element_uses_admission_not_a_preliminary_catalogue(editor, mode):
    controller = editor.controller
    if mode != "legacy":
        controller.transport.capabilities = ("nativeRetainedInputScopeV1",)
    if mode == "other-platform":
        controller.transport.platform = "linux"
    if mode == "windows":
        controller.transport.platform = "windows"
        editor.app._instance.directory["platform"] = "windows"
    with execution_scope(editor.app._executor):
        first = editor.first.click()
        last = editor.second.type_text("123")
    assert first.status == last.status == "dispatched"
    assert editor.events == ["input", "input", "read"]
    assert [call.args[1].node for call in controller.engine.execute.await_args_list] == ["field-1", "field-2"]
    assert controller.reader.directory.scoped_surfaces.await_count == (0 if mode in ("bound", "windows") else 2)


@pytest.mark.parametrize("mode", ["automatic", "explicit", "inspect", "legacy", "cross-window", "failed"])
def test_windows_script_settles_each_desktop_owner_but_shares_the_last_capture(editor, mode):
    from computer_use.native.contracts import Cleanup
    from computer_use.native.foreground_return import ForegroundReturnReceipt, current_return

    controller = editor.controller
    controller.transport.platform = editor.app._instance.directory["platform"] = "windows"
    controller.transport.capabilities = ("nativePostwriteForegroundReturn",)
    if mode != "legacy":
        controller.transport.capabilities += ("nativeVisualResponseV1",)
    active = set()

    def execute(intent, target, **kwargs):
        assert not active
        editor.events.append("input")
        if mode == "failed" and target.node == "field-2":
            raise ComputerUseError({"code": "stale_target", "detail": "gone", "target": "control", "effect": "none"})
        owner = current_return.get()
        owner.operation, owner.session = target.node, controller.transport.session_identity
        owner.separate_cleanup = True
        active.add(target.node)
        return {"status": "dispatched", "target": "field", "detail": "sent"}

    def finish(operation, timeout_ms):
        assert timeout_ms > 0
        active.remove(operation)
        editor.events.append("return " + operation)
        return ForegroundReturnReceipt(None, (), Cleanup.COMPLETE)

    controller.port.finish_foreground_return = AsyncMock(side_effect=finish)
    controller.engine.execute.side_effect = execute
    with execution_scope(editor.app._executor):
        one = editor.first.click()
        assert one.status == "dispatched"
        if mode == "inspect":
            assert one.observation is not None
        if mode == "failed":
            with pytest.raises(ComputerUseError, match="gone"):
                editor.second.type_text("abc")
        else:
            two = (editor.other if mode == "cross-window" else editor.second).type_text("abc")
            if mode == "explicit":
                view = editor.app.read(view="both", full=True)
    assert not active
    if mode == "failed":
        assert one.observation is not None and len(editor.receipts) == 1
        assert editor.events == ["input", "return field-1", "input", "read"]
        return
    assert two.status == "dispatched" and two.observation is not None and len(editor.receipts) == 2
    if mode == "explicit":
        assert two.observation is view
    if mode in ("inspect", "legacy", "cross-window"):
        assert editor.events == ["input", "read", "return field-1", "input", "read", "return field-" + (
            "3" if mode == "cross-window" else "2"
        )]
        assert one.observation is not None
    else:
        assert one.observation is None
        assert editor.events == ["input", "return field-1", "input", "read", "return field-2"]


@pytest.mark.parametrize("mode", ["shared", "ordinary", "legacy", "mac"])
def test_only_postwrite_windows_directory_requests_the_native_rendering_barrier(editor, mode):
    from computer_use.native.queries import write_result_observation
    from computer_use.protocol.execution import decode_inspect_query

    conn, port = editor.controller.transport, editor.controller.port
    conn.platform = "macos" if mode == "mac" else "windows"
    conn.capabilities = ("nativeDirectory",) + (() if mode == "legacy" else ("nativeVisualResponseV1",))
    conn.request = AsyncMock(return_value=dict(editor.app._instance.directory, platform=conn.platform))
    target = Binding("session", None, None, None)
    port._operations["read"] = (conn.session_identity, target)
    query = {"kind": "surfaces", "application": "editor"}

    async def collect():
        with write_result_observation() if mode != "ordinary" else nullcontext():
            return await port.directory("read", target, query, 1500)

    editor.app._executor.run(collect)
    sent = conn.request.await_args.args[1]["query"]
    assert sent == (dict(query, settleVisualInput=True) if mode == "shared" else query)
    assert "settleVisualInput" not in query
    assert decode_inspect_query(sent) == sent


@pytest.mark.parametrize("failure", ["blocked_by_modal", "stale_target"])
def test_native_retained_element_preserves_live_admission_failure(editor, failure):
    editor.controller.transport.capabilities = ("nativeRetainedInputScopeV1",)
    editor.controller.engine.execute.side_effect = ComputerUseError({
        "code": failure, "effect": "none", "detail": "Receiver changed.", "target": "bound element",
    })
    with pytest.raises(ComputerUseError) as caught:
        editor.first.click()
    assert caught.value.code == failure
    editor.controller.engine.execute.assert_awaited_once()
    assert editor.controller.engine.execute.await_args.args[1].node == "field-1"
    editor.controller.reader.directory.scoped_surfaces.assert_not_awaited()


def test_script_receipts_do_not_force_a_capture_or_borrow_a_future_frame(editor):
    with execution_scope(editor.app._executor):
        first = editor.first.type_text("a")
        assert first.status == "dispatched" and first["detail"] == "Sent once."
        assert first.impact is None and result_receipt(first) is editor.receipts[0]
        last = editor.second.click()
        assert first.observation_status == "not_requested" and first.observation is None
        assert editor.events == ["input", "input"]
    assert editor.events == ["input", "input", "read"]
    assert last.observation.text == "Observed after 2 inputs"
    assert last.observation is last["observation"]
    assert first.observation is None and first.choices == ()


@pytest.mark.parametrize("window", [None, 0])
@pytest.mark.parametrize("view", ["tree", "both"])
def test_script_explicit_read_covers_final_key_and_reuses_no_old_frame(editor, view, window):
    app = editor.app
    with execution_scope(app._executor):
        steps = [app.press_key(key, window=0) for key in ("Tab", "Right", "Right", "Left")]
        assert all(step.status == "dispatched" for step in steps)
        assert editor.events == ["input"] * 4
        frame = app.read(window=window, view=view, full=True)
        assert steps[-1].observation is frame
        assert steps[-1].observation_status == "available"
        assert [result_receipt(step) for step in steps] == editor.receipts
        assert all(step.observation is None for step in steps[:-1])
    assert editor.events == ["input"] * 4 + ["read"]
    call = editor.controller.interfaces.read.call_args
    assert call.kwargs["explicit_read"] and call.args[1:3] == (view, True)
    assert call.kwargs["related"].original.root_window == "a"


@pytest.mark.parametrize("field", ["observation", "observation_status", "observation_error", "window_lifecycle", "choices"])
def test_reading_an_observation_field_pins_that_moment(editor, field):
    with execution_scope(editor.app._executor):
        step = editor.first.click()
        assert editor.events == ["input"]
        assert step[field] is getattr(step, field)
        assert editor.events == ["input", "read"]
        first = step.observation
        explicit = editor.app.read()
        assert first is not explicit
        assert step.observation is first
    assert editor.events == ["input", "read", "read"]


@pytest.mark.parametrize("supplement", [True, False])
def test_script_read_failure_preserves_prefix_and_explicit_error(editor, supplement):
    error = TimeoutError("explicit view unavailable")
    capture = editor.controller.interfaces.read.side_effect
    evidence = []

    def read(*args, **kwargs):
        if kwargs.get("explicit_read"):
            if supplement:
                evidence.append(capture())
                kwargs["on_related"](evidence[0])
            editor.events.append("explicit failure")
            raise error
        return capture(*args, **kwargs)

    editor.controller.interfaces.read.side_effect = read
    with pytest.raises(TimeoutError) as failed, execution_scope(editor.app._executor):
        step = editor.first.click()
        editor.app.read(view="image")
    assert failed.value.args == error.args
    assert step.status == "dispatched" and result_receipt(step) is editor.receipts[0]
    assert len(editor.receipts) == 1
    assert step.observation.text == "Observed after 1 inputs"
    if supplement:
        assert step.observation is evidence[0]
        assert editor.events == ["input", "read", "explicit failure"]
    else:
        assert editor.events == ["input", "explicit failure", "read"]


@pytest.mark.parametrize("code", ["stale_target", "observation_incomplete", "blocked_by_modal"])
def test_rejected_followup_and_accepted_prefix_share_one_current_view(editor, code):
    error = ComputerUseError({"code": code, "detail": "expired", "effect": "none", "target": "button"})
    with pytest.raises(ComputerUseError) as caught, execution_scope(editor.app._executor):
        first = editor.first.type_text("one")
        editor.controller.engine.execute.side_effect = error
        editor.second.click()
    assert caught.value is error
    assert result_receipt(first) is editor.receipts[0]
    assert error.observation_status == first.observation_status == "available"
    assert first.observation is error.observation
    assert editor.events == ["input", "read"]


def test_verified_input_keeps_its_proof_and_shares_the_fresh_observation(editor):
    send = editor.controller.engine.execute.side_effect

    def edit(*args, **kwargs):
        receipt = send(*args, **kwargs)
        receipt.update(status="verified", impact={"attempts": ({"dispatch": "dispatched", "preparation_only": False},)})
        return receipt

    with execution_scope(editor.app._executor):
        previous = editor.first.click()
        editor.controller.engine.execute.side_effect = edit
        result = editor.second.type_text("LakeX", replace=True)
        assert result.status == "verified" and previous.observation is None
        assert editor.events == ["input", "input"]
        explicit = editor.app.read(window=0, full=True)
    assert editor.events == ["input", "input", "read"]
    assert result.observation is explicit and result_receipt(result) is editor.receipts[-1]


def test_verified_noop_cannot_discard_the_preceding_accepted_write(editor):
    with execution_scope(editor.app._executor):
        previous = editor.first.click()
        editor.controller.engine.execute.side_effect = None
        editor.controller.engine.execute.return_value = {
            "target": "field", "status": "verified", "detail": "already correct",
            "impact": {"attempts": ({"dispatch": "notDispatched", "preparation_only": False},)},
        }
        result = editor.second.type_text("unchanged", replace=True)
        assert result.status == "verified"
    assert editor.events == ["input", "read"]
    assert result.observation is previous.observation and result.observation is not None


def test_standalone_sync_calls_keep_each_observation(editor):
    one = editor.first.type_text("a")
    two = editor.second.click()
    assert editor.events == ["input", "read", "input", "read"]
    assert one.observation.text == "Observed after 1 inputs"
    assert two.observation.text == "Observed after 2 inputs"



@pytest.mark.parametrize("fault", ["script", "invalid", "refused"])
def test_exception_returns_prefix_evidence_without_repeating_any_action(editor, fault):
    with pytest.raises((ValueError, ComputerUseError)), execution_scope(editor.app._executor):
        editor.first.type_text("a")
        last = editor.second.click()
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
    assert result_receipt(last) is editor.receipts[-1]
    assert last.observation.text == "Observed after 2 inputs"


def test_crossing_windows_and_explicit_reads_keep_their_position(editor):
    with execution_scope(editor.app._executor):
        first = editor.first.click()
        other = editor.other.click()
        frame = editor.app.read()
        last = editor.second.click()
    assert editor.events == ["input", "read", "input", "read", "input", "read"]
    assert first.observation.text == "Observed after 1 inputs"
    assert other.observation is frame and frame.text == "Observed after 2 inputs"
    assert last.observation.text == "Observed after 3 inputs"
    assert len(editor.receipts) == 3


def test_use_result_inside_script_finishes_only_that_read(editor):
    with execution_scope(editor.app._executor):
        first = editor.first.type_text("a")
        assert first.observation.text == "Observed after 1 inputs"
        assert result_receipt(first) is editor.receipts[0]
        assert editor.events == ["input", "read"]
        last = editor.second.click()
    assert editor.events == ["input", "read", "input", "read"]
    assert last.observation.text == "Observed after 2 inputs"


def test_read_failure_does_not_hide_script_failure_or_dispatched_receipt(editor):
    editor.controller.interfaces.read.side_effect = RuntimeError("observation unavailable")
    with pytest.raises(ValueError, match="intentional"), execution_scope(editor.app._executor):
        last = editor.first.click()
        raise ValueError("intentional")
    assert editor.events == ["input"]
    assert last.observation_status == "unavailable"
    assert "observation unavailable" in last.observation_error.detail
    assert result_receipt(last) is editor.receipts[0]


def test_restarted_driver_cannot_answer_for_previous_action(editor):
    with execution_scope(editor.app._executor):
        last = editor.first.click()
        editor.controller.transport.session_identity = (2, "session")
    assert last.observation_error.session_usable is False
    assert editor.events == ["input"]
    assert len(editor.receipts) == 1


def test_uncertain_second_input_owns_its_read_suffix(editor):
    error = ComputerUseError(
        {"code": "input_unavailable", "target": "button", "detail": "Interrupted", "effect": "possible"}
    )
    with pytest.raises(ComputerUseError) as caught, execution_scope(editor.app._executor):
        last = editor.first.type_text("a")
        editor.controller.engine.execute.side_effect = error
        editor.second.click()
    assert caught.value is error
    assert caught.value.observation is not None
    assert editor.events == ["input", "read"]
    assert len(editor.receipts) == 1
    assert last.observation_status == "not_requested"


def test_nested_script_boundary_settles_its_parent_only_once(editor):
    with execution_scope(editor.app._executor):
        outer = editor.first.click()
        with execution_scope(editor.app._executor):
            inner = editor.second.click()
        assert inner.observation.text == "Observed after 2 inputs"
        assert outer.observation.text == "Observed after 1 inputs"
    assert editor.events == ["input", "read", "input", "read"]


def test_cancellation_never_replays_or_starts_a_new_read(editor):
    import asyncio

    with pytest.raises(asyncio.CancelledError), execution_scope(editor.app._executor):
        last = editor.first.click()
        raise asyncio.CancelledError
    assert len(editor.receipts) == 1
    assert editor.events == ["input"]
    assert last.observation_status == "not_requested"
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
    with execution_scope(editor.app._executor):
        editor.first.click()
        last = editor.second.click()
    assert editor.events == ["input", "input", "read"]
    assert editor.controller.interfaces.read.call_args.kwargs["related"].changes.baseline is baseline
    assert last.observation.text == "Observed after 2 inputs"


@pytest.mark.parametrize("status", ["verified", "dispatched"])
@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("elapsed", [0.1, 2.0])
def test_paste_shares_one_final_window_check_for_a_later_sheet(editor, monkeypatch, status, explicit, elapsed):
    monkeypatch.setattr("computer_use.interaction.read.views.changes.monotonic", lambda: 10.0)
    baseline = {"application": "app", "session": "session", "token": "1"}
    editor.controller.transport.capabilities = ("nativeResponseCatalogueV1",)
    send = editor.controller.engine.execute.side_effect

    def paste(*args, **kwargs):
        receipt = send(*args, **kwargs)
        receipt.update(
            status=status, observeWindowLayout=True, appChangeBaseline=baseline, pasteStarted=10.0 - elapsed,
            impact={"attempts": ({"dispatch": "dispatched", "preparation_only": False},)},
        )
        return receipt

    editor.controller.engine.execute.side_effect = paste
    with execution_scope(editor.app._executor):
        first = editor.first.paste("A")
        second = editor.second.paste("B")
        assert editor.events == ["input", "input"]
        if explicit:
            editor.app.read(window=0, full=True)
    assert editor.events == ["input", "input", "read"]
    assert first.status == second.status == status
    for result in (first, second):
        assert not {"pasteStarted", "observeWindowLayout", "appChangeBaseline"}.intersection(result_receipt(result))
    changes = editor.controller.interfaces.read.call_args.kwargs["related"].changes
    assert changes.baseline is baseline
    assert changes.response_watched
    assert changes.response.collecting_early() == (elapsed < 1.5)


def test_paste_without_early_handoff_does_not_add_another_response_interval(editor):
    editor.controller.transport.capabilities = ("nativeResponseCatalogueV1",)
    with execution_scope(editor.app._executor):
        editor.first.paste("A")
    assert editor.events == ["input", "read"]
    changes = editor.controller.interfaces.read.call_args.kwargs["related"].changes
    assert changes is None or changes.response is None


def test_a_later_copy_ends_the_paste_lease_but_keeps_the_initial_ui_response(editor, monkeypatch):
    monkeypatch.setattr("computer_use.interaction.read.views.changes.monotonic", lambda: 10.0)
    editor.controller.transport.capabilities = ("nativeResponseCatalogueV1",)
    send = editor.controller.engine.execute.side_effect

    def paste(*args, **kwargs):
        receipt = send(*args, **kwargs)
        receipt.update(
            observeWindowLayout=True,
            impact={"attempts": ({"dispatch": "dispatched", "actual": {"clipboard_restoration": "ownershipLost"}},)},
        )
        return receipt

    editor.controller.engine.execute.side_effect = paste
    with execution_scope(editor.app._executor):
        editor.first.paste("A")
    assert editor.events == ["input", "read"]
    response = editor.controller.interfaces.read.call_args.kwargs["related"].changes.response
    assert response.collecting_early()
    assert response.layout_until is None


def test_late_receipt_display_error_cannot_relabel_a_previous_read(editor):
    def fail_second(receipt):
        if len(editor.receipts) == 2:
            raise RuntimeError("output limit")

    with (
        listen_to_actions(fail_second),
        pytest.raises(RuntimeError, match="output limit"),
        execution_scope(editor.app._executor),
    ):
        last = editor.first.type_text("a")
        editor.second.click()
    assert editor.events == ["input", "input"]
    assert len(editor.receipts) == 2 and result_receipt(last) is editor.receipts[0]
    assert last.observation_status == "not_requested"


def test_cancellation_after_acceptance_retains_newest_receipt_and_starts_no_read(editor):
    import asyncio

    def interrupt(*args, **kwargs):
        editor.events.append("input")
        error = asyncio.CancelledError()
        error.action_receipt = {"status": "dispatched", "target": "field 2", "detail": "Sent once."}
        raise error

    with pytest.raises(asyncio.CancelledError) as cancelled, execution_scope(editor.app._executor):
        last = editor.first.click()
        editor.controller.engine.execute.side_effect = interrupt
        editor.second.click()
    assert editor.events == ["input", "input"]
    assert len(editor.receipts) == 2
    assert result_receipt(last) is editor.receipts[0]
    assert editor.receipts[1] is cancelled.value.action_receipt
    assert editor.receipts[1]["scope_cleanup"] == "unknown"
    assert last.observation_status == "not_requested"


def test_keyboard_interrupt_does_not_start_a_new_read(editor):
    with pytest.raises(KeyboardInterrupt), execution_scope(editor.app._executor):
        last = editor.first.click()
        raise KeyboardInterrupt
    assert editor.events == ["input"]
    assert result_receipt(last) is editor.receipts[0]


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
    with pytest.raises(ComputerUseError) as caught, execution_scope(editor.app._executor):
        editor.first.click()
        editor.controller.engine.execute.side_effect = fail_cleanup
        editor.second.click()

    error = caught.value
    assert editor.events == (["input", "input"] if fails_to_read else ["input", "input", "read"])
    assert error.action_receipt["status"] == "dispatched"
    assert error.action_receipt["scope_cleanup"] == "unknown"
    assert error.observation_status == ("unavailable" if fails_to_read else "available")
    assert (error.observation is None) == fails_to_read
    assert (error.observation_error is not None) == fails_to_read
    assert gaps == ([error] if fails_to_read else [])


@pytest.mark.parametrize("mode", ["changed", "unchanged", "detached", "unknown", "missing"])
def test_click_uses_only_confirmed_toggle_progress_to_shorten_the_watcher(editor, monkeypatch, mode):
    from computer_use.interaction.read.views.changes import PostwriteChanges
    from computer_use.interaction.read.views.related import RelatedRead
    from computer_use.interaction.write.request.foreground_return import watch_foreground_return

    def snapshot(node, value):
        return SimpleNamespace(
            session="session", roots=(node,),
            capture=SimpleNamespace(control_states=lambda key: {"checked": value} if key == node else None),
        )

    editor.controller.transport.capabilities = ("nativeAppChangeEvents",)
    binding = editor.app._instance.refs["1"]["binding"]
    before = snapshot(binding.node, "off")
    probe = AsyncMock(return_value=snapshot("other" if mode == "detached" else binding.node, {
        "unknown": None, "unchanged": "off",
    }.get(mode, "on")))
    if mode == "missing":
        probe.side_effect = ComputerUseError({
            "code": "stale_target", "detail": "the control disappeared", "effect": "none", "target": "control",
        })
    monkeypatch.setattr(editor.controller.reader.reader, "read", probe)
    watch = AsyncMock(return_value=())
    monkeypatch.setattr(PostwriteChanges, "watch_click", watch)
    changes = PostwriteChanges({"token": "start"}, before)
    related = RelatedRead(
        binding, tuple(map(WindowIdentity.of, editor.app._instance.directory["surfaces"])), changes=changes,
    )

    async def run():
        from computer_use.session.operations import operation_budget
        with operation_budget():
            return await watch_foreground_return(editor.controller, editor.app, related)

    settled = editor.app._executor.run(run)
    assert settled is not None
    assert watch.await_count == (0 if mode == "changed" else 1)
    assert probe.await_count == 1
    assert probe.await_args.args == (binding,)
    assert probe.await_args.kwargs["max_nodes"] == 1


@pytest.mark.parametrize("mode", ["values", "late_window", "silent", "unsupported", "cancel", "late_selection"])
@pytest.mark.parametrize("overlap", [False, True])
def test_click_keeps_foreground_ownership_through_settling_not_through_next_input(editor, monkeypatch, mode, overlap):
    import asyncio
    from contextlib import asynccontextmanager

    from computer_use.native.contracts import Cleanup
    from computer_use.native.foreground_return import ForegroundReturnReceipt, current_return

    port = editor.controller.port
    editor.controller.transport.capabilities = ("nativeAppChangeEvents",)
    if overlap:
        editor.controller.transport.capabilities += ("nativePostwriteForegroundReturn", "nativeResponseCatalogueV1")
    opened = mode in ("late_window", "late_selection")
    epoch = {"session": "session", "application": "editor", "incarnation": "process", "token": "process:7"}

    @asynccontextmanager
    async def read_token(*_, **kwargs):
        yield SimpleNamespace(token="leased", target=None, remaining=lambda: 900)

    async def changes(token, target, app, timeout, *, after, delay_ms):
        if opened and after == "process:11":
            editor.events.append("presentation")
            return {**epoch, "token": "process:11", "reason": "timeout", "events": []}
        assert (token, app, after) == ("leased", "editor", "process:7")
        assert 0 < delay_ms <= 400
        editor.events.append("watch")
        if mode == "cancel":
            raise asyncio.CancelledError
        if mode == "unsupported":
            raise ComputerUseError({"code": "unsupported", "target": "watch", "detail": "No observer", "effect": "none"})
        if mode == "silent":
            return dict(**epoch, reason="timeout", events=[])
        # Showing the window can itself produce the first value or selection
        # event. Its workspace switch may still be in progress at this point.
        events = ["AXSelectedTextChanged", "AXFocusedUIElementChanged"] if mode == "late_selection" else ["AXValueChanged"]
        return {**epoch, "token": "process:9", "reason": "event", "events": events, "elapsedMs": 165 if opened else 0}

    def click(*args, **kwargs):
        owner = current_return.get()
        owner.operation, owner.session = "deferred-foreground", editor.controller.transport.session_identity
        editor.events.append("input")
        return {
            "status": "dispatched", "target": "ordinary", "detail": "clicked",
            "appChangeBaseline": {**epoch, "token": "process:1"}, "appChangeInputBaseline": epoch,
        }

    def finish(*args, **kwargs):
        editor.events.append("returned")
        return ForegroundReturnReceipt(None, (), Cleanup.COMPLETE)

    monkeypatch.setattr(port.calls, "operation", read_token)
    if opened:
        from compat_application_fixtures import directory, surface

        facts = directory(surface("a"), surface("b"), surface("new"))
        facts["appChange"] = {**epoch, "token": "process:11"}
        editor.controller.reader.directory.scoped_surfaces.return_value = facts
    port.app_changes = changes
    port.finish_foreground_return = AsyncMock(side_effect=finish)
    editor.controller.engine.execute.side_effect = click
    with (
        listen_to_actions(lambda receipt: editor.events.append("receipt")),
        pytest.raises(asyncio.CancelledError) if mode == "cancel" else nullcontext(),
        execution_scope(editor.app._executor),
    ):
        first = editor.first.click()
        assert first.status == "dispatched" and first.detail == "clicked"
        assert editor.events[-2:] == ["returned", "receipt"]
        assert result_receipt(first) is editor.receipts[0]
        explicit = editor.app.read(full=True)
    assert len(editor.receipts) == 1
    assert editor.events.count("input") == editor.events.count("returned") == 1
    if mode == "cancel":
        assert editor.events == ["input", "watch", "returned", "receipt"]
    elif mode == "unsupported":
        assert editor.events.index("watch") < editor.events.index("returned")
        assert first.observation_status == "available"
    else:
        pending = ["presentation"] if opened else []
        assert editor.events == ["input", "watch", *pending, "returned", "receipt", "read"]
        assert first.observation is explicit


@pytest.mark.parametrize("mode", [
    "explicit", "automatic", "write", "impact", "failed", "idle", "cancel",
    "host_cancel", "cancel_during_read", "return_lost", "idle_failure", "finish_budget", "return_lost_after_read",
    "legacy_driver", "slow_input", "impact_after_read", "shutdown", "idle_shutdown", "idle_cancel",
    "late_focus", "window_focus", "unknown_timing", "image",
])
def test_focus_only_click_overlaps_the_required_capture_and_keeps_its_original_owner(editor, monkeypatch, mode):
    import asyncio
    import threading
    from contextlib import asynccontextmanager

    from computer_use.client.execution import ExecutionCancellation
    from computer_use.native.contracts import Cleanup
    from computer_use.native.foreground_return import ForegroundReturnReceipt, current_return
    from computer_use.session.operations import current_operation_budget

    port = editor.controller.port
    editor.controller.transport.capabilities = ("nativeAppChangeEvents", "nativePostwriteForegroundReturn")
    if mode != "legacy_driver":
        editor.controller.transport.capabilities += ("nativeResponseCatalogueV1",)
    editor.controller.transport.close = lambda: None
    epoch = {"session": "session", "application": "editor", "incarnation": "process", "token": "process:7"}
    cancellation = ExecutionCancellation()
    returned = threading.Event()
    original = editor.controller.interfaces.read.side_effect

    @asynccontextmanager
    async def read_token(*_, **kwargs):
        yield SimpleNamespace(token="leased", target=None, remaining=lambda: 900)

    async def changes(token, target, app, timeout, *, after, delay_ms):
        editor.events.append("focus" if after == epoch["token"] else "wait")
        if after != epoch["token"]:
            return {**epoch, "token": "process:8", "reason": "timeout", "events": []}
        event = "AXFocusedWindowChanged" if mode == "window_focus" else "AXFocusedUIElementChanged"
        timing = {} if mode == "unknown_timing" else {"elapsedMs": 165 if mode == "late_focus" else 0}
        return {**epoch, "token": "process:8", "reason": "event", "events": [event], **timing}

    def click(*args, **kwargs):
        owner = current_return.get()
        if owner is not None:
            owner.operation, owner.session = "deferred-foreground", editor.controller.transport.session_identity
            budget = current_operation_budget()
            budget.target_deadline = budget._clock() + 0.180
            if mode == "finish_budget":
                budget.deadline = budget._clock() + 1.5
            if mode == "slow_input":
                budget.target_deadline = budget._clock() - 0.02
        editor.events.append("input")
        return {
            "status": "dispatched", "target": "ordinary", "detail": "sent once",
            "appChangeBaseline": epoch, "appChangeInputBaseline": epoch,
        }

    async def read(*args, **kwargs):
        if mode == "cancel":
            raise asyncio.CancelledError
        if mode == "cancel_during_read":
            cancellation.cancel()
            await asyncio.sleep(1)
        if mode == "failed":
            raise RuntimeError("failed explicit read")
        return original(*args, **kwargs)

    def finish(operation, *args):
        assert operation == "deferred-foreground"
        editor.events.append("returned")
        returned.set()
        if mode in {"return_lost", "idle_failure", "return_lost_after_read"}:
            raise RuntimeError("lost foreground return")
        return ForegroundReturnReceipt(None, (), Cleanup.COMPLETE)

    monkeypatch.setattr(port.calls, "operation", read_token)
    port.app_changes = changes
    port.finish_foreground_return = AsyncMock(side_effect=finish)
    editor.controller.engine.execute.side_effect = click
    editor.controller.interfaces.read.side_effect = read
    failure = {
        "failed": RuntimeError, "cancel": asyncio.CancelledError, "cancel_during_read": asyncio.CancelledError,
        "return_lost": ComputerUseError, "idle_failure": ComputerUseError, "return_lost_after_read": ComputerUseError,
    }.get(mode)
    with (
        pytest.raises(failure) if failure else nullcontext() as caught,
        execution_scope(editor.app._executor, cancellation),
    ):
        first = editor.first.click()
        assert first.status == "dispatched" and result_receipt(first) is editor.receipts[0]
        if mode in ("legacy_driver", "late_focus", "window_focus", "unknown_timing"):
            assert editor.events == ["input", "focus", "wait", "returned"]
        elif mode == "slow_input":
            assert editor.events in (["input"], ["input", "returned"])
        else:
            assert editor.events == ["input", "focus"]
        if mode in (
            "explicit", "cancel", "failed", "cancel_during_read", "return_lost_after_read", "legacy_driver",
            "slow_input", "impact_after_read",
        ):
            explicit = editor.app.read(full=True)
            assert first.observation is explicit
            if mode == "impact_after_read":
                assert first.impact is None and returned.is_set()
        elif mode == "image":
            editor.app.read(view="image")
            assert editor.events == ["input", "focus", "read", "returned"]
        elif mode == "write":
            assert editor.second.type_text("next").status == "dispatched"
            assert editor.events == ["input", "focus", "returned", "input"]
        elif mode == "impact":
            assert first.impact is None and returned.is_set()
        elif mode == "host_cancel":
            cancellation.cancel()
        elif mode in ("shutdown", "idle_shutdown", "idle_cancel"):
            if mode != "shutdown":
                assert returned.wait(timeout=1)
            if mode == "idle_cancel":
                cancellation.cancel()
            else:
                editor.app._executor.close()
        elif mode in ("idle", "idle_failure"):
            assert returned.wait(timeout=1)
            assert editor.events == ["input", "focus", "returned"]
    if mode in ("host_cancel", "cancel_during_read", "shutdown", "idle_shutdown", "idle_cancel"):
        assert editor.events == ["input", "focus", "returned"]
        assert not port.calls.retired
    if mode in ("return_lost", "idle_failure", "return_lost_after_read"):
        assert caught.value.scope_cleanup == "unknown"
        assert caught.value.action_receipt.status == "dispatched"
        assert caught.value.effect == "possible"
        if mode != "idle_failure":
            assert caught.value.observation.text == "Observed after 1 inputs"
            assert caught.value.observation_status == "available"
    if mode in ("legacy_driver", "slow_input"):
        assert editor.events.count("read") == 1
    if mode == "finish_budget":
        assert 0 < port.finish_foreground_return.await_args.args[1] <= 1500
    assert len(editor.receipts) == (2 if mode == "write" else 1)
    assert editor.events.count("returned") == port.finish_foreground_return.await_count == 1
    if mode in ("explicit", "automatic"):
        assert editor.events == ["input", "focus", "read", "returned"]


@pytest.mark.parametrize("suffix", ["idle", "impact", "reading", "short_budget", "short_target"])
def test_capture_reserve_is_not_the_end_of_click_protection(monkeypatch, suffix):
    """A 225 ms popup may switch desktops after the first 210 ms read allowance."""
    import asyncio

    from computer_use.interaction.agent import observations
    from computer_use.interaction.read.views import changes

    async def run():
        events = []
        clock = [10.0]
        hard = 260 if suffix == "short_budget" else None
        soft = 175 if suffix == "short_target" else 420
        budget = SimpleNamespace(target_available_ms=lambda: min(soft, hard or soft), available_ms=lambda: hard)
        monkeypatch.setattr(changes, "current_operation_budget", lambda: budget)
        monkeypatch.setattr(changes, "monotonic", lambda: clock[0])
        monkeypatch.setattr(observations, "monotonic", lambda: clock[0])

        async def delay(seconds):
            # Execute the idle alarm without relying on the machine's load.
            clock[0] += seconds

        monkeypatch.setattr(changes, "sleep", delay)
        monkeypatch.setattr(observations, "asyncio", SimpleNamespace(
            Lock=asyncio.Lock, sleep=delay, create_task=asyncio.create_task, shield=asyncio.shield,
        ))
        controller = SimpleNamespace(port=SimpleNamespace(capabilities=(
            "nativePostwriteForegroundReturn", "nativeResponseCatalogueV1",
        )))
        response = changes.InputResponse.protected(controller, clock[0])
        executor = SimpleNamespace(register_foreground_return=lambda _: None, forget_foreground_return=lambda _: None)
        queue = observations.ScriptObservations(controller, executor)
        queue.pending = SimpleNamespace(
            related=SimpleNamespace(changes=SimpleNamespace(response=response)), receipt={}, outcome=None,
        )

        async def finish(outcome, primary):
            events.append(round(clock[0] - 10, 3))

        result = SimpleNamespace(seal_impact=lambda: None, on_impact=lambda *_: None)
        queue.protect(result, finish)
        if suffix == "idle":
            await queue._response.timer
        else:
            if suffix in ("reading", "short_target"):
                await response.settle()
                assert clock[0] == pytest.approx(10 + min(0.4, soft / 1000))
                queue.pending.outcome = object()
            await queue._finish_response()
        expected = {"short_budget": 0.13, "short_target": 0.175}
        assert events == [expected.get(suffix, 0.4)]

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["key", "new_sheet", "restored", "unknown", "timeout", "another_write", "read"])
def test_click_presentation_shares_only_live_unchanged_followup_evidence(editor, monkeypatch, mode):
    from contextlib import asynccontextmanager

    from compat_application_fixtures import directory, surface
    from computer_use.interaction.query.instances.scope import adopt, sample_directory
    from computer_use.native.contracts import Cleanup, Knowledge, NativeImpact
    from computer_use.native.foreground_return import ForegroundReturnReceipt, current_return
    from computer_use.session.interfaces import DeliveredWindowContext, LookupContext

    controller, app = editor.controller, editor.app
    controller.transport.capabilities = (
        "nativeAppChangeEvents", "nativePostwriteForegroundReturn", "nativeResponseCatalogueV1",
        "nativeRetainedInputScopeV1", "nativeWindowScope", "nativeKeyboardIntents",
    )
    port = controller.port
    epoch = {"session": "session", "application": "editor", "incarnation": "process", "token": "process:7"}
    root = WindowIdentity.of(app._instance.members["a"])
    app._instance.window_contexts[root] = DeliveredWindowContext(root, LookupContext(root), 1)
    facts = directory(surface("a"), surface("b"))
    facts["appChange"] = dict(epoch, token="process:10")
    if mode == "new_sheet":
        facts["surfaces"].append(dict(surface("child", parent="a"), modal=True))
        facts["focusedWindow"] = "child"

    @asynccontextmanager
    async def read_token(*_, **kwargs):
        yield SimpleNamespace(token="leased", target=None, remaining=lambda: 900)

    async def changes(*args, after, delay_ms, **kwargs):
        if after == epoch["token"]:
            return {
                **epoch, "token": "process:8", "reason": "event",
                "events": ["AXSelectedTextChanged", "AXFocusedUIElementChanged"], "elapsedMs": 0,
            }
        assert 0 < delay_ms <= 400 and after == "process:10"
        editor.events.append("presentation")
        return {**facts["appChange"], "reason": "timeout", "events": []}

    def click(*args, **kwargs):
        editor.events.append("input")
        owner = current_return.get()
        if owner is not None:
            owner.operation, owner.session = "deferred-foreground", controller.transport.session_identity
        return {
            "status": "dispatched", "target": "field", "detail": "sent once",
            "appChangeBaseline": epoch, "appChangeInputBaseline": epoch,
        }

    def finish(*args):
        editor.events.append("return")
        changed = {"restored": Knowledge.YES, "unknown": Knowledge.UNKNOWN}.get(mode, Knowledge.NO)
        impact = NativeImpact("complete", (), changed, "notUsed", foreground_restoration=(
            "restored" if mode == "restored" else "notNeeded"
        ))
        return ForegroundReturnReceipt(impact, (), Cleanup.COMPLETE)

    def live(*args, **kwargs):
        editor.events.append("sample")
        if mode == "timeout":
            raise TimeoutError("optional catalogue timed out")
        return facts

    original = controller.interfaces.read.side_effect

    async def read(*args, **kwargs):
        if mode == "read":
            await sample_directory(controller, app)
        if mode == "new_sheet":
            adopt(controller, app, facts)
            child = WindowIdentity.of(facts["surfaces"][-1])
            app._instance.window_contexts[root] = DeliveredWindowContext(child, LookupContext(child), 2)
        return original(*args, **kwargs)

    monkeypatch.setattr(port.calls, "operation", read_token)
    port.app_changes = changes
    port.finish_foreground_return = AsyncMock(side_effect=finish)
    controller.engine.execute.side_effect = click
    controller.interfaces.read.side_effect = read
    controller.reader.directory.scoped_surfaces.side_effect = live
    with execution_scope(app._executor):
        first = editor.first.click()
        assert first.status == "dispatched"
        if mode == "read":
            assert app.read(full=True) is first.observation
        elif mode == "another_write":
            editor.second.type_text("continue")
        else:
            app.press_key("Return", window=0)
    assert editor.events.count("return") == 1
    if mode == "read":
        assert editor.events == ["input", "sample", "read", "return"]
        return
    assert editor.events.count("input") == 2
    assert editor.events.index("return") < editor.events.index("input", 1)
    if mode == "new_sheet":
        assert editor.events.index("presentation") < editor.events.index("return")
        assert controller.engine.execute.call_args.args[1].root_window == "child"
    else:
        assert editor.events.count("sample") == (2 if mode in ("restored", "unknown") else 1)
        assert controller.engine.execute.call_args.args[1].root_window == "a"


@pytest.mark.parametrize("shutdown", [False, True])
def test_a_lost_foreground_return_does_not_abandon_another_click_or_held_drag(shutdown):
    import asyncio
    from unittest.mock import Mock

    from computer_use.client.execution import SessionExecutor

    async def run():
        executor = SessionExecutor(asyncio.get_running_loop())
        transport = SimpleNamespace(session_identity=(1, "own"), close=Mock(), wait_closed=AsyncMock())
        controller = SimpleNamespace(transport=transport)
        executor.register(controller)
        executor.register_held_drag(controller, "drag")
        failed, other = Mock(), Mock()
        failed.release = AsyncMock(side_effect=RuntimeError("unconfirmed click"))
        other.release = AsyncMock()
        executor.register_foreground_return(failed)
        executor.register_foreground_return(other)
        with pytest.raises(RuntimeError, match="unconfirmed click"):
            if shutdown:
                await executor.aclose()
            else:
                await executor.retire_inputs(None)
        failed.release.assert_awaited_once()
        other.release.assert_awaited_once()
        transport.close.assert_called_once()
        transport.wait_closed.assert_awaited_once()
        assert not executor._held_drags

    asyncio.run(run())


@pytest.mark.parametrize("explicit", [False, True])
def test_selected_item_is_an_optional_projection_not_an_immediate_read(editor, monkeypatch, explicit):
    from computer_use.interaction.write.request import observation

    monkeypatch.setattr(observation, "selection_target", lambda request, *_: request.target)
    with execution_scope(editor.app._executor):
        first = editor.first.click()
        last = editor.second.click()
        assert editor.events == ["input", "input"]
        if explicit:
            requested = editor.app.read(full=True)
            assert last.observation is requested
    assert first.observation_status == "not_requested"
    assert last.observation_status == "available"
    assert editor.events == ["input", "input", "read"]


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
    with pytest.raises(ComputerUseError) as caught, execution_scope(editor.app._executor):
        editor.first.click()
        editor.controller.engine.execute.side_effect = foreground_click
        # A receipt listener can inspect progress before the cleanup error
        # reaches the caller. It cannot consume the captured observation.
        with listen_to_actions(seen.append) if inspect else nullcontext():
            editor.second.click()

    if inspect:
        assert seen == [editor.receipts[1]]
    assert caught.value.scope_cleanup == "unknown"
    assert len(editor.receipts) == 2
    assert editor.events == ["input", "input", "read"]
    assert caught.value.observation.text == "Observed after 1 inputs"
    assert caught.value.observation_status == "available"
    assert editor.receipts[1]["target"] == caught.value.action_receipt["target"]
    assert editor.receipts[1]["scope_cleanup"] == "unknown"
    assert caught.value.action_receipt["scope_cleanup"] == "unknown"


@pytest.mark.parametrize("refused", [False, True])
def test_cancel_during_error_exit_stops_before_script_recovery(editor, refused):
    import asyncio

    from computer_use.client.execution import ExecutionCancellation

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
    with pytest.raises(asyncio.CancelledError) as stopped:
        try:
            with execution_scope(editor.app._executor, cancellation):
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
    assert result_receipt(first) is editor.receipts[0]
    assert first.observation_status == "not_requested"


@pytest.mark.parametrize("shared_executor", [False, True])
@pytest.mark.parametrize("next_action", ["read", "write"])
def test_another_computer_cannot_move_a_pending_read_past_its_own_work(editor, shared_executor, next_action):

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
        with execution_scope(editor.app._executor):
            first = editor.first.click()
            if next_action == "read":
                other.read()
            else:
                field.click()
        expected = ["input", "read"]
        if next_action == "write":
            expected.append("other input")
        assert editor.events == [*expected, "other read"]
        assert result_receipt(first) is editor.receipts[0]
        assert first.observation.text == "Observed after 1 inputs"


def test_script_on_wrapped_app_keeps_original_binding(editor):
    from computer_use import App

    class Document(App):
        pass

    class Form(App):
        pass

    form = Form.from_app(Document.from_app(editor.app))
    first, second = form.element(1), form.element(2)
    with execution_scope(editor.app._executor):
        first.type_text("Hello")
        last = second.click()
    assert editor.events == ["input", "input", "read"]
    assert result_receipt(last) is editor.receipts[1]
    assert last.observation.text == "Observed after 2 inputs"


@pytest.mark.parametrize("step", ["container", "key", "right", "paste", "app", "window"])
def test_final_observation_belongs_to_the_last_accepted_write(editor, step):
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

    with execution_scope(editor.app._executor):
        first = editor.first.type_text("a")
        last = action()
        assert result_receipt(first) is editor.receipts[0]
    if step == "container":
        assert editor.events == ["input", "read", "input", "read"]
        assert first.observation.text == "Observed after 1 inputs"
    else:
        assert editor.events == ["input", "input", "read"]
        assert first.observation is None
    assert last.observation.text == "Observed after 2 inputs"
    assert result_receipt(last) is editor.receipts[1]


def test_other_app_handle_never_owns_another_receipt(editor):
    from computer_use.client.computer import App
    from computer_use.native.scopes import RunningApplication
    from computer_use.session.state import AppState

    state = AppState("editor", running=RunningApplication("editor", "Editor", "session"))
    other_app = App(editor.controller, {"selector": "editor", "_nativeState": state}, _internal=True)
    assert other_app._instance is editor.app._instance
    other = other_app.element(2)
    with execution_scope(editor.app._executor):
        first = editor.first.click()
        other.click()
    assert editor.events == ["input", "read", "input", "read"]
    assert result_receipt(first) is editor.receipts[0]
    assert first.observation.text == "Observed after 1 inputs"


def test_global_target_on_the_same_app_cannot_replace_another_receipt(editor):
    from computer_use.client.computer import computer_for_controller

    # The legacy bound-click route still delegates to this controller. Current
    # Windows drivers use the negotiated global primitive instead.
    editor.controller.transport.platform = "linux"
    editor.controller.transport.connect = AsyncMock(return_value={"session": "session"})
    computer = computer_for_controller(editor.controller)
    with execution_scope(editor.app._executor):
        first = editor.first.click()
        computer.click(target=editor.second.target)
    assert editor.events == ["input", "read", "input", "read"]
    assert result_receipt(first) is editor.receipts[0]
    assert first.observation.text == "Observed after 1 inputs"


def test_windows_global_window_click_follows_the_previous_writes_observation(editor, monkeypatch):
    from computer_use.client.computer import computer_for_controller
    from computer_use.native.contracts import Dispatch, StepResult
    from computer_use.native.transport import encode_target

    controller = editor.controller
    controller.transport.platform = "windows"
    controller.transport.capabilities = ("nativeGlobalInputIntentsV1", "nativeGlobalInput:click", "nativeGlobalWindowClickV1")
    controller.transport.connect = AsyncMock(return_value={"session": "session"})
    monkeypatch.setattr(controller.port.calls, "operation", lambda *a, **k: nullcontext(SimpleNamespace(token="op")))

    async def send(_token, scope, intent, _timeout):
        assert intent.global_input and intent.kind == "click"
        assert intent.parameters["windowPoint"]["target"] == encode_target(editor.second._snapshot["binding"])
        editor.events.append("global")
        return StepResult(scope, Dispatch.DISPATCHED, "Sent once.")

    monkeypatch.setattr(controller.port, "execute_global", send)
    computer = computer_for_controller(controller)
    with execution_scope(editor.app._executor):
        first = editor.first.click()
        second = computer.click(target=editor.second.target)
    assert editor.events == ["input", "read", "global"]
    assert result_receipt(first) is editor.receipts[0]
    assert first.observation.text == "Observed after 1 inputs"
    assert second.status == "dispatched" and second.observation_status == "not_requested"


def test_element_key_accepted_before_cancellation_keeps_its_receipt(editor):
    import asyncio

    def cancelled(*args, **kwargs):
        editor.events.append("input")
        error = asyncio.CancelledError()
        error.action_receipt = {"status": "dispatched", "target": "second", "detail": "Sent once."}
        raise error

    with pytest.raises(asyncio.CancelledError) as caught, execution_scope(editor.app._executor):
        last = editor.first.click()
        editor.controller.engine.execute.side_effect = cancelled
        editor.second.press_key("Return")
    assert editor.events == ["input", "input"]
    assert result_receipt(last) is editor.receipts[0]
    assert editor.receipts[1] is caught.value.action_receipt
    assert editor.receipts[1]["scope_cleanup"] == "unknown"
    assert last.observation_status == "not_requested"


@pytest.mark.parametrize(("platform", "view"), [("macos", "tree"), ("windows", "tree")])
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
    with execution_scope(editor.app._executor):
        first = editor.first.click()
        editor.app.read(view="image", visual="always", window=1)
    assert profiles == [(view, False), ("image", True)]
    assert result_receipt(first) is editor.receipts[0]


def test_close_finishes_read_while_the_original_session_is_still_available(editor):
    from computer_use.client.computer import computer_for_controller

    computer = computer_for_controller(editor.controller)
    editor.controller.transport.close = lambda: editor.events.append("close")
    with execution_scope(editor.app._executor):
        first = editor.first.click()
        computer.close()
    assert editor.events == ["input", "read", "close"]
    assert result_receipt(first) is editor.receipts[0]
    assert first.observation.text == "Observed after 1 inputs"


def test_independent_script_does_not_replace_its_callers_receipt(editor):
    from computer_use.client.execution import ExecutionCancellation

    with execution_scope(editor.app._executor):
        first = editor.first.click()
        with execution_scope(editor.app._executor, ExecutionCancellation()):
            second = editor.second.click()
    assert editor.events == ["input", "read", "input", "read"]
    assert result_receipt(first) is editor.receipts[0]
    assert first.observation.text == "Observed after 1 inputs"
    assert second.observation.text == "Observed after 2 inputs"


@pytest.mark.parametrize("cancelled", [False, True])
@pytest.mark.parametrize("copied", [False, True])
def test_suspended_generator_cannot_send_a_deferred_read_into_the_next_script(editor, cancelled, copied):
    import asyncio
    from contextvars import copy_context

    from computer_use.client.execution import ExecutionCancellation

    def steps():
        yield editor.first.click()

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
    first = captured[0]
    assert result_receipt(first) is editor.receipts[0]
    if cancelled:
        assert first.observation is None
    else:
        assert first.observation.text == "Observed after 1 inputs"
    assert second.observation.text == "Observed after 2 inputs"


@pytest.mark.parametrize("stop", ["host", "keyboard", "task"])
def test_generator_close_during_cancellation_does_not_start_a_read(editor, stop):
    import asyncio

    from computer_use.client.execution import ExecutionCancellation

    def steps():
        yield editor.first.click()

    cancellation = ExecutionCancellation()
    reason = KeyboardInterrupt if stop == "keyboard" else asyncio.CancelledError
    with (
        pytest.raises(reason) if stop != "host" else nullcontext(),
        execution_scope(editor.app._executor, cancellation),
    ):
        pending = steps()
        first = next(pending)
        try:
            if stop == "host":
                cancellation.cancel()
            else:
                raise reason
        finally:
            pending.close()
    assert editor.events == ["input"]
    assert result_receipt(first) is editor.receipts[0]
    assert first.observation_status == "not_requested"


def test_worker_can_participate_in_its_callers_script(editor):
    import asyncio

    async def run():
        with execution_scope(editor.app._executor):
            await asyncio.to_thread(editor.first.click)
            second = await asyncio.to_thread(editor.second.click)
        assert result_receipt(second) is editor.receipts[1]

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
    with execution_scope(editor.app._executor):
        editor.first.click()
        prefix = editor.second.read_text(length=5)
        assert prefix.text == "Saved"
        last = editor.first.click()
        assert editor.second.read_text(cursor=prefix.next).text == " #1"
        assert editor.second.read_text().text == "Saved #2"
    assert editor.events == ["input", "read", "text", "input", "read", "text"]
    assert last.observation.text == "Observed after 2 inputs"


def test_ordinary_helper_calls_share_one_read_within_the_same_script(editor):
    def edit():
        editor.first.click()
        editor.second.click()

    with execution_scope(editor.app._executor):
        edit()
        edit()
    assert editor.events == ["input"] * 4 + ["read"]
    assert len(editor.receipts) == 4


@pytest.mark.parametrize("boundary", ["write", "read", "close", "parent", "script"])
def test_suspended_child_generator_finishes_before_the_callers_next_boundary(editor, boundary):
    import asyncio

    from computer_use.client.computer import computer_for_controller

    def steps():
        yield editor.first.click()

    async def child():
        return next(script)

    script = steps()
    with execution_scope(editor.app._executor):
        with execution_scope(editor.app._executor) if boundary == "parent" else nullcontext():
            first = asyncio.run(child())
            if boundary == "write":
                last = editor.second.click()
            elif boundary == "read":
                observed = editor.app.read()
            elif boundary == "close":
                editor.controller.transport.close = lambda: editor.events.append("close")
                computer_for_controller(editor.controller).close()
        if boundary == "parent":
            assert editor.events == ["input", "read"]
    if boundary == "write":
        assert editor.events == ["input", "input", "read"]
        assert first.observation is None and last.observation.text == "Observed after 2 inputs"
    else:
        assert editor.events == ["input", "read"] + (["close"] if boundary == "close" else [])
        assert first.observation.text == "Observed after 1 inputs"
        if boundary == "read":
            assert first.observation is observed
    assert result_receipt(first) is editor.receipts[0]
    script.close()


@pytest.mark.parametrize("next_step", ["result", "failure", "write", "cancel", "cancel_write", "cancel_read", "close"])
def test_script_joins_an_in_flight_observation_only_once(editor, monkeypatch, next_step):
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
        with execution_scope(editor.app._executor):
            first = editor.first.click()
            def observe_first():
                _ = first.observation
                return first

            with monkeypatch.context() as patch:
                patch.setattr(executor, "run", read_on_worker)
                owner = asyncio.create_task(asyncio.to_thread(observe_first))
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
                                _ = observe_first()
                    else:
                        observed = observe_first()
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
            assert result_receipt(second) is editor.receipts[1]
            assert second.observation.text == "Observed after 2 inputs"
        else:
            assert first is joined

    asyncio.run(run())
    assert editor.controller.interfaces.read.await_count == (2 if next_step == "write" else 1)
    assert editor.events.count("input") == (2 if next_step == "write" else 1)
    if next_step == "close":
        assert editor.events == ["input", "read", "close"]


def test_observation_callback_cannot_wait_for_itself_across_caller_loops(editor):
    import asyncio

    capture = editor.controller.interfaces.read.side_effect
    nested = []

    async def read(*args, **kwargs):
        nested.append(first.observation)
        nested.append(await asyncio.wait_for(asyncio.to_thread(lambda: first.observation), timeout=2))
        return capture(*args, **kwargs)

    editor.controller.interfaces.read.side_effect = read
    with execution_scope(editor.app._executor):
        for index in (1, 2):
            first = asyncio.run(asyncio.to_thread(editor.first.click))
            result = asyncio.run(asyncio.to_thread(getattr, first, "observation"))
            assert result.text == f"Observed after {index} inputs"
            assert nested[-2] is nested[-1] is None
    assert editor.events == ["input", "read", "input", "read"]


def test_fixed_app_insert_can_share_the_following_independent_element_read(editor):
    with execution_scope(editor.app._executor):
        first = editor.app.type_text("湖", window=0)
        saved = editor.second.click()
    assert editor.events == ["input", "input", "read"]
    assert first.observation_status == "not_requested" and first.observation is None
    assert [result_receipt(first), result_receipt(saved)] == editor.receipts
    assert result_receipt(saved) is editor.receipts[1]
    assert saved.observation.text == "Observed after 2 inputs"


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
    with execution_scope(editor.app._executor):
        if boundary == "previous":
            editor.first.click()
        result = app.type_text("湖", window=window)
        if boundary == "implicit":
            assert result.observation.text == "Observed after 1 inputs"
        if boundary == "read":
            assert result.observation.text == "Observed after 1 inputs"
        if boundary == "failed":
            editor.controller.engine.execute.side_effect = ComputerUseError(
                {"code": "input_unavailable", "detail": "disabled", "effect": "none", "target": "button"},
            )
            with pytest.raises(ComputerUseError):
                editor.second.click()
        elif boundary != "previous":
            last = (editor.other if boundary == "other" else editor.second).click()
    if boundary == "failed":
        assert editor.events == ["input", "read"]
        assert result.observation.text == "Observed after 1 inputs"
        last = result
    elif boundary == "previous":
        assert editor.events == ["input", "input", "read"]
        last = result
    else:
        assert editor.events == ["input", "read", "input", "read"]
    assert result_receipt(last) is editor.receipts[-1]


def test_app_window_insert_routed_to_its_delivered_child_keeps_own_read(editor):
    from compat_application_fixtures import directory, surface
    from computer_use.session.interfaces import DeliveredWindowContext, LookupContext

    facts = directory(surface("a"), surface("b"), dict(surface("modal", parent="a"), modal=True), focus="modal")
    root, _, child = map(WindowIdentity.of, facts["surfaces"])
    original = editor.controller.interfaces.read.side_effect

    def read(*args, **kwargs):
        if len(editor.receipts) == 1:
            # The click opened a child. Its observation selects the next receiver.
            editor.app._instance.window_contexts[root] = DeliveredWindowContext(child, LookupContext(child), 1)
        return original(*args, **kwargs)

    editor.controller.interfaces.read.side_effect = read
    with execution_scope(editor.app._executor):
        editor.first.click()
        assert editor.events == ["input"]
        editor.controller.reader.directory.scoped_surfaces.return_value = facts
        inserted = editor.app.type_text("湖", window=0)
        assert editor.controller.engine.execute.call_args.args[1].root_window == "modal"
        assert inserted.observation.text == "Observed after 2 inputs"
        last = editor.second.click()
    assert editor.events == ["input", "read", "input", "read", "input", "read"]
    assert result_receipt(last) is editor.receipts[2]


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
    with execution_scope(editor.app._executor):
        first = editor.app.element(1, window=window).type_text("Lake", replace=True)
        checkbox = editor.app.element(2, window=window)
        assert checkbox.state_in(initial).toggle == "off"
        second = checkbox.click()
        current = checkbox.read(until_text="confirmed #7314", timeout_ms=500)

    assert editor.events == ["check", "input", "input", "read", "check"]
    assert [result_receipt(first), result_receipt(second)] == editor.receipts
    assert result_receipt(second) is editor.receipts[-1]
    assert second.observation.text == "Observed after 2 inputs"
    assert checkbox.state_in(initial).toggle == "off" and checkbox.state_in(current).toggle == "on"
    with pytest.raises(ComputerUseError):
        editor.other.state_in(current)


@pytest.mark.parametrize("selector", ["name", "foreign", "unknown", "wrong_window", "retired"])
def test_only_retained_local_numbers_can_cross_the_pending_read(editor, selector):
    from computer_use.native.contracts import Knowledge
    from computer_use.session.interfaces import WindowEvidence, WindowLifetime

    with execution_scope(editor.app._executor):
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
    assert result_receipt(first) is editor.receipts[0]


@pytest.mark.parametrize("phase", ["read", "reply", "queue", "results", "cancel", "refused"])
def test_a_script_step_that_published_a_read_still_owns_its_input(editor, monkeypatch, phase):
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
        with execution_scope(editor.app._executor):
            first = editor.first.click()
            target = editor.second if phase == "results" else editor.other
            tasks = [asyncio.create_task(asyncio.to_thread(target.click))]
            assert await asyncio.to_thread(reached.wait, 2)
            try:
                with monkeypatch.context() as patch:
                    for _ in range({"queue": 1, "results": 2}.get(phase, 0)):
                        queued = threading.Event()
                        patch.setattr(executor, "run", worker(queued))
                        call = editor.other.click if phase == "queue" else lambda: first.observation
                        task = asyncio.create_task(asyncio.to_thread(call))
                        # A result that returned without entering the executor also counts.
                        task.add_done_callback(lambda _, signal=queued: signal.set())
                        tasks.append(task)
                        assert await asyncio.to_thread(queued.wait, 2)
                    patch.setattr(executor, "run", worker())
                    with pytest.raises(asyncio.CancelledError) if phase == "cancel" else nullcontext():
                        last = editor.second.click()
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
            # Both waiters asked about the skipped first receipt, never about its replacement.
            assert results[1] is results[2] is None and first.observation is None
        assert result_receipt(results[0] if phase == "cancel" else last) is editor.receipts[-1]
        assert len(editor.receipts) == {"queue": 4, "cancel": 2, "refused": 2}.get(phase, 3)
        expected = {"cancel": ["a", "b"], "refused": ["a", "a"], "results": ["a"]}
        assert reads == expected.get(phase, ["a", "b", "a"])

    asyncio.run(run())


@pytest.mark.parametrize("step", ["other_handle", "window", "same_window", "display_error", "cancelled"])
def test_in_flight_write_keeps_its_app_when_the_script_exits(editor, step):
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
        with execution_scope(editor.app._executor):
            first = editor.first.click()
            editor.controller.engine.execute.side_effect = delayed_reply
            with listen_to_actions(present):
                window = 0 if step == "same_window" else 1
                call = other_element.click if step == "other_handle" else lambda: editor.app.type_text("a", window=window)
                worker = asyncio.create_task(asyncio.to_thread(call))
                assert await asyncio.to_thread(dispatched.wait, 2)
        # Only the native reply is late. The worker has already sent the input.
        editor.app._executor.loop.call_soon_threadsafe(release.set)
        failure = {"display_error": RuntimeError, "cancelled": asyncio.CancelledError}.get(step)
        with pytest.raises(failure) if failure else nullcontext():
            late = await worker
        assert len(editor.receipts) == 2
        assert result_receipt(first) is editor.receipts[0]
        if step == "same_window":
            assert first.observation is None and first.observation_status == "not_requested"
            assert late.observation.text == "Observed after 2 inputs"
            assert editor.events == ["input", "input", "read"]
            return
        assert first.observation.text == "Observed after 1 inputs"
        if not failure:
            assert result_receipt(late) is editor.receipts[1]
            assert late.observation.text == "Observed after 2 inputs"
        assert editor.events == ["input", "read", "input"] + ([] if failure else ["read"])

    asyncio.run(run())


@pytest.mark.parametrize("platform", ["macos", "windows"])
@pytest.mark.parametrize("probe", ["unknown", "same", "modal"])
def test_bound_key_rechecks_receiver_without_requiring_a_new_catalogue(editor, probe, platform):
    from compat_application_fixtures import directory, surface
    from computer_use.interaction.query.instances.scope import adopt
    from computer_use.native.queries import reading_write_result
    from computer_use.session.interfaces import DeliveredWindowContext, LookupContext

    controller, app = editor.controller, editor.app
    controller.transport.capabilities = ("nativeWindowScope", "nativeKeyboardIntents")
    if platform == "windows":
        controller.transport.platform = app._instance.directory["platform"] = platform
        controller.transport.capabilities += ("nativeRetainedInputScopeV1", "nativeVisualResponseV1")
    root = WindowIdentity.of(app._instance.members["a"])
    app._instance.window_contexts[root] = DeliveredWindowContext(root, LookupContext(root), 1)
    facts = directory(surface("a"), surface("b"))
    if probe == "modal":
        facts["surfaces"].append(dict(surface("child", parent="a"), modal=True))
        facts["focusedWindow"] = "child"
        original = controller.interfaces.read.side_effect

        def read(*args, **kwargs):
            adopt(controller, app, facts)
            child = WindowIdentity.of(facts["surfaces"][-1])
            app._instance.window_contexts[root] = DeliveredWindowContext(child, LookupContext(child), 2)
            return original(*args, **kwargs)

        controller.interfaces.read.side_effect = read

    probes = []

    def receiver_directory(*args, **kwargs):
        probes.append(reading_write_result.get())
        if probe == "unknown":
            raise TimeoutError("optional catalogue unavailable")
        return facts

    with execution_scope(app._executor):
        first = editor.first.click()
        controller.reader.directory.scoped_surfaces.side_effect = receiver_directory
        last = app.press_key("Return", window=0)
    assert probes == [platform == "windows"]
    target = controller.engine.execute.call_args.args[1]
    assert target.root_window == ("child" if probe == "modal" else "a")
    assert editor.events == (["input", "read", "input", "read"] if probe == "modal" else ["input", "input", "read"])
    assert (first.observation is not None) == (probe == "modal")
    assert last.status == "dispatched" and len(editor.receipts) == 2


@pytest.mark.parametrize("method", ["key", "insert"])
def test_an_unchanged_nonmodal_child_does_not_force_a_tree_between_inputs(editor, method):
    from compat_application_fixtures import directory, surface
    from computer_use.interaction.query.instances.scope import adopt

    facts = directory(surface("a"), surface("b"), dict(surface("aux", parent="a"), kind="dialog"))
    adopt(editor.controller, editor.app, facts)
    editor.controller.reader.directory.scoped_surfaces.return_value = facts
    with execution_scope(editor.app._executor):
        editor.first.click()
        if method == "key":
            result = editor.app.press_key("Right", window=0)
        else:
            result = editor.app.type_text("5", window=0)
    assert editor.controller.engine.execute.call_args.args[1].root_window == "a"
    assert editor.events == ["input", "input", "read"]
    assert result.observation is not None


@pytest.mark.parametrize("live", ["same", "closed", "replacement", "unknown", "newly_modal", "missing_identity"])
def test_materialized_modal_needs_the_same_live_captured_child(editor, live):
    from compat_application_fixtures import directory, surface
    from computer_use.interaction.query.instances.scope import adopt
    from computer_use.session.interfaces import DeliveredWindowContext, LookupContext

    controller, app = editor.controller, editor.app
    controller.transport.capabilities = ("nativeWindowScope", "nativeKeyboardIntents")
    root = WindowIdentity.of(app._instance.members["a"])
    app._instance.window_contexts[root] = DeliveredWindowContext(root, LookupContext(root), 1)
    child = {**surface("child", parent="a"), "modal": live != "newly_modal"}
    initial = directory(surface("a"), surface("b"), child, focus="child")
    original = controller.interfaces.read.side_effect

    def read(*args, **kwargs):
        observed = original(*args, **kwargs)
        adopt(controller, app, initial)
        coverage = {"included": ("tree",)} if live == "missing_identity" else {**child, "included": ("tree",)}
        retain_observation_data(observed, (), (), directory=initial, window_coverage=(coverage,))
        return observed

    controller.interfaces.read.side_effect = read
    with execution_scope(app._executor):
        first = editor.first.click()
        assert first.observation_status == "available"
        current = directory(surface("a"), surface("b"))
        if live != "closed":
            scope = "replacement" if live == "replacement" else None
            current["surfaces"].append({**surface("child", scope=scope, parent="a"), "modal": True})
            current["focusedWindow"] = "child"
        controller.reader.directory.scoped_surfaces.return_value = current
        if live == "unknown":
            controller.reader.directory.scoped_surfaces.side_effect = TimeoutError("No directory")
        controller.interfaces.read.side_effect = original
        last = app.press_key("Escape", window=0)
    assert last.status == "dispatched"
    assert controller.engine.execute.call_args.args[1].root_window == ("child" if live == "same" else "a")
    assert editor.events == ["input", "read", "input", "read"]


@pytest.mark.parametrize("requested", [0, 1])
def test_read_of_a_sheet_parent_shares_its_close_observation_but_another_document_does_not(editor, requested):
    from compat_application_fixtures import directory, surface
    from computer_use.interaction.query.instances.scope import adopt
    from computer_use.session.interfaces import DeliveredWindowContext, LookupContext

    app, controller = editor.app, editor.controller
    visible = directory(surface("a"), surface("b"), {**surface("save", parent="a"), "modal": True}, focus="save")
    root, _, sheet = map(WindowIdentity.of, visible["surfaces"])
    adopt(controller, app, visible)
    app._instance.window_contexts[root] = DeliveredWindowContext(sheet, LookupContext(sheet), 1)
    controller.reader.directory.scoped_surfaces.return_value = visible
    original = controller.interfaces.read.side_effect

    def read(*args, **kwargs):
        latest = directory(surface("a"), surface("b"), ended=[visible["surfaces"][-1]])
        adopt(controller, app, latest)
        return original(*args, **kwargs)

    controller.interfaces.read.side_effect = read
    with execution_scope(app._executor):
        dismissed = app.press_key("Escape", window=0)
        latest = app.read(window=requested, full=True)
    assert controller.engine.execute.call_args.args[1].root_window == "save"
    assert dismissed.window_lifecycle == "closed"
    assert (dismissed.observation is latest) == (requested == 0)
    assert editor.events == ["input", "read"] + (["read"] if requested == 1 else [])


@pytest.mark.parametrize("confirmed", [True, False])
def test_only_final_click_probes_and_falls_back_once(editor, monkeypatch, confirmed):
    sample = lazy_observation(CapturedTextDocument("Updated control only"))
    retain_observation_data(sample, (), (), directory=editor.app._instance.directory, partial=True)
    probe = SimpleNamespace(observe=AsyncMock(return_value=sample if confirmed else None))
    candidate = Mock(return_value=probe)
    monkeypatch.setattr(write_observation, "local_edit", candidate)
    with execution_scope(editor.app._executor):
        first = editor.first.click(observe=False)
        candidate.assert_not_called()
        last = editor.second.click()
    candidate.assert_called_once()
    probe.observe.assert_awaited_once()
    assert editor.events == (["input", "input"] if confirmed else ["input", "input", "read"])
    assert first.observation_status == "not_requested"
    assert (last.observation is sample) == confirmed
