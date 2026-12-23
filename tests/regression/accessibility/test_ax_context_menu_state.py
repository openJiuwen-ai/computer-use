# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A context-menu action is independent of a disclosure control's open state."""

import pytest
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def control(engine, role="AXButton", *, listed=(), complete=True, expanded=False, extra=(), duplicate=False):
    raw = observation("macos")
    target = macos_node("target", role, "Options", children=[], action="AXShowMenu")
    props = target["properties"]
    props.extend([ax_field("AXExpanded", expanded), *extra])
    if listed is not None:
        for names in [listed, ["AXExpanded"]] if duplicate else [listed]:
            props.append(property_row("toolkit", "attribute_names", provider_value(["AXRole", "AXTitle", *names]),
                                      read={"complete": complete}))
    raw["nodes"] = [macos_node("root", "AXWindow", "Window", children=["target"]), target]
    return document(engine, raw)


@pytest.mark.parametrize("role", ["AXButton", "AXGroup", "AXStaticText", "AXLink", "AXTextField"])
def test_successful_unlisted_false_does_not_turn_context_menu_access_into_collapse(native_read, role):
    snap, view = control(native_read, role)
    assert "AXShowMenu" in view.text and "Options" in view.text
    assert "collapsed" not in view.text
    assert snap.capture.node_view("target", ["states"])["states"]["expanded"] == "collapsed"
    # Keep the original source available even if the field supplied no useful disclosure state.
    assert "collapsed" in CapturedElementDetails.from_document(view)(int(snap.aliases["target"])).text


@pytest.mark.parametrize("options", [
    {"listed": ["AXExpanded"]}, {"listed": None}, {"complete": False}, {"duplicate": True},
    {"extra": [ax_field("AXHasPopup", True)]}, {"listed": ["AXDisclosing"]},
    {"role": "AXRow"}, {"role": "AXDisclosureTriangle"}, {"role": "AXPopUpButton"},
    {"role": "AXComboBox"}, {"role": "AXMenuButton"},
])
def test_explicit_declaration_real_disclosure_and_unknown_catalogue_survive(native_read, options):
    _, view = control(native_read, **options)
    assert "collapsed" in view.text


def test_open_and_declared_closed_changes_retain_the_control_and_menu_action(native_read):
    unknown = control(native_read)
    opened = control(native_read, expanded=True)
    closed = control(native_read, listed=["AXExpanded"])
    assert "expanded" in opened[1].text
    for old, new, expected in ((unknown, opened, "expanded"), (unknown, closed, "collapsed")):
        change = delta(old, new)
        assert "Options" in change and expected in change and "AXShowMenu" in change
        changed_back = delta(new, old)
        assert "Options" in changed_back and "AXShowMenu" in changed_back
        assert "collapsed" not in changed_back and "(expanded)" not in changed_back
