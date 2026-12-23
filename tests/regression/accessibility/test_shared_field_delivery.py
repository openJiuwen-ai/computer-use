# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Source-backed field declarations through the compact public render and its deltas."""

import pytest
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import keypad_observation, uia_relation
from regression.test_migrated_read_provider_facts import property_row, provider_value


def status_board(engine, changed="", *, keys=tuple("0123456789")):
    raw = keypad_observation({})
    for item in raw["nodes"]:
        if item["id"] not in keys:
            continue
        status = changed if item["id"] == "4" else ""
        if status is not None:
            item["properties"].append(property_row("windows.uia", "ItemStatus", provider_value(status)))
    return document(engine, raw)


def test_shared_empty_status_tracks_individual_changes_without_rebinding(native_read):
    empty = status_board(native_read)
    pending = status_board(native_read, "Pending")
    unknown = status_board(native_read, None)
    initial = 'Elements 1–10 all have Item status: ""'
    except_five = 'Elements 1–4, 6–10 all have Item status: ""'
    for (snap, doc), declaration in ((empty, initial), (pending, except_five), (unknown, except_five)):
        assert snap.aliases == empty[0].aliases
        assert snap.aliases["4"] == "5"
        text = render_document(doc, public_api=True)
        assert declaration in text
        assert text.count(', Item status: ""') == 0
        assert "5 button Key-4" in text
        assert "Presentation fallback" not in text
    assert '"item_status","value":""' in empty[0].numbered.element_details("5", [])
    assert '"item_status","value":"Pending"' in pending[0].numbered.element_details("5", [])
    assert "item_status" not in unknown[0].numbered.element_details("5", [])
    assert "5 button Key-4, Item status: Pending" in delta(empty, pending)
    assert initial in delta(pending, empty)
    assert initial in delta(unknown, empty)
    assert except_five in delta(empty, unknown)
    assert delta(empty, status_board(native_read)) == "Tree: unchanged"


@pytest.mark.parametrize("value", ["", " ", "Pending"])
def test_short_status_lists_keep_inline_values(native_read, value):
    _, doc = status_board(native_read, value, keys="34")
    text = render_document(doc, public_api=True)
    assert '4 button Key-3, Item status: ""' in text
    assert "all have Item status:" not in text
    expected = value if value.strip() else f'"{value}"'
    assert f"5 button Key-4, Item status: {expected}" in text


HELP = "Select a cell to inspect its original value"


def panels(engine, parent=None, exception=None, *, rules=False, single=False):
    raw = keypad_observation({})
    root, _, *digits = raw["nodes"]
    root["properties"][-1] = uia_relation("RawViewChildren", ["left", "right"])
    source = "windows.uia"
    for panel, members in (("left", digits[:5]), ("right", digits[5:])):
        raw["nodes"].append(
            {
                "id": panel,
                "source": source,
                "kind": "element",
                "nativeType": "IUIAutomationElement",
                "properties": [
                    property_row(source, "ControlType", provider_value("ControlType.Table")),
                    property_row(source, "Name", provider_value(panel)),
                    uia_relation("RawViewParent", ["root"]),
                    uia_relation("RawViewChildren", [node["id"] for node in members]),
                ],
            }
        )
        for item in members:
            props = item["properties"]
            props[-2] = uia_relation("RawViewParent", [parent or panel])
            del props[2]  # Keep the test about native membership independent of visual grid detection.
            text = exception if item["id"] == "4" and exception else HELP
            props.append(property_row(source, "HelpText", provider_value(text)))
            props.append(property_row(source, "ItemStatus", provider_value("")))
            if rules:
                props[1] = property_row(source, "ControlType", provider_value("ControlType.DataItem"))
                multiple = not (single and item["id"] == "4")
                props.append(property_row(source, "Selection.CanSelectMultiple", provider_value(multiple)))
                props.append(property_row(source, "Selection.IsSelectionRequired", provider_value(False)))
                if item["id"] == "2":
                    props.append(property_row(source, "SelectionItem.IsSelected", provider_value(True)))
    return document(engine, raw)


