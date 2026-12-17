# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Logical and spatial records must keep the real row, column and member identities."""

import pytest
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def grid(*, indexed, amount="23", scale=1, offset=0, missing_roles=False):
    raw = observation("windows")
    source = "windows.uia"

    def add(key, parent, role, name, x, y, w, *, children=(), extra=(), fields=None, action=None):
        props = {
            "Name": name,
            "BoundingRectangle": {
                "x": offset + x * scale,
                "y": offset + y * scale,
                "width": w * scale,
                "height": 25 * scale,
            },
            **({"ControlType": f"ControlType.{role}"} if role else {}),
            **(fields or {}),
        }
        raw["nodes"].append(
            {
                "id": key,
                "source": source,
                "nativeType": "IUIAutomationElement",
                "kind": "element",
                "properties": [
                    *(property_row(source, k, provider_value(v)) for k, v in props.items()),
                    uia_relation("RawViewParent", [parent]),
                    uia_relation("RawViewChildren", children),
                    property_row(
                        "toolkit",
                        "actions",
                        provider_value([{"name": action}] if action else []),
                        read={"complete": True},
                    ),
                    *extra,
                ],
            }
        )

    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["table"]))
    headers = ["item", "amount"]
    add(
        "table",
        "root",
        "DataGrid" if indexed else "Table",
        "Orders",
        0,
        0,
        220,
        children=["titles", "r0", "r1", "r2"],
        fields={"Grid.RowCount": 3, "Grid.ColumnCount": 2} if indexed else None,
        extra=[
            uia_relation("Table.ColumnHeaders", headers),
            property_row(source, "TableItem.ColumnHeaderItems", None, state="unsupported"),
        ]
        if indexed
        else [],
    )
    add("titles", "table", "Header" if indexed else None, "Titles", 0, 0, 200, children=headers)
    for col, label in enumerate(headers):
        add(
            label,
            "titles",
            "HeaderItem" if indexed else "Header",
            label.title(),
            col * 100,
            0,
            100,
            action="Invoke.Invoke",
        )
    for i, pair in enumerate((("Orchid", "17"), ("Cedar", amount), ("Maple", "31"))):
        row = f"r{i}"
        y = 25 + i * 25
        children = [f"{row}c0", f"{row}c1"]
        if indexed:
            children += [f"more{i}"]
        add(
            row,
            "table",
            "DataItem" if indexed else None,
            f"Record {i}",
            0,
            y,
            220,
            children=children,
            action="SelectionItem.Select" if indexed else None,
        )
        for col, text in enumerate(pair):
            if indexed:
                add(
                    children[col],
                    row,
                    "Custom",
                    text,
                    100 * col,
                    y,
                    100,
                    fields={
                        "GridItem.Row": i,
                        "GridItem.Column": col,
                        "GridItem.RowSpan": 1,
                        "GridItem.ColumnSpan": 1,
                        "Value.IsReadOnly": True,
                        "Value.Value": text,
                    },
                    extra=[
                        uia_relation("GridItem.ContainingGrid", ["table"]),
                        property_row(source, "Table.ColumnHeaders", None, state="unsupported"),
                        uia_relation("TableItem.ColumnHeaderItems", [headers[col]]),
                    ],
                )
            else:
                add(
                    children[col],
                    row,
                    None if missing_roles else "ListItem",
                    f"{headers[col]} {i}",
                    col * 100,
                    y,
                    100,
                    fields={"Value.Value": text},
                )
        if indexed:
            add(f"more{i}", row, "Button", f"Details {i}", 200, y, 20, action="Invoke.Invoke")
    return raw


def body(pair):
    return render_document(pair[1], public_api=True)


def assert_records(pair):
    snapshot, _ = pair
    content = body(pair)
    assert "Presentation fallback" not in content
    heading = next(line for line in content.splitlines() if "Item [element" in line and "Amount [element" in line)
    assert f"Item [element {snapshot.aliases['item']}]" in heading
    assert f"Amount [element {snapshot.aliases['amount']}]" in heading
    assert_named_row(pair, 1, "Cedar", "23")


