# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public handling of the macOS document and temporary clipboard receipts."""

from dataclasses import replace

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.engine import Engine
from computer_use.native.contracts import (
    Channel,
    Cleanup,
    Dispatch,
    HostPolicy,
    InputEffect,
    Intent,
    Knowledge,
    NativeImpact,
    PreparationImpact,
    StepResult,
)
from computer_use.session.results import action_result

from regression.test_text_input_routes import EDITOR, KEYS, TARGET, RecordingPort, observed


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize(("kind", "node"), [("insert", None), ("insert", TARGET.node), ("replace", TARGET.node)])
async def test_addressed_document_only_dispatches_to_the_original_object(kind, node):
    target = replace(TARGET, node=node)
    edit = replace(
        EDITOR,
        channel=Channel.OBJECT,
        global_input=Knowledge.NO,
        preparation_impact=PreparationImpact(Knowledge.NO, Knowledge.NO, Knowledge.NO, Knowledge.NO),
        background_preparation=Knowledge.UNKNOWN,
    )
    facts = observed(edit, binding=target, native_role="AXTextArea" if node else None)
    effect = InputEffect("input", "element", "accessibility", "AXSelectedText", "invoked")
    step = StepResult(
        target,
        Dispatch.DISPATCHED,
        "original editor",
        impact=NativeImpact("complete", (effect,), Knowledge.NO, "notUsed"),
    )
    port = RecordingPort([facts], [step], HostPolicy(allow_global_input=False))
    result = action_result(await Engine(port).execute(Intent(kind, {"text": "sample"}), target))
    (command,) = port.commands
    assert command.target == target and command.receiver is None
    assert not command.foreground and not command.prepare
    (attempt,) = result.impact.attempts
    assert attempt.dispatch == "dispatched" and attempt.actual.clipboard_restoration == "notUsed"
    assert attempt.preparation_potential.activation == "no"
    assert [event.device for event in attempt.actual.effects] == ["element"]


@pytest.mark.anyio
async def test_clipboard_interruption_reports_lost_ownership_without_another_attempt():
    paste = replace(KEYS, unit="clipboard_paste")
    evidence = NativeImpact(
        "complete",
        (InputEffect("preparation", "clipboard", "clipboard", "NSPasteboard.writeObjects", "invoked"),),
        Knowledge.NO,
        "ownershipLost",
    )
    interrupted = StepResult(
        TARGET,
        Dispatch.NOT_DISPATCHED,
        "clipboard changed before paste",
        preparation=("temporary clipboard payload",),
        error_code="input_unavailable",
        # NativePasteHandoffTests checks this distinction at the sender.
        # A precondition refresh would select the same clipboard a second time.
        retry_reason="routeUnavailable",
        impact=evidence,
    )
    port = RecordingPort([observed(paste)], [interrupted, StepResult(TARGET, Dispatch.DISPATCHED, "repeated")])
    with pytest.raises(ComputerUseError) as caught:
        await Engine(port).execute(Intent("paste", {"text": "sample"}), TARGET)
    assert len(port.commands) == 1
    assert caught.value.code == "input_unavailable" and caught.value.effect == "possible"
    (attempt,) = caught.value.impact.attempts
    assert attempt.dispatch == "notDispatched" and attempt.actual.clipboard_restoration == "ownershipLost"
    assert attempt.actual.effects[0].device == "clipboard"


@pytest.mark.anyio
async def test_failed_clipboard_handback_retains_editor_observation_without_replay():
    paste = replace(KEYS, unit="clipboard_paste")
    evidence = NativeImpact(
        "complete",
        (InputEffect("input", "keyboard", "process", "native-key-post", "invoked"),),
        Knowledge.NO,
        "failed",
    )
    detail = "Clipboard restoration failed. The original editor showed the expected edit and caret."
    failed = StepResult(
        TARGET,
        Dispatch.DISPATCHED,
        detail,
        cleanup=Cleanup.FAILED,
        error_code="execution_unknown",
        impact=evidence,
    )
    port = RecordingPort([observed(paste)], [failed, StepResult(TARGET, Dispatch.DISPATCHED, "repeated")])
    with pytest.raises(ComputerUseError) as caught:
        await Engine(port).execute(Intent("paste", {"text": "sample"}), TARGET)
    assert len(port.commands) == 1 and port.calls.retired
    assert caught.value.code == "execution_unknown" and caught.value.effect == "possible"
    assert detail in str(caught.value)
    (attempt,) = caught.value.impact.attempts
    assert attempt.dispatch == "dispatched" and attempt.cleanup == "failed"
    assert attempt.actual.clipboard_restoration == "failed"


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["insert", "replace"])
async def test_unavailable_local_window_handoff_can_reinspect_the_original_native_editor(kind):
    keys = replace(KEYS, global_input=Knowledge.NO)
    editor = replace(
        EDITOR,
        channel=Channel.OBJECT,
        global_input=Knowledge.NO,
        preparation_impact=PreparationImpact(Knowledge.NO, Knowledge.NO, Knowledge.NO, Knowledge.NO),
        background_preparation=Knowledge.UNKNOWN,
    )
    unavailable = StepResult(
        TARGET,
        Dispatch.NOT_DISPATCHED,
        "Recent keyboard activity in another document prevented the window switch.",
        error_code="input_unavailable",
        retry_reason="preconditionChanged",
    )
    port = RecordingPort(
        [observed(keys), observed(editor, native_role="AXTextArea")],
        [unavailable, StepResult(TARGET, Dispatch.DISPATCHED, "original native editor")],
        HostPolicy(allow_global_input=False),
    )
    result = action_result(await Engine(port).execute(Intent(kind, {"text": "sample"}), TARGET))
    assert [item.primitive.unit for item in port.commands] == ["key_sequence", "native_text_edit"]
    assert all(item.target == TARGET and not item.foreground and not item.prepare for item in port.commands)
    assert [attempt.dispatch for attempt in result.impact.attempts] == ["notDispatched", "dispatched"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("intent", "unit"),
    [(Intent("paste", {"text": "Parcel"}), "clipboard_paste"), (Intent("key", {"key": "super+s"}), "key_sequence")],
)
async def test_occupied_document_does_not_turn_the_requested_command_into_a_text_setter(intent, unit):
    keys = replace(KEYS, unit=unit, global_input=Knowledge.NO)
    unavailable = StepResult(
        TARGET,
        Dispatch.NOT_DISPATCHED,
        "Recent keyboard activity in another document prevented the window switch.",
        error_code="input_unavailable",
        retry_reason="preconditionChanged",
    )
    port = RecordingPort([observed(keys, EDITOR)], [unavailable, unavailable], HostPolicy(allow_global_input=False))
    with pytest.raises(ComputerUseError) as caught:
        await Engine(port).execute(intent, TARGET)
    assert [item.primitive.unit for item in port.commands] == [unit, unit]
    assert all(item.target == TARGET and not item.foreground and not item.prepare for item in port.commands)
    assert caught.value.effect == "none"
    assert [attempt.dispatch for attempt in caught.value.impact.attempts] == ["notDispatched", "notDispatched"]
