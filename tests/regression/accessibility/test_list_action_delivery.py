# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""List pages should name the exact peers that advertise the same AX commands."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline, SnapshotRenderRequest
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def listing(engine, *, explicit=False, variant=None, owner="AXList", count=8):
    raw = observation("macos")
    children = [f"item{i}" for i in range(1, count + 1)]
    raw["nodes"] = [macos_node("root", owner, "", children=children)]
    for i, key in enumerate(children, 1):
        member = macos_node(key, "AXTextField", "", children=[])
        commands = [{"name": "AXConfirm", "description": "Confirm"}, {"name": "AXShowMenu", "description": "Menu"}]
        if i == 3 and variant == "different":
            commands[0] = {"name": "AXPress"}
        if i == 3 and variant == "disabled":
            member["properties"].append(ax_field("AXEnabled", False))
        if i == 3 and variant == "missing":
            commands.pop()
        member["properties"].extend(
            [
                ax_field("AXValue", f"Port {i}"),
                ax_relation("AXParent", ["root"]),
                property_row(
                    "toolkit", "actions", provider_value(commands), read={"complete": i != 3 or variant != "partial"}
                ),
            ]
        )
        raw["nodes"].append(member)
    data = json.dumps(raw).encode()
    capture = engine.open_read_frame("json", data, len(data)).capture("window", ["nativeTextInput", "nativeActuators"])
    snap = NativeSnapshot.number(capture, {key: str(i) for i, key in enumerate(capture.source_tokens)})
    prepared = PrepareSnapshotPipeline().run(
        SnapshotRenderRequest(snap, compact=True, public_api=True, share_descriptions=not explicit)
    )
    return snap, DisplayDocument.tree(prepared).scoped(("window",))


@pytest.mark.parametrize("explicit", [False, True])
def test_list_command_pair_is_declared_once_per_actual_page(native_read, explicit):
    snapshot, document = listing(native_read, explicit=explicit)
    text = render_document(document, public_api=True)
    assert "Actions [elements 1–8]: AXConfirm, AXShowMenu" in text
    assert text.count("AXConfirm") == text.count("AXShowMenu") == 1
    for i in range(1, 9):
        assert f"{i} text field" in text and f"Value: Port {i}" in text
        details = snapshot.numbered.element_details(str(i), [])
        assert "AXConfirm" in details and "AXShowMenu" in details


@pytest.mark.parametrize("variant", ["different", "missing", "disabled", "partial"])
def test_list_command_changes_only_apply_to_current_members(native_read, variant):
    before = listing(native_read)
    after = listing(native_read, variant=variant)
    text = render_document(after[1], public_api=True)
    assert "Actions [elements 1, 2, 4–8]: AXConfirm, AXShowMenu" in text
    assert "Actions [elements 1–8]" not in text
    assert after[0].aliases == before[0].aliases
    change = delta(before, after)
    assert "3 text field" in change
    assert "Actions [elements 3]: no longer shared" in change
    assert "Actions [elements 1–8]: AXConfirm, AXShowMenu" in delta(after, before)
    if variant == "missing":
        assert "AXShowMenu" not in after[0].numbered.element_details("3", [])
    if variant == "disabled":
        assert "disabled" in text
    if variant == "different":
        assert "AXPress" in text


def test_other_field_owners_and_short_lists_keep_their_actions_on_each_entry(native_read):
    for owner, count in [("AXGroup", 8), ("AXList", 1), ("AXList", 2)]:
        text = render_document(listing(native_read, owner=owner, count=count)[1], public_api=True)
        assert "Actions [elements" not in text
        assert text.count("AXConfirm") == text.count("AXShowMenu") == count
