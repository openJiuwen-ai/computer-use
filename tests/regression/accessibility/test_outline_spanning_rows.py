# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A spanning outline row keeps its own tree before independently aligned records."""

from computer_use.identity import Record
from computer_use_mcp.output import ObservationPresenter

from regression.accessibility.test_read_incremental_context import captured
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import body, replace
from regression.accessibility.test_table_visible_rows import ax_table
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import property_row, provider_value


def mixed_outline(*, row_span=1, amount="Five", heading="Region"):
    raw = ax_table(["r1", "r2"])
    replace(raw, "table", ax_field("AXRole", "AXOutline"))
    for relation in ["AXChildren", "AXRows"]:
        replace(raw, "table", ax_relation(relation, ["r0", "r1", "r2"]))
    replace(raw, "table", ax_field("AXRowCount", 3))
    for i in range(3):
        replace(raw, f"r{i}", ax_field("AXDisclosureLevel", int(i > 0)))
    replace(raw, "r0", ax_field("AXDisclosing", True))
    for key in ["c00", "c01"]:
        replace(raw, key, ax_field("AXColumnIndexRange", {"location": 0, "length": 2}))
    replace(raw, "c00", ax_field("AXRowIndexRange", {"location": 0, "length": row_span}))
    replace(raw, "c00", ax_field("AXTitle", heading))
    replace(raw, "c21", ax_field("AXTitle", amount))
    for key in ["c00", "c21"]:
        actions = property_row("toolkit", "actions", provider_value([{"name": "AXPress"}]), read={"complete": True})
        replace(raw, key, actions)
    return raw


def test_overlapping_columns_stay_in_place_with_original_targets_and_diffs(native_read):
    source = Record()
    before = mixed_outline()
    after = mixed_outline(heading="Updated", amount="Six")
    ids = {node["id"]: str(i) for i, node in enumerate(before["nodes"])}
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)

    def deliver(raw):
        item = captured(native_read, source, raw, ids)
        text = presenter.text(item)
        presenter.delivered(item)
        assert item["refs"] == {v: k for k, v in ids.items()}
        assert "Presentation fallback" not in text
        return text

    try:
        text = deliver(before)
        assert "Records" in text and "Reported visible rows:" in text
        assert text.index("Record 0") < text.index("Field 0-1") < text.index("Records") < text.index("Record 1")
        assert text.count("Column: 1–2") == 2
        assert "selected" in text and "expanded" in text
        assert "Field 1-0" in next(line for line in text.splitlines() if "Record 1" in line)
        for raw, title, amount in ((after, "Updated", "Six"), (before, "Region", "Five")):
            change = deliver(raw)
            assert change.startswith("Tree: diff") and "Record 0" in change and "Record 2" in change
            assert "Record 1" not in change
            assert f"{ids['c00']} cell {title}" in change and "Column: 1–2" in change
            assert amount in change and ids["c21"] in change and "Column 2" in change
            assert change.count("AXPress") == 2
        assert "Tree: unchanged" in deliver(before)
    finally:
        presenter.close()


def test_overlapping_range_crossing_into_records_stays_explicit(native_read):
    text = body(document(native_read, mixed_outline(row_span=2)))
    assert "Presentation fallback" not in text and "Records" not in text
    assert "Row: 1–2, Column: 1–2" in text and "Row: 2, Column: 1" in text
    assert text.count("AXPress") == 2


def test_missing_column_does_not_turn_a_wide_outline_into_a_single_column_list(native_read):
    raw = mixed_outline()
    for node in raw["nodes"]:
        if node["id"] == "table":
            node["properties"] = [prop for prop in node["properties"] if prop["key"][-1] != "AXColumnCount"]
    for i in (1, 2):
        replace(raw, f"r{i}", ax_relation("AXChildren", [f"c{i}0"]))
    raw["nodes"] = [node for node in raw["nodes"] if node["id"] not in {"c11", "c21"}]
    text = body(document(native_read, raw))
    assert "Row: 2, Column: 1" in text and "Row: 3, Column: 1" in text
    assert "Outline level: 1" in text and "Presentation fallback" not in text


def test_one_focus_report_change_identifies_the_actual_cell_in_both_directions(native_read):
    def view(focused):
        raw = mixed_outline()
        for key in ("c10", "c11", "c20", "c21"):
            replace(raw, key, ax_field("AXFocused", focused if key == "c10" else True))
        return document(native_read, raw)

    before, after = view(True), view(False)
    cell = before[0].aliases["c10"]
    for change, focused in ((delta(before, after), False), (delta(after, before), True)):
        assert "Record 1" in change and "Record 2" not in change
        assert (f"{cell} (reports focus) Field 1-0" if focused else f"{cell} Field 1-0") in change


