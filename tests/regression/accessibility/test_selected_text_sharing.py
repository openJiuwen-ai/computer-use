# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Selection text reported by multiple numbered objects has independent sources and ranges."""

import pytest
from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline, SnapshotRenderRequest
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_text_selection_ranges import _ax_range
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row

NOTE = "Initial selection"


def editor(
    engine, text=NOTE, *, last=NOTE, incomplete=None, start=2, web_parent="root", window="root", panel="AXGroup",
    value=None, partial_value=False, count=None, related=False,
):
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Window", children=[] if related else ["web"])
    if related:
        root["properties"].append(ax_relation("AXRows", ["web"]))
    nodes = [root]
    for token, role, parent, children in (
        ("web", "AXWebArea", web_parent, ["panel"]),
        ("panel", panel, "web", ["editor", "label"]),
        ("editor", "AXTextArea", "panel", []),
        ("label", "AXStaticText", "panel", []),
    ):
        node = macos_node(token, role, token.title(), children=children)
        props = node["properties"]
        props.append(ax_relation("AXParent", [parent]))
        if token == "web":
            props.append(ax_relation("AXWindow", [window]))
        selected = last if token == "label" else text
        if selected is not None:
            field = ax_field("AXSelectedText", selected)
            if incomplete and token == "label":
                field["read"] = incomplete
            props.append(field)
        if token == "editor":
            if value is not None:
                row = ax_field("AXValue", value)
                if partial_value:
                    row["read"] = {"complete": False}
                props.append(row)
            if count is not None:
                props.append(ax_field("AXNumberOfCharacters", count))
            props.extend([ax_field("AXFocused", True), ax_field("settable.AXSelectedText", True)])
            if selected is not None:
                props.append(property_row("macos.ax", "AXSelectedTextRange", _ax_range(start, len(selected))))
        nodes.append(node)
    if web_parent == "outside":
        nodes.append({**root, "id": "outside", "properties": None})
    raw["nodes"] = nodes
    return document(engine, raw)


def test_nested_selected_text_keeps_owners_and_local_range(native_read):
    before = editor(native_read)
    snapshot, view = before
    assert f"Selected text [elements 1–4]: {NOTE}" in view.text
    assert view.text.count(NOTE) == 1
    assert snapshot.refs == {"0": "root", "1": "web", "2": "panel", "3": "editor", "4": "label"}
    for ref in ("1", "2", "3", "4"):
        assert f'"text.selected_text": "{NOTE}"' in snapshot.numbered.element_details(ref, [])
    assert "3 text area (reports focus) Editor" in view.text
    assert '"kind":"replace_selection"' in snapshot.numbered.element_details("3", [])
    assert "Text selection [3] (complete): [2, 19)" in view.text
    assert delta(before, editor(native_read)) == "Tree: unchanged"
    assert "Text selection [3] (complete): [7, 24)" in delta(before, editor(native_read, start=7))


@pytest.mark.parametrize("read", [{"complete": False}, {"issues": [{"reason": "truncated", "detail": "prefix"}]}])
def test_identical_selection_prefix_is_not_a_shared_fact(native_read, read):
    complete = editor(native_read)
    partial = editor(native_read, incomplete=read)
    assert f"Selected text [elements 1–3]: {NOTE}" in partial[1].text
    assert f"4 static text Label, Selected text: {NOTE}" in partial[1].text
    assert '"text.selected_text" status: {"state":"partial"' in partial[0].numbered.element_details("4", [])
    assert "Selected text [elements 1–4]" in delta(partial, complete)
    changed = delta(complete, partial)
    assert "Selected text [elements 1–3]" in changed
    assert "Selected text [elements 1–4]" not in changed


def test_literal_selected_notice_cannot_look_like_a_withdrawal(native_read):
    words = "no longer shared in this read."
    reported = editor(native_read, words, last=words)
    missing = editor(native_read, None, last=None)
    assert f'Selected text [elements 1–4]: "{words}"' in reported[1].text
    assert f'Selected text [elements 1–4]: "{words}"' in delta(missing, reported)
    assert f"Selected text [elements 1–4]: {words}" in delta(reported, missing)


def test_changed_and_withdrawn_selection_members_remain_explicit(native_read):
    complete = editor(native_read)
    changed = editor(native_read, last="Selected elsewhere")
    missing = editor(native_read, last=None)
    withdrawn = editor(native_read, None, last=None)
    for replacement in (changed, missing):
        update = delta(complete, replacement)
        assert f"Selected text [elements 1–3]: {NOTE}" in update
        assert "Selected text [elements 4]: no longer shared in this read." in update
        assert f"Selected text [elements 1–4]: {NOTE}" in delta(replacement, complete)
    assert "4 static text Label, Selected text: Selected elsewhere" in delta(complete, changed)
    assert 'Selected text: ""' not in delta(complete, missing)
    assert "Selected text [elements 1–4]: no longer shared in this read." in delta(complete, withdrawn)
    assert NOTE not in delta(complete, withdrawn)


def test_distinct_long_selections_never_share_a_prefix(native_read):
    selected = "line\n" * 2250 + "last word"
    before = editor(native_read, selected, last=selected)
    after = editor(native_read, selected, last=selected + "!")
    assert before[1].text.count("last word") == 1
    assert "Selected text [elements 1–4]" in before[1].text
    assert "Selected text [elements 1–3]" in after[1].text
    assert "last word!" in delta(before, after)
    assert "last word!" in after[0].numbered.element_details("4", [])


