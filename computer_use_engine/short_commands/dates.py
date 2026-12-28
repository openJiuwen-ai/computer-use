# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Use a segmented editor's displayed separator for an unambiguous calendar date."""

import re
from datetime import date

from computer_use.errors import ComputerUseError
from computer_use.session.results import display_read_results

from .bindings import element_binding, target_snapshot

_YEAR_FIRST = re.compile(r"[0-9]{4}([./-])[0-9]{1,2}\1[0-9]{1,2}")


def _separator(text):
    if not isinstance(text, str) or not (match := _YEAR_FIRST.fullmatch(text)):
        return None
    separator = match[1]
    try:
        date(*map(int, text.split(separator)))
    except ValueError:
        return None
    return separator


def date_for_editor(element, value):
    """A complete date in a segmented spinner denotes the whole value, never a text fragment."""
    original = _separator(value)
    if not original:
        return None
    try:
        with display_read_results(lambda _: None):
            observation = element.read()
        target = element_binding(element)
        snapshot = target_snapshot(observation, target)
    except ComputerUseError:
        # Absence of optional format evidence cannot invalidate literal input.
        return None
    if snapshot is None:
        return None
    node = snapshot.capture.node_view(target.node, ("role", "control_value", "text")) or {}
    if node.get("role") != "spinner":
        return None
    displayed = (node.get("control_value") or {}).get("value") or (node.get("text") or {}).get("content")
    separator = _separator(displayed)
    return value.replace(original, separator) if separator else None
