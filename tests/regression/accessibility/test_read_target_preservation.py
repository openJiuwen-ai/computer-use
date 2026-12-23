# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Independent targets and reported state survive compact presentation and delivery."""

import json
from copy import deepcopy

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, number_capture
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value, value


def document(engine, raw):
    snapshot = number_capture(engine, raw)
    return snapshot, DisplayDocument.tree(prepare_snapshot(snapshot)).scoped(("window",))


def delta(before, after):
    old, previous = before
    new, current = after
    return render_document(current, plan_document_diff(previous, current, old.refs, new.refs), public_api=True)


def test_independent_uia_invokes_at_identical_bounds(native_read):
    source = "windows.uia"

    def relation(key, tokens):
        items = [value({"ref": token}, "IUIAutomationElement") for token in tokens]
        evidence = {"relation": True, "state": "complete", "certainty": "confirmed", "total": len(items)}
        return property_row(source, key, value({"items": items}, "array"),
                            read={"complete": True, "details": [[k, value(v)] for k, v in evidence.items()]})

    raw = observation("windows")
    raw["nodes"][0]["properties"].append(relation("RawViewChildren", ["outer"]))
    for token, parent, children in [("outer", "root", ["inner"]), ("inner", "outer", [])]:
        props = {"ControlType": "ControlType.Group", "Name": "", "IsEnabled": True, "IsKeyboardFocusable": False,
                 "HasKeyboardFocus": False, "IsPassword": False, "IsOffscreen": False, "Value.Value": "",
                 "Value.IsReadOnly": False, "BoundingRectangle": {"x": 10, "y": 10, "width": 120, "height": 40}}
        raw["nodes"].append({
            "id": token, "source": source, "kind": "element", "nativeType": "IUIAutomationElement",
            "properties": [*[property_row(source, k, provider_value(v)) for k, v in props.items()],
                           relation("RawViewParent", [parent]), relation("RawViewChildren", children),
                           property_row("toolkit", "actions", provider_value([{"name": "Invoke.Invoke"}]),
                                        read={"complete": True})],
        })
    snapshot, doc = document(native_read, raw)
    for token in ("outer", "inner"):
        ref = snapshot.aliases[token]
        assert ref in doc.parts[0].prepared.refs and snapshot.refs[ref] == token
        line = next(line for line in doc.text.splitlines() if line.lstrip().startswith(f"{ref} "))
        assert "Invoke.Invoke" in line
    previous = deepcopy(raw)
    previous["nodes"][1]["properties"][-1] = property_row("toolkit", "actions", provider_value([]),
                                                          read={"complete": True})
    change = delta(document(native_read, previous), (snapshot, doc))
    parent = snapshot.aliases["outer"]
    assert any("Invoke.Invoke" in line and line[1:].lstrip().startswith(f"{parent} ")
               for line in change.splitlines() if line.startswith(("~", "+")))


def collection_row(reported, *, partial=False, writable=True, local=None, certainty="confirmed"):
    raw = observation("macos")
    owner = macos_node("root", "AXOutline", "Items", children=["row"])
    selected = ax_relation("AXSelectedRows", reported)
    changes = {"certainty": value(certainty)}
    if partial:
        selected["read"]["complete"] = False
        changes.update(state=value("partial"), total=value(2))
    selected["read"]["details"] = [[key, changes.get(key, old)] for key, old in selected["read"]["details"]]
    owner["properties"].extend([ax_field("settable.AXSelectedRows", writable), ax_relation("AXRows", ["row"]), selected])
    row = macos_node("row", "AXRow", "", children=[])
    row["properties"].extend([ax_relation("AXParent", ["root"]),
                              property_row("toolkit", "actions", provider_value([]), read={"complete": True})])
    if local is not None:
        row["properties"].append(ax_field("AXSelected", local))
    raw["nodes"] = [owner, row]
    return raw


@pytest.mark.parametrize(("reported", "partial", "expected"), [
    ([], False, False), (["row"], False, True), ([], True, None), (["row"], True, True),
])
def test_row_selection_from_its_collection(native_read, reported, partial, expected):
    snapshot, doc = document(native_read, collection_row(reported, partial=partial))
    states = snapshot.capture.node_view("row")["states"]
    assert states.get("selectable") is True and states.get("selected") is expected
    label = {True: "selected", False: "selectable", None: "selectable, selection unknown"}[expected]
    assert f"{snapshot.aliases['row']} row ({label})" in doc.text


