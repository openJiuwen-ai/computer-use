# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A provider may report exact cell coordinates but no row controls."""

import pytest
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value, value


def atspi_table(*, wrapped=False, viewport=True, conflict=False, change=None):
    raw = observation("linux")
    source = "linux.atspi"
    kind = "AtspiAccessible"

    def relation(name, targets):
        details = {"relation": True, "certainty": "confirmed", "state": "complete", "total": len(targets)}
        items = [value({"ref": token}, kind) for token in targets]
        return property_row(
            source,
            name,
            value({"items": items}, f"{kind}[]"),
            read={"complete": True, "details": [[k, value(v)] for k, v in details.items()]},
        )

    def add(token, role, name, parent, children=(), *, fields=None, edges=None):
        props = {"role": role, "name": name, **(fields or {})}
        raw["nodes"].append(
            {
                "id": token,
                "kind": "element",
                "source": source,
                "nativeType": kind,
                "properties": [
                    *(property_row(source, k, provider_value(v)) for k, v in props.items()),
                    relation("parent", [parent]),
                    relation("children", children),
                    *(relation(k, targets) for k, targets in (edges or {}).items()),
                    property_row("toolkit", "actions", provider_value([]), read={"complete": True}),
                ],
            }
        )

    raw["nodes"][0]["properties"].append(relation("children", ["table"]))
    rows = ["r0", "r1", "r2"]
    titles = ["item", "amount"]
    cells = [[f"{row}-item", f"{row}-amount"] for row in rows]
    # Unordered cells and headers prevent ordinal guesses.
    order = rows if wrapped else [*cells[1], *cells[0], *cells[2]]
    add(
        "table",
        "table",
        "Orders",
        "root",
        ["amount", "item", *order],
        fields={"Table.nRows": 3, "Table.nColumns": 2},
        edges={"Selection.selectedChildren": ["r1-item"]},
    )
    for heading in titles:
        add(heading, "table column header", heading.title(), "table")
    for i, pair in enumerate((("Orchid", "17"), ("Cedar", "23"), ("Maple", "31"))):
        if wrapped:
            add(rows[i], "table row", f"Record {i}", "table", cells[i])
        for j, text in enumerate(pair):
            name = "Order number" if i == 0 and j == 0 else text
            actual = change if change is not None and i == 1 and j == 1 else text
            fields = {
                **({"visible": True, "showing": True} if viewport else {}),
                "selected": i == 1 and j == 0,
                "Text.text": actual,
                "Text.characterCount": len(actual),
                "Text.caretOffset": -1,
                "readOnly": True,
                "TableCell.rowColumnSpan": {"row": i, "column": j, "rowSpan": 1, "columnSpan": 1},
            }
            column = 0 if conflict and i == 0 else j
            edges = {"TableCell.table": ["table"], "TableCell.columnHeaderCells": [titles[column]]}
            add(cells[i][j], "table cell", name, rows[i] if wrapped else "table", fields=fields, edges=edges)
    return raw


def visible(pair):
    return render_document(pair[1], public_api=True)


@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.parametrize("viewport", [False, True])
def test_coordinates_and_column_names_survive_missing_visibility(native_read, wrapped, viewport):
    pair = document(native_read, atspi_table(wrapped=wrapped, viewport=viewport))
    content = visible(pair)
    assert "Presentation fallback" not in content
    assert "Visible records" not in content
    headings = next(line for line in content.splitlines() if "Records" in line and " | " in line)
    snapshot, doc = pair
    item = f"Item [element {snapshot.aliases['item']}]"
    amount = f"Amount [element {snapshot.aliases['amount']}]"
    assert headings.index(item) < headings.index(amount)
    row = next(line for line in content.splitlines() if "Cedar" in line)
    assert "selected" in row
    if wrapped:
        assert row.lstrip().startswith(f"Item: {snapshot.aliases['r1-item']} ")
        cells = content.splitlines()
        value = cells[cells.index(row) + 1]
        assert value.lstrip().startswith(f"Amount: {snapshot.aliases['r1-amount']} ") and "23" in value
    else:
        assert "23" in row
    assert "Order number" in content and "Orchid" in content
    assert "Column:" not in row
    if not wrapped:
        assert "Row 2:" in row and "Row:" not in row
        assert "r1" not in snapshot.aliases
        assert row.count("Cedar") == 1
    for key in ("r1-item", "r1-amount"):
        assert snapshot.aliases[key] in doc.parts[0].prepared.refs


def test_one_conflicting_column_keeps_the_other_heading_and_both_controls(native_read):
    pair = document(native_read, atspi_table(conflict=True))
    content = visible(pair)
    header = next(line for line in content.splitlines() if "Records:" in line)
    assert "Item [element" in header and "Amount [element" not in header and "Column 2" in header
    assert "Amount" in content and "Cedar" in content and "23" in content


def test_a_text_value_change_retains_the_different_accessible_name(native_read):
    before = document(native_read, atspi_table())
    after = document(native_read, atspi_table(change="24"))
    row = next(line for line in visible(after).splitlines() if "Cedar" in line)
    assert "23" in row and "Value: 24" in row
    assert "24" in delta(before, after)


@pytest.mark.parametrize("reported", [None, [], ["root"], ["table"]])
def test_each_flat_cell_must_respect_its_reported_table(native_read, reported):
    raw = atspi_table()
    props = next(node["properties"] for node in raw["nodes"] if node["id"] == "r1-amount")
    edge = next(prop for prop in props if prop["key"][-1] == "TableCell.table")
    if reported is None:
        props.remove(edge)
    else:
        members = [value({"ref": token}, "AtspiAccessible") for token in reported]
        edge["value"] = value({"items": members}, "AtspiAccessible[]")
        edge["read"]["details"] = [[k, value(len(reported)) if k == "total" else v] for k, v in edge["read"]["details"]]
    pair = document(native_read, raw)
    content = visible(pair)
    assert "Presentation fallback" not in content
    lines = content.splitlines()
    row = next(line for line in lines if "Cedar" in line)
    assert ("23" in row) == (reported is None or reported == ["table"])
    assert any("Orchid" in line and "17" in line for line in lines)
    assert any("Maple" in line and "31" in line for line in lines)
    assert "23" in content and pair[0].aliases["r1-amount"] in pair[1].parts[0].prepared.refs
