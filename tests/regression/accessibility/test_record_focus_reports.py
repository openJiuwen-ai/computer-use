# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A column can stop reporting focus without rewriting every other row or moving the real keyboard focus."""

import pytest
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails

from regression.accessibility.test_outline_spanning_rows import mixed_outline
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import replace
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import property_row, provider_value


def four_columns(exception=None):
    raw = mixed_outline()
    replace(raw, "table", ax_field("AXColumnCount", 4))
    for key in ("c00", "c01"):
        replace(raw, key, ax_field("AXColumnIndexRange", {"location": 0, "length": 4}))
    for i in (1, 2):
        tokens = [f"c{i}{j}" for j in range(4)]
        replace(raw, f"r{i}", ax_relation("AXChildren", tokens))
        for j, token in enumerate(tokens):
            if j >= 2:
                cell = macos_node(token, "AXCell", f"Field {i}-{j}", children=[])
                raw["nodes"].append(cell)
                replace(raw, token, ax_relation("AXParent", [f"r{i}"]))
                replace(raw, token, ax_field("AXRowIndexRange", {"location": i, "length": 1}))
                replace(raw, token, ax_field("AXColumnIndexRange", {"location": j, "length": 1}))
            report = exception if token == "c12" else None
            if report != "missing":
                prop = ax_field("AXFocused", report != "false")
                if report == "partial":
                    prop["read"] = {"complete": False}
                replace(raw, token, prop)
            if report == "selected":
                replace(raw, token, ax_field("AXSelected", True))
    return raw


def test_only_the_displayed_cells_share_focus_reports_inside_each_record(native_read):
    snap, doc = document(native_read, four_columns())
    assert doc.text.count("all cells report focus") == 2
    assert "(reports focus)" not in doc.text
    assert "all cells report focus" not in next(line for line in doc.text.splitlines() if "Record 0" in line)
    for i in (1, 2):
        text = next(line for line in doc.text.splitlines() if f"Record {i}" in line)
        assert "all cells report focus | " in text
        for j in range(4):
            ref = snap.aliases[f"c{i}{j}"]
            assert f"| {ref} " in text
            details = CapturedElementDetails.from_document(doc)(int(ref)).text
            assert '"states.focused": true' in details


@pytest.mark.parametrize("report", ["false", "partial", "missing", "selected"])
def test_changed_cell_evidence_stays_with_its_record_in_both_directions(native_read, report):
    before = document(native_read, four_columns())
    after = document(native_read, four_columns(report))
    assert before[0].refs == after[0].refs
    ref = after[0].aliases["c12"]
    changes = delta(before, after)
    restored = delta(after, before)
    for text in (changes, restored):
        assert "Record 1" in text and "Record 2" not in text
        assert f"| {ref} " in text and "Field 1-2" in text
    assert "all cells report focus" in restored
    if report == "selected":
        assert "selected" in changes
    else:
        assert "all cells report focus" not in changes
        assert changes.count("(reports focus)") == 3
        if report == "partial":
            assert "focus flag unknown" in changes
    assert delta(after, after) == "Tree: unchanged"


def editable_grid(*, exception=None, title="Juniper", icon=False, amount="65", reverse=False):
    data = four_columns(exception)
    for i, name in enumerate((title, "Alder"), start=1):
        row, cell, picture, editor = f"r{i}", f"c{i}0", f"icon{i}", f"edit{i}"
        replace(data, row, ax_field("AXTitle", ""))
        replace(data, cell, ax_field("AXTitle", ""))
        replace(data, cell, ax_relation("AXChildren", [editor, picture] if reverse else [picture, editor]))
        image = macos_node(picture, "AXImage", "", children=[])
        image["properties"].extend([ax_relation("AXParent", [cell]), ax_field("AXFocused", icon and i == 1)])
        field = macos_node(editor, "AXTextField", "", children=[], action="AXConfirm")
        field["properties"].extend([ax_field("AXValue", name), ax_relation("AXParent", [cell])])
        data["nodes"].extend([image, field])
    replace(data, "c12", ax_field("AXTitle", amount))
    return data


def editable_records(engine, **options):
    return document(engine, editable_grid(**options))


