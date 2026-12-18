# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep references to same-named containers and their controls in compact output."""

import pytest
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def uia_node(token, role, name, box, parent, children, **fields):
    source = "windows.uia"
    props = {
        "ControlType": "ControlType." + role,
        "Name": name,
        "BoundingRectangle": dict(zip(("x", "y", "width", "height"), box, strict=True)),
        **fields,
    }
    return {
        "id": token,
        "source": source,
        "kind": "element",
        "nativeType": "IUIAutomationElement",
        "properties": [
            *[property_row(source, key, provider_value(value)) for key, value in props.items()],
            uia_relation("RawViewParent", [parent]),
            uia_relation("RawViewChildren", children),
        ],
    }


def wrapper_frame(platform, action="empty", *, description=None, help_text=None, name="Save", offset=0):
    raw = observation(platform)
    command = "AXPress" if platform == "macos" else "Invoke.Invoke"
    root = raw["nodes"][0]
    box = (12, 24, 140, 36)
    if platform == "macos":
        raw["nodes"] = [macos_node("root", "AXWindow", "Window", children=["wrapper"])]
    else:
        root["properties"].append(uia_relation("RawViewChildren", ["wrapper"]))
    for token, role, title, parent, children, actions in (
        ("wrapper", "Group", name, "root", ["target"], action),
        ("target", "Button", "Save", "wrapper", [], "independent"),
    ):
        if token == "target":
            box = (box[0] + offset, *box[1:])
        if platform == "macos":
            item = macos_node(token, "AX" + role, title, box=box, children=children)
        else:
            item = uia_node(token, role, title, box, parent, children)
        if actions != "missing":
            catalogue = [{"name": command}] if actions == "independent" else []
            item["properties"].append(
                property_row("toolkit", "actions", provider_value(catalogue), read={"complete": actions != "partial"})
            )
        if token == "wrapper":
            for key, value in (
                ("AXDescription" if platform == "macos" else "FullDescription", description),
                ("AXHelp" if platform == "macos" else "HelpText", help_text),
            ):
                if value is not None:
                    item["properties"].append(property_row(item["source"], key, provider_value(value)))
        raw["nodes"].append(item)
    return raw


def wrapper(engine, platform, action="empty", **fields):
    return document(engine, wrapper_frame(platform, action, **fields))


@pytest.mark.parametrize("platform,command", [("macos", "AXPress"), ("windows", "Invoke.Invoke")])
def test_only_explicitly_passive_compound_shares_its_title(native_read, platform, command):
    passive = wrapper(native_read, platform)
    uncertain = wrapper(native_read, platform, "missing")
    independent = wrapper(native_read, platform, "independent")
    for (snap, doc), title_count, commands in ((passive, 1, 1), (uncertain, 2, 1), (independent, 2, 2)):
        assert snap.aliases == passive[0].aliases
        assert snap.refs["1"] == "wrapper" and snap.refs["2"] == "target"
        text = render_document(doc, public_api=True)
        assert "2 button Save" in text and ", Parent [1 container" in text
        assert text.count("Save") == title_count and text.count(command) == commands
        assert "Save" in snap.numbered.element_details("1", [])
        assert "Save" in snap.numbered.element_details("2", [])
        assert "Presentation fallback" not in text
    empty = "Parent [1 container, Actions: <none listed>]"
    assert empty in render_document(passive[1], public_api=True)
    for other in (independent, uncertain, wrapper(native_read, platform, "partial")):
        change = delta(passive, other)
        assert "Parent [1 container Save" in change and "<none listed>" not in change
        assert empty in delta(other, passive)
    assert "1 container Save" in delta(passive, uncertain)
    assert "Parent [1 container Save, Action list: incomplete]" in delta(passive, uncertain)
    assert "1 container Save" in delta(uncertain, independent)
    assert command in delta(uncertain, independent)
    assert "1 container" in delta(independent, passive)
    assert delta(passive, wrapper(native_read, platform)) == "Tree: unchanged"


@pytest.mark.parametrize("platform,command", [("macos", "AXPress"), ("windows", "Invoke.Invoke")])
@pytest.mark.parametrize("before", ["missing", "partial"])
def test_completed_parent_catalogue_reports_each_target_only_once(native_read, platform, command, before):
    old = wrapper(native_read, platform, before)
    for state, count in [("empty", 1), ("independent", 2)]:
        current = wrapper(native_read, platform, state)
        change = delta(old, current)
        assert "Element 1: Action list complete." in change
        assert "2 button Save" in change and "Parent [1 container" in change
        assert change.count("1 container") == 1 and change.count(command) == count
        assert ("<none listed>" in change) == (state == "empty")
        assert "Parent [1 container Save, Action list: incomplete]" in delta(current, old)


