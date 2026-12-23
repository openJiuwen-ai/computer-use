# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Preserve native target and reference identity in rendered observations."""

import re
from io import BytesIO
from types import SimpleNamespace

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.app import NativeAppReader
from computer_use.interaction.read.delivery.coverage import document_coverage
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.headers import ImageHeader
from computer_use.interaction.read.presentation.rendering.document import render_document
from computer_use.visual.index import build_visual_index
from PIL import Image

from regression.test_migrated_read_provider_facts import observation, open_capture, property_row, provider_value, value


def macos_node(token, role, name, *, box=None, children=None, action=None):
    source = "macos.ax"
    properties = [property_row(source, "AXRole", value(role)), property_row(source, "AXTitle", value(name))]
    if children is not None:
        relation = {"relation": True, "state": "complete", "certainty": "confirmed", "total": len(children)}
        properties.append(
            property_row(
                source,
                "AXChildren",
                value({"items": [value({"ref": child}, "AXUIElement") for child in children]}, "CFArray"),
                read={"complete": True, "details": [[key, value(item)] for key, item in relation.items()]},
            )
        )
    if box is not None:
        x, y, width, height = box
        properties.extend(
            (
                property_row(source, "AXPosition", value(provider_value({"x": x, "y": y})["data"], "AXValue.CGPoint")),
                property_row(
                    source,
                    "AXSize",
                    value(provider_value({"width": width, "height": height})["data"], "AXValue.CGSize"),
                ),
            )
        )
    if action is not None:
        properties.append(
            property_row("toolkit", "actions", provider_value([{"name": action}]), read={"complete": True})
        )
    return {"id": token, "source": source, "kind": "element", "nativeType": "AXUIElement", "properties": properties}


def number_capture(engine, raw):
    capture = open_capture(engine, raw)
    return NativeSnapshot.number(capture, {token: str(index) for index, token in enumerate(capture.source_tokens)})


@pytest.mark.parametrize("rows", [1, 2, 3])
@pytest.mark.parametrize("heading_position", [False, True])
def test_heading_and_visual_columns_keep_each_original_target_once(native_read, rows, heading_position):
    raw = observation("macos")
    heading_box = (0, 0, 32, 24) if heading_position else None
    content = [macos_node("heading", "AXHeading", "Skills", box=heading_box)]
    for index in range(rows):
        y = 59 + index * 81
        content.extend(
            (
                macos_node(f"label{index}", "AXStaticText", f"Setting {index}", box=(17, y, 150, 20)),
                macos_node(f"description{index}", "AXStaticText", f"Description {index}", box=(17, y + 24, 193, 20)),
                macos_node(f"toggle{index}", "AXCheckBox", f"Toggle {index}", box=(713, y + 10, 42, 24)),
            )
        )
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Settings", box=(0, 0, 800, 500), children=["group"]),
        macos_node("group", "AXGroup", "", box=(0, 0, 772, 450), children=[node["id"] for node in content]),
        *content,
    ]

    snapshot = number_capture(native_read, raw)
    text = DisplayDocument.tree(prepare_snapshot(snapshot)).text
    assert "Presentation fallback" not in text
    assert text.count("heading Skills") == 1
    assert len(text.encode()) < 4096
    displayed_refs = re.findall(r"^\s*(?:Region: )?(\d+) ", text, re.MULTILINE)
    assert len(displayed_refs) == len(set(displayed_refs))
    assert set(displayed_refs) == set(snapshot.refs)
    for index in range(rows):
        assert f"Setting {index}" in text
        assert f"Description {index}" in text
        toggle = f"toggle{index}"
        reference = snapshot.aliases[toggle]
        assert f"{reference} check box Toggle {index}" in text
        assert snapshot.refs[reference] == toggle
    assert snapshot.capture.node_view("group")["relations"]["children"]["targets"] == [node["id"] for node in content]


def test_compact_heading_keeps_composed_controls_addressable(native_read):
    raw = observation("macos")
    control_box = (0, 40, 100, 30)
    raw["nodes"] = [
        macos_node("root", "AXWindow", "", box=(0, 0, 300, 200), children=["heading", "wrapper"]),
        macos_node("heading", "AXHeading", "Downloads"),
        macos_node(
            "wrapper", "AXGroup", "Location /Downloads", box=control_box, children=["change"], action="AXShowMenu"
        ),
        macos_node("change", "AXButton", "Change", box=control_box, children=[], action="AXPress"),
    ]
    snapshot = number_capture(native_read, raw)
    text = DisplayDocument.tree(prepare_snapshot(snapshot)).text

    heading = next(line for line in text.splitlines() if "heading Downloads" in line)
    compound = next(line for line in text.splitlines() if "button Change" in line)
    assert text.index(heading) < text.index(compound)
    assert compound.startswith("\t\t")
    assert "Location /Downloads" in compound
    assert text.count("button Change") == 1
    assert "Presentation fallback" not in text
    assert snapshot.refs[snapshot.aliases["change"]] == "change"
    assert snapshot.capture.node_view("wrapper")["relations"]["children"]["targets"] == ["change"]


def test_reader_numbering_is_stable_until_the_driver_session_changes(native_read):
    raw = observation("macos")
    raw["nodes"] = [
        macos_node("hidden", "AXButton", "Hidden test source"),
        macos_node("root", "AXWindow", "Settings", children=["visible"]),
        macos_node("visible", "AXButton", "Save"),
    ]
    reader = NativeAppReader(SimpleNamespace())

    (first,) = reader.number_snapshots((number_capture(native_read, raw),))
    (second,) = reader.number_snapshots((number_capture(native_read, raw),))
    assert first.refs == second.refs == {"0": "root", "1": "visible", "2": "hidden"}
    assert first.capture.source_tokens == second.capture.source_tokens == ["hidden", "root", "visible"]

    previous_owner = reader.reader.element_references
    assert previous_owner.reference(("another surface", "window", "visible")) == "3"
    raw["session"] = "new-driver"
    (restarted,) = reader.number_snapshots((number_capture(native_read, raw),))
    assert restarted.refs == first.refs
    assert restarted.session == "new-driver"
    assert reader.reader.element_references is not previous_owner
    assert reader.reader.element_references.reference(("another surface", "window", "visible")) == "3"


