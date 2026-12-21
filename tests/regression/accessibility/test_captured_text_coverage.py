# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Native text length, partial capture and current element pages are independent evidence."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_target_preservation import delta
from regression.test_migrated_read_projection import ax_field, macos_node, number_capture, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

# NativeCapturedText.PreviewUnits measures UTF-16 units, including surrogate pairs.
SAMPLE = "😀" + "A" * 8000 + "inside" + "B" * 8374 + "终点"


def observed_text(key, text, mode, total=16500):
    prop = property_row("windows.uia", key, provider_value(text), state="value")
    if mode != "complete":
        issue = {"reason": "truncated"}
        if mode == "retained":
            issue["continuation"] = provider_value({"state": "truncated", "textRef": "text:demo", "totalUnits": total})
        prop["read"] = {"api": "IUIAutomation", "issues": [issue]}
        if mode != "issue-only":
            prop["read"]["complete"] = False
    return prop


def editor(engine, field, mode, *, value=SAMPLE, primary=None, pages=True, total=16500, role="Edit", extra=()):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["edit"]))
    item = uia_node("edit", role, "Notes", (10, 10, 240, 60), "root", [], IsEnabled=True, IsPassword=False)
    if primary is not None:
        item["properties"].append(observed_text("Value.Value", primary, "complete"))
    item["properties"].extend([observed_text(field, value, mode, total), *extra])
    raw["nodes"].append(item)
    body = json.dumps({"version": 6, "session": raw["session"], "id": 1, "result": raw}).encode()
    frame = engine.open_read_envelope(body, len(body))["result"]
    frame.admit_nodes("session", "instance", "window", "surface", "root", "windows", 2, [], None)
    capture = frame.capture("window", ["nativeCapturedText"] if pages else [])
    snapshot = NativeSnapshot.number(capture, {"root": "0", "edit": "1"})
    return snapshot, DisplayDocument.tree(prepare_snapshot(snapshot, public_api=True)).scoped(("window",))


@pytest.mark.parametrize("field", ["Value.Value", "Text.DocumentRange"])
def test_incomplete_editor_value_identifies_only_the_captured_part(native_read, field):
    assert len(SAMPLE.encode("utf-16-le")) // 2 == 16384
    full = editor(native_read, field, "complete")
    limited = editor(native_read, field, "limited")
    retained = editor(native_read, field, "retained")
    assert "480/16383 chars" in full[1].text and "partial" not in full[1].text
    for snapshot, doc in (limited, retained):
        assert len(doc.text) < 1000 and "😀" in doc.text and "终点" in doc.text
        assert "480/16383 captured chars" in doc.text and "partial" in doc.text
        assert "captured details: element 1" in doc.text and "inside" not in doc.text
        assert SAMPLE in CapturedElementDetails.from_document(doc)(1).text
        assert snapshot.refs == {"0": "root", "1": "edit"}
    assert "no continuation" in limited[1].text and "read_text()" not in limited[1].text
    assert "read_text()" in retained[1].text and "16500 UTF-16 units" in retained[1].text
    assert "text:demo" not in retained[1].text
    scope = ("session", "instance", "window", "surface", "root")
    assert limited[0].numbered.retained_bindings(scope, False)[0][1]["text"] is None
    assert retained[0].numbered.retained_bindings(scope, False)[0][1]["text"]["text_ref"] == "text:demo"
    for before, after in ((full, limited), (limited, retained), (retained, limited), (limited, full)):
        assert after[1].text.splitlines()[-1] in delta(before, after)
    assert "17500 UTF-16 units" in delta(retained, editor(native_read, field, "retained", total=17500))
    assert delta(retained, retained) == "Tree: unchanged"


def test_secondary_field_or_unnegotiated_pages_do_not_offer_primary_read_text(native_read):
    field = "Text.DocumentRange"
    for options in ({"primary": ""}, {"pages": False}):
        snap, doc = editor(native_read, field, "retained", **options)
        assert "partial" in doc.text and "read_text()" not in doc.text
        assert SAMPLE in snap.numbered.element_details("1", [])
    assert 'Value: "", Document text:' in editor(native_read, field, "retained", primary="")[1].text