@pytest.mark.parametrize("platform", ["macos", "windows"])
@pytest.mark.parametrize("description", ["", "Save"])
def test_explicit_duplicate_description_does_not_erase_wrapper_reference(native_read, platform, description):
    _, doc = wrapper(native_read, platform, description=description)
    text = render_document(doc, public_api=True)
    assert "Parent [1 container, Actions: <none listed>]" in text
    assert text.count("Save") == 1


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_compound_independent_text_and_separate_controls_survive(native_read, platform):
    base = wrapper(native_read, platform)
    unique = wrapper(native_read, platform, help_text="Requires edit permission")
    assert "Requires edit permission" in delta(base, unique)
    assert "Requires edit permission" in render_document(unique[1], public_api=True)
    assert "1 container Save as" in render_document(wrapper(native_read, platform, name="Save as")[1], public_api=True)
    separate = render_document(wrapper(native_read, platform, offset=250)[1], public_api=True)
    assert "1 container Save" in separate and "2 button Save" in separate
    assert "Parent [" not in separate


def record(
    engine,
    *,
    role="Custom",
    child_status="",
    owner_status="",
    action="empty",
    help_text="",
    offset=0,
    relation=None,
    top=22,
):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["table"]))
    grid = uia_node("table", "DataGrid", "Audit", (1, 2, 240, 100), "root", ["cell"])
    fields = {"ItemStatus": owner_status} if owner_status is not None else {}
    if role == "Custom":
        fields.update(
            {
                "GridItem.Row": 1,
                "GridItem.Column": 0,
                "GridItem.RowSpan": 1,
                "GridItem.ColumnSpan": 1,
                "Value.Value": "Cedar",
                "Value.IsReadOnly": True,
            }
        )
    cell = uia_node("cell", role, "Cedar", (10, 20, 175, 32), "table", ["caption"], **fields)
    command = provider_value([{"name": "Invoke.Invoke"}])
    cell["properties"].append(property_row("toolkit", "actions", command, read={"complete": True}))
    fields = {"ItemStatus": child_status} if child_status is not None else {}
    caption = uia_node(
        "caption", "Text", "Cedar", (12 + offset, top, 160, 20), "cell", [], HelpText=help_text, **fields
    )
    if action != "missing":
        commands = command if action == "independent" else provider_value([])
        caption["properties"].append(property_row("toolkit", "actions", commands, read={"complete": True}))
    if relation:
        caption["properties"].append(uia_relation(relation, ["table"]))
    raw["nodes"].extend([grid, cell, caption])
    return document(engine, raw)


@pytest.mark.parametrize("role", ["Custom", "HeaderItem", "TreeItem", "Button"])
def test_passive_owned_caption_keeps_both_status_sources_and_details(native_read, role):
    snap, doc = record(native_read, role=role)
    text = render_document(doc, public_api=True)
    assert 'Item status [elements 2, 3]: ""' in text
    assert "3 static text" not in text
    assert "Cedar" in text and "Invoke.Invoke" in text
    assert "Presentation fallback" not in text
    assert snap.refs["2"] == "cell" and snap.refs["3"] == "caption"
    details = CapturedElementDetails.from_document(doc)(3).text
    assert '"item_status","value":""' in details and "Cedar" in details


@pytest.mark.parametrize(
    "changes",
    [
        {"child_status": "Pending"},
        {"child_status": None},
        {"owner_status": None},
        {"offset": 100},
        {"action": "independent"},
        {"action": "missing"},
        {"help_text": "Check balance"},
        {"relation": "FlowsTo"},
    ],
)
def test_record_caption_with_its_own_fact_or_uncertain_ownership_retains_its_reference(native_read, changes):
    snap, doc = record(native_read, **changes)
    text = render_document(doc, public_api=True)
    assert "3 static text" in text and "3" in doc.parts[0].prepared.refs
    assert "Presentation fallback" not in text
    assert snap.refs["3"] == "caption"
    if changes.get("action") == "independent":
        assert text.count("Invoke.Invoke") == 2
    if changes.get("help_text"):
        assert "Check balance" in text