def test_native_projection_keeps_cycle_shared_and_unread_edges_across_renumbering(native_read):
    source = "linux.atspi"

    def node(token, role, children=()):
        properties = None if role is None else [property_row(source, "role", value(role))]
        if children:
            evidence = {"relation": True, "state": "complete", "certainty": "confirmed", "total": len(children)}
            properties.append(
                property_row(
                    source,
                    "children",
                    value(
                        {"items": [value({"ref": child}, "AtspiAccessible") for child in children]}, "AtspiAccessible[]"
                    ),
                    read={"complete": True, "details": [[key, value(item)] for key, item in evidence.items()]},
                )
            )
        return {
            "id": token,
            "source": source,
            "kind": "element",
            "nativeType": "AtspiAccessible",
            "properties": properties,
        }

    raw = observation("linux")
    raw["nodes"] = [
        node("unread", None),
        node("root", "frame", ["branch", "shared", "unread"]),
        node("branch", "panel", ["root", "shared"]),
        node("shared", "push button"),
    ]
    capture = open_capture(native_read, raw)
    assert capture.source_tokens == ["root", "branch", "shared", "unread"]
    initial = {"root": "7", "branch": "8", "shared": "9", "unread": "10"}
    before = NativeSnapshot.number(capture, initial)
    after = NativeSnapshot.number(capture, {token: str(21 + index) for index, token in enumerate(initial)})
    assert before.refs == {"7": "root", "8": "branch", "9": "shared", "10": "unread"}
    assert before.capture is after.capture
    assert not after.capture.contains_observed("unread")
    for snapshot, root, branch, shared, unread in ((before, "7", "8", "9", "10"), (after, "21", "22", "23", "24")):
        prepared = prepare_snapshot(snapshot)
        displayed = DisplayDocument.tree(prepared).text
        detail = DisplayDocument.tree(prepared, details=True).text
        assert re.findall(r"^\s*(\d+) button ", displayed, re.MULTILINE) == [shared]
        assert f"{branch} contains {root} (cycle)" in detail
        assert f"{root} contains {shared} (shared)" in detail
        assert f"{root} contains {unread} (unread)" in detail
        assert "child facts have not been collected" in displayed
        assert f"app.element({root}).read()" in displayed
        assert snapshot.numbered.delivery_coverage() == ([(root, None), (branch, root), (shared, branch)], [branch])
    assert capture.node_view("root")["relations"]["children"]["targets"] == ["branch", "shared", "unread"]

    reordered = open_capture(native_read, {**raw, "nodes": list(reversed(raw["nodes"]))})
    for current in (capture, reordered):
        assert current.node_view("shared", ["role", "name"]) == {"role": "button"}
        assert current.node_view("unread", ["role"]) == {}
        assert current.node_view("unread") is not None
        assert current.node_view("branch", []) == {}
        for key in ("", "missing", "7", "21"):
            assert current.node_view(key) is None
            assert current.node_view(key, ["role"]) is None

    empty = open_capture(native_read, {**raw, "roots": [], "nodes": []})
    assert empty.node_view("root") is None
    assert empty.node_view("", []) is None


@pytest.mark.parametrize("complete", [True, False])
def test_native_structural_diff_reports_removed_only_with_complete_parent_evidence(native_read, complete):
    raw = observation("macos")
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Settings", children=["parent"]),
        macos_node("parent", "AXGroup", "Permissions", children=["child"]),
        macos_node("child", "AXButton", "Change", children=[], action="AXPress"),
    ]
    previous = NativeSnapshot.number(open_capture(native_read, raw), {"root": "0", "parent": "3", "child": "9"})
    root = macos_node("root", "AXWindow", "Settings", children=[])
    if not complete:
        root["properties"][-1]["read"] = {
            "complete": False,
            "details": [
                ["relation", value(True)],
                ["state", value("partial")],
                ["certainty", value("confirmed")],
                ["total", value(1)],
            ],
        }
    raw["nodes"] = [root]
    current = NativeSnapshot.number(open_capture(native_read, raw), {"root": "0"})
    scope = ("session", None, None, "surface", None)
    before = DisplayDocument.tree(prepare_snapshot(previous)).scoped(scope)
    after = DisplayDocument.tree(prepare_snapshot(current)).scoped(scope)

    plan = plan_document_diff(
        before, after, previous.refs, current.refs, coverage=(document_coverage(before), document_coverage(after))
    )
    assert (plan.mode, plan.reason) == ("diff", "compared-native-scopes")
    assert plan.retained == {"0"}
    assert plan.not_observed == (set() if complete else {"3", "9"})
    assert plan.tree_at(0).missing == ("3", "9")
    assert plan.tree_at(0).context == {"0"}
    delivered = render_document(after, plan, public_api=True)
    label = "Removed element IDs" if complete else "Not observed in this read"
    assert f"{label}: 3, 9" in delivered
    assert "Tree: diff" in delivered

    assert plan_document_diff(None, after, {}, current.refs).reason == "no-structured-baseline"
    assert plan_document_diff(ComparisonDocument(()), after, {}, current.refs).reason == "initial-observation"
    assert plan_document_diff(after, after, current.refs, current.refs).mode == "unchanged"
    replaced = plan_document_diff(after, after, current.refs, {"0": "another window"})
    assert (replaced.mode, replaced.reason) == ("full", "new-or-replaced-native-scope")


def empty_grid(addresses=("A1", "A2", "A3", "A4", "A5")):
    raw = observation("macos")
    tokens = [f"field{index}" for index in range(len(addresses))]
    raw["nodes"] = [macos_node("root", "AXTable", "", children=tokens)]
    for token, address in zip(tokens, addresses, strict=True):
        node = macos_node(token, "AXTextField", address, children=[])
        node["properties"].extend(
            (
                property_row("macos.ax", "AXValue", value("")),
                property_row("macos.ax", "AXEnabled", value(True)),
                property_row("macos.ax", "AXSelectedText", value("")),
            )
        )
        raw["nodes"].append(node)
    return raw


def render_grid(engine, raw):
    snapshot = number_capture(engine, raw)
    text = DisplayDocument.tree(prepare_snapshot(snapshot, compact=False)).text
    ordinary_lines = text.split("\n\nAdditional native facts", 1)[0]
    return snapshot, ordinary_lines


@pytest.mark.parametrize("addresses", [("A1", "B1", "C1"), ("A1", "A2", "A3")])
def test_full_empty_grid_preserves_real_addresses_refs_and_selection(native_read, addresses):
    snapshot, text = render_grid(native_read, empty_grid(addresses))

    line = next(line for line in text.splitlines() if line.startswith("\tEmpty values"))
    assert 'Value: ""' in line and 'Selected text: ""' in line
    assert line.endswith(", ".join(f"{index} {address}" for index, address in enumerate(addresses, start=1)))
    for index in range(len(addresses)):
        token = snapshot.refs[str(index + 1)]
        assert token == f"field{index}"
        assert snapshot.capture.node_view(token)["text"]["selected_text"] == ""


@pytest.mark.parametrize("state", ["absent", "error"])
def test_empty_value_group_does_not_invent_an_empty_selection(native_read, state):
    raw = empty_grid()
    for node in raw["nodes"][1:]:
        node["properties"][-1] = property_row("macos.ax", "AXSelectedText", None, state=state)
    snapshot, text = render_grid(native_read, raw)

    assert "Empty values" in text
    assert "Selected text:" not in text
    for token in snapshot.capture.source_tokens[1:]:
        assert "selected_text" not in snapshot.capture.node_view(token).get("text", {})