def test_row_selection_respects_local_state_and_evidence(native_read):
    snapshot, _ = document(native_read, collection_row(["row"], local=False))
    assert snapshot.capture.node_view("row")["states"]["selected"] is False
    snapshot, _ = document(native_read, collection_row(["row"], certainty="inferred"))
    states = snapshot.capture.node_view("row")["states"]
    assert states["selectable"] is True and states.get("selected") is None
    snapshot, _ = document(native_read, collection_row([], writable=False))
    assert not snapshot.capture.node_view("row").get("states", {}).get("selectable")
    before = document(native_read, collection_row([]))
    after = document(native_read, collection_row(["row"]))
    assert f"{after[0].aliases['row']} row (selected)" in delta(before, after)


def single_button(engine, title, *, role="AXButton", actions=(), fields=()):
    raw = observation("macos")
    node = macos_node("target", role, title, children=[])
    node["properties"].extend([ax_field(key, val) for key, val in fields])
    node["properties"].append(property_row("toolkit", "actions", provider_value([{"name": a} for a in actions]),
                                           read={"complete": True}))
    raw["nodes"] = [macos_node("root", "AXWindow", "Panel", children=["target"]), node]
    return document(engine, raw)


@pytest.mark.parametrize("role", ["AXMenuButton", "AXButton"])
def test_explicitly_collapsed_menu_is_distinct_from_unknown(native_read, role):
    def menu(fields):
        return single_button(native_read, "Repeat", role=role, actions=["AXShowMenu", "AXPress"], fields=fields)

    unknown = menu([])
    closed = menu([("AXExpanded", False)])
    opened = menu([("AXExpanded", True)])
    assert "(collapsed)" not in unknown[1].text and "(collapsed)" in closed[1].text
    assert "(expanded)" in delta(closed, opened) and "(collapsed)" in delta(unknown, closed)


@pytest.mark.parametrize(("literal", "actions", "fields"), [
    ("Actions: AXShowMenu", ["AXShowMenu"], []),
    ("Secondary Actions: Inspect", ["Inspect"], []),
    ("Value: North", [], [("AXValue", "North")]),
])
def test_literal_title_cannot_impersonate_a_field(native_read, literal, actions, fields):
    structured = single_button(native_read, "", actions=actions, fields=fields)
    named = single_button(native_read, literal)
    assert f"button {literal}" in structured[1].text
    assert f"button {json.dumps(literal)}" in named[1].text
    assert f"button {json.dumps(literal)}" in delta(structured, named)


def test_ordinary_caption_punctuation_stays_readable(native_read):
    caption = "Start time:10:00 UTC"
    assert f"button {caption}" in single_button(native_read, caption)[1].text
    assert "button Subject:" in single_button(native_read, "Subject:")[1].text


@pytest.mark.parametrize(("reported", "partial", "local", "expected"), [
    (["row"], False, None, True), ([], False, None, False),
    (["row"], True, None, True), ([], True, None, None), (["row"], False, False, False),
])
def test_readonly_owner_reports_selection_independently_of_writability(native_read, reported, partial, local, expected):
    snapshot, doc = document(native_read, collection_row(reported, partial=partial, writable=False, local=local))
    states = snapshot.capture.node_view("row").get("states", {})
    assert states.get("selected") is expected
    assert not states.get("selectable")
    assert ("(selected)" in doc.text) == (expected is True)
    if expected is True:
        empty = document(native_read, collection_row([], writable=False))
        assert f"{snapshot.aliases['row']} row (selected)" in delta(empty, (snapshot, doc))


@pytest.mark.parametrize("disabled_node", [0, 1])
def test_disabled_collection_or_row_still_reports_selected(native_read, disabled_node):
    raw = collection_row(["row"])
    fields = raw["nodes"][disabled_node]["properties"]
    fields[:] = [p for p in fields if p["key"][-1] != "AXEnabled"]
    fields.append(ax_field("AXEnabled", False))
    snapshot, _ = document(native_read, raw)
    states = snapshot.capture.node_view("row")["states"]
    assert states["selected"] is True and not states.get("selectable")