def test_separate_cell_editor_keeps_its_owning_column_in_diffs(native_read):
    def view(text):
        raw = mixed_outline()
        replace(raw, "c10", ax_relation("AXChildren", ["edit"]))
        editor = macos_node("edit", "AXTextField", "", children=[], action="AXConfirm")
        editor["properties"].extend([ax_field("AXValue", text), ax_relation("AXParent", ["c10"])])
        raw["nodes"].append(editor)
        return document(native_read, raw)

    before, after = view("Old"), view("New")
    ids = before[0].aliases
    for change, text in ((delta(before, after), "New"), (delta(after, before), "Old")):
        assert "Column 1" in change and "Record 1" in change and "Record 2" not in change
        assert f"Within cell {ids['c10']}:" in change
        assert f"{ids['edit']} text field Value: {text}, Actions: AXConfirm" in change


def test_changed_amount_keeps_the_short_nested_first_column_of_an_unnamed_row(native_read):
    def view(amount, *, name="", title="Ocean Supplies", disabled=False):
        raw = mixed_outline()
        for i, value in [(1, title), (2, "Another supplier")]:
            cell, editor = f"c{i}0", f"edit{i}"
            replace(raw, f"r{i}", ax_field("AXTitle", name))
            replace(raw, cell, ax_field("AXTitle", ""))
            replace(raw, cell, ax_relation("AXChildren", [editor]))
            field = macos_node(editor, "AXTextField", "", children=[], action="AXConfirm")
            field["properties"].extend([ax_field("AXValue", value), ax_relation("AXParent", [cell])])
            if disabled:
                field["properties"].append(ax_field("AXEnabled", False))
            raw["nodes"].append(field)
        replace(raw, "c11", ax_field("AXTitle", amount))
        return document(native_read, raw)

    before, after = view("15"), view("25")
    ids = before[0].aliases
    for change, amount in [(delta(before, after), "25"), (delta(after, before), "15")]:
        assert "Column 2" in change and f"{ids['c11']} {amount}" in change
        assert f"Within cell {ids['c10']}:" in change
        assert change.count("Ocean Supplies") == 1 and "Another supplier" not in change
        context = next(line for line in change.splitlines() if "Ocean Supplies" in line)
        assert context.startswith(" ") and f"{ids['edit1']} text field Value: Ocean Supplies" in context
        assert "AXConfirm" not in context
    assert delta(after, after) == "Tree: unchanged"

    disabled = delta(view("15", disabled=True), view("25", disabled=True))
    assert f"{ids['edit1']} text field (disabled) Value: Ocean Supplies" in disabled

    renamed = delta(before, view("25", title="New, Actions: AXShowMenu"))
    assert renamed.count(f"Within cell {ids['c10']}:") == 1
    assert renamed.count('Value: "New, Actions: AXShowMenu", Actions: AXConfirm') == 1
    assert "Ocean Supplies" not in renamed
    title = "New, Actions: AXShowMenu"
    changed = delta(view("15", title=title), view("25", title=title))
    assert changed.count('Value: "New, Actions: AXShowMenu"') == 1 and "AXConfirm" not in changed
    named = delta(view("15", name="Order A"), view("25", name="Order A"))
    assert "Order A" in named and "Ocean Supplies" not in named
    long_title = "Long description " * 25
    assert "Long description" not in delta(view("15", title=long_title), view("25", title=long_title))


def test_an_icon_change_keeps_the_unchanged_record_name_once(native_read):
    def view(order, focused, title="Juniper"):
        raw = mixed_outline()
        replace(raw, "r1", ax_field("AXTitle", ""))
        replace(raw, "c10", ax_field("AXTitle", ""))
        replace(raw, "c10", ax_relation("AXChildren", order))
        icon = macos_node("icon", "AXImage", "", children=[])
        icon["properties"].extend([ax_relation("AXParent", ["c10"]), ax_field("AXFocused", focused)])
        editor = macos_node("editor", "AXTextField", "", children=[], action="AXConfirm")
        editor["properties"].extend([ax_relation("AXParent", ["c10"]), ax_field("AXValue", title)])
        raw["nodes"].extend([icon, editor])
        return document(native_read, raw)

    for order in (["icon", "editor"], ["editor", "icon"]):
        before, after = view(order, False), view(order, True)
        ids = before[0].aliases
        for update in (delta(before, after), delta(after, before)):
            assert f"Within cell {ids['c10']}:" in update and f"{ids['icon']} image" in update
            assert update.count(f"{ids['editor']} text field Value: Juniper") == 1
            assert "AXConfirm" not in update and "Record 2" not in update
        renamed = delta(before, view(order, True, "Cedar"))
        assert renamed.count("Value: Cedar, Actions: AXConfirm") == 1 and "Juniper" not in renamed
