# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Interpret specific version-six driver contracts that predate native intent evidence."""

import re

_DATETIME_LITERAL = re.compile(
    r"(?:[0-9]{1,4}([/.-])[0-9]{1,2}\1[0-9]{1,4}"
    r"(?: [0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)?"
    r"|[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)"
)


def legacy_text_route(platform, intent, facts, primitive):
    """Recover the guarantees conveyed by legacy declarations at their adapter boundary."""
    role, unit = facts.get("nativeRole"), primitive["unit"]
    cell_insertion = platform == "macos" and role == "AXCell" and (intent["kind"] == "insert")
    if cell_insertion and unit == "prepare_receiver":
        return "prepareOriginalEditor" if primitive["channel"] == "editor" else None
    if platform != "windows" or unit not in ("key_sequence", "clipboard_paste"):
        return None
    if role == "ControlType.Text" and intent["kind"] in ("insert", "paste"):
        return "legacyTextRange"  # Bound to the original control through the queue's focus.
    if intent["kind"] != "replace" or unit != "key_sequence":
        return None
    data = facts["input"]
    if role == "ControlType.ComboBox":
        owns_editor = data.get("editor") and data.get("editorOwner") == facts["binding"].get("node")
        if owns_editor or "selection" in primitive["pending"]:
            return "legacyContextualReplacement"
    if role == "ControlType.Spinner" and _DATETIME_LITERAL.fullmatch(intent["parameters"].get("text", "")):
        return "legacyContextualReplacement"
    return None


def legacy_macos_observation_intent(command, value):
    """Translate only the original macOS close/menu receipts that proved invocation."""
    if command.prepare:
        return None
    impact = value.get("impact") or {}
    inputs = [(effect["device"], effect["transport"], effect["mechanism"], effect["state"])
              for effect in impact.get("effects", ()) if effect["stage"] == "input"]
    unconfirmed_menu = (
        command.intent.kind == "openMenu" and value["dispatch"] == "unknown" and (impact.get("coverage") == "complete")
    )
    if (
        unconfirmed_menu
        and (not impact.get("omittedEffects"))
        and (inputs == [("element", "accessibility", "AXShowMenu", "invoked")])
    ):
        return "openMenu"
    if command.primitive.click and command.primitive.click.route_family == "macos.axAction.windowCloseButton":
        if command.intent.kind == "click" and command.intent.parameters.get("windowCloseControl") is True:
            if value["dispatch"] == "dispatched" and ("element", "accessibility", "AXPress", "invoked") in inputs:
                return "closeWindow"
    return None
