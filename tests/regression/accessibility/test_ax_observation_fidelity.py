# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Rendered AX observations must preserve the provider's targets, geometry, and reported state."""

import re

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.delivery.coverage import document_coverage
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.test_migrated_read_projection import (
    ax_field,
    ax_relation,
    compound_records,
    macos_node,
    number_capture,
    uia_relation,
)
from regression.test_migrated_read_provider_facts import observation, open_capture, property_row, value


@pytest.mark.parametrize("target", ["cell", "nested"])
def test_outline_mixed_visibility_keeps_the_actionable_target_in_view(native_read, target):
    snapshot, document = compound_records(native_read, cell_action="AXPress", clip_first=True, visible_target=target)
    ref = snapshot.aliases["c0" if target == "cell" else "t0"]
    assert snapshot.refs[ref] in {"c0", "t0"}
    assert "Partly visible:" in document.text
    mixed = document.text.split("Partly visible:", 1)[1].split("Window bounds", 1)[0]
    assert re.search(rf"\b{ref}\b", mixed) and "Outside viewport:" not in mixed


@pytest.mark.parametrize("duplicate,complete", [(False, True), (True, True), (False, False)])
def test_replaced_native_control_never_inherits_the_original_id(native_read, duplicate, complete):
    def frame(token, reference):
        raw = observation("macos")
        root = macos_node("root", "AXWindow", "Panel", children=[token, "peer"])
        if not complete:
            relation = root["properties"][-1]["read"]
            relation.update(
                complete=False,
                details=[
                    [k, value(v)]
                    for k, v in (("relation", True), ("state", "partial"), ("certainty", "confirmed"), ("total", 3))
                ],
            )
        raw["nodes"] = [root]
        for t, ident in ((token, "export"), ("peer", "export" if duplicate else "peer")):
            item = macos_node(t, "AXButton", "Export", action="AXPress")
            item["properties"].append(ax_field("AXIdentifier", ident))
            raw["nodes"].append(item)
        snap = NativeSnapshot.number(open_capture(native_read, raw), {"root": "0", token: reference, "peer": "8"})
        return snap, DisplayDocument.tree(prepare_snapshot(snap)).scoped(("panel",))

    previous, before = frame("old-instance", "1")
    current, after = frame("new-instance", "9")
    baseline = ComparisonDocument.from_spill_data(ComparisonDocument.capture(before).spill_data())
    plan = plan_document_diff(
        baseline, after, previous.refs, current.refs, coverage=(document_coverage(before), document_coverage(after))
    )
    delta = render_document(after, plan, public_api=True)
    assert plan.mode == "diff" and "9 button Export" in delta
    assert previous.refs["1"] == "old-instance" and current.refs["9"] == "new-instance" and "1" not in current.refs
    implicit = plan_document_diff(before, after, previous.refs, current.refs)
    assert render_document(after, implicit, public_api=True) == delta
    uncertain = plan_document_diff(baseline, after, previous.refs, current.refs)
    assert "Not observed in this read: 1" in render_document(after, uncertain, public_api=True)
    assert "Updated element IDs:" not in delta
    assert ("Removed element IDs: 1" if complete else "Not observed in this read: 1") in delta

    same, renumbered = frame("old-instance", "9")
    plan = plan_document_diff(
        baseline,
        renumbered,
        previous.refs,
        same.refs,
        coverage=(document_coverage(before), document_coverage(renumbered)),
    )
    delta = render_document(renumbered, plan, public_api=True)
    assert "Updated element IDs: 1 → 9" in delta
    assert "Removed element IDs: 1" not in delta and "Not observed in this read: 1" not in delta


def test_selection_note_eviction_preserves_the_captured_selection(native_read):
    def capture(selected):
        raw = observation("macos")
        raw["nodes"] = [macos_node("root", "AXWindow", "Form", children=list("abcd"))]
        for token in "abcd":
            field = macos_node(token, "AXTextField", token, children=[])
            field["properties"].append(ax_field("AXValue", "word"))
            if token in selected:
                field["properties"].extend(
                    [
                        ax_field("AXSelectedText", "word"),
                        ax_field("AXSelectedTextRange", {"location": 0, "length": 4}),
                    ]
                )
            raw["nodes"].append(field)
        snap = number_capture(native_read, raw)
        return snap, DisplayDocument.tree(prepare_snapshot(snap)).scoped(("form",))

    old, before = capture("bcd")
    new, after = capture("abcd")
    assert "Text selection [4]" in before.text and "More in captured details." in after.text
    assert new.capture.node_view("d")["text"]["selections"] == old.capture.node_view("d")["text"]["selections"]
    baseline = ComparisonDocument.from_spill_data(ComparisonDocument.capture(before).spill_data())
    delta = render_document(after, plan_document_diff(baseline, after, old.refs, new.refs), public_api=True)
    assert "Text selection [1]" in delta and "Text selection [4]: no longer reported." not in delta
    cleared, cleared_doc = capture("bc")
    removed = render_document(
        cleared_doc, plan_document_diff(before, cleared_doc, old.refs, cleared.refs), public_api=True
    )
    assert "Text selection [4]: no longer reported." in removed


class PaginationControlsUsedAsHeadings(AssertionError):
    """Geometry assigned a pagination command to the table's column heading."""


