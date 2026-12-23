# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An inner visual label can describe a button without becoming a second action."""

import pytest

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

ICON = "\ue948"


@pytest.mark.parametrize("label", [ICON, "DEG", "7", "log"])
def test_inner_presentation_reuses_owner_without_formatting_an_independent_record(native_read, label):
    snap, doc, root = trace_root(native_read, button_frame(label))
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["layout_inputs"] == len(root["sources"]) == 3
    assert counts["atoms_before_layout"] == 0
    assert counts["atom_builds"] == counts["selected_atoms"] == 2
    assert counts["inline_sources"] == 1
    assert counts["unused_slots"] == 0
    assert counts["slot_builds"] == 2 + (label != ICON)
    assert "1 button Add" in doc.text and "2 static text" not in doc.text
    assert "Visual label: 2" not in doc.text
    assert label in snap.numbered.element_details("2", [])


def test_an_independent_command_justifies_another_record(native_read):
    snap, doc, _ = trace_root(native_read, button_frame("DEG", commands=("Invoke.Invoke",)))
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["atom_builds"] == counts["selected_atoms"] == 3
    assert counts["inline_sources"] == 0
    assert "2" in doc.parts[0].prepared.refs


def button_frame(label=ICON, *, name="Add", commands=("ScrollItem.ScrollIntoView",), x=47, **overrides):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["button"]))
    box = (20, 20, 100, 36)
    control = uia_node("button", "Button", name, box, "root", ["label"], IsEnabled=True, IsKeyboardFocusable=True)
    values = {
        "IsControlElement": False,
        "IsContentElement": False,
        "IsKeyboardFocusable": False,
        "HasKeyboardFocus": False,
        "IsEnabled": True,
        "Text.DocumentRange": label,
        "Text.IsReadOnly": True,
        "Text.SupportedTextSelection": 0,
        **overrides,
    }
    props = {key: value for key, value in values.items() if value is not None}
    inner = uia_node("label", "Text", label, (x, 26, 26, 22), "button", [], **props)
    for node, actions in ((control, ("Invoke.Invoke",)), (inner, commands)):
        if actions is not None:
            catalogue = [{"name": command} for command in actions]
            node["properties"].append(
                property_row("toolkit", "actions", provider_value(catalogue), read={"complete": True})
            )
    raw["nodes"].extend((control, inner))
    return raw


@pytest.mark.parametrize(("name", "label"), [("Add", ICON), ("Logarithm", "log"), ("Seven", "7"), ("Mode", "DEG")])
def test_only_the_button_needs_a_full_record_with_a_proven_inner_label(native_read, name, label):
    snapshot, doc = document(native_read, button_frame(label, name=name))
    assert snapshot.refs == {"0": "root", "1": "button", "2": "label"}
    assert f"1 button {name}" + ("" if label == ICON else f' [text 2: "{label}"]') in doc.text
    assert "Label [" not in doc.text and "2 static text" not in doc.text
    if label == ICON:
        assert label not in doc.text
    else:
        assert doc.text.count(label) == 1
    assert snapshot.capture.node_view("label")["name"] == label
    assert label in snapshot.numbered.element_details("2", [])
    assert "Presentation fallback" not in doc.text
    assert delta((snapshot, doc), (snapshot, doc)) == "Tree: unchanged"


@pytest.mark.parametrize("virtual", [False, True])
def test_nonvirtual_collection_metadata_does_not_create_an_independent_label(native_read, virtual):
    raw = button_frame(**{"UIA.Collection": {"isVirtualizedItem": virtual}})
    snap, doc, _ = trace_root(native_read, raw)
    assert snap.capture.node_view("label")["states"]["virtualized"] is virtual
    assert (ICON in doc.text) is virtual
    assert (snap.capture.read_work()["roots"]["root"]["inline_sources"] == 0) is virtual
    assert "virtualized" in snap.numbered.element_details("2", [])


@pytest.mark.parametrize(
    "change",
    [
        {"commands": ("Invoke.Invoke",)},
        {"commands": ("custom",)},
        {"commands": None},
        {"name": ""},
        {"x": 170},
        {"IsControlElement": True},
        {"IsContentElement": None},
        {"HasKeyboardFocus": True},
        {"IsKeyboardFocusable": True},
        {"IsEnabled": False},
        {"Text.IsReadOnly": False},
        {"Text.SupportedTextSelection": 1},
        {"Text.DocumentRange": "different"},
        {"ItemStatus": "warning"},
        {"HelpText": "Alerts"},
    ],
)
def test_missing_or_independent_evidence_restores_the_original_source(native_read, change):
    original = document(native_read, button_frame())
    changed = document(native_read, button_frame(**change))
    assert ICON in changed[1].text and "2 static text" in changed[1].text
    assert ICON in delta(original, changed)
    assert delta(changed, original) != "Tree: unchanged"
    assert "Presentation fallback" not in changed[1].text


def test_status_and_icon_changes_are_attached_to_the_actual_owner(native_read):
    deg, rad = (document(native_read, button_frame(value, name="Mode")) for value in ("DEG", "RAD"))
    assert '1 button Mode [text 2: "RAD"]' in delta(deg, rad)
    assert '1 button Mode [text 2: "DEG"]' in delta(rad, deg)
    first, second = (document(native_read, button_frame(glyph)) for glyph in (ICON, "\ue949"))
    for old, new, glyph in ((first, second, "\ue949"), (second, first, ICON)):
        change = delta(old, new)
        assert glyph in change and "element 1" in change.lower() and "2" in change
        assert delta(new, new) == "Tree: unchanged"
