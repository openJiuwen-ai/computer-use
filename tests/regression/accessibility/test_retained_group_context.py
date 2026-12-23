# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Layout discovery must not separate a retained pane from its only intact branch."""

import pytest

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_command_context import commands
from regression.accessibility.test_table_record_presentation import body, field
from regression.test_migrated_read_projection import macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation


def panes(*, pattern=False, amount="17", parents=2):
    raw = observation("windows")
    box = (0, 0, 600, 400)
    keys = [f"pane{i}" for i in range(parents)]
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["navigation", keys[0]]))
    raw["nodes"].append(uia_node("navigation", "Pane", "Navigation", (0, 430, 60, 20), "root", []))
    for i, key in enumerate(keys):
        owner, dest = (keys[i - 1] if i else "root"), (keys[i + 1] if i + 1 < parents else "branch")
        raw["nodes"].append(uia_node(key, "Pane", "Orders" if i == 0 else "", box, owner, [dest]))
        field(raw, key, "SupportedPatterns", ["LegacyIAccessiblePatternIdentifiers.Pattern"] if pattern else [])
    items = [f"row{i}" for i in range(6)]
    raw["nodes"].append(uia_node("branch", "Pane", "Entries", box, keys[-1], items))
    field(raw, "branch", "SupportedPatterns", ["LegacyIAccessiblePatternIdentifiers.Pattern"])
    for i, item in enumerate(items):
        title = "Amount " + amount if i == 1 else f"Order {i}"
        raw["nodes"].append(uia_node(item, "Button", title, (0, 30 * i, 180, 25), "branch", []))
    for node in raw["nodes"][1:]:
        commands(raw, node["id"], ["Invoke.Invoke"] if node["id"] in items else [])
    return raw


@pytest.mark.parametrize("parents", [1, 2])
def test_stable_pane_keeps_both_its_heading_and_the_changed_entry(native_read, parents):
    before = document(native_read, panes(pattern=True, parents=parents))
    after = document(native_read, panes(amount="41", parents=parents))
    assert after[0].refs == before[0].refs
    for snapshot, display in (before, after):
        text = body((snapshot, display))
        assert text.index("Orders") < text.index("Entries") < text.index("Order 5")
        assert text.count("Orders") == text.count("Entries") == 1
        assert "Invoke.Invoke" in snapshot.numbered.element_details(snapshot.aliases["row1"], [])
    for change, amount in ((delta(before, after), "41"), (delta(after, before), "17")):
        assert "Entries" in change and f"Amount {amount}" in change
        assert "Order 5" not in change and "Reading order:" not in change


def test_retained_group_keeps_its_members_when_geometry_lifts_the_children(native_read):
    def captured(outer, inside, action="AXPress"):
        raw = observation("macos")
        box = (20, 30, 305, 89)
        raw["nodes"] = [
            macos_node("root", "AXWindow", "Frame", box=box, children=outer),
            macos_node("wrap", "AXGroup", "Zone", box=box, children=inside, action=action),
            macos_node("ready", "AXStaticText", "Ready", box=(25, 40, 164, 26), children=[]),
            macos_node("open", "AXButton", "Open", box=(218, 72, 82, 31), children=[], action="AXPress"),
        ]
        return document(native_read, raw)

    first = captured(["wrap", "open"], ["ready"])
    last = captured(["ready", "wrap"], ["open"])
    both = captured(["wrap"], ["ready", "open"])
    assert first[0].refs == last[0].refs == both[0].refs
    for previous, current, members in (
        (first, last, "Contains [3]"),
        (last, both, "Contains [2, 3]"),
        (both, first, "Contains [2]"),
    ):
        heading = f"1 container Zone, Actions: AXPress, {members}"
        assert heading in current[1].text
        assert heading in delta(previous, current)
        assert "3 button Open, Actions: AXPress" in current[1].text

    unknown = captured(["wrap"], ["ready", "open"], action=None)
    recovery = delta(unknown, both)
    assert "1 container Zone, Actions: AXPress, Contains [2, 3]" in recovery
    assert "Element 1: Action list complete." in recovery
    assert recovery.count("1 container Zone") == 1
