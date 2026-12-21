# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A declaration over recorded leaf cells preserves each published binding, even in a partial table."""

import pytest

from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_table_command_context import commands, editable
from regression.accessibility.test_table_record_presentation import body
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, value

KEYS = ("AXPress", "AXShowMenu")
CELLS = "all cells in the listed records of table 1"


def document(engine, raw):
    return editable(engine, raw, features=())


def page(*, exception=False, button=False, swap=False, partial_row=False, span=False, second=False):
    def prefix(name, members, total):
        edge = ax_relation(name, members)
        changes = {"state": value("partial"), "total": value(total)}
        edge["read"]["complete"] = False
        edge["read"]["details"] = [[k, changes.get(k, v)] for k, v in edge["read"]["details"]]
        return edge

    raw = observation("macos")
    roots = ["table", "table2"] if second else ["table"]
    nodes = raw["nodes"] = [macos_node("root", "AXWindow", "Inventory", children=roots)]
    for root in roots:
        add_table(raw, root, prefix, exception, button, partial_row, span)
    if swap:
        nodes[3], nodes[4] = nodes[4], nodes[3]
    if button:
        extra = macos_node("button", "AXButton", "More", children=[], action="AXConfirm")
        extra["properties"].append(ax_relation("AXParent", ["c0-0"]))
        nodes.append(extra)
    return raw


def add_table(raw, root, prefix, exception, button, partial_row, span):
    suffix = "" if root == "table" else "+second"
    rows = [f"r{i}{suffix}" for i in range(20)]
    table = macos_node(root, "AXTable", "Inventory")
    table["properties"].extend([
        ax_relation("AXParent", ["root"]), ax_field("AXColumnCount", 4), ax_field("AXRowCount", 80),
        prefix("AXChildren", rows, 80), prefix("AXRows", rows, 80),
    ])
    nodes = raw["nodes"]
    nodes.append(table)
    for i, row_id in enumerate(rows):
        members = [f"c{i}-{j}{suffix}" for j in range(4)]
        row = macos_node(row_id, "AXRow", f"Parcel {i}")
        children = prefix("AXChildren", members, 5) if partial_row and i == 3 else ax_relation("AXChildren", members)
        row["properties"].extend([ax_relation("AXParent", [root]), ax_field("AXIndex", i), children])
        nodes.append(row)
        commands(raw, row_id, KEYS[:1])
        for j, token in enumerate(members):
            edited = exception and token == "c3-1"
            cell = macos_node(token, "AXCell", f"Item {i}-{j}", children=["button"] if button and i == j == 0 else [])
            cell["properties"].extend([
                ax_relation("AXParent", [row_id]), ax_field("AXValue", "Backorder" if edited else ""),
                ax_field("AXRowIndexRange", {"location": i, "length": 2 if span and i == j == 0 else 1}),
                ax_field("AXColumnIndexRange", {"location": j, "length": 1}),
            ])
            nodes.append(cell)
            commands(raw, token, KEYS[:1] if edited else KEYS)


def test_listed_cells_never_include_their_rows_or_the_unread_suffix(native_read):
    main = document(native_read, page())
    text = body(main)
    assert "20 of 80" in text
    assert f"Actions [{CELLS}]: AXPress, AXShowMenu" in text
    assert f'Value [{CELLS}]: ""' in text
    snap = main[0]
    assert snap.refs["17"] == "r3" and snap.refs["19"] == "c3-1" and snap.refs["101"] == "c19-3"
    for ref in ("17", "19", "101"):
        assert ("AXShowMenu" in snap.numbered.element_details(ref, [])) == (ref != "17")


def test_cell_exception_withdraws_and_restores_only_its_number(native_read):
    before, after = (document(native_read, page(exception=flag)) for flag in (False, True))
    for text in (body(after), delta(before, after)):
        assert f"Actions [{CELLS} except cell 19]: AXPress, AXShowMenu" in text
        assert f'Value [{CELLS} except cell 19]: ""' in text
        assert "19 Item 3-1, Value: Backorder, Actions: AXPress" in text
    assert "Actions [elements 19]: no longer shared" in delta(before, after)
    assert "Value [elements 19]: no longer shared" in delta(before, after)
    restored = delta(after, before)
    assert f"Actions [{CELLS}]: AXPress, AXShowMenu" in restored and f'Value [{CELLS}]: ""' in restored