def test_empty_and_unavailable_selection_keep_separate_group_headers(native_read):
    raw = empty_grid(("A1", "A2", "A3", "A4", "A5", "A6"))
    for node in raw["nodes"][4:]:
        node["properties"].pop()
    _, text = render_grid(native_read, raw)

    selected, unknown = [line for line in text.splitlines() if "Empty values" in line]
    assert 'Selected text: ""' in selected
    assert selected.endswith("1 A1, 2 A2, 3 A3")
    assert "Selected text:" not in unknown
    assert unknown.endswith("4 A4, 5 A5, 6 A6")


@pytest.mark.parametrize(
    ("attribute", "data", "wording"),
    [
        ("AXPlaceholderValue", "Type here", "Placeholder: Type here"),
        ("AXDescription", "Shared cell metadata", "Description: Shared cell metadata"),
        ("AXDocument", "https://example.invalid/sheet", "Document: https://example.invalid/sheet"),
    ],
)
def test_empty_value_group_keeps_shared_field_for_each_source(native_read, attribute, data, wording):
    raw = empty_grid()
    for node in raw["nodes"][1:]:
        node["properties"].append(property_row("macos.ax", attribute, value(data)))
    snapshot, text = render_grid(native_read, raw)

    assert "Empty values" in text
    assert text.count(wording) == 1
    evidence = snapshot.capture.lookup_evidence([attribute])["nodes"]
    assert [row["values"].get(attribute) for row in evidence[1:]] == [data] * 5


@pytest.mark.parametrize(
    ("attribute", "data", "wording"),
    [
        ("AXDescription", "Only this cell", "Description: Only this cell"),
        ("AXPlaceholderValue", "Only this cell", "Placeholder: Only this cell"),
        ("AXIdentifier", "distinct-native-field", "ID: distinct-native-field"),
        ("AXFocused", True, "reports focus"),
        ("AXValue", "unknown", "Value: unknown"),
        ("AXSelected", True, "(selected)"),
    ],
)
def test_distinct_cell_facts_are_not_packed_as_empty(native_read, attribute, data, wording):
    raw = empty_grid()
    cell = raw["nodes"][3]
    cell["properties"] = [prop for prop in cell["properties"] if prop["key"][1] != attribute]
    cell["properties"].append(property_row("macos.ax", attribute, value(data)))
    snapshot, text = render_grid(native_read, raw)

    assert "Empty values" not in text
    detailed = next(line for line in text.splitlines() if line.startswith("\t3 text field"))
    assert wording in detailed
    assert "A3" in detailed and snapshot.refs["3"] == cell["id"]


def test_unread_value_does_not_acquire_empty_value_group(native_read):
    raw = empty_grid()
    cell = raw["nodes"][3]
    cell["properties"] = [prop for prop in cell["properties"] if prop["key"][1] != "AXValue"]
    snapshot, text = render_grid(native_read, raw)

    assert "Empty values" not in text
    assert "3 text field A3, Value: <unavailable>" in text
    assert "control_value" not in snapshot.capture.node_view(cell["id"])


@pytest.mark.parametrize(
    ("attribute", "start", "length", "wording"),
    [("AXSelectedTextRange", 0, 0, "Selection: 0:0"), ("AXRowIndexRange", 9, 1, "Row: 10")],
)
def test_native_range_on_one_cell_vetoes_empty_group(native_read, attribute, start, length, wording):
    raw = empty_grid()
    native_range = value(provider_value({"location": start, "length": length})["data"], "AXValue.CFRange")
    raw["nodes"][3]["properties"].append(property_row("macos.ax", attribute, native_range))

    _, text = render_grid(native_read, raw)
    detailed = next(line for line in text.splitlines() if line.startswith("\t3 text field"))
    assert wording in detailed
    assert "Empty values" not in text


def test_empty_value_group_does_not_fold_cell_with_unknown_actions(native_read):
    raw = empty_grid()
    for index, cell in enumerate(raw["nodes"][1:], start=1):
        if index != 3:
            cell["properties"].append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))

    _, text = render_grid(native_read, raw)
    assert "Empty values" not in text
    detailed = next(line for line in text.splitlines() if line.startswith("\t3 text field"))
    assert "Action list: incomplete" in detailed


def test_empty_value_group_keeps_partial_cell_subtree_open(native_read):
    raw = empty_grid()
    cell = raw["nodes"][3]
    relation = next(prop for prop in cell["properties"] if prop["key"][1] == "AXChildren")
    relation["read"] = {
        "complete": False,
        "details": [
            [key, value(item)]
            for key, item in {"relation": True, "certainty": "confirmed", "state": "partial", "total": 1}.items()
        ],
    }

    _, text = render_grid(native_read, raw)
    assert "Empty values" not in text
    assert "Subtree coverage: partial; element 3" in text


def test_empty_value_group_does_not_claim_unavailable_selection_for_a_single_cell(native_read):
    raw = empty_grid()
    raw["nodes"][3]["properties"][-1] = property_row("macos.ax", "AXSelectedText", None, state="error")

    _, text = render_grid(native_read, raw)
    assert "Empty values" not in text
    detailed = next(line for line in text.splitlines() if line.startswith("\t3 text field"))
    assert "Selected text:" not in detailed


def test_rendered_address_like_names_are_not_grouped(native_read):
    for name in ("A0", 'A1, Value: ""', "A999999999999999999", "AAAAAAAAAAAAAAAA1"):
        raw = empty_grid(("A1", "A2", name, "A4", "A5"))
        snapshot, text = render_grid(native_read, raw)
        assert "Empty values" not in text
        assert snapshot.capture.node_view(snapshot.refs["3"])["name"] == name


def test_common_cell_caption_stays_in_empty_group_header(native_read):
    raw = empty_grid(tuple(f"Cell A{index}" for index in range(1, 6)))
    _, text = render_grid(native_read, raw)
    line = next(line for line in text.splitlines() if line.startswith("\tEmpty values"))
    assert "[text field Cell;" in line
    assert line.endswith("1 A1, 2 A2, 3 A3, 4 A4, 5 A5")


def uia_relation(name, members, state="complete", certainty="confirmed"):
    info = {"relation": True, "certainty": certainty, "state": state, "total": len(members)}
    targets = [value({"ref": ref}, "IUIAutomationElement") for ref in members]
    return property_row("windows.uia", name, value({"items": targets}, "array"),
                        read={"complete": True, "details": [[key, value(v)] for key, v in info.items()]})


