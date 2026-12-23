# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Show an SDK example when the observed AX tree suggests record actions."""


def _repeated_buttons(text):
    """Use distinct numeric references only as a hint, never as click targets."""
    groups = {}
    for line in text.splitlines():
        ref, role, value = line.strip().partition(" button ")
        if not role or len(ref) > 10 or not ref.isascii() or not ref.isdecimal():
            continue
        if value.startswith("("):
            value = value.partition(") ")[2]
        name = value.partition(", Value:")[0].partition(", Actions:")[0].strip()
        if name:
            groups.setdefault(name, {})[ref] = None
    return [", ".join(list(refs)[:4]) for refs in groups.values() if len(refs) > 1][:3]


def guidance(text):
    """Suggest an existing method without copying screen text or selecting a record."""
    if "AX: collected" not in text:
        return ""
    pending = any("button (disabled" in line and " | " in line for line in text.splitlines())
    fields = text.count(" text ") + text.count(" link ") + text.count(" 链接 ")
    groups = _repeated_buttons(text) if fields >= 2 else []
    if not pending and not groups:
        return ""
    cue = "Repeated button refs by caption: " + " / ".join(groups) + ". " if groups else ""
    return (
        "SDK hint: " + cue +
        "For a requested action on ONE named record, use its row button directly in computer_use: "
        "app.click_when_ready(window=window_ref, labels=[field_text], button=caption). "
        "Use the exact unique name (even a link in a nested group) without opening it. "
        "Add stable fields if necessary. Keep button caption and status OUT of labels. "
        "For standalone controls use app.element(...).click(). Check the returned observation "
        "for a confirmation or effect. Never repeat a dispatched action."
    )