def assert_named_row(pair, i, name, expected_amount):
    snapshot, _ = pair
    lines = body(pair).splitlines()
    n = next(j for j, line in enumerate(lines) if name in line)
    row = f"r{i}"
    for token, line, prefix in (
        (row, lines[n - 1], ""),
        (f"{row}c0", lines[n], "Item: "),
        (f"{row}c1", lines[n + 1], "Amount: "),
    ):
        ref = snapshot.aliases[token]
        assert line.lstrip().startswith(prefix + ref + " ")
        assert snapshot.refs[ref] == token
    assert expected_amount in lines[n + 1]
    assert lines[n].count("\t") == lines[n + 1].count("\t") == lines[n - 1].count("\t") + 1


def test_indexed_cells_retain_independent_template_actions(native_read):
    pair = document(native_read, grid(indexed=True))
    assert_records(pair)
    lines = body(pair).splitlines()
    for i in range(3):
        ref = pair[0].aliases[f"more{i}"]
        actions = [line for line in lines if line.lstrip().startswith(f"{ref} button")]
        assert len(actions) == 1 and f"Details {i}" in actions[0] and "Invoke.Invoke" in actions[0]


@pytest.mark.parametrize("scale,offset,missing_roles", [(1, 0, False), (1.5, -650, True)])
def test_aligned_columns_do_not_require_indexed_cells(native_read, scale, offset, missing_roles):
    data = grid(indexed=False, scale=scale, offset=offset, missing_roles=missing_roles)
    pair = document(native_read, data)
    assert_records(pair)
    assert "Table rows:" not in body(pair) and "Table columns:" not in body(pair)
    assert "unchanged" in delta(pair, document(native_read, data))


def properties(data, key):
    return next(node["properties"] for node in data["nodes"] if node["id"] == key)


def replace(data, key, prop):
    props = properties(data, key)
    index = next((i for i, previous in enumerate(props) if previous["key"] == prop["key"]), len(props))
    props[index : index + 1] = [prop]


def field(data, key, name, value):
    replace(data, key, property_row("windows.uia", name, provider_value(value)))


@pytest.mark.parametrize("indexed", [False, True])
def test_changed_amount_retains_its_record_and_column(native_read, indexed):
    before = document(native_read, grid(indexed=indexed))
    after = document(native_read, grid(indexed=indexed, amount="29"))
    change = delta(before, after)
    lines = change.splitlines()
    assert lines[0] == "Tree: diff"
    heading = next(i for i, line in enumerate(lines) if "Amount" in line)
    assert after[0].aliases["r1"] in lines[heading + 1] and "Record 1" in lines[heading + 1]
    assert "Cedar" in lines[heading + 2] and "29" in lines[heading + 3]
    assert "Orchid" not in change and "Maple" not in change
    assert after[0].aliases["r1c1"] in change


@pytest.mark.parametrize("reason", ["floating", "untyped", "empty_members", "conflicting_members", "overlap"])
def test_a_header_band_needs_agreeing_roles_membership_and_geometry(native_read, reason):
    data = grid(indexed=False)
    if reason == "floating":
        field(data, "titles", "BoundingRectangle", {"x": 0, "y": 25, "width": 200, "height": 25})
        for i, key in enumerate(("item", "amount")):
            field(data, key, "BoundingRectangle", {"x": 100 * i, "y": 25, "width": 100, "height": 25})
    if reason == "untyped":
        field(data, "amount", "ControlType", "ControlType.Button")
    if reason == "empty_members":
        replace(data, "table", uia_relation("Table.ColumnHeaders", []))
    if reason == "conflicting_members":
        replace(data, "table", uia_relation("Table.ColumnHeaders", ["amount", "item"]))
    if reason == "overlap":
        field(data, "amount", "BoundingRectangle", {"x": 40, "y": 0, "width": 100, "height": 25})
    pair = document(native_read, data)
    rendered = body(pair)
    assert "Presentation fallback" not in rendered
    assert "Item [element" not in rendered
    assert "Cedar" in rendered and "23" in rendered
    assert rendered.count("Invoke.Invoke") == 2


