# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An application status has the same address in a browser and an embedded web view."""

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def panel(engine, description, message="Saved #19", *, role="AXGroup", subrole="AXApplicationStatus", titled=True):
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Form", children=["status"])
    region = macos_node("status", role, message if titled else "", children=["label"])
    leaf = macos_node("label", "AXStaticText", "", children=[])
    leaf["properties"].append(ax_field("AXValue", message))
    region["properties"].append(ax_field("AXValue", ""))
    if description is not None:
        region["properties"].append(ax_field("AXRoleDescription", description))
    if subrole is not None:
        region["properties"].append(ax_field("AXSubrole", subrole))
    raw["nodes"] = [root, region, leaf]
    for item in raw["nodes"]:
        item["properties"].append(
            property_row("toolkit", "actions", provider_value([{"name": "AXShowMenu"}]), read={"complete": True})
        )
    return document(engine, raw)


@pytest.mark.parametrize(
    "description, titled", [("输出", True), ("状态", False), ("status", True), ("output", False), (None, False)]
)
def test_explicit_status_region_has_a_stable_role_and_keeps_the_original_address(native_read, description, titled):
    previous = panel(native_read, description, titled=titled)
    current = panel(native_read, description, "Saved #20", titled=titled)
    snapshot, body = current
    ref = snapshot.aliases["status"]
    assert any(line.lstrip().startswith(f"{ref} status") for line in body.text.splitlines()), body.text
    assert "Saved #20" in body.text and "Saved #20" in delta(previous, current)
    assert snapshot.refs[ref] == "status"
    details = DisplayDocument.tree(prepare_snapshot(snapshot), details=True).text
    if description is not None:
        assert description in details
    assert "Tree: unchanged" in delta(current, current)


@pytest.mark.parametrize(
    "role,subrole", [("AXGroup", None), ("AXGroup", "AXApplicationAlert"), ("AXButton", "AXApplicationStatus")]
)
def test_generic_output_wording_does_not_create_an_application_status(native_read, role, subrole):
    snapshot, body = panel(native_read, "输出", role=role, subrole=subrole)
    assert f"{snapshot.aliases['status']} status" not in body.text
    assert "输出" in body.text


def test_role_changes_and_custom_descriptions_remain_visible(native_read):
    first = panel(native_read, "输出")
    renamed = panel(native_read, "Progress for Order 71")
    changed = panel(native_read, "输出", subrole=None)
    assert "Progress for Order 71" in renamed[1].text
    for before, after in [(first, renamed), (first, changed), (changed, first)]:
        assert "Tree: unchanged" not in delta(before, after)
        assert before[0].refs == after[0].refs
    assert "1 status" in delta(changed, first)
    assert "1 输出" in delta(first, changed)
