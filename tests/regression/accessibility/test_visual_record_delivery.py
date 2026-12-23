# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compact visual records keep each control and its scroll-area context."""

from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def lanes(*, changed=None, named=False, heights=(92, 92)):
    raw = observation("macos")
    nodes = [macos_node("root", "AXWindow", "Records", box=(0, 0, 720, 350), children=["left", "right"])]
    raw["nodes"] = nodes
    for side, base, height in (("left", 12, heights[0]), ("right", 368, heights[1])):
        cards = [f"{side}-{index}" for index in range(3)]
        nodes.append(macos_node(side, "AXScrollArea", side, box=(base, 20, 332, height), children=cards))
        for index, card in enumerate(cards):
            x, y = base + 7, 26 + 65 * index
            fields = [card + suffix for suffix in ("-what", "-when", "-state", "-open")]
            owner = macos_node(
                card,
                "AXGroup",
                "Named" if named and side == "left" and index == 0 else "",
                box=(x, y, 297, 61),
                children=fields,
            )
            nodes.append(owner)
            status = "Sent" if card == changed else "Ready"
            for ref, desc, bounds in zip(
                fields[:3],
                ("Packet", f"Slot {index + 1:02}", status),
                ((x + 13, y + 7, 171, 19), (x + 190, y + 7, 86, 19), (x + 13, y + 26, 176, 24)),
                strict=True,
            ):
                field = macos_node(ref, "AXStaticText", "", box=bounds, children=[])
                field["properties"].extend([ax_field("AXRoleDescription", "text"), ax_field("AXValue", desc)])
                nodes.append(field)
            button = macos_node(
                fields[-1], "AXButton", "Open", box=(x + 200, y + 24, 77, 29), children=[], action="AXPress"
            )
            if side == "right" and index == 0:
                button["properties"].append(ax_field("AXEnabled", False))
            nodes.append(button)
    for node in nodes:
        if not any(row["key"][1] == "actions" for row in node["properties"]):
            node["properties"].append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
    return raw


def test_inert_visual_record_keeps_its_targets_together(native_read):
    _, body = document(native_read, lanes())
    text = render_document(body, public_api=True)
    lines = [line.strip() for line in text.splitlines()]
    rows = [i for i, line in enumerate(lines) if "container" in line]
    assert len(rows) == 6
    for row in rows:
        assert "text Value: Packet" in lines[row + 1] and "text Value: Slot" in lines[row + 1]
    assert lines[rows[0]] == "2 container:" and lines[rows[0] + 1].startswith("3 text")
    assert lines[rows[0] + 3] == "button [element 6] Open, Actions: AXPress, Enabled: ?"
    assert lines[rows[3]] == "18 container:" and lines[rows[3] + 1].startswith("19 text")
    assert lines[rows[3] + 3] == "button [element 22] (disabled) Open"
    assert text.count("button") == 6


def test_only_wholly_outside_record_can_share_a_local_viewport_note(native_read):
    _, body = document(native_read, lanes())
    text = render_document(body, public_api=True)
    assert "outside 10, 11. crosses edge 7–9" in text
    assert "outside 26, 27. crosses edge 23–25" in text
    assert text.count("Outside viewport (reported bounds)") == 2
    assert "element 1 (reported geometry): outside: 10–16; intersect edge: 7–9." in text
    assert "element 17 (reported geometry): outside: 26–32; intersect edge: 23–25." in text


def test_visual_record_delta_identifies_the_correct_scroll_area(native_read):
    before = document(native_read, lanes())
    after = document(native_read, lanes(changed="right-2"))
    changes = delta(before, after)
    assert "31 text Value: Sent" in changes
    assert "17 scroll area right" in changes
    assert "Outside viewport (reported bounds)" in changes
    assert "1 scroll area left" not in changes


def test_named_record_does_not_lose_its_identity(native_read):
    _, body = document(native_read, lanes(named=True))
    text = render_document(body, public_api=True)
    assert "Item [element 2]: container Named" in text
    assert "6 button Open" in text