def test_direct_selection_can_be_enumerated_with_an_uncaptured_reverse_parent(native_read):
    snapshot, view = editor(native_read, web_parent="outside")
    assert f"Selected text [elements 1–4]: {NOTE}" in view.text
    request = SnapshotRenderRequest(snapshot, compact=True, public_api=True, share_descriptions=False)
    local = DisplayDocument.tree(PrepareSnapshotPipeline().run(request)).text
    assert local.count(f"Selected text: {NOTE}") == 4


@pytest.mark.parametrize("options", [
    {"web_parent": "editor"},
    {"web_parent": "outside", "window": "editor"},
    {"panel": "AXSheet"},
    {"panel": "AXMenu"},
    {"panel": "AXList"},
])
def test_enumeration_stops_at_scope_boundaries_and_conflicting_sources(native_read, options):
    _, view = editor(native_read, **options)
    assert f"1 web area Web, Selected text: {NOTE}" in view.text
    assert f"Selected text [elements 2–4]: {NOTE}" in view.text


def test_changed_selection_retains_quoted_text_and_distinguishes_clearing(native_read):
    initial = editor(native_read)
    text = 'word\n"second"\t '
    changed = editor(native_read, text, last=text)
    update = delta(initial, changed)
    assert r'Selected text [elements 1–4]: "word\n\"second\"\t "' in update
    assert NOTE not in update and "no longer shared" not in update
    cleared = delta(changed, editor(native_read, "", last=""))
    assert '4 static text: Selected text: ""' in cleared
    assert "Selection [3]: [2,2)" in cleared


LONG = "Draft first line\nOriginal second line with a distinct ending"
SAME = "Selected text [elements 1–4]: same text as element 3.Value"


def selected_value(engine, text=LONG, **options):
    return editor(engine, text, last=text, start=0, **options)


def test_repeated_selection_points_to_a_complete_value_in_the_same_delivery(native_read):
    matched = selected_value(native_read, value=LONG)
    assert SAME in matched[1].text
    assert matched[1].text.count("Original second line") == 1
    assert r'3 text area (reports focus) Editor, Value: "Draft first line\nOriginal second' in matched[1].text
    assert delta(matched, selected_value(native_read, value=LONG)) == "Tree: unchanged"
    changed = selected_value(native_read, text=LONG + "!", value=LONG + "!")
    update = delta(matched, changed)
    assert SAME in update and update.count('ending!"') == 1
    assert "Original second line" in changed[0].numbered.element_details("4", [])


def test_selection_shrinks_or_value_alone_changes(native_read):
    matched = selected_value(native_read, value=LONG)
    shorter = selected_value(native_read, text=LONG[:-3], value=LONG)
    value_only = selected_value(native_read, value=LONG + "!")
    missing = editor(native_read, LONG, last=None, value=LONG, start=0)
    for other in (shorter, missing):
        # No editor line is sent again. A new selection must be readable on its own.
        update = delta(other, matched)
        assert SAME not in update
        assert r'Selected text [elements 1–4]: "Draft first line\nOriginal second line' in update
    assert 'distinct end"' in delta(matched, shorter)
    assert "Selected text [elements 1–3]" in delta(matched, missing)
    changed = delta(matched, value_only)
    assert SAME not in changed and 'ending!"' in changed and 'ending"' in changed
    assert SAME in delta(value_only, matched)


@pytest.mark.parametrize("options", [{"partial_value": True}, {"count": len(LONG) + 7}])
def test_selection_does_not_reuse_an_incomplete_value(native_read, options):
    matched = selected_value(native_read, value=LONG)
    partial = selected_value(native_read, value=LONG, **options)
    assert SAME not in partial[1].text and partial[1].text.count("Original second line") == 2
    changed = delta(matched, partial)
    assert SAME not in changed and "Original second line" in changed


def test_short_equal_values_keep_direct_spelling(native_read):
    view = selected_value(native_read, text="note", value="note")[1].text
    assert "Selected text [elements 1–4]: note" in view
    assert "Value: note" in view


def test_literal_fallback_in_related_root_preserves_its_local_owner(native_read):
    before = selected_value(native_read, value=LONG, text=LONG[:-3], related=True)
    after = selected_value(native_read, value=LONG, related=True)
    assert SAME in after[1].text
    update = delta(before, after)
    assert "1 web area Web" in update
    assert '\n~\t\tSelected text [elements 1–4]: "Draft first line' in update


def test_changed_shared_help_cannot_hide_the_change_of_selected_text(native_read):
    def peers(text, help_text):
        raw = observation("macos")
        root = macos_node("root", "AXWindow", "Window", children=["editor", "first", "second"])
        raw["nodes"] = [root]
        for token in ("editor", "first", "second"):
            role = "AXTextArea" if token == "editor" else "AXStaticText"
            node = macos_node(token, role, token.title(), children=[])
            fields = node["properties"]
            fields.extend([ax_relation("AXParent", ["root"]), ax_field("AXHelp", help_text)])
            fields.append(ax_field("AXSelectedText", text))
            if token == "editor":
                fields.append(ax_field("AXValue", text))
            raw["nodes"].append(node)
        return document(native_read, raw)

    before = peers("A long literal copied from the first draft", "Applies to all of these controls")
    after = peers("A long literal copied from another draft", "Applies to all of these fields")
    update = delta(before, after)
    assert "Applies to all of these fields" in update and "another draft" in update
    assert "Selected text [elements 1–3]: same text as element 1.Value" in update


def test_reference_like_ui_text_stays_quoted(native_read):
    words = "same text as element 3.Value"
    literal = selected_value(native_read, text=words, value=LONG)
    assert f'Selected text [elements 1–4]: "{words}"' in literal[1].text
    assert f'Selected text [elements 1–4]: "{words}"' in delta(selected_value(native_read, value=LONG), literal)
