# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Column headings can be named buttons and still have their own native sort operation."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails

from regression.accessibility.test_read_target_preservation import delta
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def columns(engine, change=None, *, count=4):
    names = ["Title", "Notes", "Size", "Type"][:count]
    keys = [f"header{i}" for i in range(count)]
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Library", children=["header"])
    header = macos_node("header", "AXGroup", "", children=keys)
    header["properties"].append(ax_relation("AXParent", ["root"]))
    raw["nodes"] = [root, header]
    for index, (key, name) in enumerate(zip(keys, names, strict=True)):
        case = change if index == 1 else None
        node = macos_node(key, "AXButton", name, box=(110 * index, 0, 110, 28), children=[])
        props = node["properties"]
        props.extend([
            ax_relation("AXParent", ["header"]),
            ax_field("AXEnabled", case != "disabled"),
        ])
        if case != "unnamed":
            props.append(ax_field("AXRoleDescription", "Header"))
        if case != "ordinary":
            props.append(ax_field("AXSubrole", "AXSortButton"))
        if case != "missing":
            actions = [] if case == "empty" else [{"name": "AXPress", "description": "按下"}]
            if case == "alias":
                actions = [{"name": "Reorder", "description": "AXPress"}]
            if case == "extra":
                actions.append({"name": "AXShowMenu"})
            props.append(property_row("toolkit", "actions", provider_value(actions), read={"complete": case != "partial"}))
        raw["nodes"].append(node)
    frame = engine.open_read_frame("json", json.dumps(raw).encode(), 65536)
    capture = frame.capture("window", ["nativeActionIntents", "nativeActuators", "nativeKeyboardIntents", "nativeTextInput"])
    snap = NativeSnapshot.number(capture, {key: str(i) for i, key in enumerate(capture.source_tokens)})
    return snap, DisplayDocument.tree(prepare_snapshot(snap)).scoped(("window",))


def test_sorted_column_names_do_not_hide_their_native_invocation(native_read):
    snap, doc = columns(native_read)
    assert "[elements 2–5]: AXPress" in doc.text
    assert doc.text.count("AXPress") == 1
    for index, name in enumerate(("Title", "Notes", "Size", "Type"), start=2):
        assert f"{index} Header {name}" in doc.text
        assert snap.refs[str(index)] == f"header{index - 2}"
        assert "AXPress" in CapturedElementDetails.from_document(doc)(index).text


@pytest.mark.parametrize("change", ["ordinary", "disabled", "missing", "empty", "partial", "extra"])
def test_native_invocation_belongs_only_to_the_members_that_report_it(native_read, change):
    first = columns(native_read)
    after = columns(native_read, change)
    assert first[0].refs == after[0].refs
    assert "[elements 2–5]: AXPress" not in after[1].text
    assert "[elements 2, 4, 5]: AXPress" in after[1].text
    assert "[elements 2–5]: AXPress" in delta(after, first)
    change_text = delta(first, after)
    assert "[elements 3]: no longer shared" in change_text or "Element 3: Secondary Actions" in change_text
    assert "3 Header" in after[1].text
    if change == "extra":
        assert "AXShowMenu" in change_text and "3 Header Notes" in change_text


def test_a_single_sort_header_still_advertises_its_local_action(native_read):
    _, doc = columns(native_read, count=1)
    assert "2 Header Title" in doc.text and "AXPress" in doc.text
    assert "[elements " not in doc.text

def test_an_unlocalized_header_keeps_the_role_but_never_invents_a_command(native_read):
    _, doc = columns(native_read, "unnamed")
    assert "3 sort button Notes" in doc.text
    assert "[elements 2–5]: AXPress" in doc.text
    _, ordinary = columns(native_read, "ordinary")
    assert "3 Header Notes" in ordinary.text
    missing = columns(native_read, "missing")[1]
    assert "3 Header Notes" in missing.text
    _, alias = columns(native_read, "alias")
    assert "[elements 2–5]: AXPress" not in alias.text
    assert "Reorder" in CapturedElementDetails.from_document(alias)(3).text
