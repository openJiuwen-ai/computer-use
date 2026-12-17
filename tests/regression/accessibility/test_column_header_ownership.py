# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A table's own sort controls can overlap unrelated controls outside the table."""

import pytest

from regression.accessibility.test_outline_spanning_rows import mixed_outline
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import body, replace
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import property_row, provider_value


def library(change=None):
    data = mixed_outline()
    outside = macos_node("outside", "AXButton", "Inspect", children=[], box=(110, 45, 110, 24))
    outside["properties"].extend(
        [
            ax_relation("AXParent", ["root"]),
            property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
        ]
    )
    replace(data, "root", ax_relation("AXChildren", ["table", "outside"]))
    data["nodes"].append(outside)
    members = ["r0", "r1", "r2", "col0", "col1", "band"]
    for i in range(2):
        column = macos_node(f"col{i}", "AXColumn", "", children=[], box=(110 * i, 0, 110, 300))
        column["properties"].extend(
            [
                ax_relation("AXParent", ["table"]),
                ax_field("AXIndex", 0 if change == "duplicate" else i),
                ax_relation("AXRows", [f"c{j}{i}" for j in range(3)]),
            ]
        )
        data["nodes"].append(column)
    for suffix in (["", "other"] if change == "two" else [""]):
        group = f"band{suffix}"
        if suffix:
            members.append(group)
        # The container's own frame has zero height. The buttons have valid independent frames.
        band = macos_node(group, "AXGroup", "", children=[f"h{i}{suffix}" for i in range(2)], box=(0, 45, 220, 0))
        band["properties"].extend(
            [
                ax_relation("AXParent", ["table"]),
                property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
            ]
        )
        data["nodes"].append(band)
        for i, title in enumerate(["Title", "Size"]):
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