def test_outside_record_runs_stop_at_scroll_area_boundaries(native_read):
    _, body = document(native_read, lanes(heights=(65, 65)))
    text = render_document(body, public_api=True)
    assert text.count("Outside viewport (reported bounds)") == 2
    for panel, start, end in (("left", 7, 12), ("right", 23, 28)):
        section = text.split(f"scroll area {panel}", 1)[1].split("Region [right]", 1)[0]
        assert (
            section.index("Outside viewport")
            < section.index(f"{start} container:")
            < section.index(f"{end} container:")
        )


def test_actionable_record_keeps_its_entry_and_member_action(native_read):
    raw = lanes()
    raw["nodes"][2]["properties"][-1] = property_row(
        "toolkit", "actions", provider_value([{"name": "AXPress"}]), read={"complete": True}
    )
    _, body = document(native_read, raw)
    text = render_document(body, public_api=True)
    assert "Entry: 2 container Actions: AXPress" in text
    assert "6 button Open, Actions: AXPress" in text


def test_changed_status_still_identifies_which_adjacent_controls_are_outside(native_read):
    before = document(native_read, lanes())
    after = document(native_read, lanes(changed="right-1"))
    changes = delta(before, after)
    assert "17 scroll area right" in changes and "1 scroll area left" not in changes
    assert "26 text Value: Sent" in changes
    assert "outside 26, 27. crosses edge 23–25" in changes
    assert "outside 10, 11" not in changes


def test_only_the_changed_area_reports_a_record_crossing_the_viewport_edge(native_read):
    before = document(native_read, lanes(heights=(92, 65)))
    after = document(native_read, lanes())
    edge = delta(before, after)
    assert "17 scroll area right" in edge and "1 scroll area left" not in edge
    assert "outside 26, 27. crosses edge 23–25" in edge
    assert "button [element 27] Open" in edge and "Slot 02" in edge
    outside = delta(after, before)
    assert "Outside viewport (reported bounds)" in outside
    assert "button [element 27] Open" in outside and "Slot 02" in outside


def test_unknown_button_bounds_do_not_inherit_other_records_visibility(native_read):
    raw = lanes(heights=(65, 65))
    button = raw["nodes"][11]
    button["properties"] = [row for row in button["properties"] if row["key"][1] not in {"AXPosition", "AXSize"}]
    _, body = document(native_read, raw)
    text = render_document(body, public_api=True)
    assert "unknown: 11." in text
    assert "11 button Open, Actions: AXPress" in text
    assert "Outside viewport (reported bounds)" not in text.split("11 button", 1)[0]


def test_visual_record_values_cannot_move_across_member_boundaries(native_read):
    def captured(slot, status):
        raw = lanes()
        for index, text in ((4, slot), (5, status)):
            properties = raw["nodes"][index]["properties"]
            next(row for row in properties if row["key"][1] == "AXValue")["value"]["data"] = text
        return document(native_read, raw)

    for separator in ("  ", "; "):
        boundary = f"{separator}5 text Value: "
        before = captured(f"A{boundary}B", "C")
        after = captured("A", f"B{boundary}C")
        assert before[1].text != after[1].text
        changed = delta(before, after)
        assert "4 text Value: A" in changed and "5 text Value:" in changed and f"B{boundary}C" in changed


def test_visual_record_keeps_the_parent_of_a_repositioned_caption(native_read):
    def captured(nested):
        raw = lanes()
        nodes = raw["nodes"]
        nodes[6] = macos_node(
            "left-0-open",
            "AXGroup",
            "Open",
            box=(19, 26, 268, 58),
            children=["left-0-what"] if nested else [],
            action="AXPress",
        )
        if nested:
            nodes[2]["properties"][2] = ax_relation("AXChildren", ["left-0-when", "left-0-state", "left-0-open"])
        nodes[3]["properties"].append(ax_relation("AXParent", ["left-0-open" if nested else "left-0"]))
        return document(native_read, raw)

    direct, nested = captured(False), captured(True)
    assert direct[0].refs == nested[0].refs
    for text in (direct[1].text, nested[1].text):
        assert "3 text Value: Packet | 4 text Value: Slot 01" in text
        assert "6 container Open, Actions: AXPress" in text
    assert "3 within element 6" not in direct[1].text
    assert "3 within element 6" in nested[1].text
    assert "3 within element 6" in delta(direct, nested)


