# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A toolbar's repeated native commands and bounds keep their original membership."""

import pytest
from computer_use.interaction.read.delivery.coverage import document_coverage
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def bar(engine, *, count=10, lowered=None, missing=None, extra=None):
    raw = observation("macos")
    keys = [f"key{i}" for i in range(count)]
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Review", children=["bar"]),
        macos_node("bar", "AXToolbar", "Tools", children=keys),
    ]
    raw["nodes"][1]["properties"].append(ax_relation("AXParent", ["root"]))
    for index, key in enumerate(keys):
        actions = [{"name": "AXPress"}]
        if index == extra:
            actions.append({"name": "AXShowMenu"})
        node = macos_node(key, "AXCheckBox", "Sort " + key, box=(100 * index, 0, 98, 31), children=[])
        node["properties"].extend([
            ax_relation("AXParent", ["bar"]),
            ax_field("AXEnabled", True),
            ax_field("AXValue", 1 if index == 2 else 0),
            ax_field("AXMinValue", -2 if index == lowered else 0),
            property_row("toolkit", "actions", provider_value(actions), read={"complete": True}),
        ])
        if index != missing:
            node["properties"].append(ax_field("AXMaxValue", 1))
        raw["nodes"].append(node)
    return document(engine, raw)


def test_native_command_remains_local_without_ten_duplicate_examples(native_read):
    snapshot, doc = bar(native_read, extra=5)
    assert doc.text.count('perform_action("AXPress")') == 1
    for i in range(10):
        (line,) = [row for row in doc.text.splitlines() if f"Sort key{i}" in row]
        assert f"{i + 2} " in line and "AXPress" in line
        assert ("AXShowMenu" in line) == (i == 5)
        assert snapshot.refs[str(i + 2)] == f"key{i}"
        assert "AXPress" in CapturedElementDetails.from_document(doc)(i + 2).text


def test_common_bounds_keep_explicit_owners_and_a_local_state(native_read):
    _, doc = bar(native_read)
    assert "Minimum [elements 2–11]: 0" in doc.text
    assert "Maximum [elements 2–11]: 1" in doc.text
    assert "4 [x]" in doc.text and "5 [ ]" in doc.text


def test_one_changed_bound_does_not_change_the_neighbour_or_invent_a_missing_limit(native_read):
    before = bar(native_read)
    after = bar(native_read, lowered=4, missing=6)
    text = after[1].text
    assert "Minimum [elements 2–5, 7–11]: 0" in text
    assert "Maximum [elements 2–7, 9–11]: 1" in text
    assert "Minimum: -2" in text
    change = delta(before, after)
    assert "Minimum: -2" in change and "Sort key4" in change
    assert "8" in change and "Maximum" in change
    assert "no change" not in change.lower()


def test_sparse_toolbar_keeps_its_standalone_example_and_numeric_labels(native_read):
    _, doc = bar(native_read, count=1)
    assert 'perform_action("AXPress")' in doc.text
    assert "Minimum: 0" in doc.text and "Maximum: 1" in doc.text


def test_member_can_regain_the_exact_limit_without_rebinding(native_read):
    unreported = bar(native_read, missing=3)
    common = bar(native_read)
    assert unreported[0].refs == common[0].refs
    lost = delta(common, unreported)
    assert "Maximum [elements 5]: no longer shared" in lost
    assert "Maximum [elements 2–4, 6–11]: 1" in lost and "Maximum: 0" not in lost
    assert "Maximum [elements 2–11]: 1" in delta(unreported, common)
    changed = delta(bar(native_read, extra=2), bar(native_read, extra=3))
    assert "4 [x] check box Sort key2, Activate: AXPress" in changed
    assert "5 [ ] check box Sort key3, Activate: AXPress, Actions: AXShowMenu" in changed
    assert changed.count("AXShowMenu") == 1