def test_changed_column_keeps_the_owner_and_the_editor_without_unrelated_values(native_read):
    before = editable_records(native_read)
    after = editable_records(native_read, amount="350")
    ids = before[0].aliases
    assert before[0].refs == after[0].refs
    owner = f"{ids['c10']} Action list"
    editor = f"{ids['edit1']} text field Value: Juniper"
    original = before[1].text
    assert original.index(owner) < original.index(editor) < original.index("Field 1-1")
    assert f"Column 1: {owner}" in original
    assert f'Column 3: {ids["c12"]} "65"' in original
    for change, amount in [(delta(before, after), "350"), (delta(after, before), "65")]:
        assert owner in change and change.count(editor) == 1 and "AXConfirm" not in change
        assert f'Column 3: {ids["c12"]} "{amount}"' in change
        assert "Field 1-1" not in change and "Field 1-3" not in change and "Alder" not in change
    renamed = delta(before, editable_records(native_read, title="Cedar", amount="350"))
    assert renamed.count("Cedar, Actions: AXConfirm") == 1 and "Juniper" not in renamed and "350" in renamed


@pytest.mark.parametrize("reverse", [True, False])
def test_a_changed_icon_keeps_its_order_relative_to_the_name(native_read, reverse):
    before = editable_records(native_read, reverse=reverse)
    after = editable_records(native_read, reverse=reverse, icon=True)
    ids = before[0].aliases
    for change in (delta(before, after), delta(after, before)):
        icon = f"{ids['icon1']} image"
        editor = f"{ids['edit1']} text field Value: Juniper"
        assert change.count(icon) == change.count(editor) == 1 and "AXConfirm" not in change
        assert (change.index(editor) < change.index(icon)) == reverse


def test_a_withdrawn_row_state_includes_every_cell_but_not_the_unchanged_command_list(native_read):
    before = editable_records(native_read)
    after = editable_records(native_read, exception="false")
    ids = before[0].aliases
    removed = delta(before, after)
    added = delta(after, before)
    assert removed.count("(reports focus)") == 3 and "all cells report focus" not in removed
    assert added.count("all cells report focus") == 1
    for change in (removed, added):
        amount = next(line for line in change.splitlines() if "65" in line)
        assert f'{ids["c12"]} ' in amount and "Field 1-1" in change and "Field 1-3" in change
        assert change.count("Juniper") == 1 and "Alder" not in change
        assert "AXConfirm" not in change


def short_name(engine, amount, *, more=False):
    data = editable_grid(amount=amount)
    data["nodes"] = [node for node in data["nodes"] if not node["id"].startswith("icon")]
    for i in (1, 2):
        replace(data, f"c{i}0", ax_relation("AXChildren", [f"edit{i}"]))
    if more:
        replace(data, "c13", ax_relation("AXChildren", ["more"]))
        detail = macos_node("more", "AXTextField", "", children=[], action="AXConfirm")
        detail["properties"].extend([ax_field("AXValue", "M" * 190), ax_relation("AXParent", ["c13"])])
        data["nodes"].append(detail)
    for node in data["nodes"]:
        if not node["id"].startswith("edit"):
            replace(data, node["id"], property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
    return document(engine, data)


def test_short_first_cell_has_the_same_owner_as_a_long_one_when_another_value_changes(native_read):
    before = short_name(native_read, "65")
    after = short_name(native_read, "350")
    ids = before[0].aliases
    assert before[0].refs == after[0].refs
    for change, amount in [(delta(before, after), "350"), (delta(after, before), "65")]:
        assert f'{ids["edit1"]} text field Value: Juniper' in change and "Alder" not in change
        assert f'Column 3: {ids["c12"]} "{amount}"' in change
        assert "Field 1-1" not in change and "Field 1-3" not in change and "AXConfirm" not in change


def test_long_detail_in_another_cell_preserves_the_original_grouping(native_read):
    snapshot, doc = short_name(native_read, "65", more=True)
    ids = snapshot.aliases
    first = next(line for line in doc.text.splitlines() if "Juniper" in line)
    assert f'{ids["c10"]}  {ids["edit1"]} text field' in first and "Field 1-3" in first
    assert f'Within cell {ids["c13"]}:' in doc.text and doc.text.count("M" * 190) == 1