@pytest.mark.parametrize("reason", ["missing", "wrong_parent", "wrong_header", "misaligned", "multiline"])
def test_one_unmeasurable_record_does_not_take_other_rows_with_it(native_read, reason):
    data = grid(indexed=False)
    if reason == "missing":
        replace(data, "r1", uia_relation("RawViewChildren", ["r1c0"]))
        data["nodes"] = [n for n in data["nodes"] if n["id"] != "r1c1"]
    if reason == "wrong_parent":
        replace(data, "r1c1", uia_relation("RawViewParent", ["r0"]))
    if reason == "wrong_header":
        replace(data, "r1c1", uia_relation("TableItem.ColumnHeaderItems", ["item"]))
    if reason == "misaligned":
        field(data, "r1c1", "BoundingRectangle", {"x": 40, "y": 50, "width": 100, "height": 25})
    if reason == "multiline":
        field(data, "r1c1", "Value.Value", "23\nadjusted")
    snapshot, doc = document(native_read, data)
    rendered = body((snapshot, doc))
    assert "Presentation fallback" not in rendered
    assert "Amount [element" in rendered
    assert_named_row((snapshot, doc), 0, "Orchid", "17")
    assert_named_row((snapshot, doc), 2, "Maple", "31")
    assert "Cedar" in rendered and snapshot.aliases["r1c0"] in doc.parts[0].prepared.refs
    assert not any("Cedar" in line and ("Item:" in line or " | " in line) for line in rendered.splitlines())


def test_undelivered_parent_id_does_not_create_an_executable_alias(native_read):
    data = grid(indexed=False)
    for key in ["titles", "r0", "r1", "r2", "item", "amount", "r1c0", "r1c1"]:
        replace(data, key, uia_relation("RawViewParent", ["stub"]))
    data["nodes"].append(
        {
            "id": "stub",
            "kind": "element",
            "source": "windows.uia",
            "nativeType": "IUIAutomationElement",
            "properties": [],
        }
    )
    pair = document(native_read, data)
    assert_records(pair)
    snapshot, doc = pair
    assert snapshot.aliases.get("stub") not in doc.parts[0].prepared.refs
    assert snapshot.capture.node_view("r1")["relations"]["parent"]["targets"] == ["stub"]


def test_row_position_and_passive_caption_are_shown_once(native_read):
    data = grid(indexed=True)
    replace(data, "r1c0", uia_relation("RawViewChildren", ["label"]))
    data["nodes"].append(
        {
            "id": "label",
            "kind": "element",
            "source": "windows.uia",
            "nativeType": "IUIAutomationElement",
            "properties": [
                property_row("windows.uia", "Name", provider_value("Cedar")),
                property_row("windows.uia", "ControlType", provider_value("ControlType.Text")),
                uia_relation("RawViewParent", ["r1c0"]),
                uia_relation("RawViewChildren", []),
                property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
            ],
        }
    )
    pair = document(native_read, data)
    assert_records(pair)
    rendered = body(pair)
    assert rendered.count("Cedar") == 1
    assert rendered.count("Row: 2") == 1
    assert pair[0].aliases["label"] in pair[1].parts[0].prepared.refs


def test_a_conflicting_indexed_row_expands_only_its_own_branch(native_read):
    data = grid(indexed=True)
    replace(data, "r1c1", uia_relation("GridItem.ContainingGrid", ["root"]))
    pair = document(native_read, data)
    rendered = body(pair)
    assert "Presentation fallback" not in rendered
    assert "Amount [element" in rendered
    assert_named_row(pair, 0, "Orchid", "17")
    assert_named_row(pair, 2, "Maple", "31")
    assert "Cedar" in rendered and "23" in rendered and "Details 1" in rendered


def test_captured_rows_do_not_claim_a_complete_table(native_read):
    data = grid(indexed=True)
    field(data, "table", "Grid.RowCount", 80)
    pair = document(native_read, data)
    assert_records(pair)
    assert "3 of 80" in body(pair)


