# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A script can inspect an identified control even when the provider's label contains state-like text."""

from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use import ComputerUseError, Element
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.native.contracts import Binding
from computer_use.session.observation import CapturedTextDocument, lazy_observation, peek_observation_text

from regression.test_migrated_read_provider_facts import PROVIDERS, observation, open_capture, property_row, value

WINDOW = Binding("session", "app", "w1", "surface", "root")


def element(binding=WINDOW, ref=None):
    # A lookup by name need not have a public number.
    snapshot = {"binding": binding, "source": {"ref": ref}}
    return Element(SimpleNamespace(_executor=object()), object(), snapshot, _internal=True)


def part(native_read, provider, role, fields, binding=WINDOW, number="17"):
    raw = observation(provider)
    source = PROVIDERS[provider][0]
    raw["nodes"][0]["properties"][0]["value"] = value(role)
    raw["nodes"][0]["properties"][1]["value"] = value("Express [x] (off)")
    raw["nodes"][0]["properties"].extend(property_row(source, name, value(data)) for name, data in fields)
    tree = NativeSnapshot.number(open_capture(native_read, raw), {"root": number})
    scope = binding.session, binding.instance, binding.root_window, binding.surface, None
    return DisplayTree(SimpleNamespace(snapshot=tree), scope)


@pytest.mark.parametrize(("provider", "role", "facts", "toggle"), [
    ("macos", "AXCheckBox", [("AXValue", 0)], "off"),
    ("macos", "AXCheckBox", [("AXValue", True)], "on"),
    ("macos", "AXCheckBox", [("AXValue", 2)], "mixed"),
    ("macos", "AXCheckBox", [("AXValue", "")], None),
    ("macos", "AXCheckBox", [("AXValue", "0")], None),
    ("macos", "AXTextField", [("AXValue", "off")], None),
    ("windows", "ControlType.CheckBox", [("Toggle.ToggleState", "Off")], "off"),
    ("windows", "ControlType.CheckBox", [("Toggle.ToggleState", "Indeterminate")], "mixed"),
    ("linux", "check box", [("checked", True)], "on"),
    ("linux", "check box", [("checked", False), ("indeterminate", True)], "mixed"),
])
def test_state_uses_typed_provider_evidence_without_text_or_new_lookup(native_read, provider, role, facts, toggle):
    frame = lazy_observation(DisplayDocument((part(native_read, provider, role, facts),)))
    state = element().state_in(frame)
    assert state.toggle == toggle
    assert state.selected is None
    with pytest.raises(FrozenInstanceError):
        state.toggle = "off"
    assert peek_observation_text(frame) is None


def test_an_older_capture_stays_readable_and_combined_disagreement_is_field_local(native_read):
    def captured(checked):
        return part(native_read, "macos", "AXCheckBox", [
            ("AXValue", checked), ("AXEnabled", True), ("AXSelected", False), ("AXFocused", True),
        ])

    before, after = captured(0), captured(1)
    handle = element()
    earlier = lazy_observation(DisplayDocument((before,)))
    assert handle.state_in(lazy_observation(DisplayDocument((after,)))).toggle == "on"
    combined = handle.state_in(lazy_observation(DisplayDocument((before, after))))
    assert combined.enabled is True and combined.selected is False and combined.focused is True
    assert combined.toggle is None
    assert handle.state_in(earlier).toggle == "off"


def test_display_number_cannot_bridge_foreign_captures_or_choose_another_control(native_read):
    frame = lazy_observation(DisplayDocument((part(native_read, "macos", "AXCheckBox", [("AXValue", 1)]),)))
    for change in ({"node": "elsewhere"}, {"session": "other"}, {"instance": "other"}, {"root_window": "other"},
                   {"surface": "other"}):
        with pytest.raises(ComputerUseError):
            element(replace(WINDOW, **change), "17").state_in(frame)
    with pytest.raises(ComputerUseError):
        element().state_in(lazy_observation(CapturedTextDocument("17 [x] checkbox Express")))
    with pytest.raises(ComputerUseError):
        element().state_in(None)


def test_only_the_original_node_states_are_materialized():
    capture = SimpleNamespace(session="session", surface="surface", control_states=Mock(return_value={
        "checked": "off", "enabled": 1, "expanded": "leaf", "busy": False,
    }))
    snapshot = NativeSnapshot(capture, Mock(), {"root": "4"})
    part = DisplayTree(SimpleNamespace(snapshot=snapshot), ("session", "app", "w1", "surface", None))
    frame = lazy_observation(DisplayDocument((part, part)))
    state = element().state_in(frame)
    capture.control_states.assert_called_once_with("root")
    assert state.toggle == "off" and state.busy is False and state.expansion == "leaf" and state.enabled is None


@pytest.mark.parametrize(("platform", "role", "field", "first", "second", "expected"), [
    ("macos", "AXCheckBox", "AXValue", 0, 1, None),
    ("macos", "AXCheckBox", "AXValue", True, 1, "on"),
    ("windows", "ControlType.CheckBox", "Toggle.ToggleState", "Off", "On", None),
    ("linux", "check box", "checked", False, True, None),
    ("linux", "check box", "checked", False, False, "off"),
])
def test_conflicting_plain_reports_in_one_node_do_not_choose_the_first_toggle(
    native_read, platform, role, field, first, second, expected,
):
    tree = part(native_read, platform, role, [(field, first), (field, second)])
    frame = lazy_observation(DisplayDocument((tree,)))
    assert element().state_in(frame).toggle == expected
    assert peek_observation_text(frame) is None


