# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Independent, read-only verification of saved XLSX cell values and formulas."""

import ast
import re
from pathlib import Path

from .artifact import canonical


def _row(value, end):
    if isinstance(value, str) and (match := re.fullmatch(r"end([+-][0-9]{1,7})?", value)):
        value = end + int(match[1] or 0)
    if type(value) is not int or not 1 <= value <= 1048576:
        raise ValueError("Use a worksheet row number or end with an optional signed offset")
    return value


def verification(step):
    from openpyxl.utils.cell import column_index_from_string

    fields = {"op", "path", "sheet", "end_row", "rows", "mode"}
    if set(step) - fields or step.get("mode", "ensure") != "ensure":
        raise ValueError("Unknown workbook verification option")
    path = Path(step["path"])
    if not path.is_absolute() or path.suffix.casefold() != ".xlsx":
        raise ValueError("Workbook verification requires an absolute XLSX path")
    if not isinstance(step.get("sheet"), str) or not 1 <= len(step["sheet"]) <= 31:
        raise ValueError("Specify the saved worksheet name")
    end = step.get("end_row")
    if type(end) is not int or not 1 <= end <= 1048576:
        raise ValueError("Specify the numeric end_row for the saved range")
    if not isinstance(step.get("rows"), list) or not step["rows"]:
        raise ValueError("Specify the worksheet rows and expected cells")
    cells = {}
    for group in step["rows"]:
        if not isinstance(group, dict) or set(group) - {"first", "last", "cells"}:
            raise ValueError("Each row group specifies first, optional last and cells")
        first, last = _row(group.get("first"), end), _row(group.get("last", group.get("first")), end)
        columns = group.get("cells")
        if (
            not isinstance(columns, dict)
            or not columns
            or last < first
            or len(cells) + (last - first + 1) * len(columns) > 4096
        ):
            raise ValueError("Workbook verification supports 1–4096 requested cells")
        for column, template in columns.items():
            if not re.fullmatch(r"[A-Z]{1,3}", column) or column_index_from_string(column) > 16384:
                raise ValueError("Specify Excel column letters for each expected cell")
            if template is not None and type(template) not in (str, bool, int, float):
                raise ValueError("Expected worksheet values must be scalar")
            for row in range(first, last + 1):
                value = (
                    template.replace("{row}", str(row)).replace("{end}", str(end))
                    if isinstance(template, str)
                    else template
                )
                key = f"{column}{row}"
                if key in cells and cells[key] != value:
                    raise ValueError(f"Conflicting worksheet expectations for {key}")
                cells[key] = value
    return {
        "op": "read_workbook",
        "path": str(path),
        "sheet": step["sheet"],
        "cells": cells,
        **({"mode": "ensure"} if "mode" in step else {}),
    }


def read(step):
    from openpyxl import load_workbook

    # A normal-mode read parses the sheet once and visits sparse target cells by address.
    book = load_workbook(step["path"], data_only=False, keep_links=False)
    try:
        sheet = book[step["sheet"]]
        values = {}
        for key, expected in step["cells"].items():
            cell = sheet[key]
            formula = isinstance(expected, str) and expected.startswith("=")
            if (formula and cell.data_type != "f") or type(cell.value) not in (str, bool, int, float, type(None)):
                values[key] = {"cell_type": cell.data_type}
            else:
                values[key] = cell.value
        return canonical(values)
    finally:
        book.close()


def recorded(step, code, text):
    """Accept the source's printed address/value pairs only for a read of the same file and sheet."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, RecursionError):
        return False
    literals, books, sheets = {}, set(), set()

    def literal(node):
        return (
            node.value
            if isinstance(node, ast.Constant)
            else literals.get(node.id)
            if isinstance(node, ast.Name)
            else None
        )

    separators = set()
    for node in sorted(ast.walk(tree), key=lambda n: getattr(n, "lineno", 0)):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name, value = node.targets[0].id, node.value
            literals[name] = literal(value)
            books.discard(name)
            sheets.discard(name)
            if (
                isinstance(value, ast.Call)
                and getattr(value.func, "attr", getattr(value.func, "id", "")) == "load_workbook"
            ):
                file = (
                    value.args[0]
                    if value.args
                    else next((k.value for k in value.keywords if k.arg == "filename"), None)
                )
                if literal(file) == step["path"]:
                    books.add(name)
            if (
                isinstance(value, ast.Subscript)
                and isinstance(value.value, ast.Name)
                and value.value.id in books
                and literal(value.slice) == step["sheet"]
            ):
                sheets.add(name)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "print"
            and len(node.args) >= 2
            and not node.keywords
        ):
            address, *markers, value = node.args
            if not all(isinstance(part, ast.Constant) and isinstance(part.value, str) for part in markers):
                continue
            if (
                isinstance(value, ast.Call)
                and isinstance(value.func, ast.Name)
                and value.func.id == "repr"
                and len(value.args) == 1
            ):
                value = value.args[0]
            if isinstance(value, ast.Attribute) and value.attr == "value" and isinstance(value.value, ast.Subscript):
                cell = value.value
                if (
                    isinstance(cell.value, ast.Name)
                    and cell.value.id in sheets
                    and ast.dump(cell.slice) == ast.dump(address)
                ):
                    separators.add(" ".join(["", *(part.value for part in markers), ""]))
    if not separators:
        return False
    separator = "|".join(re.escape(part) for part in sorted(separators, key=len, reverse=True))
    address_value = re.compile(rf"([A-Z]{{1,3}}[1-9][0-9]*)(?:{separator})(.+)")
    found = {}
    for line in text.splitlines():
        match = address_value.fullmatch(line.strip())
        if match and match[1] in step["cells"]:
            try:
                found[match[1]] = ast.literal_eval(match[2])
            except (ValueError, SyntaxError):
                return False
    return canonical(found) == canonical(step["cells"])
