# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Show an SDK example when the observed AX tree suggests record actions."""

import re


def _repeated_buttons(text):
    """Use distinct numeric references only as a hint, never as click targets."""
    groups = {}
    for line in text.splitlines():
        ref, role, value = line.strip().partition(" button ")
        if not role or len(ref) > 10:
            continue
        if not ref.isascii() or not ref.isdecimal():
            continue
        if value.startswith("("):
            value = value.partition(") ")[2]
        name = value.partition(", Value:")[0].partition(", Actions:")[0].strip()
        if name:
            groups.setdefault(name, {})[ref] = None
    return [", ".join(list(refs)[:4]) for refs in groups.values() if len(refs) > 1][:3]


def _cell_refs(lines, indent, members):
    """Read only direct cells listed in this compact row, without their contents."""
    fields, buttons = [], []
    active = False
    for line in lines:
        value = line.lstrip()
        depth = len(line) - len(value)
        if depth <= indent:
            break
        if depth == indent + 1 and value.startswith("Within cell "):
            active = value.removeprefix("Within cell ").removesuffix(":") in members
            continue
        # A cell's direct value is either level with its marker or indented
        # one step below. Ignore deeper descendants and unrelated siblings.
        if not active or depth > indent + 2:
            active = False
            continue
        active = False
        item = re.match(r"([0-9]{1,10}) (button|text|link|链接) ", value)
        if item:
            refs = buttons if item[2] == "button" else fields
            refs.append(item[1])
    if fields and len(buttons) == 1:
        return ", ".join(fields[:4]) + " -> " + buttons[0]
    return ""


def _compact_rows(text):
    """Bound the model hint to four rows. The SDK always validates the native tree."""
    pairs = []
    lines = text.splitlines()
    for pos, line in enumerate(lines):
        if " Row: " not in line or " | " not in line:
            continue
        cells = set(re.findall(r" \| ([0-9]{1,10}) ", line))
        indent = len(line) - len(line.lstrip())
        pair = _cell_refs(lines[pos + 1:pos + 65], indent, cells)
        if pair:
            pairs.append(pair)
        if len(pairs) == 4:
            break
    return "Same row (field refs -> button ref): " + " / ".join(pairs) + ". " if pairs else ""


def guidance(text):
    """Suggest an existing method without copying screen text or selecting a record."""
    if "AX: collected" not in text:
        return ""
    pending = any("button (disabled" in line and " | " in line for line in text.splitlines())
    fields = text.count(" text ") + text.count(" link ") + text.count(" 链接 ")
    groups = _repeated_buttons(text) if fields >= 2 else []
    if not pending and not groups:
        return ""
    cue = _compact_rows(text)
    if not cue and groups:
        cue = "Repeated button refs by caption: " + " / ".join(groups) + ". "
    return (
        f"SDK hint: {cue}"
        "For a requested action on ONE named record, use its row button directly in computer_use: "
        "result = app.click_when_ready(window=window_ref, labels=[field_text], button=caption). "
        "Use ONLY the exact record name if unique, even a link. Do not open it. "
        "Use texts from that row. Exclude headings, status, reference numbers and button caption. "
        "Read result.status and result.observation directly. Check for a confirmation or effect. "
        "Never repeat a dispatched action. For standalone controls use app.element(...).click()."
    )