def keypad_observation(flows):
    raw = observation("windows")
    source = "windows.uia"

    root = raw["nodes"][0]
    raw["nodes"].append({"id": "outside", "source": source, "nativeType": "IUIAutomationElement",
                         "kind": "element", "properties": []})
    numbers = list("0123456789")
    root["properties"].append(uia_relation("RawViewChildren", numbers))
    for digit in numbers:
        n = int(digit)
        row, column = (3, 1) if n == 0 else (2 - (n - 1) // 3, (n - 1) % 3)
        rect = {"x": column * 94, "y": row * 55, "width": 91, "height": 53}
        raw["nodes"].append({
            "id": digit, "source": source, "nativeType": "IUIAutomationElement", "kind": "element",
            "properties": [
                property_row(source, "Name", value(f"Key-{digit}")),
                property_row(source, "ControlType", value("ControlType.Button")),
                property_row(source, "BoundingRectangle", provider_value(rect)),
                uia_relation("RawViewParent", ["root"]), uia_relation("RawViewChildren", []),
                *[property_row(source, name, None, state="unsupported") if state == "unsupported"
                  else uia_relation(name, targets, state, certainty)
                  for name, targets, state, certainty in flows.get(digit, ())],
            ],
        })
    return raw


def keypad_result(native_read, flows):
    snapshot = number_capture(native_read, keypad_observation(flows))
    doc = DisplayDocument.tree(prepare_snapshot(snapshot))
    return doc.text, snapshot.refs


def test_unsupported_uia_reading_flow_preserves_keypad_rows(native_read):
    flows = {digit: [(name, [], "unsupported", "unknown") for name in ("FlowsTo", "FlowsFrom")]
             for digit in "0123456789"}
    text, _ = keypad_result(native_read, flows)
    assert re.findall(r"Key-(\d)", text) == list("7894561230")


@pytest.mark.parametrize("edges", [
    {"7": [("FlowsTo", [], "partial", "unknown")]},
    {"7": [("FlowsTo", ["outside"], "partial", "confirmed")]},
    {"7": [("FlowsTo", ["4"], "complete", "confirmed")]},
    {"8": [("FlowsFrom", ["4"], "partial", "unknown")]},
])
def test_nonconflicting_flow_keeps_entire_keypad_text(native_read, edges):
    assert keypad_result(native_read, edges) == keypad_result(native_read, {})


def test_confirmed_partial_flow_changes_only_conflicting_keypad_rows(native_read):
    baseline, refs = keypad_result(native_read, {})
    # The two edges require interleaving the first two visual rows.
    edges = {"7": [("FlowsTo", ["4"], "complete", "confirmed")],
             "8": [("FlowsFrom", ["4", "outside"], "partial", "confirmed")]}
    text, current_refs = keypad_result(native_read, edges)
    assert current_refs == refs
    assert text.index("Key-7") < text.index("Key-4") < text.index("Key-8")
    assert sorted(re.findall(r"Key-(\d)", text)) == list("0123456789")
    assert any("Key-8 |" in line and "Key-9" in line for line in text.splitlines())
    for line in baseline.splitlines():
        if any(f"Key-{digit}" in line for digit in "4561230"):
            assert line in text.splitlines()


def test_whole_rows_move_without_reformatting_cells(native_read):
    baseline, refs = keypad_result(native_read, {})
    text, actual_refs = keypad_result(native_read, {"4": [("FlowsTo", ["7"], "complete", "confirmed")]})
    rows = baseline.splitlines()
    top = next(i for i, line in enumerate(rows) if "Key-7" in line)
    rows[top], rows[top + 1] = rows[top + 1], rows[top]
    assert text.splitlines() == rows
    assert actual_refs == refs


def test_reading_order_change_and_restoration_are_delivered_in_diff(native_read):
    def frame(edges):
        snapshot = number_capture(native_read, keypad_observation(edges))
        return DisplayDocument.tree(prepare_snapshot(snapshot)).scoped(("keypad",)), snapshot.refs

    neutral = frame({})
    swapped = frame({"4": [("FlowsTo", ["7"], "complete", "confirmed")]})
    compatible = frame({"7": [("FlowsTo", ["4"], "complete", "confirmed")]})
    for (before, old_refs), (after, new_refs), expected in (
        (neutral, swapped, "diff"), (swapped, swapped, "unchanged"),
        (swapped, neutral, "diff"), (neutral, compatible, "unchanged"),
    ):
        delta = plan_document_diff(before, after, old_refs, new_refs)
        assert delta.mode == expected
        text = render_document(after, delta, public_api=True)
        if expected == "diff":
            assert "Reading order" in text and "Key-0" not in text


def ax_relation(key, targets):
    members = [value({"ref": t}, "AXUIElement") for t in targets]
    facts = {
        "relation": True,
        "certainty": "confirmed",
        "state": "complete",
        "offset": 0,
        "total": len(members),
    }
    return property_row(
        "macos.ax",
        key,
        value({"items": members}, "CFArray"),
        read={"complete": True, "details": [[k, value(v)] for k, v in facts.items()]},
    )


def ax_field(key, v):
    return property_row("macos.ax", key, provider_value(v))


def test_outline_caption_and_nested_button_share_the_delivered_row(native_read):
    def capture(caption, button, *, shell_action=False, duplicate=False):
        def node(token, role, name, children, y):
            result = macos_node(token, role, name, box=(0, y, 180, 24))
            result["properties"].append(ax_relation("AXChildren", children))
            result["properties"].append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
            return result

        outline = node("outline", "AXOutline", "Folders", ["r1", "r2"], 0)
        outline["properties"].extend(
            (
                ax_relation("AXParent", ["root"]),
                ax_relation("AXRows", ["r1", "r2"]),
                ax_field("AXRowCount", 2),
                ax_field("AXColumnCount", 1),
            )
        )
        raw = observation("macos")
        raw["nodes"] = [node("root", "AXWindow", "Test", ["outline"], 0), outline]
        for index, title in enumerate(("Other", caption), 1):
            row_id, cell_id = f"r{index}", f"c{index}"
            y = index * 30
            row = node(row_id, "AXRow", "", [cell_id], y)
            row["properties"].extend(
                (
                    ax_relation("AXParent", ["outline"]),
                    ax_field("AXSelected", False),
                    ax_field("AXIndex", index - 1),
                    ax_field("AXDisclosureLevel", 1),
                )
            )
            children = ["shell"] if index == 2 else []
            if duplicate and index == 2:
                children.append("copy")
                copy = node("copy", "AXStaticText", title, [], y)
                copy["properties"].append(ax_relation("AXParent", [cell_id]))
                raw["nodes"].append(copy)
            cell = node(cell_id, "AXCell", title, children, y)
            cell["properties"].extend(
                (
                    ax_relation("AXParent", [row_id]),
                    ax_field("AXSelected", False),
                    ax_field("AXFocused", True),
                    ax_field("AXRowIndexRange", {"location": index - 1, "length": 1}),
                    ax_field("AXColumnIndexRange", {"location": 0, "length": 1}),
                )
            )
            if index == 2:
                cell["properties"].append(ax_field("AXDescription", "Folder details"))
            raw["nodes"].extend((row, cell))
        shell = node("shell", "AXGroup", "", ["edit"], 60)
        shell["properties"].extend((ax_relation("AXParent", ["c2"]), ax_field("AXDescription", "Folder details")))
        if shell_action:
            shell["properties"] = [item for item in shell["properties"] if item["key"] != ["toolkit", "actions"]]
            shell["properties"].append(
                property_row(
                    "toolkit",
                    "actions",
                    provider_value([{"name": "AXPress"}]),
                    read={"complete": True},
                )
            )
        raw["nodes"].append(shell)
        edit = node("edit", "AXButton", button, [], 60)
        edit["properties"].append(ax_relation("AXParent", ["shell"]))
        raw["nodes"].append(edit)
        snap = number_capture(native_read, raw)
        doc = DisplayDocument.tree(prepare_snapshot(snap)).scoped(("outline",))
        return doc, snap.refs

    def difference(old, new):
        before, old_refs = old
        after, new_refs = new
        return render_document(after, plan_document_diff(before, after, old_refs, new_refs), public_api=True)

    start = capture("Folder", "Edit")
    changed = capture("Folder", "Rename")
    renamed = capture("8 > 7", "Rename")
    ids = {token: ref for ref, token in start[1].items()}
    full = start[0].text
    assert f"{ids['r2']} Folder" in full and f"> {ids['c2']}" not in full
    assert full.count("Folder details") == 1
    assert any(
        f"{ids['r2']} Folder" in line and f"{ids['edit']} button Edit" in line for line in full.splitlines()
    )
    assert "Tree: unchanged" in difference(start, start)
    delta = difference(start, changed)
    assert "Tree: diff" in delta and "Rename" in delta and "Folder" in delta
    assert "8 > 7" in difference(changed, renamed)
    actionable = capture("Folder", "Rename", shell_action=True)
    assert any(
        f"{ids['shell']} " in line and f"{ids['edit']} button Rename" in line
        for line in actionable[0].text.splitlines()
    ), actionable[0].text
    assert "Tree: diff" in difference(changed, actionable)

    # The caption is folded during projection, then the collection represents
    # the passive cell by its row. Report both the direct and final destination.
    for active in (False, True):
        document, refs = capture("Folder", "Edit", duplicate=True, shell_action=active)
        ids = {token: ref for ref, token in refs.items()}
        prepared = document.parts[0].prepared
        (root,) = prepared.handle.presentation_evidence()
        folds = {item["source"]: item for item in root["elisions"]}
        assert ids["edit"] in prepared.refs and ids["edit"] not in folds
        assert folds[ids["copy"]]["destinations"] == [ids["c2"]]
        assert folds[ids["copy"]]["resolved"] == [ids["r2"]]
        assert folds[ids["c2"]]["resolved"] == [ids["r2"]]
        if active:
            assert ids["shell"] in prepared.refs and ids["shell"] not in folds
        else:
            assert ids["shell"] not in prepared.refs and folds[ids["shell"]]["resolved"] == [ids["r2"]]


def compound_records(native_read, *, selected=False, checked=False, writable=True, cell_action=None, second=False,
                     table_role="AXOutline", clip_first=False, missing_bounds=False, total=2, visible_target=None):
    def node(token, role, children, parent, box, fields=(), actions=(), name=""):
        result = macos_node(token, role, name, box=box)
        result["properties"] += [
            ax_relation("AXChildren", children),
            property_row("toolkit", "actions", provider_value([{"name": a} for a in actions]),
                         read={"complete": True}),
            *[ax_field(k, v) for k, v in fields],
        ]
        if parent:
            result["properties"].append(ax_relation("AXParent", [parent]))
        return result

    raw = observation("macos")
    raw["nodes"] = [node("root", "AXWindow", ["table"], None, (0, 0, 400, 230)),
                    node("table", table_role, ["r0", "r1"], "root", (0, 0, 390, 210),
                         [("AXColumnCount", 1), ("AXRowCount", total), ("settable.AXSelectedRows", writable)])]
    raw["nodes"][1]["properties"].append(ax_relation("AXRows", ["r0", "r1"]))
    for i in range(2):
        y = 280 if clip_first and i == 0 else 38 + i * 42
        r, c, label_id, t = (f"{k}{i}" for k in ("r", "c", "l", "t"))
        row = node(r, "AXRow", [c], "table", None if missing_bounds and i == 0 else (0, y + 41, 370, 40),
                   [("AXSelected", selected and i == 1), ("AXIndex", i)])
        wrapper = visible_target == "nested" and i == 0
        holder = "wrapper" if wrapper else c
        cell_y = 30 if visible_target == "cell" and i == 0 else y
        cell = node(c, "AXCell", (["wrapper"] if wrapper else [label_id, t]) + (["another"] if second and i == 1 else []), r,
                    (0, cell_y, 370, 40), [("AXSelected", selected and i == 1),
                    ("AXColumnIndexRange", {"location": 0, "length": 1}),
                    ("AXRowIndexRange", {"location": i, "length": 1})], [cell_action] if cell_action else [])
        label = node(label_id, "AXStaticText", [], holder, (12, y + 8, 85, 24), [("AXValue", f"Device {i}")])
        label["properties"].append(ax_relation("AXServesAsTitleForUIElements", [t]))
        switch = node(t, "AXCheckBox", [], holder, (325, 30 if wrapper else y + 8, 36, 16),
                      [("AXValue", int(checked and i == 1)), ("AXSubrole", "AXSwitch")], ["AXPress"])
        switch["properties"].append(ax_relation("AXTitleUIElement", [label_id]))
        raw["nodes"].extend((row, cell, label, switch))
        if wrapper:
            raw["nodes"].append(node(holder, "AXGroup", [label_id, t], c, (0, y, 370, 40), name="Controls"))
        if second and i == 1:
            raw["nodes"].append(node("another", "AXButton", [], c, (190, y + 8, 90, 24),
                                     [("AXDescription", "Device 1")], ["AXPress"]))
    snap = number_capture(native_read, raw)
    doc = DisplayDocument.tree(prepare_snapshot(snap)).scoped(("row",))
    return snap, doc


def test_offset_outline_label_keeps_selection_and_control_independent(native_read):
    before, doc = compound_records(native_read)
    row, cell, switch = (before.aliases[t] for t in ("r1", "c1", "t1"))
    record = next(line for line in doc.text.splitlines() if "Device 1" in line)
    assert record.lstrip().startswith(f"{row} (selectable) Device 1  {switch} [ ]"), record
    assert record.count("Device 1") == 1
    assert not re.search(rf"\b{cell}\b", record) and "[ ]" in record
    assert before.capture.node_view("r1")["states"]["selectable"] is True
    assert before.capture.node_view("t1")["relations"]["labelled_by"]["targets"] == ["l1"]
    passive, passive_doc = compound_records(native_read, writable=False)
    assert not passive.capture.node_view("r1")["states"].get("selectable")
    assert "(selectable)" not in passive_doc.text
    for option, expected in [({"checked": True}, switch), ({"selected": True}, row)]:
        snap, changed = compound_records(native_read, **option)
        delta = render_document(changed, plan_document_diff(doc, changed, before.refs, snap.refs), public_api=True)
        assert "Tree: diff" in delta and re.search(rf"\b{expected}\b", delta), delta
        assert "Device 1" in delta and ("selected" in delta) == ("selected" in option), delta
        modified = [line.lstrip("~ \t") for line in delta.splitlines() if line.startswith("~")]
        assert modified == [next(line.strip() for line in changed.text.splitlines() if "Device 1" in line)], delta
        if "selected" in option:
            assert modified[0].startswith(f"{row} (selected) Device 1"), delta
        else:
            assert f"{switch} [x]" in modified[0] and f"{row} (selectable) Device 1" in modified[0], delta
    active = compound_records(native_read, cell_action="AXPress")[1].text
    assert any(all(re.search(rf"\b{ref}\b", line) for ref in (row, cell, switch))
               for line in active.splitlines()), active
    extra, peers = compound_records(native_read, second=True)
    assert any(f"{extra.aliases['another']} button" in line and re.search(rf"\b{switch}\b", line)
               and line.count("Device 1") == 2 for line in peers.text.splitlines()), peers.text


def test_flat_record_viewport_uses_known_geometry_and_keeps_logical_identity(native_read):
    base, original = compound_records(native_read)
    current, doc = compound_records(native_read, clip_first=True)
    assert current.refs == base.refs
    assert doc.text.index("Inside viewport:") < doc.text.index("Device 1") < doc.text.index("Outside viewport:")
    assert doc.text.index("Outside viewport:") < doc.text.index("Device 0")
    delta = render_document(doc, plan_document_diff(original, doc, base.refs, current.refs), public_api=True)
    assert "Tree: diff" in delta and "outside" in delta.lower()
    _, uncertain = compound_records(native_read, clip_first=True, missing_bounds=True)
    assert "Visibility unknown:" in uncertain.text
    assert any("Device 0" in line and "[ ]" in line for line in uncertain.text.splitlines())


def test_table_column_keeps_its_control_inline(native_read):
    snap, doc = compound_records(native_read, table_role="AXTable")
    row, cell, control = (snap.aliases[k] for k in ("r1", "c1", "t1"))
    assert any(line.lstrip().startswith(row + " ") and f"| {cell}" in line and f"{control} [ ]" in line
               and "Device 1" in line for line in doc.text.splitlines()), doc.text


def test_unread_later_rows_keep_known_compound_prefix(native_read):
    snap, doc = compound_records(native_read, total=20)
    assert "Table rows: 20" in doc.text and "Outline (captured rows): Rows" in doc.text
    for i in range(2):
        row, switch = (snap.aliases[f"{kind}{i}"] for kind in ("r", "t"))
        assert any(line.lstrip().startswith(f"{row} (selectable) Device {i}") and f"{switch} [ ]" in line
                   for line in doc.text.splitlines()), doc.text


def test_control_prefix_escapes_literal_caption_and_keeps_own_actions(native_read):
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Controls", children=["radio", "menu", "static"])
    radio = macos_node("radio", "AXRadioButton", "(selected) Default", children=[])
    radio["properties"] += [ax_field("AXValue", 1), ax_field("AXEnabled", False)]
    switch = macos_node("menu", "AXCheckBox", "Alerts", children=[])
    switch["properties"] += [
        ax_field("AXValue", 0), ax_field("AXSubrole", "AXSwitch"),
        property_row("toolkit", "actions", provider_value([
            {"name": "AXPress"}, {"name": "AXShowMenu", "description": "Options"},
        ]), read={"complete": True}),
    ]
    raw["nodes"] = [root, radio, switch, macos_node("static", "AXStaticText", "[x] Pending", children=[])]
    snap = number_capture(native_read, raw)
    body = DisplayDocument.tree(prepare_snapshot(snap)).text
    lines = body.splitlines()
    assert any('(*)' in line and '(disabled)' in line and '"(selected) Default"' in line for line in lines), body
    assert any(line.strip().startswith(f'{snap.aliases["menu"]} [ ]') and "AXShowMenu" in line for line in lines), body
    assert any('"[x] Pending"' in line and 'clickable' not in line for line in lines), body


@pytest.mark.parametrize("role,writable,selectable", [
    ("AXRow", True, True), ("AXRow", False, False), ("AXCell", True, False),
])
def test_standalone_row_only_uses_positive_local_selection_evidence(native_read, role, writable, selectable):
    raw = observation("macos")
    target = macos_node("root", role, "Entry", children=[])
    target["properties"] += [ax_field("AXSelected", False), ax_field("settable.AXSelected", writable)]
    raw["nodes"] = [target]
    body = DisplayDocument.tree(prepare_snapshot(number_capture(native_read, raw))).text
    assert ("(selectable) Entry" in body) is selectable, body


@pytest.mark.parametrize("role,subrole,value,mark", [
    ("AXButton", "AXSwitch", 0, "[ ]"), ("AXButton", "AXSwitch", 1, "[x]"),
    ("AXCheckBox", None, 2, "[-]"), ("AXButton", None, 1, None),
])
def test_value_glyph_requires_a_known_binary_role_and_state(native_read, role, subrole, value, mark):
    raw = observation("macos")
    target = macos_node("root", role, "Choice", children=[])
    target["properties"].append(ax_field("AXValue", value))
    if subrole:
        target["properties"].append(ax_field("AXSubrole", subrole))
    raw["nodes"] = [target]
    doc = DisplayDocument.tree(prepare_snapshot(number_capture(native_read, raw)))
    assert doc.text.startswith(f"0 {mark} " if mark else "0 button Choice"), doc.text


def test_public_diff_aligns_the_displayed_form_rows(native_read):
    def frame(order=(0, 1, 2, 3), actions=("Pin", "Share"), title="Preferences"):
        raw = observation("macos")
        raw["nodes"] = [
            macos_node("root", "AXWindow", "Panel", box=(0, 0, 360, 320), children=["g"]),
            macos_node("g", "AXGroup", title, box=(5, 5, 320, 280), children=[f"b{i}" for i in order]),
        ]
        for i in range(4):
            button = macos_node(f"b{i}", "AXButton", f"Option {i}", box=(15, 30 + i * 50, 80, 25))
            button["properties"].append(property_row("toolkit", "actions", provider_value(
                [{"name": name} for name in (("AXPress", *actions) if i == 2 else ("AXPress",))]
            ), read={"complete": True}))
            raw["nodes"].append(button)
        snapshot = number_capture(native_read, raw)
        return DisplayDocument.tree(prepare_snapshot(snapshot)).scoped(("panel",)), snapshot.refs

    before, refs = frame()
    for after, current in (frame(order=(1, 2, 3, 0)), frame(actions=("Share", "Pin"))):
        assert before.text == after.text
        assert plan_document_diff(before, after, refs, current).mode == "unchanged"
    after, current = frame(title="Options")
    diff = render_document(after, plan_document_diff(before, after, refs, current), public_api=True)
    assert "Options" in diff and "Option 0" not in diff
    after, current = frame(actions=("Pin", "Inspect"))
    diff = render_document(after, plan_document_diff(before, after, refs, current), public_api=True)
    assert "Inspect" in after.text and "Inspect" in diff and "Option 0" not in diff


@pytest.mark.parametrize(("hidden", "expected"), [("4", {"Key-5", "Key-6"}), ("root", set())])
def test_offscreen_uia_names_cannot_remove_a_visible_ocr_region(native_read, hidden, expected):
    raw = keypad_observation({})
    for node in raw["nodes"]:
        if node["id"] == hidden:
            node["properties"].append(property_row("windows.uia", "IsOffscreen", value(True)))
        elif node["id"] == "5" and hidden != "root":
            node["properties"].append(property_row("windows.uia", "IsOffscreen", value(False)))
    snapshot = number_capture(native_read, raw)
    prepared = prepare_snapshot(snapshot, compact=True, public_api=True)
    # "Key-6" has no visibility flag, while the explicitly hidden branch
    # remains available as AX evidence but does not explain visible pixels.
    assert "Key-4" in DisplayDocument.tree(prepared).text
    assert set(prepared.handle.visual_names(["Key-4", "Key-5", "Key-6"])) == expected


@pytest.mark.parametrize("role", ["AXButton", "AXStaticText"])
@pytest.mark.parametrize("top, covered", [(260, False), (300, True), (360, True), (None, True)])
def test_scrolled_out_controls_cannot_remove_an_onscreen_visual_label(native_read, role, top, covered):
    box = (140, top, 180, 70) if top is not None else None
    leaf = macos_node("leaf", role, "Freight" if role == "AXButton" else "", box=box)
    if role == "AXStaticText":
        leaf["properties"].append(property_row("macos.ax", "AXValue", value("Freight")))
    panel = macos_node("panel", "AXScrollArea", "", box=(130, 350, 220, 90), children=["leaf"])
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "Operations", children=["panel"]), panel, leaf]
    prepared = prepare_snapshot(number_capture(native_read, raw))
    assert "Freight" in DisplayDocument.tree(prepared).text
    assert prepared.handle.visual_names(["Freight"]) == (["Freight"] if covered else [])