def test_shared_fields_keep_each_collection_local(native_read):
    _, doc = panels(native_read)
    text = render_document(doc, public_api=True)
    for refs in ("1–5", "6–10"):
        assert f"Elements {refs} all have Help: {HELP}" in text
        assert f'Elements {refs} all have Item status: ""' in text


def test_help_on_enumerated_members_survives_unobserved_inverse_parent(native_read):
    known = panels(native_read, "outside")
    updated = panels(native_read, "outside", "Requires edit permission")
    snap, doc = known
    text = render_document(doc, public_api=True)
    assert f"Elements 1–5 all have Help: {HELP}" in text
    assert f"Elements 6–10 all have Help: {HELP}" in text
    assert HELP in snap.numbered.element_details("5", [])
    assert snap.aliases == updated[0].aliases
    assert "5 button Key-4" in delta(known, updated)
    assert "Requires edit permission" in delta(known, updated)
    assert f"Elements 1–4 all have Help: {HELP}" in render_document(updated[1], public_api=True)
    assert "Elements 6–10 all have Help:" not in delta(known, updated)


def test_help_with_observed_conflicting_parent_stays_local(native_read):
    _, doc = panels(native_read, "right")
    text = render_document(doc, public_api=True)
    assert all("Elements 1–" not in line for line in text.splitlines() if " all have Help:" in line)
    assert text.count(f"Help: {HELP}") >= 5


def test_repeated_collection_rules_do_not_merge_selection_or_single_row_exceptions(native_read):
    many = panels(native_read, rules=True)
    one = panels(native_read, rules=True, single=True)
    initial = render_document(many[1], public_api=True)
    changed = render_document(one[1], public_api=True)
    assert "Multiple selection [elements 1–5]: true" in initial
    assert "Multiple selection [elements 1–4]: true" in changed
    assert "5 row Key-4, Multiple selection: false" in changed
    for text in (initial, changed):
        assert "Selection required [elements 1–5]: false" in text
        assert "Multiple selection [elements 6–10]: true" in text
        assert "3 row (selected) Key-2" in text
    assert "Multiple selection: false" in delta(many, one)
    assert "can_select_multiple" in one[0].numbered.element_details("5", [])


@pytest.mark.parametrize("state", ["unsupported", "not_read", "partial"])
def test_missing_evidence_never_contributes_an_empty_status(native_read, state):
    raw = keypad_observation({})
    for node in raw["nodes"][2:]:
        args = {}
        payload = provider_value("")
        if node["id"] == "4":
            if state == "partial":
                args = {"read": {"complete": False}}
            else:
                payload = None
                args = {"state": state}
        node["properties"].append(property_row("windows.uia", "ItemStatus", payload, **args))
    _, doc = document(native_read, raw)
    text = render_document(doc, public_api=True)
    assert 'Elements 1–4, 6–10 all have Item status: ""' in text
    assert "5 button Key-4" in text


@pytest.mark.parametrize("issue", ["partial", "truncated"])
def test_item_status_coverage_issue_excludes_only_its_owner(native_read, issue):
    raw = keypad_observation({})
    for item in raw["nodes"][2:]:
        read = {"complete": True, "issues": [{"reason": issue}]} if item["id"] == "4" else {}
        item["properties"].append(property_row("windows.uia", "ItemStatus", provider_value(""), read=read))
    incomplete = document(native_read, raw)
    complete = status_board(native_read)
    assert incomplete[0].refs == complete[0].refs
    assert 'Elements 1–4, 6–10 all have Item status: ""' in incomplete[1].text
    assert "Item status [elements 5]: <unknown>" in delta(complete, incomplete)
    assert 'Elements 1–10 all have Item status: ""' in delta(incomplete, complete)
    detail = incomplete[0].numbered.element_details("5", [])
    assert '"item_status","value":""' in detail and "partial" in detail


def test_even_uniform_nonempty_status_stays_by_each_target(native_read):
    raw = keypad_observation({})
    for node in raw["nodes"][2:]:
        node["properties"].append(property_row("windows.uia", "ItemStatus", provider_value("Pending")))
    text = render_document(document(native_read, raw)[1], public_api=True)
    assert text.count("Item status: Pending") == 10
    assert "all have Item status:" not in text