def test_selection_requires_confirmed_ownership(native_read):
    raw = collection_row(["row"], writable=False)
    fields = raw["nodes"][1]["properties"]
    fields[:] = [p for p in fields if p["key"][-1] != "AXParent"]
    snapshot, _ = document(native_read, raw)
    assert snapshot.capture.node_view("row").get("states", {}).get("selected") is None


@pytest.mark.parametrize("role", ["Button", "Group", "MenuItem", "TreeItem", "ComboBox", "SplitButton"])
def test_reported_expand_collapse_states_are_distinct_in_full_and_diff(native_read, role):
    states = {None: None, "Collapsed": "collapsed", "Expanded": "expanded",
              "PartiallyExpanded": "partially expanded", "LeafNode": "leaf"}
    observations = {}
    labels = {label for label in states.values() if label}
    for source_state, label in states.items():
        raw = observation("windows")
        props = raw["nodes"][0]["properties"]
        props[0] = property_row("windows.uia", "ControlType", value("ControlType." + role))
        actions = [{"name": name} for name in ("ExpandCollapse.Expand", "ExpandCollapse.Collapse")]
        props.append(property_row("toolkit", "actions", provider_value(actions), read={"complete": True}))
        if source_state:
            props.append(property_row("windows.uia", "ExpandCollapse.ExpandCollapseState", value(source_state)))
        current = observations[label] = document(native_read, raw)
        assert {name for name in labels if f"({name})" in current[1].text} == ({label} if label else set())
    for previous, old in observations.items():
        for label, new in observations.items():
            change = delta(old, new)
            if label == previous:
                assert change == "Tree: unchanged"
            else:
                assert "Tree: diff" in change
                changed = [line for line in change.splitlines() if line.startswith("~")]
                assert len(changed) == 1
                assert {name for name in labels if f"({name})" in changed[0]} == ({label} if label else set())


def test_readonly_selection_beyond_relation_note_limit(native_read):
    def lists(selected):
        raw = observation("macos")
        root = macos_node("root", "AXWindow", "Panel", children=[f"list{i}" for i in range(4)])
        raw["nodes"] = [root]
        for i in range(4):
            owner_id = f"list{i}"
            rows = [f"{owner_id}-north", f"{owner_id}-south"]
            owner = macos_node(owner_id, "AXOutline", f"List {i}", children=rows)
            active = rows[selected if i == 3 else 0]
            owner["properties"].extend([ax_field("settable.AXSelectedRows", False),
                                        ax_relation("AXRows", rows), ax_relation("AXSelectedRows", [active])])
            raw["nodes"].append(owner)
            for token, label in zip(rows, ("North", "South")):
                row = macos_node(token, "AXRow", label, children=[])
                row["properties"].append(ax_relation("AXParent", [owner_id]))
                raw["nodes"].append(row)
        return document(native_read, raw)

    old, new = lists(0), lists(1)
    change = delta(old, new)
    north, south = (new[0].aliases[f"list3-{direction}"] for direction in ("north", "south"))
    assert f"{north} row (selected) North" in old[1].text
    assert f"{north} row North" in change and f"{south} row (selected) South" in change
    assert "selectable" not in new[1].text


@pytest.mark.parametrize(("local", "expected"), [
    (0, False), (1, True), (0.0, False), (1.0, True), (False, False), (True, True),
])
def test_local_row_selection_has_the_same_priority_for_ax_numbers_and_flags(native_read, local, expected):
    raw = collection_row([] if expected else ["row"], local=local)
    snapshot, _ = document(native_read, raw)
    assert snapshot.capture.node_view("row")["states"]["selected"] is expected


@pytest.mark.parametrize("disabled", ["row", "root"])
@pytest.mark.parametrize("flag", [0, False])
def test_numeric_and_boolean_disabled_flags_do_not_make_an_ax_row_selectable(native_read, disabled, flag):
    raw = collection_row(["row"])
    props = next(row for row in raw["nodes"] if row["id"] == disabled)["properties"]
    props[:] = [prop for prop in props if prop["key"][-1] != "AXEnabled"]
    props.append(ax_field("AXEnabled", flag))
    snapshot, _ = document(native_read, raw)
    fields = snapshot.capture.node_view("row")["states"]
    assert fields["selected"] is True and fields.get("selectable") is not True