@pytest.mark.parametrize("owner", ["stub", "root", "table"])
def test_unconfirmed_visual_grid_cannot_break_native_observation(native_read, owner):
    # A visual row must have one native partition. A missing or competing
    # parent may prevent layout, but every button remains independently visible.
    data = grid(indexed=False)
    buttons = ["r0c0", "r0c1", "r1c0", "r1c1"]
    data["nodes"] = [node for node in data["nodes"] if node["id"] in ("root", "table", *buttons)]
    data["nodes"].append(
        {
            "id": "stub",
            "kind": "element",
            "source": "windows.uia",
            "nativeType": "IUIAutomationElement",
            "properties": [],
        }
    )
    for key in buttons:
        field(data, key, "ControlType", "ControlType.Button")
        replace(data, key, uia_relation("RawViewParent", [owner]))
        replace(
            data,
            key,
            property_row("toolkit", "actions", provider_value([{"name": "Invoke.Invoke"}]), read={"complete": True}),
        )
    replace(data, "table", uia_relation("RawViewChildren", buttons))
    pair = document(native_read, data)
    rendered = body(pair)
    assert "Presentation fallback" not in rendered
    for key in buttons:
        assert pair[0].aliases[key] in pair[1].parts[0].prepared.refs
    assert rendered.count("Invoke.Invoke") == 4


def test_exact_coordinate_names_can_be_factored_but_exceptions_stay_local(native_read):
    data = grid(indexed=False)
    for i in range(3):
        for col, label in enumerate(("Item", "Amount")):
            field(data, f"r{i}c{col}", "Name", f"{label} Record {i}")
    pair = document(native_read, data)
    assert_records(pair)
    assert "cell names = column + row" in body(pair)
    assert "Item Record 1" not in body(pair) and "Amount Record 1" not in body(pair)
    field(data, "r1c1", "Name", "Amount Record 1 pending")
    changed = document(native_read, data)
    assert "Amount Record 1 pending" in body(changed)
    assert "pending" in delta(pair, changed)


@pytest.mark.parametrize("reason", ["missing", "out_of_bounds", "collision", "misbound"])
def test_uncertain_cell_placement_keeps_other_complete_indexed_records(native_read, reason):
    data = grid(indexed=True)
    if reason == "missing":
        replace(data, "r1", uia_relation("RawViewChildren", ["r1c0", "more1"]))
        data["nodes"] = [node for node in data["nodes"] if node["id"] != "r1c1"]
    if reason == "out_of_bounds":
        field(data, "r1c1", "GridItem.Column", 2)
    if reason == "collision":
        field(data, "r1c1", "GridItem.Column", 0)
    if reason == "misbound":
        replace(data, "r1c1", uia_relation("RawViewParent", ["r2"]))
    pair = document(native_read, data)
    content = body(pair)
    assert "Presentation fallback" not in content
    assert "Amount [element" in content and "Details 1" in content and "Cedar" in content
    assert_named_row(pair, 0, "Orchid", "17")
    assert_named_row(pair, 2, "Maple", "31")


@pytest.mark.parametrize("role", ["Table", "DataGrid"])
def test_native_cell_membership_does_not_require_the_wrapper_to_be_a_data_item(native_read, role):
    data = grid(indexed=True)
    field(data, "table", "ControlType", f"ControlType.{role}")
    for i in range(3):
        replace(data, f"r{i}", property_row("windows.uia", "ControlType", None, state="unsupported"))
    pair = document(native_read, data)
    assert_records(pair)
    assert body(pair).count("SelectionItem.Select") == 3


def test_separate_regions_must_not_borrow_remote_column_labels(native_read):
    data = grid(indexed=False)
    for i in range(3):
        for suffix, x, w in [("", 0, 200), ("c0", 0, 100), ("c1", 100, 100)]:
            field(data, f"r{i}{suffix}", "BoundingRectangle", {"x": x, "y": 1000 + i * 25, "width": w, "height": 25})
    rendered = body(document(native_read, data))
    assert "Presentation fallback" not in rendered and "Item [element" not in rendered
    assert "Cedar" in rendered and "23" in rendered