@pytest.mark.parametrize("first, other", [("14", "15"), ("", "15"), ("15", "")])
def test_only_conflicting_plain_uia_status_reports_withdraw_the_local_value(native_read, first, other):
    def captured(second, *, source="windows.uia", **metadata):
        raw = keypad_observation({})
        fields = next(item["properties"] for item in raw["nodes"] if item["id"] == "4")
        fields.append(property_row("windows.uia", "ItemStatus", provider_value(first)))
        fields.append(property_row(source, "ItemStatus", provider_value(second), **metadata))
        return document(native_read, raw)

    normal = status_board(native_read, first, keys="4")
    for adjacent in (
        captured(first),
        captured(other, source="toolkit"),
        captured(other, arguments=[provider_value(1)]),
        captured(other, read={"complete": False}),
    ):
        assert delta(normal, adjacent) == "Tree: unchanged"
    conflict = captured(other)
    assert conflict[0].refs == normal[0].refs
    assert "5 button Key-4" in conflict[1].text and "Item status:" not in conflict[1].text
    assert "Item status [elements 5]: <unknown>" in delta(normal, conflict)
    assert "5 button Key-4, Item status:" in delta(conflict, normal)
    details = conflict[0].numbered.element_details("5", [])
    assert f'"item_status","value":"{first}"' in details
    assert any("::ItemStatus#" in line and f'"value":"{other}"' in line for line in details.splitlines())
    assert "conflict" in details


def test_withdrawn_shared_status_distinguishes_unreported_from_new_values(native_read):
    empty = status_board(native_read)
    absent = status_board(native_read, keys=())
    missing = delta(empty, absent)
    assert "Item status [elements 1–10]: <unknown>" in missing
    assert 'Elements 1–10 all have Item status: ""' in delta(absent, empty)
    assert "Removed element" not in missing

    # An entire declaration can dissolve while two members still report values.
    local = delta(empty, status_board(native_read, "Pending", keys="34"))
    assert "Item status [elements 1–3, 6–10]: <unknown>" in local
    assert "5 button Key-4, Item status: Pending" in local
    assert '4 button Key-3, Item status: ""' in local


def test_one_withdrawn_member_never_overrides_its_current_status(native_read):
    empty = status_board(native_read)
    assert "Item status [elements 5]: <unknown>" in delta(empty, status_board(native_read, None))
    local = delta(empty, status_board(native_read, "Pending"))
    assert "Item status [elements 5]" not in local
    assert "5 button Key-4, Item status: Pending" in local


def test_restored_status_is_locally_explicit_for_the_returning_member_only(native_read):
    empty = status_board(native_read)
    restored = delta(status_board(native_read, "Pending"), empty)
    assert 'Elements 1–10 all have Item status: ""' in restored
    assert '5 button Key-4, Item status: ""' in restored
    assert restored.count(', Item status: ""') == 1
    assert "Pending" not in restored and "<unknown>" not in restored
    recovered = delta(status_board(native_read, keys=()), empty)
    assert ', Item status: ""' not in recovered


def test_restored_field_is_in_the_changed_row_and_does_not_hide_a_renamed_sibling(native_read):
    pending = status_board(native_read, "Pending")
    restored = delta(pending, status_board(native_read))
    assert restored.count("5 button Key-4") == 1
    assert '5 button Key-4, Item status: "" | 6 button Key-5' in restored

    raw = keypad_observation({})
    for item in raw["nodes"][2:]:
        item["properties"].append(property_row("windows.uia", "ItemStatus", provider_value("")))
        if item["id"] == "5":
            prop = next(p for p in item["properties"] if p["key"][-1] == "Name")
            prop["value"] = provider_value("Clear")
    changed = delta(pending, document(native_read, raw))
    assert '5 button Key-4, Item status: "" | 6 button Clear' in changed


