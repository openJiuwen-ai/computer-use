# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The ability to select an item is independent from the state actually observed."""

from dataclasses import replace as bind
from types import SimpleNamespace

import pytest
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.session.observation import lazy_observation

from regression.accessibility.test_flat_table_commands import flat_table
from regression.accessibility.test_read_target_preservation import collection_row, delta, document
from regression.accessibility.test_table_command_context import orders
from regression.accessibility.test_table_record_presentation import body, properties, replace
from regression.test_captured_element_state import WINDOW, element
from regression.test_migrated_read_provider_facts import property_row, provider_value


def selection_item(source, state):
    if source == "macos":
        return collection_row([], partial=state is None, local=state), "row", " row ("
    if source == "windows.uia":
        raw, key, prop, marker = orders(), "r0", "SelectionItem.IsSelected", "Record 0,"
    else:
        raw, key, prop, marker = flat_table(), "r1-amount", "selected", "Row 2:"
        replace(raw, key, property_row(source, "selectable", provider_value(True)))
    fields = properties(raw, key)
    fields[:] = [p for p in fields if p["key"][1] != prop]
    if state is not None:
        replace(raw, key, property_row(source, prop, provider_value(state)))
    return raw, key, marker


@pytest.mark.parametrize("source", ["macos", "windows.uia", "linux.atspi"])
def test_missing_selection_is_locally_visible_and_round_trips_in_the_delivered_diff(native_read, source):
    frames = {}
    for state in (False, None, True):
        raw, token, marker = selection_item(source, state)
        pair = frames[state] = document(native_read, raw)
        snapshot, _ = pair
        states = snapshot.capture.node_view(token)["states"]
        assert states["selectable"] and states.get("selected") is state
        row = next(line for line in body(pair).splitlines() if marker in line)
        assert ("selection unknown" in row) == (state is None)
        assert snapshot.aliases[token] in row
        if state is not True:
            assert "selectable" in row
        assert delta(pair, pair) == "Tree: unchanged"
    for old, new in ((False, None), (None, False), (True, None), (None, True)):
        update = delta(frames[old], frames[new])
        row = next(line for line in update.splitlines() if marker in line)
        assert ("selection unknown" in row) == (new is None)
        assert "Row 1:" not in update and "Row 3:" not in update


def test_partial_selection_is_a_positive_when_the_collection_actually_lists_the_row(native_read):
    included = document(native_read, collection_row(["row"], partial=True))
    uncertain = document(native_read, collection_row([], partial=True))
    absent = document(native_read, collection_row([]))
    assert "1 row (selected)" in body(included)
    assert "selection unknown" not in body(included)
    assert "selection unknown" in body(uncertain)
    assert "selection unknown" not in body(absent)
    assert "1 row " in delta(uncertain, absent)


@pytest.mark.parametrize(("source", "prop"), [
    ("macos", "AXSelected"), ("windows.uia", "SelectionItem.IsSelected"), ("linux.atspi", "selected"),
])
@pytest.mark.parametrize("report", ["partial", "conflict"])
def test_unconfirmed_local_selection_keeps_evidence_without_asserting_a_state(native_read, source, prop, report):
    partials = {}
    for selected in (True, False):
        raw, token, marker = selection_item(source, selected)
        original = document(native_read, raw)
        fields = properties(raw, token)
        selection = next(item for item in fields if item["key"][1] == prop)
        if report == "partial":
            selection["read"] = {"complete": False}
            reason = f"partial report {str(selected).lower()}"
        else:
            fields.append(dict(selection, value=provider_value(not selected)))
            reason = "conflicting reports"
        partials[selected] = pair = document(native_read, raw)
        snapshot, _ = pair
        ref = snapshot.aliases[token]
        assert snapshot.capture.node_view(token)["states"]["selected"] is selected
        frame = lazy_observation(DisplayDocument((DisplayTree(SimpleNamespace(snapshot=snapshot)),)))
        assert element(bind(WINDOW, node=token)).state_in(frame).selected is None
        details = snapshot.numbered.element_details(ref, [])
        assert f'"states.selected": {str(selected).lower()}' in details
        if report == "partial":
            assert '"states.selected" status: {"state":"partial"' in details
        for text in (body(pair), delta(original, pair)):
            line = next(line for line in text.splitlines() if marker in line)
            target = line.split(ref + " ", 1)[-1]
            assert f"selection unknown [{reason}]" in target
            assert "(selected" not in target
            if source == "linux.atspi":
                first = snapshot.aliases["r1-item"]
                assert f"{first} cell (selected, read-only) Name and value: Cedar | {ref} cell" in line
                assert "Name and value: 23" in target and '"text.content": "23"' in details
                assert '"text.content": "Cedar"' in snapshot.numbered.element_details(first, [])
                assert element(bind(WINDOW, node="r1-item")).state_in(frame).selected is True
        assert "selection unknown" not in delta(pair, original)
        assert marker in delta(pair, original)
    if report == "partial":
        assert "partial report false" in delta(partials[True], partials[False])


