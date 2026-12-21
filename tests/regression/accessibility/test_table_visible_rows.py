# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Viewport, capture progress and multi-selection are independent facts."""

from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, value


def ax_table(visible, *, partial=False, count=3):
    def relation(name, targets, *, total=None):
        edge = ax_relation(name, targets)
        if total is not None:
            changes = {"state": value("partial"), "total": value(total)}
            edge["read"]["complete"] = False
            edge["read"]["details"] = [[k, changes.get(k, v)] for k, v in edge["read"]["details"]]
        return edge

    raw = observation("macos")
    rows = [f"r{i}" for i in range(count)]
    table = macos_node("table", "AXTable", "Orders")
    table["properties"].extend(
        [
            ax_relation("AXParent", ["root"]),
            ax_field("AXColumnCount", 2),
            ax_field("AXRowCount", 20),
            relation("AXChildren", rows, total=20),
            relation("AXRows", rows, total=20),
            relation("AXVisibleRows", visible, total=count if partial else None),
            relation("AXSelectedRows", ["r1"], total=2),
            ax_field("settable.AXSelectedRows", True),
        ]
    )
    raw["nodes"] = [macos_node("root", "AXWindow", "Orders", children=["table"]), table]
    for i, key in enumerate(rows):
        children = [f"c{i}0", f"c{i}1"]
        row = macos_node(key, "AXRow", f"Record {i}", children=children)
        row["properties"].extend([ax_relation("AXParent", ["table"]), ax_field("AXIndex", i)])
        raw["nodes"].append(row)
        for j, token in enumerate(children):
            cell = macos_node(token, "AXCell", f"Field {i}-{j}", children=[])
            cell["properties"].extend(
                [
                    ax_relation("AXParent", [key]),
                    ax_field("AXRowIndexRange", {"location": i, "length": 1}),
                    ax_field("AXColumnIndexRange", {"location": j, "length": 1}),
                ]
            )
            raw["nodes"].append(cell)
    return raw


def read(pair):
    return render_document(pair[1], public_api=True)


def test_visible_rows_change_without_removing_a_captured_member(native_read):
    before = document(native_read, ax_table(["r0", "r1"]))
    after = document(native_read, ax_table(["r1", "r2"]))
    refs = after[0].aliases
    content = read(after)
    assert "Presentation fallback" not in content
    assert "3 of 20" in content and "Field 0-0" in content
    assert "1 listed of 2" in content and f"Selected rows of {refs['table']}: {refs['r1']}" in content
    status = f"Reported visible rows: elements {refs['r1']}, {refs['r2']}"
    assert status in content
    change = delta(before, after)
    assert status in change and "Field 0-0" not in change
    assert before[0].refs == after[0].refs


def test_partial_visible_probe_is_not_a_complete_viewport(native_read):
    pair = document(native_read, ax_table(["r1"], partial=True))
    content = read(pair)
    assert "Presentation fallback" not in content
    assert f"Reported visible rows (partial): element {pair[0].aliases['r1']}" in content
    assert "3 of 20" in content and "Field 2-1" in content


def test_independent_row_button_remains_under_its_owner(native_read):
    raw = ax_table(["r1"])
    props = next(node["properties"] for node in raw["nodes"] if node["id"] == "r1")
    pos = next(i for i, prop in enumerate(props) if prop["key"][-1] == "AXChildren")
    props[pos] = ax_relation("AXChildren", ["c10", "c11", "open"])
    button = macos_node("open", "AXButton", "Show receipt", children=[], action="AXPress")
    button["properties"].append(ax_relation("AXParent", ["r1"]))
    raw["nodes"].append(button)
    pair = document(native_read, raw)
    content = read(pair)
    assert "Presentation fallback" not in content
    lines = content.splitlines()
    line = next(i for i, text in enumerate(lines) if "Record 1" in text)
    assert "Field 1-0" in lines[line] and "Field 1-1" in lines[line]
    assert lines[line + 1].lstrip().startswith(pair[0].aliases["open"] + " ")
    assert "Show receipt" in lines[line + 1] and "AXPress" in lines[line + 1]
    assert content.count("Show receipt") == 1


def test_visible_run_uses_actual_row_anchors_and_survives_scrolling(native_read):
    rows = [f"r{i}" for i in range(12)]
    before = document(native_read, ax_table(rows[:11], count=len(rows)))
    after = document(native_read, ax_table(rows[1:], count=len(rows)))
    refs = after[0].aliases
    span = f"11 listed rows from element {refs['r1']} through element {refs['r11']}"
    declaration = f"Reported visible rows: {span}"
    assert declaration in read(after)
    assert declaration in delta(before, after)
    assert after[0].refs == before[0].refs
    content = read(after)
    for i, row in enumerate(rows):
        assert after[0].refs[refs[row]] == row and f"Record {i}" in content
    partial = document(native_read, ax_table(rows[1:], count=len(rows), partial=True))
    assert f"Reported visible rows (partial): {span}" in read(partial)


def test_hole_in_visible_run_still_lists_individual_members(native_read):
    members = [f"r{i}" for i in range(12) if i != 7]
    pair = document(native_read, ax_table(members, count=12))
    ids = ", ".join(pair[0].aliases[key] for key in members)
    assert f"Reported visible rows: elements {ids}" in read(pair)
    complete = document(native_read, ax_table([f"r{i}" for i in range(12)], count=12))
    assert f"Reported visible rows: elements {ids}" in delta(complete, pair)


def test_scrambled_visible_members_do_not_invent_an_interval(native_read):
    members = [f"r{i}" for i in range(12)]
    members[3], members[8] = members[8], members[3]
    pair = document(native_read, ax_table(members, count=12))
    assert "Reported visible rows: elements " in read(pair)
    assert "listed rows from" not in read(pair)
