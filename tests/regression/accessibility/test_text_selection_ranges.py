# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep independent selection reports, raw offsets and control bindings when a range is uncertain."""

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.test_migrated_read_projection import ax_field, macos_node, number_capture
from regression.test_migrated_read_provider_facts import observation, open_capture, property_row, provider_value, value


def _ax_range(location, length):
    return value(
        {
            "fields": [
                [name, value({"integer": str(number)}, "CFIndex")]
                for name, number in (("location", location), ("length", length))
            ]
        },
        "AXValue.CFRange",
    )


def _editor_with_range(engine, *properties, role="AXTextArea", content="Initial note"):
    raw = observation("macos")
    editor = macos_node("root", role, "Memo", children=[])
    editor["properties"].extend([
        ax_field("AXFocused", False),
        ax_field("AXValue", content),
        ax_field("settable.AXSelectedText", True),
        *properties,
    ])
    raw["nodes"] = [editor]
    snapshot = number_capture(engine, raw)
    view = DisplayDocument.tree(prepare_snapshot(snapshot, public_api=True)).scoped(("form",))
    return snapshot, view


def test_contradictory_ax_selection_keeps_reports_and_control_without_a_false_position(native_read):
    snapshot, document = _editor_with_range(
        native_read,
        ax_field("AXSelectedText", ""),
        property_row("macos.ax", "AXSelectedTextRange", _ax_range(31, 4294967289)),
    )
    assert "Initial note" in document.text
    assert "4294967320" not in document.text
    assert "Text selection [0] (conflict)" in document.text
    assert "position unknown" in document.text
    assert snapshot.refs["0"] == "root"
    node = snapshot.capture.node_view("root")
    assert node["text"]["selected_text"] == ""
    assert "collapsed" not in node["text"]["selections"][0]
    assert any(action["kind"] == "replace_selection" and action["available"] for action in node["actions"])
    detail = snapshot.numbered.element_details("0", ["form"])
    assert "AXSelectedText" in detail and '"location":31' in detail and '"length":4294967289' in detail


@pytest.mark.parametrize("length", [-1, 2**64 - 1])
def test_unusable_ax_length_does_not_discard_the_start_or_abort_the_window(native_read, length):
    snapshot, document = _editor_with_range(
        native_read,
        property_row("macos.ax", "AXSelectedTextRange", _ax_range(3, length)),
    )
    assert "Initial note" in document.text
    assert "start=3, end=unknown" in document.text
    assert "not collapsed" not in document.text
    assert str(length) in snapshot.numbered.element_details("0", ["form"])


@pytest.mark.parametrize("platform", ["windows", "linux"])
def test_bad_range_endpoint_leaves_independent_text_ranges_available(native_read, platform):
    raw = observation(platform)
    root = raw["nodes"][0]
    ranges = [{"start": 4, "end": 2**64 - 1}, {"start": 1, "end": 2}]
    if platform == "windows":
        name = "Text.Selection"
        data = {"ranges": ranges, "state": "complete"}
    else:
        name, data = "Text.selections", ranges
    root["properties"].append(property_row(root["source"], name, provider_value(data)))
    snapshot = number_capture(native_read, raw)
    text = DisplayDocument.tree(prepare_snapshot(snapshot, public_api=True)).text
    assert "start=4, end=unknown" in text and "[1, 2)" in text
    assert str(2**64 - 1) in snapshot.numbered.element_details("0", ["form"])


def test_ax_reported_count_applies_to_each_range_without_using_a_value_preview(native_read):
    snapshot, document = _editor_with_range(
        native_read,
        ax_field("AXSelectedTextRanges", [{"location": 31, "length": 3}, {"location": 18, "length": 2}]),
        ax_field("AXSelectedText", ""),
        ax_field("AXNumberOfCharacters", 32),
    )
    assert "start=31, end=unknown" in document.text and "[18, 20)" in document.text
    detail = snapshot.numbered.element_details("0", ["form"])
    assert "AXNumberOfCharacters" in detail and '"location":31' in detail


def test_ax_nonempty_reports_with_distinct_lengths_stay_available(native_read):
    snapshot, document = _editor_with_range(
        native_read,
        ax_field("AXSelectedTextRange", {"location": 2, "length": 4}),
        ax_field("AXSelectedText", "a\nb"),
    )
    assert "[2, 6)" in document.text
    assert snapshot.capture.node_view("root")["text"]["selected_text"] == "a\nb"
    detail = snapshot.numbered.element_details("0", ["form"])
    assert "different UTF-16 lengths" in detail


@pytest.mark.parametrize(
    ("selected", "length", "extra"),
    [
        (ax_field("AXSelectedText", "🙂"), 2, ()),
        (dict(ax_field("AXSelectedText", ""), read={"complete": False}), 3, ()),
        (ax_field("AXSelectedText", ""), 3, (ax_field("AXSubrole", "AXSecureTextField"),)),
        (ax_field("AXSelectedText", "word"), 4, (dict(ax_field("AXNumberOfCharacters", 12), read={"complete": False}),)),
    ],
)
def test_ax_position_is_independent_of_value_preview_and_unreliable_text(native_read, selected, length, extra):
    _, document = _editor_with_range(
        native_read,
        selected,
        ax_field("AXSelectedTextRange", {"location": 19, "length": length}),
        *extra,
    )
    assert f"[19, {19 + length})" in document.text
    assert "conflict" not in document.text and "different UTF-16 lengths" not in document.text


@pytest.mark.parametrize("location", [2**32 - 1, 2**63 - 10])
def test_ax_wide_offsets_are_not_truncated_without_independent_counterevidence(native_read, location):
    _, document = _editor_with_range(
        native_read,
        property_row("macos.ax", "AXSelectedTextRange", _ax_range(location, 20)),
    )
    assert f"[{location}, {location + 20})" in document.text


