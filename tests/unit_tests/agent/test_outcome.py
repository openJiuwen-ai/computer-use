# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An uncertain input effect must not read like a failure that changed nothing.

The samples below include result text from the 2026-12 agent runs. The
engine reports three outcomes through ``isError``: nothing delivered, delivered
but unconfirmed, and rejected before input. Only the middle case punishes a
retry, and the runs contain both shapes of that retry: a click re-issued on the
same element after ``Action [dispatched]``, and a duplicate payment after a
submit that reported ``Effect: possible``.
"""

import pytest

from computer_use_agent.outcome import (
    LAST_STEP_UNSENT_MARKER, MARKER, SCOPE_MARKER, UNSENT_MARKER, annotate,
    annotate_result, effect_of,
)

EFFECT_NONE = """ComputerUseError: [request]: native observation identity changed
Effect: none"""

EFFECT_POSSIBLE = """ComputerUseError: write [foreground return]: the foreground could not be restored
Effect: possible"""

EFFECT_PARTIAL = """ComputerUseError: [click]: two of three steps were delivered
Effect: partial"""

DISPATCHED_ONLY = """Action [dispatched]: #1 Window 0 / Element 1524 / click. Pointer click
submitted at the original element's point; UIA confirmed the target or its
descendant. Read to verify its effect.
dispatched"""

PLAIN_FAILURE = """ComputerUseError: [key]: unsupported key or modifiers: win. Keys: a-z, 0-9,
punctuation -=[]\\;',./`, Return, Tab, Escape, BackSpace, Delete, space, Left,
Right, Up, Down, Home, End, Page_Up, Page_Down, F1, F2, F3, F4, F5, F6, F7, F8,
F9, F10, F11, F12; modifiers: super, ctrl, alt, shift (joined with +)
Effect: none"""


@pytest.mark.parametrize("text, expected", [
    (EFFECT_NONE, "none"),
    (PLAIN_FAILURE, "none"),
    (EFFECT_POSSIBLE, "unconfirmed"),
    (EFFECT_PARTIAL, "unconfirmed"),
    (DISPATCHED_ONLY, "unconfirmed"),
    ("", None),
    (None, None),
])
def test_effect_of(text, expected):
    assert effect_of(text) == expected


def test_only_uncertain_results_are_marked():
    assert annotate(EFFECT_POSSIBLE).startswith(MARKER)
    assert annotate(EFFECT_PARTIAL).startswith(MARKER)
    assert annotate(DISPATCHED_ONLY).startswith(MARKER)
    # A no-effect failure is already actionable; marking it would hide the cause.
    assert annotate(EFFECT_NONE) == EFFECT_NONE
    assert annotate(PLAIN_FAILURE) == PLAIN_FAILURE


def test_marking_is_idempotent():
    once = annotate(EFFECT_POSSIBLE)
    assert annotate(once) == once


def test_marker_forbids_the_retry_that_duplicates_a_record():
    lowered = MARKER.lower()
    assert "may already have been delivered" in lowered
    assert "not the same as" in lowered
    assert "never repeat this action" in lowered
    assert "destination list" in lowered and "stop submitting" in lowered


def test_failure_payload_carries_the_marker_in_both_fields():
    # A failed ToolOutput renders ``error``, so the marker has to reach that
    # field too, otherwise the model never sees it.
    data, error = annotate_result({"content": EFFECT_POSSIBLE}, None)
    assert data["content"].startswith(MARKER)
    assert error.startswith(MARKER)


def test_success_payload_is_untouched():
    data, error = annotate_result({"content": "Window 0: OpenBank. Tree: full"}, None)
    assert data["content"] == "Window 0: OpenBank. Tree: full"
    assert error is None


OUT_OF_SCOPE = """ComputerUseError: the point is outside the selected window's captured scope
Effect: none"""

IN_A_GAP = """ComputerUseError: the point is in a gap outside the captured windows
Effect: none"""


@pytest.mark.parametrize("text", [OUT_OF_SCOPE, IN_A_GAP])
def test_out_of_scope_point_is_told_what_went_wrong(text):
    # 27 of these in the 12-06 batch, each costing a full model round trip: the
    # model re-sent the same point against the same frame. "Effect: none" alone
    # says the input did not land, not that the frame can never contain it.
    marked = annotate(text)
    assert marked.startswith(SCOPE_MARKER)
    assert "did not reach the app" in marked.lower()
    assert "the same coordinates against the same frame cannot land" in marked.lower()
    assert annotate(marked) == marked


def test_out_of_scope_is_not_reported_as_an_uncertain_write():
    # It is a definite non-delivery: the retry that MARKER forbids is not the
    # remedy here, re-capturing is.
    assert not annotate(OUT_OF_SCOPE).startswith(MARKER)
    assert effect_of(OUT_OF_SCOPE) == "none"


def test_out_of_scope_payload_reaches_the_error_field():
    data, error = annotate_result({}, OUT_OF_SCOPE)
    assert error.startswith(SCOPE_MARKER)
    assert not data.get("content")


UNKNOWN_MODAL = """Reported input window: unknown
Window 1: "quarterly.xlsx - LibreOffice Calc" (main, current, modal unknown, not expanded); window=1
Directory partial: UIA window enrichment timed out"""

LISTED_DIALOG = """Window 1: "quarterly.xlsx - LibreOffice Calc" (main, current); window=1
Window 7: "" (modal unknown, parent=1); window=7"""


def test_unknown_modal_metadata_does_not_establish_input_failure():
    # Missing focus and modal metadata describe the observation, not delivery.
    assert annotate(UNKNOWN_MODAL) == UNKNOWN_MODAL


def test_a_dialog_that_is_merely_listed_is_not_lost_input():
    # Every window listing names its dialogs. A dialog as its own entry is a
    # window in the list, not evidence that a keystroke went nowhere, so marking
    # it would put the scope note on every read in the app.
    assert annotate(LISTED_DIALOG) == LISTED_DIALOG
    assert effect_of(LISTED_DIALOG) is None


def test_marker_stops_the_second_dispatch_on_a_toggle():
    # stage_makeup left the like in the right state after three clicks: the
    # engine reported the first click as dispatched, so the model clicked twice
    # more, and the event count is what the task scores.
    lowered = MARKER.lower()
    assert "counts once" in lowered
    assert "a second" in lowered and "undoes the first" in lowered


UNSENT_CLICK = """ComputerUseError: click [Window 0 / Element 1714 / Publish]: the original element made \
viewport progress but is still outside the bounded preparation; no requested click sent
Effect: possible"""


def test_unsent_click_keeps_viewport_progress_separate_from_requested_input():
    # Scrolling changed the viewport even though the requested click did not land.
    assert effect_of(UNSENT_CLICK) == "unconfirmed"
    marked = annotate(UNSENT_CLICK)
    assert marked.startswith(UNSENT_MARKER)
    assert "stale" in marked and "scroll" in marked.lower()
    assert annotate(marked) == marked


def test_unsent_text_after_pointer_focus_keeps_possible_preparation_effects():
    text = (
        "ComputerUseError: type_text [Editor]: editor selection restoration failed; no requested input sent\n"
        "Effect: possible"
    )
    progress = {"isError": True, "failure": {"code": "input_unavailable", "effect": "possible"}}
    data, error = annotate_result({"content": text, "execution_progress": progress}, text)
    assert effect_of(text) == "unconfirmed"
    assert error == data["content"]
    assert "NOT SENT" in error and "preparation" in error.lower()
    assert "unchanged" not in error and "scroll" not in error.lower()


@pytest.mark.parametrize("value", ["no requested input sent", UNSENT_CLICK])
def test_successful_read_cannot_supply_an_input_failure(value):
    text = f"Window 5, App: Notes.\nTree: full\n1 text area, Value:\n{value}"
    progress = {"completion": "finished", "receipts": []}
    data, error = annotate_result({"content": text, "execution_progress": progress}, None)
    assert data["content"] == text
    assert error is None


def test_dispatched_input_evidence_overrides_unsent_text():
    progress = {"isError": True, "failure": {"effect": "partial", "receipt": {"status": "dispatched"}}}
    data, error = annotate_result({"content": UNSENT_CLICK, "execution_progress": progress}, UNSENT_CLICK)
    assert data["content"] == error == MARKER + UNSENT_CLICK


@pytest.mark.parametrize("later_actions", [0, 8])
def test_dispatched_action_survives_a_later_failed_read(later_actions):
    blocks = [{"type": "text", "text": text} for text in (DISPATCHED_ONLY, EFFECT_NONE)]
    text = DISPATCHED_ONLY + "\n\n" + EFFECT_NONE
    receipts = [{"status": "dispatched"}] + [{"status": "verified"}] * later_actions
    progress = {"receipts": receipts[-8:], "failure": {"effect": "none"}}
    raw = {"content": blocks, "_meta": {"computer-use": {"receipts": receipts}}}
    data = {"content": text, "execution_progress": progress, "mcp_result": raw}
    marked, error = annotate_result(data, text)
    assert marked["content"] == error == MARKER + text


def test_dispatched_input_cannot_be_a_scope_refusal():
    failure = {"effect": "possible", "impact": {"attempts": [{"dispatch": "dispatched"}]}}
    text = "ComputerUseError: write [Editor]: outside the captured windows\nEffect: possible"
    data, error = annotate_result({"content": text, "execution_progress": {"failure": failure}}, text)
    assert data["content"] == error == MARKER + text


@pytest.mark.parametrize("earlier", [UNSENT_CLICK, OUT_OF_SCOPE])
def test_only_terminal_diagnostic_classifies_a_write_in_a_shared_text_block(earlier):
    # At the MCP block limit a final diagnostic shares the last block with previous output.
    text = earlier + "\n\n" + EFFECT_POSSIBLE
    assert annotate(text) == MARKER + text


def test_output_overflow_uses_reserved_diagnostic_instead_of_previous_output():
    metadata = {"terminalDiagnostic": EFFECT_POSSIBLE, "failure": {"effect": "possible"}}
    data = {"content": UNSENT_CLICK, "mcp_result": {"_meta": {"computer-use": metadata}}}
    marked, error = annotate_result(data, UNSENT_CLICK)
    assert marked["content"] == error == MARKER + UNSENT_CLICK


def test_an_unsent_click_is_marked_in_the_error_field_too():
    data, error = annotate_result({"content": ""}, UNSENT_CLICK)
    assert error.startswith(UNSENT_MARKER)
    assert "OUTCOME: unconfirmed" not in error


READ_ONLY_UNKNOWN_WINDOW = """Reported input window: unknown
Window 1: "quarterly.xlsx - LibreOffice Calc" (main, current); window=1
Tree: full"""


def test_read_only_unknown_input_window_is_left_alone():
    # A successful app.read() can echo the same phrase without any write. Marking
    # it as lost input made the model abandon a working observation.
    data, error = annotate_result({"content": READ_ONLY_UNKNOWN_WINDOW}, None)
    assert data["content"] == READ_ONLY_UNKNOWN_WINDOW
    assert error is None
    assert annotate(READ_ONLY_UNKNOWN_WINDOW) == READ_ONLY_UNKNOWN_WINDOW


@pytest.mark.parametrize("observation", [READ_ONLY_UNKNOWN_WINDOW, UNKNOWN_MODAL])
@pytest.mark.parametrize("outcome, progress", [
    (DISPATCHED_ONLY, {"receipts": [{"status": "dispatched"}]}),
    (EFFECT_POSSIBLE, {"receipts": [], "failure": {"effect": "possible"}}),
    (EFFECT_PARTIAL, {"receipts": [], "failure": {"effect": "partial"}}),
])
def test_unknown_observation_keeps_input_effect_in_delivered_result(observation, outcome, progress):
    # Exercise the annotation boundary used by Toolkit.call, including the
    # error field rendered for failed tools. Neither observation fact refutes
    # a receipt or the explicit possible/partial effect of the write.
    text = outcome + "\n" + observation
    data, error = annotate_result({"content": text, "execution_progress": progress}, text)
    assert data["content"] == MARKER + text
    assert error == MARKER + text


@pytest.mark.parametrize("observation", [READ_ONLY_UNKNOWN_WINDOW, UNKNOWN_MODAL])
def test_unknown_observation_next_to_read_failure_is_unchanged(observation):
    # A script can return one read before a second read fails, without input.
    failure = "ComputerUseError: read [Editor]: window observation timed out\nEffect: none"
    text = observation + "\n" + failure
    data, error = annotate_result({
        "content": text,
        "execution_progress": {"receipts": [], "failure": {"effect": "none"}},
    }, failure)
    assert data["content"] == text
    assert error == failure


MIXED_DISPATCH_THEN_UNSENT = (
    DISPATCHED_ONLY
    + "\n"
    + UNSENT_CLICK
)


@pytest.mark.parametrize("status", ["dispatched", "verified"])
def test_later_unsent_step_keeps_earlier_dispatch(status):
    assert effect_of(MIXED_DISPATCH_THEN_UNSENT) == "unconfirmed"
    progress = {
        "receipts": [
            {"status": status},
            {"status": "failed"},
        ]
    }
    data, error = annotate_result(
        {"content": MIXED_DISPATCH_THEN_UNSENT, "execution_progress": progress},
        MIXED_DISPATCH_THEN_UNSENT,
    )
    assert data["content"].startswith(LAST_STEP_UNSENT_MARKER)
    assert "Action [dispatched]" in data["content"]
    assert error.startswith(LAST_STEP_UNSENT_MARKER)


@pytest.mark.parametrize("effect", ["confirmed", "complete"])
def test_unknown_effect_spellings_are_not_no_input_evidence(effect):
    # The SDK protocol only admits none/possible/partial.
    assert effect_of(f"Effect: {effect}") is None