@pytest.mark.parametrize(("source", "prop", "enabled"), [
    ("macos", "AXSelected", "AXEnabled"),
    ("windows.uia", "SelectionItem.IsSelected", "IsEnabled"),
    ("linux.atspi", "selected", "enabled"),
])
@pytest.mark.parametrize(("reason", "confirmed"), [("partial", False), ("truncated", False), ("note", True)])
def test_selection_issue_is_field_local_and_an_informational_note_is_not_a_failure(
    native_read, source, prop, enabled, reason, confirmed,
):
    raw, token, marker = selection_item(source, True)
    fields = properties(raw, token)
    selection = next(item for item in fields if item["key"][1] == prop)
    fields.append(property_row(selection["key"][0], enabled, provider_value(True)))
    selection["read"] = {"issues": [{"reason": reason, "detail": "provider observation"}]}
    if reason != "truncated":
        selection["read"]["complete"] = True
    pair = document(native_read, raw)
    snapshot, _ = pair
    states = snapshot.capture.control_states(token)
    assert states.get("enabled") is True
    assert states.get("selected") is (True if confirmed else None)
    row = next(line for line in body(pair).splitlines() if marker in line)
    assert ("selection unknown [partial report true]" in row) == (not confirmed)
    details = snapshot.numbered.element_details(snapshot.aliases[token], [])
    assert ("provider observation" in details) == (not confirmed)


@pytest.mark.parametrize(("source", "prop"), [
    ("macos", "AXSelected"), ("windows.uia", "SelectionItem.IsSelected"), ("linux.atspi", "selected"),
])
@pytest.mark.parametrize("status", ["unavailable", "unsupported", "timeout"])
def test_selection_failure_without_a_value_is_distinct_from_not_read_or_partial(native_read, source, prop, status):
    raw, token, marker = selection_item(source, True)
    if source == "macos":
        raw = collection_row([], partial=True, local=True)
    selection = next(item for item in properties(raw, token) if item["key"][1] == prop)
    selection.update(state=status, value=None)
    pair = document(native_read, raw)
    row = next(line for line in body(pair).splitlines() if marker in line)
    assert f"selection unknown [{status}]" in row
    assert pair[0].capture.control_states(token).get("selected") is None
    assert "partial report" not in row


@pytest.mark.parametrize(("members", "value"), [([], False), (["row"], True)])
def test_failed_direct_selection_keeps_independent_membership_evidence(native_read, members, value):
    raw = collection_row(members, local=True)
    selection = next(item for item in properties(raw, "row") if item["key"][1] == "AXSelected")
    selection.update(state="unsupported", value=None)
    pair = document(native_read, raw)
    assert pair[0].capture.control_states("row").get("selected") is None
    assert pair[0].capture.node_view("row")["states"]["selected"] is value
    assert f"selection unknown [direct unsupported, collection reports {str(value).lower()}]" in body(pair)