def described_tool(engine, label="Remove", name="Operation:Remove\nTarget:none", *, other=None):
    raw = observation("macos")
    item = macos_node("item", "AXGroup", "Item", children=[])
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Review", children=["bar"]),
        macos_node("bar", "AXToolbar", "Tools", children=["item"]),
        item,
    ]
    raw["nodes"][1]["properties"].append(ax_relation("AXParent", ["root"]))
    commands = [{"name": name, "description": label}]
    if other:
        commands.append({"name": other})
    item["properties"].extend([
        ax_relation("AXParent", ["bar"]),
        property_row("toolkit", "actions", provider_value(commands), read={"complete": True}),
    ])
    return document(engine, raw)


def test_multiline_command_provides_an_unambiguous_callable_key_and_retains_exact_name(native_read):
    raw = "Operation:Remove\nTarget:none"

    def key_for(view, name=raw):
        rows, _ = view[0].numbered.retained_bindings(("session", None, None, "surface", None), False)
        aliases = next(row["action_aliases"] for row in rows if row["node"] == "item")
        key, = (alias for alias, original in aliases.items() if original == name)
        assert key in view[1].text
        assert f'"{key}"' in CapturedElementDetails.from_document(view[1])(2).text
        return key

    before = described_tool(native_read)
    assert key_for(before) == "Remove"
    for label in ("Detach", "", "move"):
        after = described_tool(native_read, label)
        assert before[0].refs == after[0].refs
        assert key_for(after) in delta(before, after)
        assert "Remove" in delta(after, before)
    assert key_for(described_tool(native_read, other="Remove")).startswith("Remove_")
    for name in ("Operation:Remove now\nTarget:none", "Operation:Add\nTarget:Remove"):
        after = described_tool(native_read, name=name)
        assert key_for(after, name) == "Remove"
        assert "Action mapping changed for element 2" in delta(before, after)


def tools(engine, parent, *, known=None, action=False, count=5):
    raw = observation("macos")
    keys = [f"key{i}" for i in range(count)]
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Review", children=["bar"]),
        macos_node("bar", parent, "Tools", children=keys),
    ]
    raw["nodes"][1]["properties"].append(ax_relation("AXParent", ["root"]))
    for i, key in enumerate(keys):
        node = macos_node(key, "AXButton", f"Edit {i}", box=(100 * i, 0, 98, 31), children=[])
        node["properties"].append(ax_relation("AXParent", ["bar"]))
        if i == 2 and known is not None:
            node["properties"].append(ax_field("AXEnabled", known))
        if i == 2 and action:
            actions = provider_value([{"name": "AXPress"}])
            node["properties"].append(property_row("toolkit", "actions", actions, read={"complete": True}))
        raw["nodes"].append(node)
    return document(engine, raw)


@pytest.mark.parametrize("parent", ["AXToolbar", "AXGroup", "AXTabGroup"])
def test_local_reports_follow_each_button_across_toolbar_region_and_visual_row(native_read, parent):
    unknown = tools(native_read, parent)
    known = tools(native_read, parent, known=True, action=True)
    assert unknown[0].refs == known[0].refs
    for label, value in [("Enabled", "<unknown>"), ("Action list", "incomplete")]:
        original = f"{label} [elements 2–6]: {value}"
        updated = f"{label} [elements 2, 3, 5, 6]: {value}"
        assert unknown[1].text.count(original) == known[1].text.count(updated) == 1
        assert updated in delta(unknown, known)
        assert original in delta(known, unknown)
    assert "Enabled: ?" not in unknown[1].text
    change = delta(unknown, known)
    assert "4 button Edit 2" in change and "AXPress" in change and "Enabled [elements 4]: true" in change
    assert "AXPress" in CapturedElementDetails.from_document(known[1])(4).text
    assert "AXPress" not in CapturedElementDetails.from_document(known[1])(3).text