@pytest.mark.parametrize(
    "key,value,expected",
    [
        ("AcceleratorKey", "Ctrl+M", "Shortcut: Ctrl+M"),
        ("AccessKey", "Alt+S", "Shortcut: Alt+S"),
        ("Value.Value", 'Keep | 6 button Key-5, Item status: ""', r'Value: "Keep | 6 button Key-5, Item status: \"\""'),
    ],
)
def test_restoring_empty_status_preserves_subsequent_fields_once_in_place(native_read, key, value, expected):
    def page(pending):
        raw = keypad_observation({})
        for item in raw["nodes"][2:]:
            fields = item["properties"]
            status = "Pending" if pending and item["id"] == "4" else ""
            fields.append(property_row("windows.uia", "ItemStatus", provider_value(status)))
            if item["id"] == "4":
                fields.append(property_row("windows.uia", key, provider_value("Old" if pending else value)))
            elif item["id"] == "5" and not pending:
                next(p for p in fields if p["key"][-1] == "Name")["value"] = provider_value("Clear")
        return document(native_read, raw)

    before, after = page(True), page(False)
    assert before[0].refs == after[0].refs
    changed = delta(before, after)
    assert changed.count("5 button Key-4") == changed.count(expected) == 1
    assert f'5 button Key-4, Item status: "", {expected} | 6 button Clear' in changed
    assert '5 button Key-4, Item status: Pending' in delta(after, before)


@pytest.mark.parametrize(
    "name, shortcut, header",
    [
        ("", False, '5 button Item status: ""'),
        ("", True, '5 button Item status: "", Shortcut: Ctrl+M'),
        ("Open", False, '5 button Open, Item status: ""'),
        ("Open, part", True, '5 button "Open, part", Item status: "", Shortcut: Ctrl+M'),
        (
            'Open | 6 button, Item status: ""',
            True,
            r'5 button "Open | 6 button, Item status: \"\"", Item status: "", Shortcut: Ctrl+M',
        ),
    ],
)
def test_restoring_status_matches_unnamed_padded_or_quoted_controls_once(native_read, name, shortcut, header):
    def page(status):
        raw = keypad_observation({})
        for item in raw["nodes"][2:]:
            fields = item["properties"]
            current = status if item["id"] == "4" else ""
            fields.append(property_row("windows.uia", "ItemStatus", provider_value(current)))
            if item["id"] == "4":
                next(p for p in fields if p["key"][-1] == "Name")["value"] = provider_value(name)
                if shortcut:
                    fields.append(property_row("windows.uia", "AcceleratorKey", provider_value("Ctrl+M")))
        return document(native_read, raw)

    old, new = page("Pending"), page("")
    assert old[0].refs == new[0].refs
    change = delta(old, new)
    assert change.count("5 button") == change.count(header) == 1
    assert any(header in line and " | 6 button Key-5" in line for line in change.splitlines())
    assert 'Item status: Pending' in delta(new, old)


def test_readers_can_assign_one_explicit_shared_value_to_each_ref_and_separate_its_exception(native_read):
    initial = status_board(native_read)
    pending = status_board(native_read, "Pending")
    shared = 'Elements 1–10 all have Item status: ""'
    except_five = 'Elements 1–4, 6–10 all have Item status: ""'
    assert shared in render_document(initial[1], public_api=True)
    changed = delta(initial, pending)
    assert except_five in changed and shared not in changed
    assert '5 button Key-4, Item status: Pending' in changed
    restored = delta(pending, initial)
    assert shared in restored and except_five not in restored
    assert '5 button Key-4, Item status: ""' in restored
    cleared = delta(initial, status_board(native_read, keys=()))
    assert "Item status [elements 1–10]: <unknown>" in cleared and "all have" not in cleared


def test_an_independent_help_exception_keeps_its_scope_and_identity_explicit(native_read):
    common = panels(native_read)
    exception = panels(native_read, exception="Applies only to this key")
    before = render_document(common[1], public_api=True)
    assert f"Elements 1–5 all have Help: {HELP}" in before
    assert f"Elements 6–10 all have Help: {HELP}" in before
    change = delta(common, exception)
    assert f"Elements 1–4 all have Help: {HELP}" in change
    assert "Applies only to this key" in change and "5 button Key-4" in change
    assert "Elements 6–10" not in change