def test_folded_caption_status_change_and_clear_resolve_to_the_original_number(native_read):
    known = record(native_read)
    pending = record(native_read, child_status="Pending")
    unknown = record(native_read, child_status=None)
    assert "3 static text Item status: Pending" in delta(known, pending)
    assert 'Item status [elements 2, 3]: ""' in delta(pending, known)
    assert 'Item status [elements 2, 3]: ""' not in delta(pending, unknown)
    assert "3 static text" in delta(pending, unknown)


@pytest.mark.parametrize(
    "role, changes",
    [
        ("Button", {"relation": "FlowsTo"}),
        ("Button", {"offset": 100}),
        ("Button", {"child_status": None}),
        ("TreeItem", {"child_status": None}),
    ],
)
def test_repeated_title_keeps_conflicting_or_incomplete_members_visible(native_read, role, changes):
    _, doc = record(native_read, role=role, **changes)
    text = render_document(doc, public_api=True)
    assert "3 static text" in text
    assert "3" in doc.parts[0].prepared.refs


def test_caption_alignment_accepts_native_rounding_without_absorbing_a_neighbor(native_read):
    # The provider rounded the caption top to one pixel above its containing checkbox.
    for top, folded in ((19, True), (0, False)):
        _, doc = record(native_read, role="CheckBox", top=top)
        text = render_document(doc, public_api=True)
        assert ("3 static text" not in text) == folded
        assert "Invoke.Invoke" in text


def test_shared_status_includes_folded_numbers_and_reveals_a_single_changed_caption(native_read):
    def capture(exception):
        raw = observation("windows")
        buttons = [f"button-{i}" for i in range(5)]
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", buttons))
        for i, token in enumerate(buttons):
            label = f"title-{i}"
            box = (10, 10 + 40 * i, 175, 32)
            button = uia_node(token, "Button", token, box, "root", [label], ItemStatus="")
            title = uia_node(label, "Text", token, box, token, [], ItemStatus=exception if i == 2 else "")
            for item, commands in ((button, [{"name": "Invoke.Invoke"}]), (title, [])):
                item["properties"].append(
                    property_row("toolkit", "actions", provider_value(commands), read={"complete": True})
                )
                raw["nodes"].append(item)
        return document(native_read, raw)

    empty = capture("")
    pending = capture("Pending")
    assert empty[0].aliases == pending[0].aliases
    assert 'Elements 1–10 all have Item status: ""' in render_document(empty[1], public_api=True)
    child = empty[0].aliases["title-2"]
    assert f"{child} static text Item status: Pending" in delta(empty, pending)
    assert 'Elements 1–10 all have Item status: ""' in delta(pending, empty)
    assert '"item_status","value":""' in CapturedElementDetails.from_document(empty[1])(int(child)).text


def unsupported_label(**metadata):
    info = {"relation": True, "certainty": "unknown", "state": "unsupported", **metadata}
    read = {"complete": False, "details": [[key, provider_value(item)] for key, item in info.items()]}
    return property_row("windows.uia", "LabeledBy", None, state="unsupported", read=read)


def visual_key(engine, glyph="↷", *, probe=None, action=False, outside=False, neighbor=False, sibling=False):
    raw = observation("windows")
    keys = [("key", "label", "Rotate", glyph)]
    if neighbor:
        keys.append(("other", "other-label", "Invert", "±"))
    children = ["key", "label"] if sibling else [key for key, *_ in keys]
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", children))
    for index, (key_id, label_id, title, text) in enumerate(keys):
        x = 8 + index * 60
        key = uia_node(
            key_id, "Button", title, (x, 15, 50, 48), "root", [] if sibling else [label_id], AcceleratorKey="Ctrl+R"
        )
        label = uia_node(
            label_id,
            "Text",
            text,
            (90 if outside else x + 2, 20, 30, 38),
            "root" if sibling else key_id,
            [],
            **{"Value.Value": text, "Value.IsReadOnly": True},
        )
        for node, active in ((key, True), (label, action)):
            entries = [{"name": "Invoke.Invoke"}] if active else []
            node["properties"].append(
                property_row("toolkit", "actions", provider_value(entries), read={"complete": True})
            )
            node["properties"].append(probe or unsupported_label())
        raw["nodes"].extend([key, label])
    return document(engine, raw)


