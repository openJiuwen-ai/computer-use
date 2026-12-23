# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Measured sub-controls keep their own commands and local positions."""

import pytest

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_contextual_members import caption, commands
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation


def named_command_region(*, landmark=80003, other="Home", x=20, parent="row", width=355, hidden=False):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["outside", "region"]))
    raw["nodes"].extend(
        [
            commands(
                uia_node("outside", "SplitButton", other, (-90, 80, 110, 32), "root", [], IsEnabled=True),
                "Invoke.Invoke",
            ),
            commands(uia_node("region", "Group", "", (20, 80, width, 32), "root", ["row"], LandmarkType=landmark)),
            commands(uia_node("row", "Group", "", (20, 80, 250, 32), "region", ["inside", "next"])),
            commands(
                uia_node(
                    "inside", "SplitButton", "Home", (x, 80, 110, 32), parent, [], IsEnabled=True, IsOffscreen=hidden
                ),
                "Invoke.Invoke",
            ),
            commands(uia_node("next", "SplitButton", "Docs", (130, 80, 140, 32), "row", []), "Invoke.Invoke"),
        ]
    )
    return raw


@pytest.mark.parametrize("landmark, label", [(80003, "in navigation"), (80004, "in search"), (80001, "in form")])
def test_same_name_in_and_outside_a_measured_landmark_needs_a_local_qualifier(native_read, landmark, label):
    def frame(**opts):
        return trace_root(native_read, named_command_region(landmark=landmark, **opts))[:2]

    plain, current = frame(other="Other"), frame()
    inside = current[0].aliases["inside"]
    for text in [current[1].text, delta(plain, current)]:
        line = next(line for line in text.splitlines() if label in line)
        assert line.lstrip("~+ \t").startswith(inside + " ") and "Home" in line and text.count(label) == 1
    assert label not in plain[1].text
    assert "Home" in delta(current, plain) and label not in delta(current, plain)
    assert delta(current, current) == "Tree: unchanged"


@pytest.mark.parametrize(
    "opts",
    [{"landmark": 0}, {"landmark": 80000}, {"width": 20}, {"x": 650}, {"hidden": True}, {"parent": "root"}],
)
def test_geometry_or_a_conflicting_chain_alone_cannot_claim_a_landmark(native_read, opts):
    _, doc, _ = trace_root(native_read, named_command_region(**opts))
    assert doc.text.count("Home") == 2 and "in navigation" not in doc.text


def test_a_same_name_child_inside_the_same_area_does_not_justify_a_location(native_read):
    raw = named_command_region(other="Back")
    inside = commands(uia_node("inside", "SplitButton", "Home", (20, 80, 110, 32), "row", ["sub"]), "Invoke.Invoke")
    raw["nodes"][4] = inside
    raw["nodes"].append(
        commands(uia_node("sub", "SplitButton", "Home", (25, 84, 90, 24), "inside", []), "Invoke.Invoke")
    )
    _, doc, _ = trace_root(native_read, raw)
    assert doc.text.count("Home") == 2 and "in navigation" not in doc.text


def test_partial_name_matches_do_not_make_a_landmark_a_disambiguator(native_read):
    _, doc, _ = trace_root(native_read, named_command_region(other="Go Home"))
    assert doc.text.count("Home") == 2 and "in navigation" not in doc.text


def test_an_actual_toolbar_can_distinguish_the_matching_button_in_the_body(native_read):
    def view(body):
        raw = observation("macos")
        raw["nodes"] = [macos_node("root", "AXWindow", "Edit", box=(0, 0, 640, 480), children=["bar", "open"])]
        for key, role, name, box, parent, children in (
            ("bar", "AXToolbar", "", (0, 0, 640, 40), "root", ["tool"]),
            ("tool", "AXButton", "Open", (0, 0, 96, 40), "bar", []),
            ("open", "AXButton", body, (44, 78, 96, 40), "root", []),
        ):
            item = macos_node(key, role, name, box=box, children=children)
            item["properties"].append(ax_relation("AXParent", [parent]))
            raw["nodes"].append(commands(item, "AXPress") if name else commands(item))
        return trace_root(native_read, raw)[:2]

    plain, current = view("Save"), view("Open")
    assert "in toolbar" not in plain[1].text
    assert "button (in toolbar) Open" in current[1].text
    assert current[1].text.count("in toolbar") == 1
    assert "button (in toolbar) Open" in delta(plain, current)


