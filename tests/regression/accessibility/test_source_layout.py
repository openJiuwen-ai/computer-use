# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An adopted caption retains its own coordinates, relation, and native receiver."""

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from manual.observation_work import controls

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_read_work import numbered, traced_capture
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def switches(*, label_y=806, action=None, targets=("switch",), left=356):
    raw = observation("macos")
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Permissions", box=(left - 20, 760, 560, 200), children=["label", "switch", "two"]),
        macos_node("label", "AXStaticText", "Terminal", box=(left, label_y, 58, 24), children=[], action=action),
        macos_node("switch", "AXCheckBox", "", box=(left + 406, 812, 36, 16), children=[], action="AXShowMenu"),
        macos_node("two", "AXCheckBox", "", box=(left + 406, 852, 36, 16), children=[], action="AXPress"),
    ]
    label = raw["nodes"][1]
    if action is None:
        label["properties"].append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
    label["properties"].append(ax_relation("AXServesAsTitleForUIElements", targets))
    for node in raw["nodes"][2:]:
        node["properties"].append(ax_field("AXValue", 1))
        if node["id"] in targets:
            node["properties"].append(ax_relation("AXTitleUIElement", ["label"]))
    return raw


def trace_root(engine, raw):
    snapshot = numbered(traced_capture(engine, raw))
    prepared = prepare_snapshot(snapshot, public_api=True, trace=True)
    doc = DisplayDocument.tree(prepared).scoped(("window",))
    (root,) = prepared.handle.presentation_evidence()
    assert root is not None and "Presentation fallback" not in doc.text
    return snapshot, doc, root


@pytest.mark.parametrize("left", [356, -640])
def test_original_anchor_moves_without_rebinding_the_switch(native_read, left):
    before = trace_root(native_read, switches(left=left))
    after = trace_root(native_read, switches(left=left, label_y=846))
    assert before[0].refs == after[0].refs == {"0": "root", "1": "label", "2": "switch", "3": "two"}
    for (snap, doc, root), position in ((before, "same-row"), (after, "separate")):
        assert "Terminal" in doc.text and "Actions: AXShowMenu" in doc.text
        assert snap.capture.node_view("switch")["geometry"]["bounds"]["x"] == left + 406
        assert set(snap.refs) == {row["source"] for row in root["sources"]}
        link, = root["label_edges"]
        assert (link["label"], link["target"], link["position"]) == ("1", "2", position)
        assert link["from_title"] and link["from_label"]
        assert "Terminal" not in str(link)
    assert "1" in after[1].parts[0].prepared.refs


@pytest.mark.parametrize("action", ["AXPress", "AXShowMenu", "Custom"])
def test_command_bearing_label_preserves_each_receiver(native_read, action):
    _, doc, root = trace_root(native_read, switches(action=action))
    assert "1" in doc.parts[0].prepared.refs and "2" in doc.parts[0].prepared.refs
    assert not any(edge["source"] == "1" for edge in root["elisions"])
    assert next(row["independent"] for row in root["sources"] if row["source"] == "1")


def test_ambiguous_native_title_is_not_assigned_to_the_closest_control(native_read):
    _, doc, root = trace_root(native_read, switches(targets=("switch", "two")))
    assert {item["target"] for item in root["label_edges"]} == {"2", "3"}
    assert "1" in doc.parts[0].prepared.refs
    assert all(item["shared"] for item in root["label_edges"])


@pytest.mark.parametrize("role", ["AXScrollArea", "AXList", "AXToolbar", "AXWebArea", "AXGroup"])
def test_title_across_two_native_regions_keeps_both_positions_and_relation(native_read, role):
    raw = switches()
    _, label, control, second = raw["nodes"]
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Form", box=(330, 760, 560, 200), children=["left", "right"]),
        macos_node("left", role, "Left", box=(340, 770, 210, 172), children=["label"]),
        label,
        macos_node("right", role, "Right", box=(575, 770, 300, 172), children=["switch", "two"]),
        control,
        second,
    ]
    snap, doc, root = trace_root(native_read, raw)
    assert snap.aliases["label"] in doc.parts[0].prepared.refs
    assert doc.text.index("Left") < doc.text.index("Terminal") < doc.text.index("Right")
    assert f'Labels for: {snap.aliases["switch"]}' in doc.text
    assert "Actions: AXShowMenu" in doc.text
    link, = root["label_edges"]
    assert link["position"] == "same-row" and link["from_title"] and link["from_label"]
    assert link["separate"] and not link["same_region"]


