# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A physical column and all its cells can corroborate the scope of a header."""

import pytest

from regression.accessibility.test_column_header_ownership import library
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_record_focus_reports import editable_grid
from regression.accessibility.test_source_layout import trace_root
from regression.accessibility.test_table_record_presentation import replace
from regression.test_migrated_read_projection import ax_field, macos_node
from regression.test_migrated_read_provider_facts import property_row, provider_value


def render(engine, raw):
    return trace_root(engine, raw)[:2]


def sorted_records(
    titles=("名称", "修改日期", "大小", "类型"), *, amount="65", shift=0, band=None, partial=False, scale=1
):
    raw = library(band, data=editable_grid(amount=amount), titles=titles)

    def bounds(key, x, y, w, h):
        for prop in macos_node("_", "AXCell", "", box=(x * scale, y * scale, w * scale, h * scale))["properties"]:
            if prop["key"][-1] in ("AXPosition", "AXSize"):
                replace(raw, key, prop)

    for i in (1, 2):
        y = 80 + 30 * i
        bounds(f"r{i}", 0, y, 440, 30)
        for j in range(4):
            bounds(f"c{i}{j}", 110 * j + (shift if (i, j) == (1, 2) else 0), y, 110, 30)
        bounds(f"icon{i}", 0, y + 3, 20, 23)
        bounds(f"edit{i}", 24, y + 3, 80, 23)
    for j in range(4):
        bounds(f"col{j}", 110 * j, 0, 110, 300)
        if band is None:
            bounds(f"h{j}", 110 * j, 45, 110, 24)
    if partial:
        prop = ax_field("AXTitle", titles[2])
        prop["read"] = {"complete": False}
        replace(raw, "h2", prop)
    return raw


@pytest.mark.parametrize("scale", [1, 3])
def test_column_members_and_button_bounds_agree_on_the_same_short_label(native_read, scale):
    before = render(native_read, sorted_records(scale=scale))
    snap, doc = before
    header = next(line for line in doc.text.splitlines() if "Records:" in line)
    for i, title in enumerate(("名称", "修改日期", "大小", "类型")):
        assert f"Column {i + 1} {title} [sort button {snap.aliases[f'h{i}']}]" in header
    assert f'大小: {snap.aliases["c12"]} "65"' in doc.text and "Column 3 (大小)" not in doc.text
    assert doc.text.count("Column 3 ") == 1
    assert f"{snap.aliases['h2']} sort button" in doc.text
    assert "AXPress" in snap.numbered.element_details(snap.aliases["h2"], [])
    change = delta(before, render(native_read, sorted_records(scale=scale, amount="350")))
    assert "Juniper" in change and "大小:" in change and '"350"' in change
    assert "Field 1-1" not in change and "Alder" not in change
    assert "Presentation fallback" not in doc.text


@pytest.mark.parametrize(
    "options",
    [
        {"band": "overlap"},
        {"band": "two"},
        {"band": "disabled"},
        {"shift": 55},
        {"titles": ("名称", "修改日期", "大小", "大小")},
        {"partial": True},
        {"titles": ("名称", "修改日期", "大小", "x" * 58)},
    ],
)
def test_ambiguous_or_incomplete_columns_restore_their_own_coordinates(native_read, options):
    good = render(native_read, sorted_records())
    other = render(native_read, sorted_records(**options))
    for text in (other[1].text, delta(good, other)):
        assert "Column 3" in text and '"65"' in text
        assert "大小 [sort button" not in text
    restored = delta(other, good)
    assert "大小 [sort button" in restored and "大小:" in restored and "Juniper" in restored
    assert delta(other, other) == "Tree: unchanged"


def test_heading_rename_keeps_the_same_owner_and_changes_field_context(native_read):
    old = render(native_read, sorted_records())
    new = render(native_read, sorted_records(("名称", "修改日期", "长度", "类型")))
    assert old[0].refs == new[0].refs
    change = delta(old, new)
    assert f"长度 [sort button {new[0].aliases['h2']}]" in change and "长度:" in change and "大小:" not in change
    assert "Juniper" in change and "Alder" in change and "Field 1-1" not in change


def icon_records(*, overlap=False, change=None, amount="65", action=False):
    raw = sorted_records(amount=amount)
    for name in ("c10", "icon1", "c20", "icon2"):
        replace(
            raw,
            name,
            property_row(
                "toolkit",
                "actions",
                provider_value([{"name": "AXPress"}] if action and name == "icon1" else []),
                read={"complete": True},
            ),
        )
    if overlap:
        for prop in macos_node("_", "AXImage", "", box=(12, 113, 20, 23))["properties"]:
            if prop["key"][-1] in ("AXPosition", "AXSize"):
                replace(raw, "icon1", prop)
    if change is not None:
        replace(raw, "icon1", ax_field(*change))
    return raw


def test_plain_icon_and_independent_text_field_stay_with_their_measured_cell(native_read):
    before = render(native_read, icon_records())
    after = render(native_read, icon_records(amount="86"))
    for text in (before[1].text, delta(before, after), delta(after, before)):
        assert "名称: 6 cell [15 image]" in text
        assert text.index("6 cell [15 image]") < text.index("16 text field Value: Juniper") < text.index("大小: 11")
    change = delta(before, after)
    assert "AXConfirm" not in change and "Alder" not in change and '大小: 11 "86"' in change
    assert "AXConfirm" in before[0].numbered.element_details("16", [])
    assert "AXConfirm" not in before[0].numbered.element_details("15", [])


@pytest.mark.parametrize(
    "options,marker",
    [
        ({"overlap": True}, "15 image"),
        ({"change": ("AXFocused", True)}, "reports focus"),
        ({"change": ("AXTitle", "Synchronizing")}, "Synchronizing"),
        ({"action": True}, "AXPress"),
    ],
)
def test_a_distinct_or_overlapping_icon_keeps_its_own_line(native_read, options, marker):
    before = render(native_read, icon_records())
    other = render(native_read, icon_records(**options))
    for text in (other[1].text, delta(before, other)):
        assert "[15 image]" not in text and marker in text and "Juniper" in text
    assert "名称: 6 cell [15 image]" in delta(other, before)