def ribbon(
    *,
    names=("Inbox", "Reports"),
    mirrored=False,
    overlap=0,
    extra=None,
    face=None,
    provide="RouteTrailEntryButton",
    second_icon="\ue701",
    action=False,
    content=False,
    vertical=False,
    stride=160,
):
    raw = observation("windows")
    parents = [f"item{i}" for i in range(len(names))]
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", parents))
    for idx, (name, parent) in enumerate(zip(names, parents, strict=True)):
        main, inner, text, secondary, mark = (c + str(idx) for c in "mistg")
        x = idx * stride - 130
        y = 100
        attributes = {
            "IsControlElement": False,
            "IsContentElement": False,
            "HasKeyboardFocus": False,
            "IsKeyboardFocusable": False,
            "IsEnabled": True,
        }
        split = uia_node(
            parent,
            "SplitButton",
            name,
            (x, y, 150, 40),
            "root",
            [main, secondary],
            IsEnabled=True,
            IsControlElement=True,
            IsContentElement=True,
            IsKeyboardFocusable=True,
        )
        left = x + (40 if mirrored else 0)
        right = (x if mirrored else x + 110) - overlap
        first = uia_node(
            main, "Button", provide, (left, y, 110, 40), parent, [inner], **attributes, AutomationId="Shell_Entry"
        )
        box = (left + 4, y + 6, 90, 28)
        wrap = uia_node(inner, "Group", "RouteTrailEntryPanel", box, main, [text], **attributes)
        value = caption(
            text,
            (face if idx == 0 and face is not None else name),
            box,
            parent=inner,
            content=True,
            actions=("Invoke.Invoke",) if action and not idx else (),
            **(extra or {}) if not idx else {},
        )
        other = uia_node(
            secondary,
            "Button",
            "",
            (right, y, 40, 40),
            parent,
            [mark],
            **attributes,
            AutomationId="Shell_Indicator",
        )
        glyph = caption(
            mark,
            "DirectionIconBlock",
            (right + 6, y + 5, 28, 28),
            parent=secondary,
            AutomationId="Shell_DirectionIconBlock",
            content=content,
            **{"Text.DocumentRange": second_icon},
        )
        branch = [
            commands(split, "Invoke.Invoke", "ExpandCollapse.Expand", "ExpandCollapse.Collapse"),
            commands(first, "Invoke.Invoke"),
            commands(wrap, "ScrollItem.ScrollIntoView"),
            value,
            commands(other, "Invoke.Invoke"),
            glyph,
        ]
        if vertical:
            for item in branch:
                bounds = item["properties"][2]["value"]["data"]["fields"]
                bounds[0][1], bounds[1][1] = bounds[1][1], bounds[0][1]
                bounds[2][1], bounds[3][1] = bounds[3][1], bounds[2][1]
        raw["nodes"].extend(branch)
    return raw


@pytest.mark.parametrize("mirrored, side, other", [(False, "left", "right"), (True, "right", "left")])
def test_repeated_control_zones_use_their_measured_position(native_read, mirrored, side, other):
    snap, doc, plan = trace_root(native_read, ribbon(mirrored=mirrored))
    text = doc.text
    assert f"2 button ({side} part)" in text and f"5 button ({other} part" in text
    assert f"5 button ({other} part, icon)" in text
    assert "RouteTrailEntry" not in text and "DirectionIconBlock" not in text and "\ue701" not in text
    assert text.count("Inbox") == text.count("Reports") == 1
    assert all(f"{i} button" in text for i in [2, 5, 8, 11])
    for ref in ("1", "2", "5", "7", "8", "11"):
        assert "Invoke.Invoke" in snap.numbered.element_details(ref, [])
    assert "RouteTrailEntryButton" in snap.numbered.element_details("2", [])
    assert "DirectionIconBlock" in snap.numbered.element_details("6", [])
    assert {entry["source"] for entry in plan["labels"]} >= {"3", "4", "6"}
    work = snap.capture.read_work()["roots"]["root"]
    assert work["unused_slots"] == work["unused_atoms"] == 0
    assert work["atom_builds"] == 7
    assert "Presentation fallback" not in text and delta((snap, doc), (snap, doc)) == "Tree: unchanged"


def test_subcontrol_positions_change_even_if_the_names_and_child_order_do_not(native_read):
    original, moved = [trace_root(native_read, ribbon(mirrored=x))[:2] for x in (False, True)]
    assert "right part" in delta(original, moved)
    assert "left part" in delta(moved, original)


def test_vertical_parts_are_labelled_independently_of_source_order(native_read):
    _, doc, _ = trace_root(native_read, ribbon(vertical=True, mirrored=True))
    assert "2 button (bottom part)" in doc.text and "5 button (top part" in doc.text


@pytest.mark.parametrize(
    "settings, literal",
    [
        ({"names": ("Inbox",)}, "RouteTrailEntryButton"),
        ({"names": ("Inbox", "Inbox")}, "RouteTrailEntryButton"),
        ({"provide": "Remove"}, "Remove"),
        ({"face": "Inbox • 3 unread"}, "3 unread"),
        ({"action": True}, "4 static text"),
        ({"content": True}, "DirectionIconBlock"),
        ({"extra": {"HelpText": "Needs approval"}}, "Needs approval"),
        ({"second_icon": "9"}, "9"),
    ],
)
def test_visible_or_unproven_information_cannot_be_treated_as_template_text(native_read, settings, literal):
    clean = trace_root(native_read, ribbon())[:2]
    changed = trace_root(native_read, ribbon(**settings))[:2]
    assert literal in changed[1].text and literal in delta(clean, changed)
    assert "Presentation fallback" not in changed[1].text


def test_overlapping_receivers_are_not_labelled_as_disjoint(native_read):
    _, doc, _ = trace_root(native_read, ribbon(overlap=27))
    assert "left part" not in doc.text and "right part" not in doc.text
    assert "RouteTrailEntryButton" in doc.text and "DirectionIconBlock" in doc.text


@pytest.mark.parametrize("stride", [0, 90, 1600])
def test_remote_or_superimposed_controls_do_not_prove_a_template(native_read, stride):
    _, doc, _ = trace_root(native_read, ribbon(stride=stride))
    assert "RouteTrailEntryButton" in doc.text and "DirectionIconBlock" in doc.text
    assert "left part" in doc.text and "right part" in doc.text
