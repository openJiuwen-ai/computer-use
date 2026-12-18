# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A table's own sort controls can overlap unrelated controls outside the table."""

import pytest

from regression.accessibility.test_outline_spanning_rows import mixed_outline
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_record_focus_reports import editable_grid
from regression.accessibility.test_table_record_presentation import body, replace
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import property_row, provider_value


def library(change=None, *, data=None, titles=("Title", "Size")):
    if data is None:
        data = mixed_outline()
    width = len(titles)
    outside = macos_node("outside", "AXButton", "Inspect", children=[], box=(110, 45, 110, 24))
    outside["properties"].extend(
        [
            ax_relation("AXParent", ["root"]),
            property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
        ]
    )
    replace(data, "root", ax_relation("AXChildren", ["table", "outside"]))
    data["nodes"].append(outside)
    members = ["r0", "r1", "r2", *(f"col{i}" for i in range(width)), "band"]
    for i in range(width):
        column = macos_node(f"col{i}", "AXColumn", "", children=[], box=(110 * i, 0, 110, 300))
        column["properties"].extend(
            [
                ax_relation("AXParent", ["table"]),
                ax_field("AXIndex", 0 if change == "duplicate" else i),
                ax_relation("AXRows", [f"c0{i}" if i < 2 else "c00", f"c1{i}", f"c2{i}"]),
            ]
        )
        data["nodes"].append(column)
    for suffix in (["", "other"] if change == "two" else [""]):
        group = f"band{suffix}"
        if suffix:
            members.append(group)
        # The container's own frame has zero height. The buttons have valid independent frames.
        buttons = [f"h{i}{suffix}" for i in range(width)]
        band = macos_node(group, "AXGroup", "", children=buttons, box=(0, 45, 110 * width, 0))
        band["properties"].extend(
            [
                ax_relation("AXParent", ["table"]),
                property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
            ]
        )
        data["nodes"].append(band)
        for i, title in enumerate(titles):
            case = change if i == 1 else None
            box = (0 if case == "overlap" else 110 * i, 91 if case == "offset" else 45, 110, 24)
            key = f"h{i}{suffix}"
            item = macos_node(key, "AXButton", title, children=[], box=box, action="AXPress")
            item["properties"].extend(
                [
                    ax_relation("AXParent", ["root" if case == "foreign" else group]),
                    ax_field("AXEnabled", case != "disabled"),
                ]
            )
            if case != "ordinary":
                item["properties"].append(ax_field("AXSubrole", "AXSortButton"))
            data["nodes"].append(item)
    replace(data, "table", ax_relation("AXChildren", members))
    if change == "swapped":
        replace(data, "col0", ax_relation("AXRows", ["c00", "c11", "c21"]))
    if change == "explicit":
        replace(data, "table", ax_relation("AXColumnHeaderUIElements", ["h0", "outside"]))
    return data


@pytest.mark.parametrize("change", [None, "disabled"])
def test_a_sort_band_belongs_to_its_own_table_even_with_exact_overlap(native_read, change):
    pair = document(native_read, library(change))
    snap, doc = pair
    text = body(pair)
    group = snap.aliases["band"]
    assert f"{group} container (column headers)" in text
    assert text.count("(column headers)") == 1
    for key in ("outside", "h0", "h1"):
        ref = snap.aliases[key]
        assert snap.refs[ref] == key and ref in doc.parts[0].prepared.refs
        assert ("AXPress" in snap.numbered.element_details(ref, [])) == (key != "outside")
    assert "Inspect" in text and "Title" in text and "Size" in text
    assert "Presentation fallback" not in text


@pytest.mark.parametrize("change", ["ordinary", "duplicate", "overlap", "offset", "foreign", "explicit", "two", "swapped"])
def test_uncertain_ownership_never_borrows_the_overlapping_button(native_read, change):
    pair = document(native_read, library(change))
    text = body(pair)
    assert "(column headers)" not in text
    assert "Record 1" in text and "Record 2" in text and "Five" in text
    assert "Inspect" in text and "Title" in text and "Size" in text and "AXPress" in text


def test_changing_a_sort_title_keeps_the_container_and_same_target(native_read):
    raw = library()
    original = document(native_read, raw)
    replace(raw, "h1", ax_field("AXTitle", "Pages"))
    changed = document(native_read, raw)
    diff = delta(original, changed)
    assert changed[0].refs == original[0].refs
    assert "(column headers)" in diff and "Pages" in diff and "Inspect" not in diff
    assert f"{changed[0].aliases['h1']} sort button Pages" in diff

def test_column_hint_stays_with_the_group_role_and_keeps_the_provider_title(native_read):
    raw = library()
    replace(raw, "band", ax_field("AXTitle", "Order controls"))
    pair = document(native_read, raw)
    group = pair[0].aliases["band"]
    assert f"{group} container (column headers) Order controls" in body(pair)


@pytest.mark.parametrize("change", [None, "foreign", "swapped", "two"])
def test_nested_columns_only_repeat_verified_titles_and_keep_their_cell_refs(native_read, change):
    def page(amount):
        raw = library(change, data=editable_grid(amount=amount), titles=("名称", "修改日期", "大小", "类型"))
        return document(native_read, raw)

    before, after = page("65"), page("350")
    ids = before[0].aliases
    assert before[0].refs == after[0].refs
    column = "Column 3 (大小)" if change is None else "Column 3"
    for text, amount in [(before[1].text, "65"), (delta(before, after), "350"), (delta(after, before), "65")]:
        assert f'{column}: {ids["c12"]} "{amount}"' in text
        assert "Juniper" in text
    if change is None:
        assert f'Column 2 (修改日期): {ids["c11"]} "Field 1-1"' in before[1].text
        assert "Column 2 (修改日期)" not in delta(before, after)
    else:
        assert "Column 2 (" not in before[1].text


def test_partial_button_title_does_not_label_a_column_or_hide_the_neighbouring_title(native_read):
    def page(complete):
        raw = library(data=editable_grid(), titles=("名称", "修改日期", "大小", "类型"))
        if not complete:
            header = next(node for node in raw["nodes"] if node["id"] == "h1")
            title = next(prop for prop in header["properties"] if prop["key"][-1] == "AXTitle")
            title["read"] = {"complete": False}
        return document(native_read, raw)

    full, partial = page(True), page(False)
    ids = full[0].aliases
    assert full[0].refs == partial[0].refs
    assert f'Column 3 (大小): {ids["c12"]} "65"' in partial[1].text
    for text in (partial[1].text, delta(full, partial)):
        assert f'Column 2: {ids["c11"]} "Field 1-1"' in text
        assert "Column 2 (修改日期)" not in text
    assert f'Column 2 (修改日期): {ids["c11"]}' in delta(partial, full)