def test_short_incomplete_value_is_not_a_confirmed_clear(native_read):
    empty = editor(native_read, "Value.Value", "complete", value="")
    partial = editor(native_read, "Value.Value", "limited", value="")
    assert 'Value: ""' in empty[1].text and "partial" not in empty[1].text
    assert "partial" in partial[1].text and "partial" in delta(empty, partial)
    assert 'Value: ""' in delta(partial, empty)


def test_partial_value_does_not_require_a_known_editable_role(native_read):
    before = editor(native_read, "Value.Value", "complete", value="List", role="Group")
    after = editor(native_read, "Value.Value", "limited", value="List", role="Group")
    assert "partial" in after[1].text and "List" in after[1].text
    assert "partial" in delta(before, after) and "partial" not in delta(after, before)


def test_ax_partial_value_is_not_a_confirmed_clear(native_read):
    raw = observation("macos")
    field = ax_field("AXValue", "")
    field["read"] = {"complete": False, "issues": [{"reason": "truncated"}]}
    editor_node = macos_node("root", "AXTextField", "Notes", children=[])
    editor_node["properties"].append(field)
    raw["nodes"] = [editor_node]
    doc = DisplayDocument.tree(prepare_snapshot(number_capture(native_read, raw), public_api=True))
    assert "partial" in doc.text and "read_text()" not in doc.text


def editing_reports(*, focus=False, caret="unsupported", selection=None, relation=None):
    if selection is None:
        selection = {"collapsed": True, "text": ""}
    if relation is None:
        relation = uia_relation("LabeledBy", [], state="unsupported", certainty="unknown")
    return [
        property_row("windows.uia", "HasKeyboardFocus", provider_value(focus)),
        property_row("windows.uia", "Text.CaretRange", None, state=caret),
        property_row("windows.uia", "Text.Selection", provider_value({"ranges": [selection], "state": "complete"})),
        relation,
    ]


@pytest.mark.parametrize("mode", ["complete", "limited", "retained"])
@pytest.mark.parametrize("caret", ["unsupported", "not_read"])
def test_unfocused_editor_without_a_reported_position_can_excerpt(native_read, mode, caret):
    snapshot, doc = editor(native_read, "Text.DocumentRange", mode, extra=editing_reports(caret=caret))
    assert len(doc.text) < 1000 and "480/16383" in doc.text and "inside" not in doc.text
    assert ("partial" in doc.text) == (mode != "complete")
    assert "inside" in CapturedElementDetails.from_document(doc)(1).text
    assert snapshot.capture.node_view("edit")["text"]["selections"][0]["collapsed"] is True


@pytest.mark.parametrize(
    "extra",
    [
        editing_reports(focus=True),
        editing_reports(caret="error"),
        editing_reports(selection={"collapsed": False, "text": "inside"}),
        editing_reports(selection={"collapsed": True, "text": "inside"}),
        editing_reports(selection={"text": ""}),
        editing_reports(selection={"start": 8004, "text": ""}),
        editing_reports(relation=uia_relation("LabeledBy", ["root"])),
        editing_reports(relation=uia_relation("LabeledBy", [], state="partial")),
    ],
)
def test_uncertain_or_anchored_selection_keeps_all_captured_text(native_read, extra):
    _, doc = editor(native_read, "Text.DocumentRange", "limited", extra=extra)
    assert SAMPLE in doc.text and "partial" in doc.text


@pytest.mark.parametrize("field", ["Value.Value", "Text.DocumentRange"])
def test_explicit_truncation_does_not_bind_an_empty_prefix_as_complete_text(native_read, field):
    complete = editor(native_read, field, "complete", value="")
    partial = editor(native_read, field, "issue-only", value="")
    scope = ("session", "instance", "window", "surface", "root")
    assert complete[0].numbered.retained_bindings(scope, False)[0][1]["text"] == {"value": ""}
    assert partial[0].numbered.retained_bindings(scope, False)[0][1]["text"] is None
    assert "partial capture" in delta(complete, partial)
    assert 'Value: ""' in delta(partial, complete)


