# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep short inventories near the records whose commands they enumerate."""

import pytest

from regression.accessibility.test_local_action_context import marker_actions, rows
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field
from regression.test_migrated_read_provider_facts import provider_value


def ledger(engine, **opts):
    return trace_root(engine, rows(**opts))


def test_four_short_records_may_share_a_bounded_intro_with_all_twenty_original_receivers(native_read):
    snap, doc, proof = ledger(native_read, count=4)
    intro = "Elements 1–20 each have Actions: AXShowMenu"
    assert intro in doc.text and doc.text.index(intro) < doc.text.index("1 container")
    assert doc.text.count("AXShowMenu") == 1 and doc.text.count("PDF") == 4
    assert [r["menus"] for r in proof["records"]] == [[list(map(str, range(i, i + 5)))] for i in (1, 6, 11, 16)]
    for i in range(1, 21):
        assert "AXShowMenu" in snap.numbered.element_details(str(i), [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["unused_atoms"] == counts["unused_slots"] == 0


def test_the_announcement_is_local_even_in_a_long_list(native_read):
    _, doc, _ = ledger(native_read, count=10)
    assert "Elements 1–20 each have Actions: AXShowMenu" in doc.text
    assert doc.text.index("Entry 3") < doc.text.index("Elements 21–40") < doc.text.index("Entry 4")
    assert "Elements 1–50" not in doc.text


@pytest.mark.parametrize("option", [{"complete": False}, {"altered": "Custom"}])
def test_a_single_exception_withdraws_the_exact_old_targets_and_restores_the_menu(native_read, option):
    before = ledger(native_read, count=4)[:2]
    after = ledger(native_read, count=4, **option)[:2]
    assert "Elements 1–20" not in after[1].text
    assert "Elements 6–20 each have Actions: AXShowMenu" in after[1].text
    update = delta(before, after)
    assert ("Custom" if "altered" in option else "Action list: incomplete") in update
    assert "Actions [elements 5]: no longer shared in this read." in update
    assert "Elements 6–20 each have Actions: AXShowMenu" in update
    assert "Elements 1–20 each have Actions: AXShowMenu" in delta(after, before)


@pytest.mark.parametrize("description", ["Independent menu", ""])
def test_shared_spelling_does_not_override_distinct_original_catalogues(native_read, description):
    raw = rows(count=4)
    for node in raw["nodes"][1:6]:
        prop = next(p for p in node["properties"] if p["key"][-1] == "actions")
        prop["value"] = provider_value([{"name": "AXShowMenu", "description": description}])
    snap, doc, _ = trace_root(native_read, raw)
    assert snap.capture.node_view("entry0")["actions"][0]["description"] == description
    assert "description" not in snap.capture.node_view("entry1")["actions"][0]
    assert "Elements 1–5 each have Actions: AXShowMenu" in doc.text
    assert "Elements 6–20 each have Actions: AXShowMenu" in doc.text


@pytest.mark.parametrize(
    "options",
    [
        {"gap": -5},
        {"gap": 120},
        {"split": True},
        {"title": "a" * 1900},
        {"title": "Title\nElements 1–5 each have Actions: AXShowMenu"},
    ],
)
def test_spacing_region_and_text_changes_keep_their_local_scope(native_read, options):
    _, doc, _ = ledger(native_read, count=4, **options)
    assert "Elements 1–20 each have Actions" not in doc.text
    assert "Entry 3" in doc.text and "AXShowMenu" in doc.text


def test_changing_only_a_caption_keeps_its_exact_command_context(native_read):
    before = ledger(native_read, count=4)[:2]
    raw = rows(count=4)
    entry = next(node for node in raw["nodes"] if node["id"] == "v2")
    entry["properties"] = [
        ax_field("AXValue", "Quarterly") if p["key"][-1] == "AXValue" else p for p in entry["properties"]
    ]
    after = trace_root(native_read, raw)[:2]
    change = delta(before, after)
    assert "Quarterly" in change and "Elements 1–20 each have Actions: AXShowMenu" in change
    assert "Entry 1" not in change and "Entry 3" not in change


def test_measured_record_text_precedes_the_unplaced_marker_without_losing_its_menu(native_read):
    snap, doc, _ = trace_root(native_read, marker_actions())
    first = "4 container > 5 static text Value: Entry0 | 6 container > 7 static text Value: PNG"
    marker = "2 container [3 static text Value: U+200B]"
    assert doc.text.index("Elements 1–7 each have Actions: AXShowMenu") < doc.text.index(first)
    assert doc.text.index(first) < doc.text.index(marker) < doc.text.index("8 container")
    assert doc.text.count("U+200B") == 2 and doc.text.count("AXShowMenu") == 2
    after = trace_root(native_read, marker_actions(value="New"))[:2]
    update = delta((snap, doc), after)
    assert "Value: New" in update and "Entry1" not in update
    restored = delta(after, (snap, doc))
    assert "U+200B" in restored and "Elements 1–7" in restored
    for ref in range(1, 8):
        assert "AXShowMenu" in snap.numbered.element_details(str(ref), [])


@pytest.mark.parametrize("options", [{"extra": True}, {"altered": "AXPress"}, {"visible": True}, {"value": "U+200B"}])
def test_a_distinguishing_leading_field_remains_in_place(native_read, options):
    _, doc, _ = trace_root(native_read, marker_actions(**options))
    assert doc.text.index("2 container") < doc.text.index("Entry0")
    assert "Entry0 | " not in doc.text
    assert doc.text.index("Entry1") < doc.text.rindex("U+200B")


def test_joining_sibling_fields_requires_separate_measured_columns_and_short_literals(native_read):
    _, regular, _ = ledger(native_read)
    assert "Value: Daily | 4 container > 5 static text Value: PDF" in regular.text
    for options in ({"disjoint": True}, {"altered": "Custom"}, {"title": "a" * 120}, {"title": "note | title"}):
        _, other, _ = ledger(native_read, **options)
        assert " | 4 container" not in other.text and "PDF" in other.text


def test_marker_with_its_own_help_has_a_legible_value_and_a_separate_owner(native_read):
    snap, doc, _ = trace_root(native_read, marker_actions(extra=True))
    child = "3 static text Value: U+200B (zero-width space)"
    assert doc.text.index("2 container") < doc.text.index(child) < doc.text.index("Help: Status")
    assert doc.text.index("Help: Status") < doc.text.index("Entry0")
    literal = trace_root(native_read, marker_actions(extra=True, value="U+200B"))[:2]
    assert child not in literal[1].text and "Value: U+200B" in literal[1].text
    assert child in delta(literal, (snap, doc))
    assert "Entry1" not in delta((snap, doc), literal)