@pytest.mark.parametrize("conflict", ["position", "owner", None])
@pytest.mark.parametrize("table_declaration", [True, False])
def test_header_and_cell_must_agree_on_column_and_table(native_read, conflict, table_declaration):
    data = grid(indexed=True)
    if not table_declaration:
        replace(data, "table", property_row("windows.uia", "Table.ColumnHeaders", None, state="unsupported"))
    field(data, "amount", "GridItem.Column", 0 if conflict == "position" else 1)
    owner = "root" if conflict == "owner" else "table"
    replace(data, "amount", uia_relation("GridItem.ContainingGrid", [owner]))
    pair = document(native_read, data)
    content = body(pair)
    assert "Presentation fallback" not in content
    heading = next(line for line in content.splitlines() if "Records:" in line)
    assert "Item [element" in heading
    if conflict:
        assert "Amount" not in heading and "Column 2" in heading
    else:
        assert "Amount [element" in heading
    assert "Cedar" in content and "23" in content
    header = pair[0].aliases["amount"]
    assert f"{header} header item Amount, Secondary Actions: Invoke.Invoke" in content


def test_foreign_header_leaves_the_other_measured_column_intact(native_read):
    data = grid(indexed=False)
    replace(data, "amount", uia_relation("GridItem.ContainingGrid", ["root"]))
    pair = document(native_read, data)
    content = body(pair)
    heading = next(line for line in content.splitlines() if "Captured records" in line)
    assert "Item [element" in heading and "Amount" not in heading
    assert f"{pair[0].aliases['amount']} container Amount, Secondary Actions: Invoke.Invoke" in content
    assert any("Cedar" in line and "23" in line for line in content.splitlines())


@pytest.mark.parametrize("indexed", [True, False])
def test_each_cell_of_a_named_record_carries_its_own_column_and_target(native_read, indexed):
    pair = document(native_read, grid(indexed=indexed))
    for i, (name, amount) in enumerate((("Orchid", "17"), ("Cedar", "23"), ("Maple", "31"))):
        assert_named_row(pair, i, name, amount)


@pytest.mark.parametrize("indexed", [True, False])
def test_a_named_cell_update_delivers_unchanged_siblings_as_context(native_read, indexed):
    before = document(native_read, grid(indexed=indexed))
    changed = grid(indexed=indexed, amount="29")
    after = document(native_read, changed)
    lines = delta(before, after).splitlines()
    assert lines[0] == "Tree: diff"
    assert any(line.startswith(" ") and "Item:" in line and "Cedar" in line for line in lines)
    assert any(line.startswith("~") and "Amount:" in line and "29" in line for line in lines)
    assert not any("Orchid" in line or "Maple" in line for line in lines)
    field(changed, "r1c0", "Value.Value", "Lime")
    reverse = delta(after, document(native_read, changed)).splitlines()
    assert any(line.startswith("~") and "Item:" in line and "Lime" in line for line in reverse)
    assert any(line.startswith(" ") and "Amount:" in line and "29" in line for line in reverse)


@pytest.mark.parametrize("label", ["Item", " ", "word " * 40])
def test_ambiguous_or_verbose_columns_keep_a_single_positional_record(native_read, label):
    data = grid(indexed=True)
    field(data, "amount", "Name", label)
    pair = document(native_read, data)
    line = next(line for line in body(pair).splitlines() if "Cedar" in line)
    assert "23" in line and line.count(" | ") == 2
    assert all(pair[0].aliases[token] in line for token in ("r1", "r1c0", "r1c1"))


@pytest.mark.parametrize("title", ["Price:", "16 button", "Short | Long", "X: Y"])
def test_a_title_cannot_be_mistaken_for_a_field_or_element_number(native_read, title):
    data = grid(indexed=True)
    field(data, "item", "Name", title)
    pair = document(native_read, data)
    line = next(line for line in body(pair).splitlines() if "Cedar" in line)
    ref = pair[0].aliases["r1c0"]
    assert line.strip().startswith(f'"{title}": {ref} ')


def test_neighboring_record_edits_deliver_each_bound_field_once(native_read):
    raw = grid(indexed=True)
    before = document(native_read, raw)
    field(raw, "r0c1", "Value.Value", "55")
    field(raw, "r1c0", "Value.Value", "Lime")
    change = delta(before, document(native_read, raw))
    assert change.count("Orchid") == change.count("Cedar") == 1 and "Maple" not in change
    assert change.count("Amount: ") == change.count("Item: ") == 2
    assert change.index("Orchid") < change.index("55") < change.index("Lime") < change.index('"23"')
    assert [line[0] for line in change.splitlines() if "Amount: " in line or "Item: " in line] == [" ", "~", "~", " "]
