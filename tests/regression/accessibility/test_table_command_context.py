# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Table actions, row coordinates and cell identities remain directly attributable."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import body, field, grid, properties, replace
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

SELECTION = ("SelectionItem.Select", "SelectionItem.AddToSelection", "SelectionItem.RemoveFromSelection")


def commands(raw, target, keys, *, complete=True):
    actions = provider_value([{"name": key} for key in keys])
    replace(raw, target, property_row("toolkit", "actions", actions, read={"complete": complete}))


def orders():
    raw = grid(indexed=True)
    for i in range(3):
        commands(raw, f"r{i}", SELECTION)
        field(raw, f"r{i}", "SupportedPatterns", ["SelectionItemPatternIdentifiers.Pattern"])
        field(raw, f"r{i}", "SelectionItem.IsSelected", i == 1)
    return raw


def test_repeated_selection_catalogue_is_bound_to_rows_and_keeps_cell_actions(native_read):
    snap, display = document(native_read, orders())
    text = body((snap, display))
    refs = [snap.aliases[f"r{i}"] for i in range(3)]
    declaration = f"Secondary Actions [elements {', '.join(refs)}]"
    (shared,) = [line for line in text.splitlines() if declaration in line]
    for command in SELECTION:
        assert command in shared and text.count(command) == 1
        assert all(command in snap.numbered.element_details(ref, []) for ref in refs)
    for i, ref in enumerate(refs):
        row = next(line.strip() for line in text.splitlines() if f"Record {i}" in line)
        assert row.startswith(ref + " ") and row.endswith(f"Record {i}, Row: {i + 1}")
        assert ("(selected)" in row) == (i == 1)
        assert "selectable" in row or "selected" in row
        assert any(f"Details {i}" in line and "Invoke.Invoke" in line for line in text.splitlines())


def test_row_number_never_runs_into_a_local_action_name(native_read):
    text = body(document(native_read, grid(indexed=True)))
    assert text.count("SelectionItem.Select, Row: ") == 3


def listing(*, omit=False, complete=True):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["list"]))
    entries = ["east", "north", "west"]
    raw["nodes"].append(uia_node("list", "List", "Routes", (4, 2, 400, 100), "root", entries))
    for i, key in enumerate(entries):
        item = uia_node(key, "ListItem", key.title(), (4, 5 + 30 * i, 400, 30), "list", [key + "-details"])
        raw["nodes"].append(item)
        field(raw, key, "SelectionItem.IsSelected", i == 1)
        field(raw, key, "SupportedPatterns", ["SelectionItemPatternIdentifiers.Pattern"])
        field(raw, key, "ItemStatus", f"Member {i + 1} of 3")
        keys = SELECTION if i == 1 and omit else ("Invoke.Invoke", *SELECTION)
        commands(raw, key, keys, complete=i != 1 or complete)
    for i, key in enumerate(entries):
        entry = key + "-details"
        raw["nodes"].append(uia_node(entry, "Button", "Details", (360, 5 + 30 * i, 40, 20), key, []))
        commands(raw, entry, ["Invoke.Invoke"])
    return raw


@pytest.mark.parametrize("omit", [True, False])
def test_list_actions_bind_to_the_items_without_their_nested_buttons(native_read, omit):
    before = document(native_read, listing())
    snap, _ = before
    text = body(before)
    shared = "Secondary Actions [elements 2–4]: Invoke.Invoke"
    assert shared in text
    assert "3 row (selected) North, Item status: Member 2 of 3" in text
    for ref in ("2", "3", "4"):
        assert "Invoke.Invoke" in snap.numbered.element_details(ref, [])
        assert f"{int(ref) + 3} button Details, Secondary Actions: Invoke.Invoke" in text

    # Only one member stops reporting a complete, identical command set.
    after = document(native_read, listing(omit=omit, complete=omit))
    assert after[0].refs == snap.refs
    change = delta(before, after)
    assert "Secondary Actions [elements 3]: no longer shared" in change
    assert "Secondary Actions [elements 2, 4]: Invoke.Invoke" in change
    assert "3 row (selected) North" in change and shared not in change
    if omit:
        assert "Invoke.Invoke" not in after[0].numbered.element_details("3", [])
    assert shared in delta(after, before)


def editable(engine, raw, features=("nativeTextReplacement",)):
    message = json.dumps(raw).encode()
    frame = engine.open_read_frame("json", message, len(message))
    cap = frame.capture("window", list(features))
    snap = NativeSnapshot.number(cap, {token: str(i) for i, token in enumerate(cap.source_tokens)})
    return snap, DisplayDocument.tree(prepare_snapshot(snap)).scoped(("window",))