def _wrapped_static_document(native_read, frame, variation):
    role = {"button": "AXButton", "text_area": "AXTextArea"}.get(variation, "AXStaticText")
    action = {"press": "AXPress", "menu": "AXShowMenu", "scroll": "AXScrollToVisible"}.get(variation)
    child = macos_node("label", role, "", box=(140, 260, 180, 70), action=action)
    text = "Monthly freight " + ("update" if variation == "changed" else "summary")
    child["properties"].append(property_row("macos.ax", "AXValue", value(text)))
    raw = observation("macos")
    if variation == "clipped":
        parent = macos_node("scroll", "AXScrollArea", "", box=(130, 350, 220, 90), children=["label"])
        raw["nodes"] = [macos_node("root", "AXWindow", "Cargo", children=["scroll"]), parent, child]
    elif variation == "container":
        panel = macos_node("panel", "AXGroup", text, box=(140, 260, 180, 70), children=["label"])
        raw["nodes"] = [
            macos_node("root", "AXWindow", "Cargo", children=["panel"]), panel, macos_node("label", "AXButton", "Next"),
        ]
    else:
        raw["nodes"] = [macos_node("root", "AXWindow", "Cargo", children=["label"]), child]
    snapshot = number_capture(native_read, raw)
    prepared = prepare_snapshot(snapshot)
    tree = DisplayDocument.tree(prepared)
    if variation in ("wrapped", "menu", "scroll"):
        assert text in tree.text
        assert snapshot.aliases["label"] in prepared.handle.refs()
    capture = {
        "displayed": True,
        "scopeConfirmed": variation != "unconfirmed",
        "target": {"surface": "surface"},
        "coordinates": {
            "nativeSpace": "screen-pixels" if variation == "wrong_units" else "screen-points",
            "toNative": (0.5, 0, 0, 0.5, 100, 200),
        },
        "capture": {"id": "old"} if variation == "other_frame" else frame,
    }
    header = ImageHeader("single", (0,), True, (capture,), frame)
    return DisplayDocument((DisplayText("image_header", (header,)), *tree.parts))