def test_a_label_reassigned_to_a_different_target_updates_both_claims(native_read):
    before = trace_root(native_read, switches())
    after = trace_root(native_read, switches(targets=("two",)))
    changed = delta(before[:2], after[:2])
    assert "Labels for: 3" in changed and "3 [x] check box Terminal" in changed
    assert "2 [x] check box Actions: AXShowMenu" in changed
    assert "2 [x] check box Terminal" not in changed
    assert before[2]["label_edges"][0]["same_region"]
    assert before[0].refs == after[0].refs


@pytest.mark.parametrize("depth", [0, 1, 4])
def test_position_only_wrappers_cost_no_additional_atoms(native_read, depth):
    snapshot, doc, root = trace_root(native_read, controls(100, depth))
    assert len(root["sources"]) == 101 + 100 * depth
    assert {row["source"] for row in root["sources"]} == set(snapshot.refs)
    counts = snapshot.capture.read_work()["roots"]["root"]
    assert counts["layout_sources"] == 101 + 100 * depth
    assert counts["atom_builds"] == counts["slot_builds"] == 101
    assert counts["selected_atoms"] == counts["consumed_atoms"] == 101
    assert counts["selected_slots"] == counts["consumed_slots"] == 101
    assert counts["unused_atoms"] == counts["unused_slots"] == 0
    for i in (0, 49, 99):
        assert f'{snapshot.aliases[f"b-{i}"]} button Item {i}' in doc.text


def test_one_new_menu_has_one_receiver_and_its_withdrawal_is_visible(native_read):
    before, added, after = [
        trace_root(native_read, controls(100, 4, menu=present))[:2] for present in (False, True, False)
    ]
    snap, document = added
    group, button = (snap.aliases[token] for token in ("g-50-0", "b-50"))
    assert document.text.count("Actions: AXShowMenu") == 1
    assert f"{group} container Actions: AXShowMenu" in delta(before, added)
    assert f"{button} button Item 50, Actions: AXPress" in document.text
    assert f"No longer individually displayed: {group}" in delta(added, after)
    assert after[1].text == before[1].text
    assert snap.refs[group] == "g-50-0" and snap.refs[button] == "b-50"
    assert "AXShowMenu" in snap.numbered.element_details(group, [])
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["selected_atoms"] == counts["atom_builds"] == counts["consumed_atoms"] == 102
    assert counts["selected_slots"] == counts["slot_builds"] == counts["consumed_slots"] == 101
    assert counts["unused_atoms"] == counts["unused_slots"] == 0


def layout_frame(*, content=False, commands=(), frame=(0, 0, 400, 80)):
    raw = observation("windows")
    nodes = raw["nodes"]
    nodes[0] = uia_node("root", "Window", "Window", (0, 0, 400, 80), "root", ["group", "other"])
    nodes[0]["properties"].remove(uia_relation("RawViewParent", ["root"]))
    flags = {"IsControlElement": False, "IsKeyboardFocusable": False}
    if content is not None:
        flags["IsContentElement"] = content
    nodes.append(uia_node("group", "Group", "", frame, "root", ["cut", "paste"], **flags))
    if commands is not None:
        nodes[-1]["properties"].append(property_row(
            "toolkit", "actions", provider_value([{"name": k} for k in commands]), read={"complete": True},
        ))
    for i, token in enumerate(("cut", "paste", "other")):
        nodes.append(uia_node(token, "Button", token, (14 + i * 120, 20, 80, 32), "group" if i < 2 else "root", []))
        nodes[-1]["properties"].append(property_row(
            "toolkit", "actions", provider_value([{"name": "Invoke.Invoke"}]), read={"complete": True},
        ))
    return raw


@pytest.mark.parametrize("change", [
    {}, {"content": None}, {"content": True}, {"commands": None}, {"commands": ("Invoke.Invoke",)},
    {"frame": (6, 10, 220, 64)},
])
def test_only_confirmed_passive_same_frame_can_lose_the_group_heading(native_read, change):
    snapshot, doc, root = trace_root(native_read, layout_frame(**change))
    group = snapshot.aliases["group"]
    assert (group in doc.parts[0].prepared.refs) == bool(change)
    assert len(root["sources"]) == 5
    for token in ("cut", "paste", "other"):
        assert f"{snapshot.aliases[token]} button {token}" in doc.text
