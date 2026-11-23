# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Dispose of a paired-trial workbook, including a modal left by a failed trial."""

import re
from pathlib import Path
from tempfile import gettempdir
from time import monotonic, sleep

from computer_use_agent.compile.calc import document_matches


def _is_fixture(path):
    parent = path.parent
    name = r"(?:source|pair-[1-9][0-9]*)\.xlsx"
    if parent.name == "fixtures":
        return re.fullmatch(r"compile-[0-9a-f]{8}-" + name, path.name)
    return (
        parent.parent == Path(gettempdir()).resolve()
        and parent.name.startswith("cua-compile-benchmark-")
        and re.fullmatch(rf"compile-{re.escape(parent.name)}-{name}", path.name)
    )


def _workbook(computer, rows, path):
    matches = []
    for row in rows:
        if row.title == path.name:
            app = computer.app(row.app_id)
            if document_matches(app.read(window=row.window_ref, full=True).text, path):
                matches.append(row)
    if len(matches) == 1:
        return matches[0]
    if matches or any(row.title == path.name for row in rows):
        raise RuntimeError(f"Could not establish a unique document identity for {path.name}")
    return None


def _attached_button(app, row, owner):
    text = app.read(window=row.window_ref, full=True).text
    if not re.search(rf"^Window relation: [^\n]*\bparent={owner}(?:,|\s|$)", text, re.MULTILINE):
        return None
    if row.title == "Format Cells":
        return "Cancel"
    for label in ("Don't Save", "Don’t Save", "Discard Changes", "Discard"):
        if re.search(rf'\bbutton(?: \([^\n)]+\))?\s+"?{label}"?(?=,|\s*\||\s*$)', text, re.MULTILINE):
            return label
    return None


def close_fixture(computer, path):
    """Close the identified disposable workbook without persisting accidental edits."""
    path = Path(path).resolve()
    if not _is_fixture(path):
        raise ValueError(f"Not a generated Calc benchmark fixture: {path}")
    rows = computer.list_windows(app_name="LibreOffice").windows
    book = _workbook(computer, rows, path)
    if book is None:
        return
    app = computer.app(book.app_id)
    close_sent = False
    clicked = set()
    deadline = monotonic() + 8
    while monotonic() < deadline:
        owned = [row for row in rows if row.app_id == book.app_id]
        opened = any(row.window_ref == book.window_ref for row in owned)
        for row in owned:
            if row.window_ref == book.window_ref:
                continue
            button = _attached_button(app, row, book.window_ref)
            if button:
                action = (row.window_ref, button)
                if action not in clicked:
                    app.element([{"role": "button", "name": button}], window=row.window_ref, fresh=True).click()
                    clicked.add(action)
                break
        else:
            if not opened:
                return
            if not close_sent:
                app.close_window(book.window_ref)
                close_sent = True
        sleep(0.15)
        rows = computer.list_windows(app_name="LibreOffice").windows
    raise RuntimeError(f"Disposable fixture is still open: {path.name}")