@pytest.mark.parametrize(
    "variation",
    [
        "wrapped", "menu", "scroll", "other_frame", "unconfirmed", "wrong_units", "clipped",
        "outside", "same_row", "changed", "partial", "duplicate", "button", "press", "text_area",
    ],
)
def test_visual_lines_only_cover_a_complete_wrapped_static_value(native_read, variation, monkeypatch):
    def line(label, x, y):
        return {"text": label, "rect": {"x": x, "y": y, "width": 80, "height": 30}}

    first = line("Monthly freight", 100, 140)
    last = line("summary", 450 if variation == "outside" else 100, 140 if variation == "same_row" else 200)
    lines = [first, line("+", 500, 170), last, line("Lee", 480, 310)]
    if variation == "partial":
        lines.remove(last)
    if variation == "duplicate":
        lines.append(line("summary", 480, 400))
    frame = {"id": "new", "scope": "surface", "visualText": {"source": "macOSVision", "lines": lines}}
    doc = _wrapped_static_document(native_read, frame, variation)
    output = BytesIO()
    Image.new("RGB", (640, 480), "white").save(output, format="PNG")
    with monkeypatch.context() as patch:
        patch.setattr(DisplayDocument, "text", property(lambda _: pytest.fail("OCR forced a full tree render")))
        index = build_visual_index(output.getvalue(), document=doc, metadata=frame)
    expected = ["+", "Lee"] if variation in ("wrapped", "menu", "scroll") else [row["text"] for row in lines]
    assert [(e.ref, e.label) for e in index.elements] == list(enumerate(expected, 1))
    icon = next(e for e in index.elements if e.label == "+")
    assert (icon.frame_id, icon.center) == ("new", (540, 185))
    if variation == "wrapped":
        # Reusing the recognition result does not reuse prior AX coverage or numbering.
        fresh = {**frame, "id": "next"}
        new_doc = _wrapped_static_document(native_read, fresh, "changed")
        current = build_visual_index(output.getvalue(), document=new_doc, metadata=fresh)
        assert [e.label for e in current.elements] == ["Monthly freight", "+", "summary", "Lee"]
        assert current.elements[1].frame_id == "next" and icon.frame_id == "new"


