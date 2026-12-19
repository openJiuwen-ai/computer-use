# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compress repeated, inactive offscreen structure without assuming all offscreen UI is inactive."""

import pytest

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_contextual_members import commands
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_source_layout import trace_root
from regression.accessibility.test_table_record_presentation import grid, replace
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import observation


def accessory(key, role, parent, children=(), *, title="", action="", complete=True, **extra):
    fields = {
        "IsOffscreen": True,
        "IsKeyboardFocusable": False,
        "HasKeyboardFocus": False,
        "IsEnabled": True,
        "IsControlElement": True,
        "IsContentElement": False,
        "AutomationId": key,
        **extra,
    }
    part = uia_node(key, role, title, (-500, 15, 17, 20), parent, list(children), **fields)
    return commands(part, *([action] if action else []), complete=complete)


def table_with_accessories(**changes):
    raw = grid(indexed=True)
    for i in range(3):
        parent, header, grip, handle, tail = (f"{p}{i}" for p in ("r", "h", "g", "t", "z"))
        replace(raw, parent, uia_relation("RawViewChildren", [header, f"{parent}c0", f"{parent}c1", tail]))
        raw["nodes"].extend(
            [
                accessory(header, "HeaderItem", parent, [grip, handle]),
                accessory(grip, "Thumb", header),
                accessory(handle, "Thumb", header, **(changes if i == 1 else {})),
                accessory(tail, "Custom", parent, IsContentElement=True),
            ]
        )
    raw["nodes"] = [n for n in raw["nodes"] if not n["id"].startswith("more")]
    return raw


def bars(*, single=False, **changes):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["pane"]))
    order = ["v"] if single else ["v", "h"]
    raw["nodes"].append(commands(uia_node("pane", "Pane", "", (0, 0, 100, 180), "root", order)))
    fields = {
        "RangeValue.Value": 0,
        "RangeValue.Minimum": 0,
        "RangeValue.Maximum": 0,
        "RangeValue.SmallChange": 0.1,
        "RangeValue.LargeChange": 1,
        "RangeValue.IsReadOnly": True,
        "IsEnabled": False,
    }
    for key in order:
        raw["nodes"].append(
            accessory(
                key,
                "ScrollBar",
                "pane",
                **{**fields, **(changes if key == "v" else {})},
            )
        )
    return raw


def test_identical_disabled_singleton_ranges_are_one_report_with_both_receivers(native_read):
    snap, doc, info = trace_root(native_read, bars())
    assert (
        "Elements 2, 3: scroll bar (reported disabled, read-only) Click: deferred, Minimum: 0, Maximum: 0, Offscreen: true, Value: 0" in doc.text
    )
    assert "Small step:" not in doc.text and "Large step:" not in doc.text
    for ref in ("2", "3"):
        assert '"numeric_value.small_step": 0.1' in snap.numbered.element_details(ref, [])
        assert {"rangeSmallStep", "rangeLargeStep"} <= {
            f["attribute"] for f in info["fields"] if f["source"] == ref and f["kind"] == "details"
        }
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({"IsOffscreen": False}, "Small step: 0.1"),
        ({"RangeValue.Maximum": 3}, "Maximum: 3"),
        ({"RangeValue.Value": 2}, "Value: 2"),
        ({"RangeValue.IsReadOnly": False}, "Small step: 0.1"),
        ({"IsEnabled": True}, "Small step: 0.1"),
        ({"IsEnabled": True, "action": "Invoke.Invoke"}, "Invoke.Invoke"),
        ({"title": "Progress"}, "Progress"),
        ({"HelpText": "Page position"}, "Page position"),
        ({"complete": False}, "Action list: incomplete"),
    ],
)
def test_only_complete_passive_reports_can_share_an_offscreen_line(native_read, changes, expected):
    before, after = [document(native_read, bars(**params)) for params in ({}, changes)]
    for text in (after[1].text, delta(before, after)):
        assert "2 scroll bar" in text and "Elements 2, 3:" not in text
        assert expected in text and "Small step: 0.1" in text
    assert "Elements 2, 3:" in delta(after, before)


def test_a_disabled_part_still_has_its_original_catalogue(native_read):
    snap, doc = document(native_read, bars(action="Invoke.Invoke"))
    assert "Elements 2, 3:" not in doc.text and "2 scroll bar (reported disabled, read-only) Click: deferred" in doc.text
    assert "Small step: 0.1" in doc.text and "Invoke.Invoke" in snap.numbered.element_details("2", [])


def test_inactive_row_accessories_are_local_and_retain_their_hierarchy(native_read):
    snapshot, doc = document(native_read, table_with_accessories())
    line = "Offscreen elements: 18 header item [children: 19, 20 handle] | 21 unknown"
    assert line in doc.text and doc.text.count("Offscreen elements:") == 3
    assert doc.text.index("Cedar") < doc.text.index(line) < doc.text.index("Maple")
    for ref in ("18", "19", "20", "21"):
        assert '"states.offscreen": true' in snapshot.numbered.element_details(ref, [])
    assert delta((snapshot, doc), (snapshot, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "changes, text",
    [
        ({"title": "Resize"}, "Resize"),
        ({"action": "Invoke.Invoke"}, "Invoke.Invoke"),
        ({"IsOffscreen": False}, "20 handle"),
        ({"complete": False}, "Action list: incomplete"),
        ({"ItemStatus": "Warning"}, "Warning"),
        ({"IsKeyboardFocusable": True}, "focusable"),
    ],
)
def test_a_changed_accessory_reappears_under_the_correct_row(native_read, changes, text):
    before, after = [document(native_read, table_with_accessories(**params)) for params in ({}, changes)]
    assert "Offscreen elements: 18" not in after[1].text and after[1].text.count("Offscreen elements:") == 2
    update = delta(before, after)
    assert text in update and "20 handle" in update
    assert "Maple" not in update and "Orchid" not in update
    assert "Offscreen elements: 18" in delta(after, before)
