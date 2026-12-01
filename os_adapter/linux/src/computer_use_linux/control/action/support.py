# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.


def equivalent_action(kind, role, names):
    """Identify a provider action with the requested click/menu semantics."""
    toggles = ("toggle button", "check box", "radio button")
    buttons = (
        "push button",
        "button",
        "push button menu",
        "menu item",
        "check menu item",
        "radio menu item",
        "link",
        "page tab",
    )
    if kind == "openMenu":
        order = ("showmenu", "show menu")
    elif role in toggles:
        order = ("click", "press", "toggle", "activate")
    elif role in buttons:
        order = ("click", "press", "activate")
    elif role == "combo box":
        order = ("click", "press")
    elif kind == "click":
        # AT-SPI exposes an explicit machine-readable interaction name on any role.
        order = ("click",)
    else:
        return None
    for candidate in order:
        matches = [name for name in names if name.casefold() == candidate]
        if matches:
            return matches[0] if len(matches) == 1 else None
    return None


def action_matches(catalogue, selected, *, match_by="name"):
    """Exact native identity, including description when it was observed.

    Names may be duplicated by a provider. A description request must be unique
    across the whole catalogue, including actions with different names. Missing
    or truncated descriptions cannot be assumed to differ from the request.
    """
    if catalogue["state"] != "complete":
        return []
    if match_by == "description":
        for item in catalogue["items"]:
            status = item.get("descriptionStatus", {}).get("state")
            if status == "absent":
                continue
            if status is not None or "description" not in item:
                return []
        matches = [i for i, item in enumerate(catalogue["items"]) if item.get("description") == selected["description"]]
        if len(matches) == 1 and catalogue["items"][matches[0]]["name"] != selected["name"]:
            return []  # A retained description must not silently bind a different action.
        return matches
    matches = [(i, a) for i, a in enumerate(catalogue["items"]) if a["name"] == selected["name"]]
    if "description" in selected:
        if any(a.get("descriptionStatus", {}).get("state") not in (None, "absent") for _, a in matches):
            return []
        matches = [(i, a) for i, a in matches if a.get("description") == selected["description"]]
    return [i for i, _ in matches]
