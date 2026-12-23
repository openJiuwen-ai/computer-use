# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A wide parent can be either a pure wrapper or the only menu receiver."""

import pytest

from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def two_panes(*, depth=3, missing="", menu=False, scale=1, left=0):
    raw = observation("macos")
    raw["nodes"] = []

    def item(key, role, title, bounds, children, *, action=None, checked=None):
        x, y, width, height = bounds
        area = (left + scale * x, scale * y, scale * width, scale * height)
        if missing and (key.startswith(missing) or missing == "*"):
            area = None
        element = macos_node(key, role, title, box=area, children=children, action=action)
        props = element["properties"]
        if action is None:
            props.append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
        if checked is not None:
            props.append(ax_field("AXValue", checked))
        raw["nodes"].append(element)

    for level in range(depth + 1):
        key = f"layer-{level}" if level else "root"
        members = [f"layer-{level + 1}"] if level < depth else ["first", "second"]
        item(key, "AXGroup" if level else "AXWindow", "" if level else "Transfers", (0, 0, 900, 568), members,
             action="AXShowMenu" if menu and level == depth else None)
    for i, (region, x, width, title) in enumerate([("first", 0, 256, "Inbox"), ("second", 256, 644, "Nearby")]):
        keys = [f"{region}-{part}" for part in ("label", "toggle", "button")]
        item(region, "AXGroup", "", (x, 0, width, 568), keys)
        item(keys[0], "AXStaticText", title, (x + 4, 12, 190, 40), [])
        item(keys[1], "AXCheckBox", "Share", (x + 4, 65, 200, 40), [], action="AXPress", checked=1 - i)
        item(keys[2], "AXButton", "Open", (x + 4, 116, 200, 40), [], action="AXPress")
    return raw


@pytest.mark.parametrize("options", [
    {"depth": 0}, {"depth": 3}, {"depth": 48}, {"missing": "*"}, {"scale": 1.5, "left": -1580},
    {"scale": 0.75, "left": -300}, {"menu": True},
])
def test_equivalent_pane_layouts_preserve_the_objects_that_own_each_action(native_read, options):
    raw = two_panes(**options)
    snap, doc, root = trace_root(native_read, raw)
    ref = snap.aliases
    work = snap.capture.read_work()["roots"]["root"]
    assert work["relation_builds"] == work["layout_builds"] == 1
    assert work["source_visits"] == work["layout_sources"] == len(root["sources"]) == len(raw["nodes"])
    assert work["source_edges"] == len(raw["nodes"]) - 1
    assert work["document_flow_visits"] <= 3 * len(raw["nodes"])
    assert len(snap.refs) == len(raw["nodes"])
    assert "Inbox" in doc.text and "Nearby" in doc.text
    first, second = doc.text.split("Nearby")
    for name, text, status in (("first", first, "[x]"), ("second", second, "[ ]")):
        check, button = ref[f"{name}-toggle"], ref[f"{name}-button"]
        assert f"{check} {status} check box Share, Actions: AXPress" in text
        assert f"{button} button Open, Actions: AXPress" in text
        assert snap.refs[button] == f"{name}-button" and snap.refs[check] == f"{name}-toggle"
    if options.get("menu"):
        assert f'{ref["layer-3"]} container Actions: AXShowMenu' in doc.text
        assert doc.text.count("AXShowMenu") == 1
    else:
        assert "AXShowMenu" not in doc.text
    if options.get("missing"):
        assert "Region [" not in doc.text
    else:
        assert "Region [left]" in first and "Region [right]" in doc.text
        assert work["atom_builds"] == 9 + int(options.get("menu", False))


def test_a_single_damaged_panel_does_not_invalidate_other_members_or_the_window(native_read):
    full, baseline, _ = trace_root(native_read, two_panes())
    reduced, after, source = trace_root(native_read, two_panes(missing="first-"))
    assert reduced.refs == full.refs
    assert baseline.text.split("Region [right]")[1] == after.text.split("Region [right]")[1]
    positional = {reduced.refs[anchor["source"]] for anchor in source["sources"] if anchor["positional"]}
    assert "first-button" not in positional and "second-button" in positional
    assert "Inbox" in after.text and "[x] check box Share" in after.text
    assert f'{reduced.aliases["first-button"]} button Open, Actions: AXPress' in after.text