@pytest.mark.parametrize(
    ("kind", "x", "y", "covered"),
    [
        ("wrapped", 100, 140, True), ("wrapped", 410, 140, True),
        ("wrapped", 450, 140, False), ("wrapped", 100, 310, False),
        ("wrong_units", 450, 310, True), ("container", 450, 310, True),
    ],
)
def test_visual_label_disjoint_from_same_named_text_retains_its_own_coordinates(native_read, kind, x, y, covered):
    line = {"text": "Monthly freight summary", "rect": {"x": x, "y": y, "width": 80, "height": 30}}
    frame = {"id": "new", "scope": "surface", "visualText": {"source": "macOSVision", "lines": [line]}}
    doc = _wrapped_static_document(native_read, frame, kind)
    output = BytesIO()
    Image.new("RGB", (640, 480), "white").save(output, format="PNG")
    index = build_visual_index(output.getvalue(), document=doc, metadata=frame)
    if covered:
        assert index is None
    else:
        assert index is not None
        (item,) = index.elements
        assert (item.ref, item.label, item.center) == (1, line["text"], (x + 40, y + 15))

@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("far", ["Monthly freight summary"]), ("near", []), ("wrapped", []), ("partial", []),
        ("other", ["Monthly freight summary"]), ("duplicate", ["Monthly freight summary"] * 2),
        ("changed", ["Monthly freight", "summary"]), ("old_canvas", ["Monthly freight summary"]),
        ("same_id", ["Monthly freight summary"]), ("uncertain", ["Monthly freight summary"]),
        ("peer_reused", ["Monthly freight summary"]), ("touching", ["Monthly freight summary"]),
        ("overlap", []), ("covered_one", ["Monthly freight summary"]),
    ],
)
def test_composite_visuals_use_original_member_coordinates(native_read, case, expected):
    from computer_use.interaction.read.acquisition.images.composite.visual_text import CanvasText

    # Odd scales and an offset canvas cannot be compared directly to AX screen bounds.
    def line(name, x, y):
        return {"text": name, "rect": {"x": x, "y": y, "width": 80, "height": 30}}

    def frame(key, lines):
        return {
            "id": key, "scope": key, "width": 640, "height": 480,
            "visualText": {
                "source": "macOSVision", "language": "en", "status": "complete", "truncated": False,
                "lines": lines,
            },
        }

    direct = line("Monthly freight summary", 100, 140)
    lines = [direct]
    if case == "other":
        lines = []
    elif case in {"far", "peer_reused", "covered_one"}:
        lines = [line(direct["text"], 450, 310)]
        if case == "covered_one":
            lines.insert(0, direct)
    elif case in {"touching", "overlap"}:
        lines = [line(direct["text"], 440 if case == "touching" else 439.99999, 140)]
    elif case in {"wrapped", "partial", "changed"}:
        lines = [line("Monthly freight", 100, 140), line("summary", 100, 200)]
    primary = frame("surface", lines)
    peer = frame("neighbor", [direct] if case in {"other", "duplicate"} else [])
    document = _wrapped_static_document(native_read, primary, "changed" if case == "changed" else "wrapped")
    capture, = document.parts[0].values[0].captures
    members = []
    width = 206 if case in {"touching", "overlap"} else 321
    pieces = (("B", (0, 0, 280, 200)), ("A", (300, 90, width, 239)))
    if case == "covered_one":
        pieces = (pieces[1], ("B", (300, 120, 130, 90)))
    canvas = CanvasText()
    for key, box in pieces:
        source = primary if key == "A" else peer
        members.append({
            **capture, "target": {"surface": source["scope"], "capture": source["id"]},
            "window": key, "capture": source, "scopeConfirmed": case != "uncertain",
        })
        with Image.new("RGBA", box[2:], "white") as pixels:
            canvas.draw(SimpleNamespace(box=box, scope_confirmed=True), source, pixels)
    metadata = {"id": "joined", "scope": "ui:surface", **canvas.metadata()}
    kind = "partial" if case == "partial" else "composite"
    if case == "same_id":
        pieces = (("A", pieces[0][1]), pieces[1])
    elif case == "peer_reused":
        pieces = (*pieces, ("B", (0, 280, 80, 30)))
    announced = {**metadata, "id": "other"} if case == "old_canvas" else metadata
    header = ImageHeader(kind, (0, 1), True, tuple(members), announced, pieces)
    view = DisplayDocument((DisplayText("image_header", (header,)), *document.parts[1:]))
    output = BytesIO()
    Image.new("RGB", (621, 329), "white").save(output, format="PNG")
    index = build_visual_index(output.getvalue(), document=view, metadata=metadata)
    assert ([element.label for element in index.elements] if index else []) == expected
    if case == "far":
        assert index.elements[0].rect == pytest.approx((
            300 + 450 * 321 / 640, 90 + 310 * 239 / 480, 80 * 321 / 640, 30 * 239 / 480,
        ))