def named_cells():
    raw = grid(indexed=False, missing_roles=True)
    for i in range(3):
        for column, title in enumerate(("Item", "Amount")):
            target = f"r{i}c{column}"
            field(raw, target, "Name", f"{title} Record {i}")
            field(raw, target, "Value.IsReadOnly", False)
            field(raw, target, "SupportedPatterns", ["ValuePatternIdentifiers.Pattern"])
    return raw


def test_coordinate_names_stay_with_their_editable_values(native_read):
    raw = named_cells()
    before = editable(native_read, raw)
    snap, _ = before
    text = body(before)
    assert "cell names = column + row" not in text
    ref = snap.aliases["r1c1"]
    cells = text.splitlines()
    item = next(i for i, line in enumerate(cells) if "Cedar" in line)
    assert f"Amount: {ref} (supports text replacement) Amount Record 1, Value: 23" in cells[item + 1]
    assert "Amount Record 1" in snap.numbered.element_details(ref, [])
    field(raw, "r1c1", "Name", "Amount Record 1 held")
    after = editable(native_read, raw)
    assert "Amount Record 1 held" in body(after)
    assert "Amount Record 1 held" in delta(before, after)
    assert "Amount Record 1, Value: 23" in delta(after, before)


@pytest.mark.parametrize(
    "keys, complete", [(SELECTION[:1], True), (SELECTION, False), ((*SELECTION, "Invoke.Invoke"), True)]
)
def test_row_exceptions_leave_and_rejoin_only_their_own_catalogue(native_read, keys, complete):
    raw = orders()
    original = document(native_read, raw)
    commands(raw, "r1", keys, complete=complete)
    changed = document(native_read, raw)
    refs = [changed[0].aliases[f"r{i}"] for i in range(3)]
    middle = refs[1]
    for text in (body(changed), delta(original, changed)):
        assert f"Secondary Actions [elements {refs[0]}, {refs[-1]}]" in text
        row = next(line for line in text.splitlines() if "Record 1" in line)
        assert middle in row
        # An incomplete catalogue can still report specific native keys.
        assert all(key in row for key in keys)
        if not complete:
            assert "Action list: incomplete" in row
            assert all(key in changed[0].numbered.element_details(middle, []) for key in keys)
        assert ("SelectionItem.RemoveFromSelection" in row) == ("SelectionItem.RemoveFromSelection" in keys)
        assert "Details 1" not in row
    assert f"Secondary Actions [elements {middle}]: no longer shared" in delta(original, changed)
    restored = delta(changed, original)
    assert f"Secondary Actions [elements {', '.join(refs)}]" in restored
    assert "Record 1, Row: 2\n" in restored
    assert "Item: 10" in restored and "Amount: 11" in restored
    assert delta(changed, changed) == "Tree: unchanged"


def test_no_inferred_selection_state_on_rows_without_a_pattern(native_read):
    raw = orders()
    for i in range(3):
        field(raw, f"r{i}", "SupportedPatterns", [])
    text = body(document(native_read, raw))
    assert text.count("SelectionItem.Select") == 3
    assert "Secondary Actions [elements" not in text


def test_uniform_column_qualifiers_keep_bare_cell_text_distinct_from_the_reference(native_read):
    raw = orders()
    for i in range(3):
        for col in range(2):
            field(raw, f"r{i}c{col}", "IsKeyboardFocusable", True)
    before = editable(native_read, raw, features=("nativeKeyboardIntents",))
    text = body(before)
    heading = next(line for line in text.splitlines() if "Rows [" in line)
    assert heading.count("[cells: unknown (read-only, focusable)") == 2
    assert 'Item: 10 "Cedar"\n\t\t\t\tAmount: 11 "23"' in text
    assert "9 (selected)" in text
    field(raw, "r1c1", "IsEnabled", False)
    field(raw, "r1c1", "Value.IsReadOnly", False)
    after = editable(native_read, raw, features=("nativeKeyboardIntents",))
    for sent in (body(after), delta(before, after)):
        header = next(line for line in sent.splitlines() if "Rows [" in line)
        assert "read-only" not in header.split("Amount [element", 1)[1]
        assert "11 (reported disabled) 23, Click: deferred" in sent
        assert "7 (read-only, focusable) 17" in sent


def test_existing_focus_only_column_keeps_its_compact_caption(native_read):
    raw = orders()
    for row in range(3):
        for column in range(2):
            target = f"r{row}c{column}"
            props = properties(raw, target)
            props[:] = [prop for prop in props if prop["key"][-1] != "Value.IsReadOnly"]
            field(raw, target, "HasKeyboardFocus", True)
    text = body(document(native_read, raw))
    assert text.count("(reports focus)") == 2
    assert "Item: 10 Cedar\n\t\t\t\tAmount: 11 23" in text