def test_ax_not_found_remains_a_missing_position(native_read):
    snapshot, document = _editor_with_range(
        native_read,
        property_row("macos.ax", "AXSelectedTextRange", _ax_range(2**63 - 1, 0)),
    )
    assert "Text selection [0]" not in document.text
    assert "NSNotFound" in snapshot.numbered.element_details("0", ["form"])


@pytest.mark.parametrize("after_count", [2, 3])
def test_only_verified_full_ax_text_can_bound_positions(native_read, after_count):
    counts = {
        "character_count_before": 3,
        "character_count_after": after_count,
        "character_count_before_status": 0,
        "character_count_after_status": 0,
        "native_status": 0,
    }
    snapshot, document = _editor_with_range(
        native_read,
        ax_field("AXSelectedTextRange", {"location": 2, "length": 3}),
        ax_field("AXSubrole", "AXSearchField"),
        property_row(
            "macos.ax",
            "AXStringForRange",
            value("A🙂"),
            arguments=[_ax_range(0, 3)],
            read={
                "complete": True,
                "api": "AXUIElementCopyParameterizedAttributeValue",
                "details": [[key, value(number)] for key, number in counts.items()],
            },
        ),
        content="",
    )
    if after_count == 3:
        assert snapshot.capture.node_view("root")["text"]["content"] == "A🙂"
        assert "start=2, end=unknown" in document.text
    else:
        assert "[2, 5)" in document.text


def _selection_delta(before, after):
    old, previous = before
    new, current = after
    baseline = ComparisonDocument.from_spill_data(ComparisonDocument.capture(previous).spill_data())
    return render_document(current, plan_document_diff(baseline, current, old.refs, new.refs), public_api=True)


def test_selection_conflict_and_recovery_survive_baseline_eviction(native_read):
    def observe(length):
        return _editor_with_range(
            native_read,
            ax_field("AXSelectedText", "Ini"),
            ax_field("AXSelectedTextRange", {"location": 0, "length": length}),
        )

    reported = observe(3)
    inconsistent = observe(0)
    uncertain = _selection_delta(reported, inconsistent)
    assert "Text selection [0] (conflict)" in uncertain and "position unknown" in uncertain
    assert "[0,0)" not in uncertain
    assert "[0, 3)" in _selection_delta(inconsistent, reported)
    assert "Tree: unchanged" in _selection_delta(inconsistent, inconsistent)


def test_conflicting_ax_range_reports_are_distinct_from_a_missing_report(native_read):
    selected = ax_field("AXSelectedText", "")
    one = ax_field("AXSelectedTextRange", {"location": 1, "length": 2})
    many = ax_field("AXSelectedTextRanges", [{"location": 3, "length": 4}, {"location": 7, "length": 2}])
    absent = _editor_with_range(native_read, selected)
    multiple = _editor_with_range(native_read, selected, many)
    conflict = _editor_with_range(native_read, selected, one, many)
    statement = "Text selection [0] (conflict)"
    assert statement in conflict[1].text and "0 ranges" not in conflict[1].text
    detail = conflict[0].numbered.element_details("0", ["form"])
    assert all(f'"start":{start}' in detail for start in (1, 3, 7))
    for prior in (absent, multiple):
        update = _selection_delta(prior, conflict)
        assert statement in update and "no longer reported" not in update
    assert "[3, 7)" in _selection_delta(conflict, multiple)
    assert "no longer reported" in _selection_delta(conflict, absent)


@pytest.mark.parametrize("field", ["AXSelectedText", "AXSelectedTextRange"])
def test_ax_selection_with_a_read_issue_cannot_conflict_with_an_independent_value(native_read, field):
    rows = [ax_field("AXSelectedText", ""), ax_field("AXSelectedTextRange", {"location": 1, "length": 3})]
    for row in rows:
        if row["key"][1] == field:
            row["read"] = {"issues": [{"reason": "truncated", "detail": "only a prefix was captured"}]}
    _, document = _editor_with_range(native_read, *rows)
    assert "[1, 4)" in document.text and "conflict" not in document.text


@pytest.mark.parametrize("completion", [{}, {"complete": True}, {"complete": False}])
def test_ax_text_reports_keep_explicit_truncation_local_to_the_affected_fields(native_read, completion):
    raw = observation("macos")
    issue = {"issues": [{"reason": "truncated", "detail": "Only a prefix was captured."}], **completion}
    raw["nodes"][0]["properties"] = [
        property_row("macos.ax", "AXRole", value("AXTextField")),
        property_row("macos.ax", "AXTitle", value("Name"), read=issue),
        property_row("macos.ax", "AXValue", value("Name"), read=issue),
        property_row("macos.ax", "AXPlaceholderValue", value("Name"), read=issue),
        property_row("macos.ax", "AXHelp", value("Enter name")),
    ]
    capture = open_capture(native_read, raw)
    snapshot = NativeSnapshot.number(capture, {"root": "0"})
    details = snapshot.numbered.element_details("0", [])
    for key in ("name", "control_value.value", "placeholder"):
        assert f'"{key}" status: {{"state":"partial"' in details
    assert "Only a prefix was captured." in details
    assert '"help" status:' not in details and "Enter name" in details


def test_ax_unusable_range_cannot_preserve_a_start_beyond_the_reported_count(native_read):
    snapshot, document = _editor_with_range(
        native_read,
        property_row("macos.ax", "AXSelectedTextRange", _ax_range(90, -1)),
        ax_field("AXNumberOfCharacters", 12),
    )
    assert "position unknown" in document.text and "start=90" not in document.text
    detail = snapshot.numbered.element_details("0", ["form"])
    assert '"location":90' in detail and '"length":-1' in detail
