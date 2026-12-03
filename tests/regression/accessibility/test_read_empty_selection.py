# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A captured empty selection on an inactive wrapper is retained as detail."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails
from computer_use.interaction.read.presentation.rendering.document import render_document
from computer_use.session.observation import lazy_observation


def _capture(engine, focused, selection, *, role="AXGroup", value="", with_range=True, absent_range=False):
    def typed(type_name, data):
        return {"nativeType": type_name, "data": data}

    selection_range = typed("AXValue.CFRange", {
        "fields": [[name, typed("CFIndex", {"integer": str(value)})]
                   for name, value in (("location", 0), ("length", len(selection)))],
    })
    properties = [
        ("AXRole", typed("CFString", role)),
        ("AXTitle", typed("CFString", "Named container")),
        ("AXValue", typed("CFString", value)),
        ("AXSelectedText", typed("CFString", selection)),
    ]
    if with_range:
        properties.append(("AXSelectedTextRange", selection_range))
    if focused is not None:
        properties.append(("AXFocused", typed("CFBoolean", focused)))
    raw = {
        "kind": "observation", "session": "session", "platform": "macos", "roots": ["root"],
        "read": {"intervalNs": [1, 2], "details": [
            ["observation_id", typed("CFString", "capture")], ["surface", typed("CFString", "surface")],
        ]},
        "nodes": [{
            "id": "root", "kind": "element", "nativeType": "AXUIElement", "source": "macos.ax",
            "properties": [{"key": ["macos.ax", name], "value": value} for name, value in properties],
        }],
    }
    if absent_range:
        raw["nodes"][0]["properties"].append({
            "key": ["macos.ax", "AXSelectedTextRange"], "state": "absent",
            "value": None, "read": {"complete": False, "issues": [{"reason": "absent", "detail": "AXError -25212"}]},
        })
    payload = json.dumps(raw).encode()
    frame = engine.open_read_frame("json", payload, len(payload))
    return NativeSnapshot.number(frame.capture("window", []), {"root": "0"})


@pytest.mark.parametrize(("focused", "selection"), [(False, ""), (True, ""), (False, "abc"), (None, "")])
def test_inactive_empty_selection_is_retained_without_repeated_native_note(native_read, focused, selection):
    snapshot = _capture(native_read, focused, selection)
    prepared = prepare_snapshot(snapshot)
    document = DisplayDocument.tree(prepared)
    observed = lazy_observation(DisplayDocument.tree(prepared, details=True))
    details = observed.read_details(length=4096).text

    assert "Named container" in document.text
    if selection:
        assert f"Selected text: {selection}" in details
    else:
        assert 'Selected text: ""' in details or 'text.selected_text: ""' in details
    if focused:
        assert "Selection" in document.text and "[0,0)" in document.text
    elif selection:
        assert selection in document.text and "Text selection [0]" in document.text
    elif focused is None:
        assert 'Selected text: ""' in document.text
    else:
        assert 'Selected text: ""' not in document.text


@pytest.mark.parametrize("absent_range", [False, True])
def test_empty_selection_reported_without_a_range_on_an_inactive_noneditor(native_read, absent_range):
    for role in ("AXGroup", "AXButton", "AXStaticText"):
        snapshot = _capture(native_read, False, "", role=role, with_range=False, absent_range=absent_range)
        prepared = prepare_snapshot(snapshot)
        assert 'Selected text: ""' not in DisplayDocument.tree(prepared).text
        document = DisplayDocument.tree(prepared)
        observed = lazy_observation(document, element_details=CapturedElementDetails.from_document(document))
        details = observed.read_details(element=0, length=4096).text
        assert '"text.selected_text": ""' in details

    editor = _capture(native_read, True, "abc", role="AXTextField", with_range=False)
    assert "abc" in DisplayDocument.tree(prepare_snapshot(editor)).text


@pytest.mark.parametrize(("role", "focused", "visible"), [
    ("AXGroup", False, False), ("AXGroup", True, True), ("AXTextField", False, True),
])
def test_empty_value_of_inactive_wrapper_moves_only_to_its_details(native_read, role, focused, visible):
    snapshot = _capture(native_read, focused, "", role=role, with_range=False)
    document = DisplayDocument.tree(prepare_snapshot(snapshot))
    assert ('Value: ""' in document.text) == visible
    observed = lazy_observation(document, element_details=CapturedElementDetails.from_document(document))
    details = observed.read_details(element=0, length=4096).text
    assert '"control_value.value": ""' in details


def test_inactive_wrapper_value_changes_remain_visible_in_diff(native_read):
    def capture(value):
        snapshot = _capture(native_read, False, "", value=value, with_range=False)
        document = DisplayDocument.tree(prepare_snapshot(snapshot)).scoped(("session", None, None, "surface", None))
        return snapshot, document

    empty, before = capture("")
    populated, after = capture("In progress")
    added = plan_document_diff(before, after, empty.refs, populated.refs)
    cleared = plan_document_diff(after, before, populated.refs, empty.refs)
    assert added.mode == cleared.mode == "diff"
    assert "Value: In progress" in render_document(after, added, public_api=True)
    assert "Named container" in render_document(before, cleared, public_api=True)


def test_selection_note_is_incremental_and_kept_in_explicit_details(native_read):
    def view(selected):
        snapshot = _capture(native_read, True, selected, role="AXTextField")
        return snapshot, DisplayDocument.tree(prepare_snapshot(snapshot)).scoped(("editor",))

    original, before = view("alpha")
    changed, after = view("bravo!")
    same = plan_document_diff(before, before, original.refs, original.refs)
    assert "Text selection [0]" in before.text
    assert "Text selection [0]" not in render_document(before, same, public_api=True)
    delta = plan_document_diff(before, after, original.refs, changed.refs)
    assert "Text selection [0]" in render_document(after, delta, public_api=True)
    assert "bravo" in DisplayDocument.tree(prepare_snapshot(changed), details=True).text


def test_compact_notes_share_one_budget_across_scopes(native_read):
    snapshot = _capture(native_read, True, "selected", role="AXTextField")
    prepared = prepare_snapshot(snapshot)
    document = DisplayDocument.join(tuple(DisplayDocument.tree(prepared).scoped((str(i),)) for i in range(8)))
    text = render_document(document, public_api=True)
    assert text.count("Text selection [0]") == 3
    assert text.count("More in captured details.") == 1