@pytest.mark.parametrize("field", ["Value.Value", "Text.DocumentRange"])
def test_invalid_continuation_keeps_the_reported_text_and_error_together(native_read, field):
    complete = editor(native_read, field, "complete", value="visible")
    invalid = editor(native_read, field, "retained", value="visible", total=2)
    scope = ("session", "instance", "window", "surface", "root")
    assert invalid[0].numbered.retained_bindings(scope, False)[0][1]["text"] is None
    assert "capture error" in invalid[1].text and "visible" in invalid[1].text
    assert "read_text()" not in invalid[1].text and "text:demo" not in invalid[1].text
    assert "capture error" in delta(complete, invalid)
    assert "Value: visible" in delta(invalid, complete)
    assert "continuation coverage is invalid" in invalid[0].numbered.element_details("1", [])


def test_partial_ax_value_equal_to_a_title_is_still_an_independent_report(native_read):
    raw = observation("macos")
    item = macos_node("root", "AXStaticText", "Notes", children=[])
    prop = ax_field("AXValue", "Notes")
    item["properties"].append(prop)
    raw["nodes"] = [item]

    def read():
        snapshot = number_capture(native_read, raw)
        return snapshot, DisplayDocument.tree(prepare_snapshot(snapshot)).scoped(("window",))

    complete = read()
    prop["read"] = {"complete": False}
    partial = read()
    assert complete[1].text.count("Notes") == 1
    assert "Notes, Value: [partial capture; no continuation] Notes" in partial[1].text
    assert "partial capture" in delta(complete, partial)
    assert "static text Name and value: Notes" in delta(partial, complete)
    assert delta(partial, partial) == "Tree: unchanged"


@pytest.mark.parametrize("field", ["Value.Value", "Text.DocumentRange"])
def test_matching_title_does_not_hide_value_status_or_current_text_pages(native_read, field):
    def read(mode, total=6):
        return editor(native_read, field, mode, value="Notes", total=total, role="Text")

    complete = read("complete")
    retained = read("retained")
    error = read("retained", total=2)
    assert complete[1].text.count("Notes") == 1
    for frame, status in ((retained, "partial capture"), (error, "capture error")):
        snapshot, doc = frame
        assert f"Notes, Value: [{status}" in doc.text and doc.text.count("Notes") == 2
        assert status in delta(complete, frame)
        assert "static text Name and value: Notes" in delta(frame, complete)
        evidence = snapshot.capture.lookup_evidence(["Name", field])["nodes"]
        assert next(n["values"] for n in evidence if n["node"] == "edit") == {"Name": "Notes", field: "Notes"}
    assert "read_text()" in retained[1].text and "read_text()" not in error[1].text
    assert "capture error" in delta(retained, error) and "read_text()" in delta(error, retained)


@pytest.mark.parametrize("role,reason", [("entry", "truncated"), ("document text", "partial")])
def test_atspi_incomplete_text_is_not_a_confirmed_clear_or_a_numeric_fallback(native_read, role, reason):
    raw = observation("linux")
    props = raw["nodes"][0]["properties"]
    props[0]["value"] = provider_value(role)
    text = property_row("linux.atspi", "Text.text", provider_value(""))
    props.extend([text, property_row("linux.atspi", "Value.currentValue", provider_value(42))])

    def read():
        snapshot = number_capture(native_read, raw)
        return snapshot, DisplayDocument.tree(prepare_snapshot(snapshot, public_api=True)).scoped(("window",))

    complete = read()
    text["read"] = {"issues": [{"reason": reason}]}
    partial = read()
    scope = ("session", "instance", "window", "surface", "root")
    assert complete[0].numbered.retained_bindings(scope, False)[0][0]["text"] == {"value": ""}
    assert partial[0].numbered.retained_bindings(scope, False)[0][0]["text"] is None
    assert "partial capture" in delta(complete, partial)
    assert '""' in delta(partial, complete)
    assert all("Range value: 42" in doc.text for _, doc in (complete, partial))