def test_disagreement_is_field_local_and_parameterized_or_foreign_values_are_separate(native_read):
    raw = observation("macos")
    props = raw["nodes"][0]["properties"]
    props[0]["value"] = value("AXCheckBox")
    props.extend([
        property_row("macos.ax", "AXValue", value(1)),
        property_row("macos.ax", "AXValue", value(0), arguments=[value(3)]),
        property_row("toolkit", "AXValue", value(False)),
        property_row("macos.ax", "AXEnabled", value(1)),
        property_row("macos.ax", "AXEnabled", value(True)),
        property_row("macos.ax", "AXFocused", value(False)),
        property_row("macos.ax", "AXFocused", value(True)),
    ])
    tree = NativeSnapshot.number(open_capture(native_read, raw), {"root": "5"})
    frame = lazy_observation(DisplayDocument((DisplayTree(SimpleNamespace(snapshot=tree)),)))
    state = element().state_in(frame)
    assert state.enabled is True and state.toggle == "on"
    assert state.focused is None
    assert tree.capture.node_view("root", ("states",))["states"]["focused"] is False


@pytest.mark.parametrize(("role", "fields", "expected"), [
    ("AXRow", [("AXDisclosing", True)], "expanded"),
    ("AXRow", [("AXDisclosing", False)], "collapsed"),
    ("AXRow", [("AXExpanded", False), ("AXDisclosing", True)], None),
    ("AXRow", [("AXExpanded", True), ("AXDisclosing", True)], "expanded"),
    ("AXRow", [("AXDisclosing", False), ("AXDisclosing", True)], None),
    ("AXButton", [("AXDisclosing", True)], None),
    ("AXButton", [("AXExpanded", False), ("AXDisclosing", True)], "collapsed"),
])
def test_disclosure_uses_the_same_applicable_roles_as_the_read_pipeline(native_read, role, fields, expected):
    frame = lazy_observation(DisplayDocument((part(native_read, "macos", role, fields),)))
    assert element().state_in(frame).expansion == expected


@pytest.mark.parametrize(("options", "expected"), [
    ({}, None), ({"listed": ["AXExpanded"]}, "collapsed"),
    ({"listed": None}, "collapsed"), ({"expanded": True}, "expanded"),
])
def test_context_menu_default_remains_raw_evidence_without_claiming_expansion(native_read, options, expected):
    from regression.accessibility.test_ax_context_menu_state import control

    snap, view = control(native_read, **options)
    frame = lazy_observation(view.scoped(("session", "app", "w1", "surface", None)))
    assert element(replace(WINDOW, node="target")).state_in(frame).expansion == expected
    assert snap.capture.node_view("target", ("states",))["states"]["expanded"] == (
        "expanded" if options.get("expanded") else "collapsed"
    )


def test_unscoped_sources_match_the_native_surface_without_assuming_a_window(native_read):
    tree = part(native_read, "macos", "AXCheckBox", [("AXValue", 1)])
    frame = lazy_observation(DisplayDocument((replace(tree, scope=()),)))
    assert element(replace(WINDOW, root_window=None)).state_in(frame).toggle == "on"
    with pytest.raises(ComputerUseError):
        element(replace(WINDOW, surface="other")).state_in(frame)


def test_an_unread_neighbor_cannot_erase_a_control_reported_by_another_view(native_read):
    raw = observation("macos")
    root = raw["nodes"][0]
    raw["roots"] = ["parent"]
    raw["nodes"] = [
        dict(root, id="parent"),
        dict(root, properties=None, read={"issues": [{"reason": "outside_window_scope"}]}),
    ]
    tree = NativeSnapshot.number(open_capture(native_read, raw), {"parent": "2", "root": "17"})
    assert not tree.capture.contains_observed("root") and "root" in tree.aliases
    placeholder = DisplayTree(SimpleNamespace(snapshot=tree))
    with pytest.raises(ComputerUseError):
        element().state_in(lazy_observation(DisplayDocument((placeholder,))))
    local = part(native_read, "macos", "AXCheckBox", [("AXValue", 1)], number="4")
    local = replace(local, scope=(*local.scope[:4], "parent"))
    assert element().state_in(lazy_observation(DisplayDocument((placeholder, local)))).toggle == "on"
    observed_empty = part(native_read, "macos", "AXCheckBox", [])
    assert element().state_in(lazy_observation(DisplayDocument((observed_empty, local)))).toggle is None


def test_partial_state_does_not_invalidate_adjacent_complete_fields(native_read):
    raw = observation("macos")
    props = raw["nodes"][0]["properties"]
    props[0]["value"] = value("AXCheckBox")
    props.extend([
        property_row("macos.ax", "AXValue", value(0), read={"complete": False}),
        property_row("macos.ax", "AXEnabled", value(True)),
    ])
    snap = NativeSnapshot.number(open_capture(native_read, raw), {"root": "5"})
    frame = lazy_observation(DisplayDocument((DisplayTree(SimpleNamespace(snapshot=snap)),)))
    state = element().state_in(frame)
    assert state.toggle is None and state.enabled is True
    assert snap.capture.node_view("root", ("states",))["states"]["checked"] == "off"


@pytest.mark.parametrize(("fields", "expected"), [
    ([("checked", False), ("indeterminate", False), ("indeterminate", True)], None),
    ([("checked", False), ("indeterminate", True), ("indeterminate", False)], None),
    ([("checked", True), ("checked", False), ("indeterminate", True)], "mixed"),
    ([("checked", False), ("indeterminate", False)], "off"),
])
def test_mixed_state_has_priority_only_when_the_indeterminate_field_agrees(native_read, fields, expected):
    tree = part(native_read, "linux", "check box", fields)
    assert element().state_in(lazy_observation(DisplayDocument((tree,)))).toggle == expected