def test_unsupported_label_probe_preserves_an_existing_visual_pair_and_its_delta(native_read):
    sample = visual_key(native_read)
    snap, doc = sample
    text = render_document(doc, public_api=True)
    assert (
        "1 button Rotate, Shortcut: Ctrl+R, Secondary Actions: Invoke.Invoke, Enabled: ?, "
        "Label [2 static text (read-only) Name and value: ↷]"
    ) in text
    assert "Visual label: 2" not in text
    assert snap.refs["1"] == "key" and snap.refs["2"] == "label"
    assert '"kind":"labelled_by","state":"unsupported"' in snap.numbered.element_details("1", [])
    assert "↷" in snap.numbered.element_details("2", [])
    assert delta(sample, visual_key(native_read)) == "Tree: unchanged"
    changed = delta(sample, visual_key(native_read, "π/2"))
    assert any(
        "1 button Rotate" in line and "Label [2 static text (read-only) Name and value: π/2]" in line
        for line in changed.splitlines()
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"probe": uia_relation("LabeledBy", [], "partial", "unknown")},
        {"probe": uia_relation("LabeledBy", [], "error", "unknown")},
        {"probe": uia_relation("LabeledBy", ["root"], "unsupported", "unknown")},
        {"probe": uia_relation("LabeledBy", ["root"])},
        {"probe": unsupported_label(total=1)},
        {"action": True},
        {"outside": True},
    ],
)
def test_a_probe_cannot_establish_or_override_visual_label_evidence(native_read, changes):
    _, doc = visual_key(native_read, **changes)
    text = render_document(doc, public_api=True)
    assert "1 button Rotate" in text and "2 static text" in text
    assert "[2 static text" not in text and "Label [" not in text
    assert text.count("Invoke.Invoke") == (2 if changes.get("action") else 1)


def test_changed_visual_key_does_not_replay_the_neighboring_command(native_read):
    original = visual_key(native_read, neighbor=True)
    changed = visual_key(native_read, "π/2", neighbor=True)
    assert "3 button Invert" in render_document(changed[1], public_api=True)
    update = delta(original, changed)
    assert "1 button Rotate" in update and "Label [2 static text (read-only) Name and value: π/2]" in update
    assert "3 button Invert" not in update and "±" not in update


def test_overlapping_sibling_without_label_lookup_keeps_the_weaker_visual_reference(native_read):
    _, doc = visual_key(native_read, sibling=True)
    text = render_document(doc, public_api=True)
    assert "1 button Rotate, Visual label: 2" in text
    assert "2 static text (read-only) Name and value: ↷" in text


def test_packed_recovery_respects_a_quoted_separator_inside_the_display_name(native_read):
    def page(complete):
        raw = observation("macos")
        keys = ["first", "second", "last"]
        raw["nodes"] = [macos_node("root", "AXWindow", "Commands", children=keys)]
        for index, key in enumerate(keys):
            node = macos_node(
                key,
                "AXButton",
                "One | Two" if index == 0 else f"Item {index}",
                action="AXPress" if complete or index else None,
                children=[],
                box=(120 * index, 0, 112, 28),
            )
            raw["nodes"].append(node)
        return document(native_read, raw)

    change = delta(page(False), page(True))
    assert change.count('1 button "One | Two", Actions: AXPress') == 1
    assert "Element 1: Action list complete." in change
    assert change.count("Actions: AXPress") == 3


@pytest.mark.parametrize(
    "field, value, report",
    [
        ("AXEnabled", False, "enabled unknown [partial report false]"),
        ("AXSelected", True, "selection unknown [partial report true]"),
        ("AXFocused", True, "focus flag unknown [partial report true]"),
        ("AXElementBusy", True, "busy unknown [partial report true]"),
        ("AXExpanded", True, "expansion unknown [partial report expanded]"),
    ],
)
def test_a_repeated_cell_title_keeps_its_own_uncertain_state(native_read, field, value, report):
    raw = observation("macos")
    cell = macos_node("root", "AXCell", "Cedar", box=(0, 0, 100, 30), children=["title"], action="AXPress")
    title = macos_node("title", "AXStaticText", "Cedar", box=(1, 1, 98, 28), children=[])
    title["properties"].append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
    raw["nodes"] = [cell, title]
    folded = document(native_read, raw)
    assert "1" not in folded[1].parts[0].prepared.refs
    title["properties"].append(property_row("macos.ax", field, provider_value(value), read={"complete": False}))
    changed = document(native_read, raw)
    assert changed[0].refs == folded[0].refs == {"0": "root", "1": "title"}
    for text in (changed[1].text, delta(folded, changed)):
        assert f"1 static text ({report})" in text
    assert "0 cell Cedar" in changed[1].text and changed[1].text.count("AXPress") == 1
    assert delta(changed, changed) == "Tree: unchanged"