@pytest.mark.parametrize("headers", [
    pytest.param("none", marks=pytest.mark.xfail(
        raises=PaginationControlsUsedAsHeadings, strict=True,
        reason="Without declared headers develop labels table columns with adjacent pagination buttons",
    )),
    "table", "indexed", "cell",
])
def test_pagination_controls_above_table_remain_independent_of_column_headings(native_read, headers):
    def node(token, role, name, parent, children=(), box=None, fields=()):
        item = macos_node(token, role, name, box=box, action="AXPress" if role == "AXButton" else None)
        item["properties"].append(ax_relation("AXChildren", children))
        if parent:
            item["properties"].append(ax_relation("AXParent", [parent]))
        item["properties"].extend(ax_field(key, data) for key, data in fields)
        return item

    raw = observation("macos")
    rows, header_ids = ["r0", "r1", "r2"], ["name", "size"]
    table = node("table", "AXTable", "Files", "root", rows, fields=[("AXColumnCount", 2), ("AXRowCount", 3)])
    table["properties"].extend([ax_relation("AXRows", rows), ax_relation("AXVisibleRows", rows)])
    raw["nodes"] = [
        node("root", "AXScrollArea", "", None, ["table", "prev", "next"], (0, 0, 240, 100)),
        table,
        node("prev", "AXButton", "Previous page", "root", box=(0, 0, 120, 20)),
        node("next", "AXButton", "Next page", "root", box=(120, 0, 120, 20)),
    ]
    for i, row in enumerate(rows):
        cells = [f"{row}c{j}" for j in range(2)]
        y = 20 + 30 * i
        raw["nodes"].append(node(row, "AXRow", "", "table", cells, (0, y, 240, 30), [("AXIndex", i)]))
        for j, token in enumerate(cells):
            item = node(
                token,
                "AXCell",
                f"Value {i}-{j}",
                row,
                box=(120 * j, y, 120, 30),
                fields=[
                    ("AXRowIndexRange", {"location": i, "length": 1}),
                    ("AXColumnIndexRange", {"location": j, "length": 1}),
                ],
            )
            if headers == "cell":
                item["properties"].append(ax_relation("AXColumnHeaderUIElements", [header_ids[j]]))
            raw["nodes"].append(item)
    if headers != "none":
        if headers != "cell":
            table["properties"].append(ax_relation("AXColumnHeaderUIElements", list(reversed(header_ids))))
        for index, (token, title) in enumerate(zip(header_ids, ("Name", "Size"), strict=True)):
            raw["nodes"].append(
                node(token, "AXColumn", title, "table", fields=[("AXIndex", index)] if headers == "indexed" else [])
            )
    snap = number_capture(native_read, raw)
    text = DisplayDocument.tree(prepare_snapshot(snap)).text
    heading = next(line for line in text.splitlines() if "Rows [row]" in line)
    if "Previous page" in heading or "Next page" in heading:
        raise PaginationControlsUsedAsHeadings(heading)
    assert all(
        f"{snap.aliases[key]} button {title}" in text
        for key, title in (("prev", "Previous page"), ("next", "Next page"))
    )
    if headers in ("indexed", "cell"):
        assert heading.index("Name") < heading.index("Size")
    else:
        assert "Column 1" in heading and "Column 2" in heading
    if headers == "table":
        assert "Name" in text and "Size" in text


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_session_numbering_distinguishes_a_button_rename_from_replacement(native_read, platform):
    from computer_use.interaction.read.numbering.pipeline import number_snapshots
    from computer_use.interaction.read.numbering.references import read_references

    def capture(token, title):
        raw = observation(platform)
        if platform == "macos":
            root = macos_node("root", "AXWindow", "Order", children=[token])
            button = macos_node(token, "AXButton", title, action="AXPress")
            button["properties"].append(ax_field("AXIdentifier", "primary"))
        else:
            root = raw["nodes"][0]
            root["properties"].append(uia_relation("RawViewChildren", [token]))
            button = {
                "id": token,
                "kind": "element",
                "source": "windows.uia",
                "nativeType": "IUIAutomationElement",
                "properties": [
                    property_row("windows.uia", "ControlType", value("ControlType.Button")),
                    property_row("windows.uia", "Name", value(title)),
                    property_row("windows.uia", "AutomationId", value("primary")),
                    uia_relation("RawViewParent", ["root"]),
                    uia_relation("RawViewChildren", []),
                ],
            }
        raw["nodes"] = [root, button]
        return number_capture(native_read, raw)

    initial = capture("first", "Review order")
    allocator = read_references(initial.session, platform)
    first, renamed, replacement = [
        number_snapshots((snapshot,), allocator)[0]
        for snapshot in (initial, capture("first", "Review details"), capture("next", "Submit order"))
    ]
    number = first.aliases["first"]
    assert renamed.aliases["first"] == number and number not in replacement.refs
    documents = [
        DisplayDocument.tree(prepare_snapshot(snap)).scoped(("order",)) for snap in (first, renamed, replacement)
    ]
    edit = render_document(documents[1], plan_document_diff(*documents[:2], first.refs, renamed.refs), public_api=True)
    swap = render_document(
        documents[2], plan_document_diff(*documents[1:], renamed.refs, replacement.refs), public_api=True
    )
    assert f"{number} button Review details" in edit and "Removed element IDs" not in edit
    assert f"Removed element IDs: {number}" in swap and "Updated element IDs" not in swap
    assert f"{replacement.aliases['next']} button Submit order" in swap
