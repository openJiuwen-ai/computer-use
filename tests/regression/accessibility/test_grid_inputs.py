# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Text-input capability belongs to exact members of a measured grid."""

import json

from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline, SnapshotRenderRequest
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def field_grid(engine, *, value="7", state=None, action=None, table="AXTable", role="AXTextField", selections=None):
    raw = observation("macos")
    keys = [f"{column}{row}" for row in range(1, 4) for column in "ABC"]
    raw["nodes"] = [macos_node("root", table, "Order", children=keys, box=(0, 0, 300, 110))]
    for index, key in enumerate(keys):
        y, x = divmod(index, 3)
        node = macos_node(
            key,
            role if key == "B2" else "AXTextField",
            key,
            box=(100 * x, 25 * y, 99, 24),
            children=[],
            action=action if key == "B2" else None,
        )
        properties = node["properties"]
        properties.extend(
            [
                ax_relation("AXParent", ["root"]),
                ax_field("AXValue", value if key == "B2" else ("" if key == "A3" else key)),
                ax_field("settable.AXFocused", True),
                ax_field("AXEnabled", key != "B2" or state != "disabled"),
            ]
        )
        if selections is not None:
            selected = selections.get(key, "")
            if selected is not None:
                properties.append(selected if isinstance(selected, dict) else ax_field("AXSelectedText", selected))
        if key == "B2" and state == "selected":
            properties.append(ax_field("AXSelected", True))
        if key != "B2" or not action:
            properties.append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
        raw["nodes"].append(node)
    payload = json.dumps(raw).encode()
    capture = engine.open_read_frame("json", payload, len(payload)).capture(
        "window", ["nativeTextInput", "nativeActuators"]
    )
    snapshot = NativeSnapshot.number(capture, {token: str(i) for i, token in enumerate(capture.source_tokens)})
    doc = DisplayDocument.tree(
        PrepareSnapshotPipeline().run(
            SnapshotRenderRequest(snapshot, compact=True, public_api=True, share_descriptions=False)
        )
    ).scoped(("window",))
    return snapshot, doc


def test_repeated_grid_inputs_keep_role_address_and_local_value(native_read):
    snap, doc = field_grid(native_read, state="selected", action="AXShowMenu")
    text = render_document(doc, public_api=True)
    assert "Visual grid (3 columns, text-input [elements 1–9]):" in text
    assert text.count("text-input") == 1 and text.count("text field") == 9
    assert "5 text field (selected) B2, Value: 7, Actions: AXShowMenu" in text
    assert '7 text field A3, Value: ""' in text
    assert "1 text field A1, Value: A1" in text
    for token, ref in snap.aliases.items():
        if token != "root":
            assert snap.refs[ref] == token
            assert f"{ref} text field " in text
    details = snap.numbered.element_details("5", ("window",))
    assert "AXShowMenu" in details and "B2" in details


def test_grid_input_exceptions_keep_capability_local_to_real_members(native_read):
    initial = field_grid(native_read)
    for opts, content in [({"state": "disabled"}, "5 text field (disabled) B2"), ({"role": "AXButton"}, "5 button B2")]:
        changed = field_grid(native_read, **opts)
        for text in (render_document(changed[1], public_api=True), delta(initial, changed)):
            assert "text-input [elements 1–4, 6–9]" in text
            assert content in text and "Presentation fallback" not in text
    text = delta(initial, field_grid(native_read, value="8"))
    assert "text-input [elements 1–9]" in text and "5 text field B2, Value: 8" in text
    assert "A3," not in text


def test_non_table_controls_keep_explicit_input_state(native_read):
    _, doc = field_grid(native_read, table="AXList")
    text = render_document(doc, public_api=True)
    assert "5 text field (text-input) B2, Value: 7" in text
    assert "text-input [elements" not in text


def test_repeated_native_selection_notes_keep_nonempty_and_unread_siblings_distinct(native_read):
    all_empty = field_grid(native_read, selections={})
    snapshot, doc = changed = field_grid(native_read, selections={"A2": None, "B2": "7"})
    text = render_document(doc, public_api=True)
    assert 'Selected text [elements 1–3, 6–9]: ""' in text
    assert "5 text field B2, Value: 7, Selected text: 7" in text
    assert "4 text field: Selected text" not in text
    assert '"text.selected_text": ""' in snapshot.numbered.element_details("1", ("window",))
    assert '"text.selected_text"' not in snapshot.numbered.element_details("4", ("window",))
    assert '"text.selected_text": "7"' in snapshot.numbered.element_details("5", ("window",))
    update = delta(all_empty, changed)
    assert "Selected text [elements 4, 5]: no longer shared" in update
    assert 'Selected text [elements 1–3, 6–9]: ""' in update and "B2" in update and "Selected text: 7" in update
    assert 'Selected text [elements 1–9]: ""' in delta(changed, all_empty)


def test_incomplete_empty_selection_stays_separate_from_confirmed_empty_peers(native_read):
    partial = property_row(
        "macos.ax",
        "AXSelectedText",
        provider_value(""),
        read={"complete": False, "issues": [{"reason": "partial", "detail": "Truncated"}]},
    )
    before = field_grid(native_read, selections={})
    changed = field_grid(native_read, selections={"B2": partial})
    full = render_document(changed[1], public_api=True)
    update = delta(before, changed)
    for text in (full, update):
        assert 'Selected text [elements 1–4, 6–9]: ""' in text
        assert '5 text field: Selected text: ""' in text
    assert "Selected text [elements 5]: no longer shared" in update


def test_removed_grid_declaration_restores_remaining_notes(native_read):
    original = field_grid(native_read, selections={})
    missing = dict.fromkeys(("C1", "A2", "B2", "C2", "A3", "B3", "C3"))
    remaining = field_grid(native_read, selections=missing)
    update = delta(original, remaining)
    assert "Selected text [elements 1–9]: no longer shared" in update
    assert '1 text field: Selected text: ""' in update
    assert '2 text field: Selected text: ""' in update
    assert '3 text field: Selected text: ""' not in update
    assert 'Selected text [elements 1–9]: ""' in delta(remaining, original)