def test_two_adjacent_buttons_keep_their_local_reports(native_read):
    _, doc = tools(native_read, "AXToolbar", count=2)
    assert doc.text.count("Enabled: ?") == 2
    assert "Enabled [elements" not in doc.text
    assert "2 button Edit 0, Action list: incomplete, Enabled: ?" in doc.text
    assert "3 button Edit 1, Action list: incomplete, Enabled: ?" in doc.text


@pytest.mark.parametrize("enabled", [False, True])
def test_wide_row_shows_changed_buttons_without_repeating_distant_ones(native_read, enabled):
    before = tools(native_read, "AXGroup", count=18)
    after = tools(native_read, "AXGroup", count=18, known=enabled, action=True)
    assert before[0].refs == after[0].refs
    assert "2 button Edit 0 | 3 button Edit 1 | 4 button Edit 2" in before[1].text
    for old, new in ((before, after), (after, before)):
        change = delta(old, new)
        assert "Tools" in change and "4 button" in change and "Edit 2" in change
        assert "Edit 6" not in change and "Edit 17" not in change
        assert "…" in change
    text = delta(before, after)
    assert ("disabled" in text) != enabled
    assert ("AXPress" in text) == enabled
    assert "AXPress" not in delta(after, before)
    assert "AXPress" in CapturedElementDetails.from_document(after[1])(4).text


def command_row(engine, *, role="AXButton", swap=False, partial=(), names=None, command="AXPress", count=13):
    raw = observation("macos")
    keys = [f"k{i}" for i in range(count)]
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Review", children=["bar"]),
        macos_node("bar", "AXGroup", "Tools", children=keys),
    ]
    raw["nodes"][1]["properties"].append(ax_relation("AXParent", ["root"]))
    actions = provider_value([{"name": command}] if command else [])
    for i, key in enumerate(keys):
        position = {4: 5, 5: 4}.get(i, i) if swap else i
        caption = (names or {}).get(i, f"Item {i}")
        item = macos_node(key, role, caption, box=(position * 96, 0, 93, 40), children=[])
        item["properties"].extend([
            ax_relation("AXParent", ["bar"]),
            ax_field("AXEnabled", True),
            property_row("toolkit", "actions", actions, read={"complete": i not in partial}),
        ])
        raw["nodes"].append(item)
    return document(engine, raw)


def test_detached_row_keeps_exact_caption_and_distant_command_recovery(native_read):
    before = command_row(native_read, command="", partial=[7, 8, 9, 10])
    after = command_row(native_read, command="", partial=[7, 8, 9], names={1: "Word | … | 9 button OK"})
    old, prev = before
    new, current = after
    assert old.refs == new.refs
    baseline = ComparisonDocument.from_spill_data(ComparisonDocument.capture(prev).spill_data())
    plan = plan_document_diff(
        baseline, current, old.refs, new.refs, coverage=(document_coverage(prev), document_coverage(current))
    )
    text = render_document(current, plan, public_api=True)
    assert text == delta(before, after)
    assert '3 button "Word | … | 9 button OK"' in text
    assert text.count("12 button Item 10") == text.count("Element 12: Action list complete.") == 1
    assert "8 button Item 6" not in text and "14 button Item 12" not in text


def test_wide_controls_retain_order_roles_and_membership(native_read):
    original = command_row(native_read)
    moved = command_row(native_read, swap=True)
    assert original[0].refs == moved[0].refs
    change = delta(original, moved)
    assert change.index("7 button Item 5") < change.index("6 button Item 4")
    assert all(f"{i + 2} button Item {i}" in change for i in range(13))
    for role, count in (("AXLink", 13), ("AXButton", 12), ("AXButton", 14)):
        new = command_row(native_read, role=role, count=count)
        text = delta(original, new)
        label = "link" if role == "AXLink" else "button"
        assert all(f"{i + 2} {label} Item {i}" in text for i in range(count))
    assert "Removed element IDs: 14" in delta(original, command_row(native_read, count=12))