@pytest.mark.parametrize("variation", ["visible", "changed", "covered", "utf16"])
def test_composite_ocr_budget_applies_after_covered_ax_labels(native_read, variation):
    from computer_use.interaction.read.acquisition.images.composite.visual_text import CanvasText

    def line(text, x, y):
        return {"text": text, "rect": {"x": x, "y": y, "width": 80, "height": 30}, "confidence": 0.9}

    def frame(scope, lines):
        return {
            "id": scope, "scope": scope, "width": 640, "height": 480,
            "visualText": {
                "source": "macOSVision", "language": "en", "status": "complete", "truncated": False,
                "lines": lines,
            },
        }

    count = 32 if variation == "utf16" else 63
    block = "🔷" * 127 if variation == "utf16" else "Item"
    rows = [line(f"{block}{i:02}", 10 + (i % 7) * 86, 10 + (i // 7) * 42) for i in range(count)]
    if variation == "utf16":
        rows[0] = rows[1]
    else:
        rows.insert(0, line("Monthly freight summary", 100, 140))
    primary = frame("surface", rows)
    extra = [line("Apply", 100, 140)]
    if variation == "utf16":
        extra.append(line("🔵" * 126, 100, 200))
    else:
        extra.append(line("Later", 100, 200))
    peer = frame("neighbor", extra)
    document = _wrapped_static_document(native_read, primary, "changed" if variation == "changed" else "wrapped")
    capture, = document.parts[0].values[0].captures
    members = []
    pieces = (("A", (0, 0, 640, 480)), ("B", (660, 0, 640, 480)))
    canvas = CanvasText()
    for key, box in pieces:
        source = primary if key == "A" else peer
        members.append({
            **capture, "target": {"surface": source["scope"], "capture": source["id"]},
            "window": key, "capture": source,
        })
        with Image.new("RGBA", box[2:], "white") as pixels:
            canvas.draw(SimpleNamespace(box=box, scope_confirmed=True), source, pixels)
    if variation == "covered":
        with Image.new("RGBA", (640, 480), "white") as pixels:
            canvas.draw(SimpleNamespace(box=pieces[1][1], scope_confirmed=True), {}, pixels)
    metadata = {"id": "joined", "scope": "ui:surface", **canvas.metadata()}
    header = ImageHeader("composite", (0, 1), True, tuple(members), metadata, pieces)
    view = DisplayDocument((DisplayText("image_header", (header,)), *document.parts[1:]))
    output = BytesIO()
    Image.new("RGB", (1300, 480), "white").save(output, format="PNG")
    index = build_visual_index(output.getvalue(), document=view, metadata=metadata, overflow=canvas.overflow)
    labels = [entry.label for entry in index.elements]
    assert ("Apply" in labels) is (variation in {"visible", "utf16"})
    assert "Later" not in labels and "🔵" * 126 not in labels
    assert len(index.elements) <= 64
    assert sum(len(label.encode("utf-16-le")) // 2 for label in labels) <= 8192
    if "Apply" in labels:
        assert index.elements[-1].rect == (760, 140, 80, 30)
        assert index.elements[-1].confidence == 0.9
