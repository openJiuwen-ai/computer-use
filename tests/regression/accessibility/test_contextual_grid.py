# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The grid supplies positions without concatenating several paragraphs into one line."""

import pytest

from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def catalogue(long=True, change="Install", span=True, locale=False, layout="AXList"):
    width = 108
    cells = [(f"{r}{c}", (c * width, 32 * r + 38, width - 8, 26)) for c in range(3) for r in range(3)]
    if span:
        cells = [("header", (0, 0, 2 * width - 8, 25))] + cells + [("extra", (3 * width, 38, width - 8, 26))]
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", layout, "Apps", box=(0, 0, width * 3, 132), children=[k for k, _ in cells])]
    for key, box in cells:
        title = f"{key} {change if key == '11' else 'App'}"
        if long and key != "header":
            title += "测试" * 9 if locale else " — Publisher, Category | Tools and utilities, Get"
        item = macos_node(key, "AXGroup" if key == "header" else "AXButton", title, box=box, children=[])
        item["properties"].extend(
            [
                ax_relation("AXParent", ["root"]),
                ax_field("AXEnabled", False),
                property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
            ]
        )
        raw["nodes"].append(item)
    return raw


@pytest.mark.parametrize("span", [True, False])
def test_wide_cells_keep_columns_without_absorbing_a_literal_separator(native_read, span):
    before = trace_root(native_read, catalogue(span=span))[:2]
    after = trace_root(native_read, catalogue(span=span, change="Update"))[:2]
    middle = 6 if span else 5
    text = after[1].text
    assert all(line.count("button (disabled)") <= 1 for line in text.splitlines())
    assert text.count("Category | Tools") == 9 + int(span)
    assert f'Row 2, Column 2: {middle} button (disabled) "11 Update' in text
    if span:
        assert text.count("across columns 1–2") == 1
        assert "Row 1 (column unknown): 11 button (disabled)" in text and "Column 4" not in text
    change = delta(before, after)
    assert "11 Update" in change and "10 App" not in change and "12 App" not in change
    assert "Row 2, Column 2" in change
    assert delta(before, before) == "Tree: unchanged"
    assert before[0].refs == after[0].refs and after[0].refs[str(middle)] == "11"


def test_wrapping_is_by_screen_columns_and_preserves_short_rows(native_read):
    narrow = trace_root(native_read, catalogue(span=False, long=False))[1].text
    wide = trace_root(native_read, catalogue(span=False, locale=True))[1].text
    assert "00 App | 4 button (disabled) 01 App" in narrow
    assert "Row 1, Column 2: 4 button (disabled)" in wide
    assert wide.count("测试" * 9) == 9