@pytest.mark.parametrize("depth", [8, 128, 512])
def test_each_removed_panel_has_one_indexed_source_and_a_bounded_destination_walk(native_read, depth):
    snap, _, plan = trace_root(native_read, two_panes(depth=depth))
    work = snap.capture.read_work()["roots"]["root"]
    assert work["elision_writes"] == len(plan["elisions"]) == depth
    assert work["elision_visits"] == depth
    assert work["elision_edges"] == sum(len(entry["destinations"]) for entry in plan["elisions"])
    assert work["elision_outputs"] == 2 * depth
    for entry in plan["elisions"]:
        assert [snap.refs[ref] for ref in entry["resolved"]] == ["first", "second"]


def asymmetric(*, depth=1, wrapper="full", pane="AXGroup"):
    """Only the left column is inside extra native view wrappers."""
    raw = two_panes(depth=0)
    root, left = raw["nodes"][:2]
    for node, field, replacement in (
        (root, "AXChildren", ax_relation("AXChildren", ["outer-0", "second"])),
        (left, "AXRole", ax_field("AXRole", pane)),
    ):
        props = node["properties"]
        props[next(i for i, item in enumerate(props) if item["key"][-1] == field)] = replacement
    for i in range(depth):
        child = f"outer-{i + 1}" if i + 1 < depth else "first"
        frame = {"missing": None, "zero": (0, 0, 0, 568)}.get(wrapper, (0, 0, 900, 568))
        group = macos_node(f"outer-{i}", "AXGroup", "Team" if wrapper == "named" else "",
                           box=frame, children=[child], action="AXShowMenu" if wrapper == "menu" else None)
        if wrapper != "menu":
            group["properties"].append(
                property_row("toolkit", "actions", provider_value([]), read={"complete": wrapper != "partial"})
            )
        raw["nodes"].append(group)
    return raw


@pytest.mark.parametrize("depth", [0, 3])
def test_one_sibling_partition_creates_only_one_position_per_unnamed_pane(native_read, depth):
    _, doc, trace = trace_root(native_read, two_panes(depth=depth))
    assert doc.text.count("Region [left]") == doc.text.count("Region [right]") == 1
    # Two native boundaries and two positions. A second scan after projection
    # must not assign the same facts again under a different operation name.
    assert sum(stage["changes"] for stage in trace["stages"] if "spatial_regions" in stage["name"]) == 4


@pytest.mark.parametrize("wrapper", ["full", "missing"])
@pytest.mark.parametrize("pane", ["AXGroup", "AXScrollArea"])
@pytest.mark.parametrize("depth", [1, 64])
def test_native_panel_under_a_one_sided_wrapper_keeps_its_real_members(native_read, wrapper, pane, depth):
    snap, doc, trace = trace_root(native_read, asymmetric(depth=depth, wrapper=wrapper, pane=pane))
    left, right = doc.text.split("Region [right]")
    assert "Region [left]" in left and "Inbox" in left and "Nearby" in right
    assert "[x] check box Share" in left and "[ ] check box Share" in right
    for side, body in (("first", left), ("second", right)):
        assert f'{snap.aliases[side + "-button"]} button Open, Actions: AXPress' in body
    affected = {snap.refs[ref] for stage in trace["stages"] if stage["name"] == "protect_spatial_regions"
                for ref in stage["affected"]}
    assert affected == {"first", "second"}
    assert snap.capture.read_work()["roots"]["root"]["region_wrapper_visits"] == depth


@pytest.mark.parametrize("wrapper", ["named", "menu", "partial", "zero"])
def test_unconfirmed_or_meaningful_outer_group_does_not_transfer_a_partition(native_read, wrapper):
    snap, doc, trace = trace_root(native_read, asymmetric(wrapper=wrapper))
    assert not any(stage["changes"] for stage in trace["stages"] if stage["name"] == "protect_spatial_regions")
    assert doc.text.count("button Open, Actions: AXPress") == 2
    if wrapper == "named":
        assert "Team" in doc.text
    if wrapper == "menu":
        assert f'{snap.aliases["outer-0"]} container Actions: AXShowMenu' in doc.text