@pytest.mark.parametrize("option", ["button", "partial_row", "span"])
def test_nonregular_members_and_child_controls_keep_explicit_bindings(native_read, option):
    pair = document(native_read, page(**{option: True}))
    text = body(pair)
    assert "listed records of table" not in text
    assert "AXShowMenu" in text and "Value" in text
    if option == "button":
        assert "More" in text and "AXConfirm" in text


def test_adjacent_tables_have_distinct_scopes_and_restore_twice(native_read):
    before, after = (document(native_read, page(second=True, exception=flag)) for flag in (False, True))
    text = body(after)
    other = "all cells in the listed records of table 102"
    assert f"Actions [{CELLS} except cell 19]" in text and f"Actions [{other}]" in text
    assert after[0].refs["120"] == "c3-1+second"
    for previous, current in [(before, after), (after, before)] * 2:
        changed = delta(previous, current)
        assert other not in changed and "table 102" not in changed
        assert (f"{CELLS} except cell 19" in changed) == (current is after)
        assert (f"Actions [{CELLS}]:" in changed) == (current is before)


def test_reordered_public_numbers_keep_exact_cell_bindings(native_read):
    pair = document(native_read, page(swap=True))
    assert pair[0].refs["3"] == "c0-1" and pair[0].refs["4"] == "c0-0"
    assert "4 Item 0-0 | 3 Item 0-1" in body(pair)


def test_same_cell_count_and_endpoints_with_a_new_middle_member(native_read):
    raw = page(second=True)
    old = document(native_read, raw)
    # Exchange the two centre cells while keeping every public ID and every
    # cell's own contents. The two table scopes differ only in their members.
    for index, target in ((17, "c3-1+second"), (118, "c3-1"), (19, "r3+second"), (120, "r3")):
        key, pos = ("AXChildren", 1) if index in (17, 118) else ("AXParent", 0)
        edge = next(p for p in raw["nodes"][index]["properties"] if p["key"][-1] == key)
        edge["value"]["data"]["items"][pos]["data"]["ref"] = target
    new = document(native_read, raw)
    assert old[0].refs == new[0].refs
    assert "18 Item 3-0 | 120 Item 3-1" in body(new)
    assert "119 Item 3-0 | 19 Item 3-1" in body(new)
    for previous, current in [(old, new), (new, old)] * 2:
        text = delta(previous, current)
        for number in (1, 102):
            assert f"Actions [all cells in the listed records of table {number}]" in text
            assert f"Value [all cells in the listed records of table {number}]" in text
        assert "19 Item 3-1" in text and "120 Item 3-1" in text


def test_unrecorded_header_cells_keep_their_own_value_and_commands(native_read):
    raw = page()
    props = raw["nodes"][1]["properties"]
    children = next(p for p in props if p["key"][-1] == "AXChildren")
    children["value"]["data"]["items"].extend(ax_relation("AXChildren", ["header"])["value"]["data"]["items"])
    header = macos_node("header", "AXList", "Column keys", children=["key"])
    header["properties"].append(ax_relation("AXParent", ["table"]))
    key = macos_node("key", "AXCell", "Key name", action="AXConfirm", children=[])
    key["properties"].extend([ax_relation("AXParent", ["header"]), ax_field("AXValue", "Legend")])
    raw["nodes"].extend([header, key])
    pair = document(native_read, raw)
    text = body(pair)
    assert f"Actions [{CELLS}]" in text and f"Value [{CELLS}]" in text
    assert "102 list Column keys" in text and "103 cell Key name, Value: Legend, Actions: AXConfirm" in text
    assert "AXShowMenu" not in pair[0].numbered.element_details("103", [])


def test_multiple_exceptions_name_exact_cells_and_only_the_changed_field(native_read):
    raw = page()
    for token in ("c3-1", "c3-2", "c3-3", "c8-0"):
        commands(raw, token, KEYS[:1])
    current = document(native_read, raw)
    assert f"Actions [{CELLS} except cells 19–21, 43]" in body(current)
    assert f'Value [{CELLS}]: ""' in body(current)
    for ref in ("18", "19", "20", "21", "43", "44"):
        detail = current[0].numbered.element_details(ref, [])
        assert ("AXShowMenu" in detail) == (ref in ("18", "44"))
