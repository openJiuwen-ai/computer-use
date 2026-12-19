# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Replacement, direct typing and selection are three independent capabilities."""

import pytest

from regression.accessibility.test_enabled_reports import control
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_selection_command_owners import TREE_KEYS, choices
from regression.accessibility.test_table_command_context import commands, editable, field, listing

FEATURES = ["nativeActionIntents", "nativeKeyboardIntents", "nativeTextInput", "nativeTextReplacement"]
VALUE = "ValuePatternIdentifiers.Pattern"
SELECTION = "SelectionItemPatternIdentifiers.Pattern"


def replaceable(engine, *, text_read_only=None, partial_key=None):
    extra = [
        ("SupportedPatterns", [VALUE, SELECTION]),
        ("SelectionItem.IsSelected", False),
        ("Value.IsReadOnly", False),
        ("IsKeyboardFocusable", True),
    ]
    if text_read_only is not None:
        extra.append(("Text.IsReadOnly", text_read_only))
    return control(
        engine,
        "windows",
        True,
        role="ControlType.ListItem",
        title="Project",
        actions="SelectionItem.Select",
        features=FEATURES,
        extra=extra,
        partial_key=partial_key,
    )


def test_unknown_typing_does_not_narrow_a_selectable_item_to_replacement_only(native_read):
    item = replaceable(native_read)
    limited = replaceable(native_read, text_read_only=True)
    partial = replaceable(native_read, partial_key="Value.IsReadOnly")
    for text in (item[1].text, delta(limited, item), delta(partial, item)):
        assert "selectable" in text and "supports text replacement" in text and "Project" in text
        assert "replace-only" not in text and "typing unavailable" not in text
        assert "text-input" not in text
    for text in (limited[1].text, delta(item, limited)):
        assert "text read-only" in text and "supports text replacement" in text
        assert "typing unavailable" not in text and "text-input" not in text
    assert "supports text replacement" not in partial[1].text
    assert "supports text replacement" not in delta(item, partial)
    assert "SelectionItem.Select" in item[0].numbered.element_details("0", [])


def test_opaque_spin_can_support_replacement_while_typing_is_unavailable(native_read):
    _, doc = control(
        native_read,
        "linux",
        True,
        role="spin button",
        title="Quantity",
        actions=False,
        features=FEATURES,
        extra=(
            ("sensitive", True),
            ("editable", True),
            ("interfaces", ["EditableText", "Component"]),
            ("focusable", True),
        ),
    )
    assert "supports text replacement" in doc.text and "typing unavailable" in doc.text
    assert "replace-only" not in doc.text and "text-input" not in doc.text


def replacement_list(engine, *, exception=None):
    raw = listing(complete=exception != "commands")
    for key in ("east", "north", "west"):
        field(raw, key, "Value.IsReadOnly", exception == "read-only" and key == "north")
        field(raw, key, "SupportedPatterns", [SELECTION, VALUE])
        field(raw, key, "IsEnabled", exception != "disabled" or key != "north")
    return editable(engine, raw, FEATURES)


@pytest.mark.parametrize("exception", ["commands", "disabled", "read-only"])
def test_only_confirmed_selectable_peers_share_replacement_and_keep_local_state(native_read, exception):
    before = replacement_list(native_read)
    after = replacement_list(native_read, exception=exception)
    common = "Text replacement [elements 2–4]: available"
    text = before[1].text
    assert common in text and "supports text replacement" not in text
    assert "Secondary Actions [elements 2–4]: Invoke.Invoke, SelectionItem.Select" in text
    assert "2 row (selectable) East" in text and "3 row (selected) North" in text
    assert "5 button Details" in text and "7 button Details" in text
    assert common not in after[1].text
    assert "2 row (selectable, supports text replacement) East" in after[1].text
    assert "4 row (selectable, supports text replacement) West" in after[1].text
    assert "Text replacement [elements 2–4]: no longer shared in this read." in delta(before, after)
    assert common in delta(after, before)
    assert delta(before, before) == "Tree: unchanged"


def invoked_tree(engine, exception=None):
    raw = choices(changed=exception)
    for key in ("first", "second", "third"):
        field(raw, key, "SupportedPatterns", [SELECTION, VALUE])
        field(raw, key, "Value.IsReadOnly", False)
        last = key == "third"
        keys = TREE_KEYS if last and exception == "no-invoke" else (*TREE_KEYS, "Invoke.Invoke")
        commands(raw, key, keys, complete=not last or exception != "unfinished")
    return editable(engine, raw, FEATURES)


@pytest.mark.parametrize("exception", ["no-invoke", "unfinished", "disabled", "foreign", "partial"])
def test_tree_invocation_can_share_the_exact_selection_group_only(native_read, exception):
    before = invoked_tree(native_read)
    after = invoked_tree(native_read, exception)
    common = "Secondary Actions [elements 2–4]: " + ", ".join((*TREE_KEYS, "Invoke.Invoke"))
    replacement = "Text replacement [elements 2–4]: available"
    text = before[1].text
    assert common in text and replacement in text
    assert text.count("Invoke.Invoke") == 1
    assert "2 row (selectable, expanded) first" in text and "3 row (selected, leaf) second" in text
    assert "4 row (selectable, leaf) third" in text
    assert all("Invoke.Invoke" in before[0].numbered.element_details(ref, []) for ref in ("2", "3", "4"))
    assert common not in after[1].text and replacement not in after[1].text
    if exception == "no-invoke":
        assert "Invoke.Invoke" not in after[0].numbered.element_details("4", [])
        assert "Secondary Actions [elements 4]: no longer shared" in delta(before, after)
    assert common in delta(after, before) and replacement in delta(after, before)