def test_visual_record_keeps_group_membership_of_direct_fields(native_read):
    def captured(nested, extra=()):
        raw = lanes()
        nodes = raw["nodes"]
        direct = [] if nested else ["left-0-state"]
        children = ["left-0-state", "left-0-open"] if nested else ["left-0-open"]
        nodes[2]["properties"][2] = ax_relation("AXChildren", ["left-0-what", "left-0-when", *direct, "wrap"])
        children.extend(extra)
        nodes.append(macos_node("wrap", "AXGroup", "Zone", box=(19, 26, 297, 61), children=children, action="AXPress"))
        nodes.extend(macos_node(key, "AXButton", key, children=[], action="AXPress") for key in extra)
        nodes[5]["properties"].append(ax_relation("AXParent", ["wrap" if nested else "left-0"]))
        nodes[6]["properties"].append(ax_relation("AXParent", ["wrap"]))
        return raw

    direct = document(native_read, captured(False))
    raw = captured(True)
    nested = document(native_read, raw)
    assert direct[0].refs == nested[0].refs
    for text in (direct[1].text, nested[1].text):
        assert "33 container Zone, Actions: AXPress" in text
    assert "[6 within element 33]" in direct[1].text
    assert "5 within element 33" not in direct[1].text
    group = "[elements 5, 6 within element 33]"
    assert group in nested[1].text
    assert group in delta(direct, nested)
    extended = document(native_read, captured(True, ("Export", "Copy", "Share")))
    assert "[elements 5, 6, 34–36 within element 33]" in extended[1].text

    # Provider storage order can change while tree order and public references stay put.
    nodes = raw["nodes"]
    nodes[5], nodes[6] = nodes[6], nodes[5]
    reordered = NativeSnapshot.number(document(native_read, raw)[0].capture, dict(nested[0].aliases))
    again = reordered, DisplayDocument.tree(prepare_snapshot(reordered)).scoped(("window",))
    assert again[1].text == nested[1].text
    assert "Tree: unchanged" in delta(nested, again)


def test_visual_record_keeps_the_parent_of_a_flattened_group(native_read):
    def captured(nested):
        raw = lanes()
        nodes = raw["nodes"]
        fields = ["left-0-what", "left-0-when", "outer"]
        nodes[2]["properties"][2] = ax_relation("AXChildren", fields if nested else [*fields, "inner"])
        outer = ["left-0-state", "inner"] if nested else ["left-0-state"]
        for token, children in (("outer", outer), ("inner", ["left-0-open"])):
            nodes.append(
                macos_node(token, "AXGroup", token, box=(19, 26, 297, 61), children=children, action="AXPress")
            )
        return document(native_read, raw)

    direct, nested = captured(False), captured(True)
    assert "34 within element 33" not in direct[1].text
    group = "[elements 5, 34 within element 33]"
    assert group in nested[1].text
    assert group in delta(direct, nested)
    assert "[6 within element 34]" in nested[1].text


def test_record_buttons_are_explicitly_numbered_with_their_own_state(native_read):
    snapshot, doc = document(native_read, lanes())
    text = render_document(doc, public_api=True)
    lines = text.splitlines()
    for side in ("left", "right"):
        for index in range(3):
            owner = f"{side}-{index}"
            start = lines.index(next(line for line in lines if line.lstrip().startswith(snapshot.aliases[owner] + " ")))
            command = owner + "-open"
            ref = snapshot.aliases[command]
            line = lines[start + 3].lstrip()
            assert line.startswith(f"button [element {ref}] ")
            assert "Open" in line and ("(disabled)" in line) == (owner == "right-0")
            assert snapshot.refs[ref] == command and ref in doc.parts[0].prepared.refs
            assert snapshot.aliases[owner + "-state"] + " text Value: Ready" in lines[start + 2]


def test_record_update_keeps_current_button_and_label_as_unmodified_context(native_read):
    before = document(native_read, lanes())
    after = document(native_read, lanes(changed="left-0"))
    diff = delta(before, after)
    assert "Slot 02" not in diff and "Slot 03" not in diff and "17 scroll area" not in diff
    assert diff.count("Slot 01") == diff.count("button [element 6]") == 1
    assert [line[0] for line in diff.splitlines() if "Slot " in line or "Sent" in line or "Open" in line] == [" ", "~", " "]
    assert "Ready" not in diff
