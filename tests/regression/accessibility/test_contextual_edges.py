# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A repeated structure at a viewport edge can group only commands reported there."""

import pytest

from regression.accessibility.test_local_action_context import rows
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import macos_node


def edge_rows(*, height=1, inset=0, width=380, flat=None, full=2, other=False, scale=1, caption=368, **opts):
    raw = rows(count=full + 2, **opts)
    span = full * 48
    for i, node in enumerate(raw["nodes"]):
        if i == 0:
            box = (-130, 0, 700, span)
        else:
            row, part = divmod(i - 1, 5)
            x, w = [(-100, width if row == 0 else 380), (-100, 380), (-89, caption), (190, 90), (200, 70)][part]
            y, h = (row - 1) * 48, 48
            if row in (0, full + 1):
                y, h = (inset if not row else span - height), height
                if not row and part == 2 and flat is not None:
                    h = flat
            box = (x, y, w, h)
        x, y, w, h = box
        replace = ("AXPosition", "AXSize", "AXRole") if i == 3 and other else ("AXPosition", "AXSize")
        source = macos_node("bounds", "AXImage", "", box=(scale * x - 80, scale * y + 60, scale * w, scale * h))
        node["properties"] = [p for p in node["properties"] if p["key"][-1] not in replace]
        node["properties"].extend(p for p in source["properties"] if p["key"][-1] in replace)
    return raw


@pytest.mark.parametrize("scale", [0.5, 1, 4])
@pytest.mark.parametrize("height", [0, 1])
def test_edge_templates_share_exactly_the_menus_of_each_record(native_read, height, scale):
    snap, doc, evidence = trace_root(native_read, edge_rows(height=height, scale=scale))
    for first in (1, 6, 11, 16):
        assert f"Elements {first}–{first + 4} each have Actions: AXShowMenu" in doc.text
    assert doc.text.count("AXShowMenu") == 4
    assert "Daily" in doc.text and "Entry 3" in doc.text
    assert "AXShowMenu" in snap.numbered.element_details("3", [])
    assert len(evidence["records"]) == 4
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "options",
    [{"inset": 8}, {"other": True}, {"width": 200}, {"full": 1}, {"height": 0, "flat": 8}, {"inset": 5, "height": 0}],
)
def test_shared_ownership_requires_two_measured_neighbours_and_an_edge_match(native_read, options):
    _, doc, _ = trace_root(native_read, edge_rows(**options))
    assert "Elements 1–5" not in doc.text and "Daily" in doc.text


def test_a_narrow_lifted_caption_retains_the_local_action_on_its_wider_container(native_read):
    _, doc, _ = trace_root(native_read, edge_rows(caption=192))
    assert "Elements 1–5" not in doc.text
    assert "2 container Actions: AXShowMenu" in doc.text and "Daily" in doc.text


@pytest.mark.parametrize("options", [{"complete": False}, {"altered": "Custom"}])
def test_the_template_never_supplies_a_missing_or_conflicting_command(native_read, options):
    before = trace_root(native_read, edge_rows(height=0))[:2]
    after = trace_root(native_read, edge_rows(height=0, **options))[:2]
    assert "Elements 1–5" not in after[1].text
    assert "Elements 16–20 each have Actions: AXShowMenu" in after[1].text
    change = delta(before, after)
    assert ("Custom" if "altered" in options else "incomplete") in change
    assert "Elements 1–5 each have Actions: AXShowMenu" in delta(after, before)
    assert "Entry 3" not in change
