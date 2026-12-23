# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Typed arguments for the ordinary desktop SDK's conditional row click."""

DESCRIPTION = """Wait for a specific desktop record's button and click it ONCE.
For a standalone button use computer_use with app.element(...).click().
Use this tool for a requested row action, even if the button is still disabled. Supply
the exact stable cell texts of a single row and its button name. The SDK follows
the record through reordering and checks the button again before clicking.
No scripts, loops or imports are needed. Inspect the returned action and observed
state to verify the outcome. Never repeat an uncertain click. For viewing only,
use computer_use instead."""

PROPERTIES = {
    "app_id": {"type": "integer", "minimum": 0, "description": "Application ID from the SDK catalogue."},
    "window": {"type": "integer", "minimum": 0, "description": "Its observed window_ref."},
    "labels": {
        "type": "array",
        "items": {"type": "string"},
        "minItems": 1,
        "description": "Stable exact fields from the same row. Include its ID when present. Omit changing status.",
    },
    "button": {"type": "string", "description": "Exact button name without role, number or disabled marker."},
    "timeout": {"type": "number", "minimum": 0.001, "maximum": 60, "description": "Wait seconds, default 30."},
}
REQUIRED = ("app_id", "window", "labels", "button")


def request(inputs):
    """Produce one literal SDK call without accepting script text or Python objects."""
    if not isinstance(inputs, dict) or inputs.keys() - PROPERTIES.keys() or not inputs.keys() >= set(REQUIRED):
        raise ValueError("Supply app_id, window, labels, button and optionally timeout")
    app_id, window, labels, button = (inputs[key] for key in REQUIRED)
    if any(type(ref) is not int or ref < 0 for ref in (app_id, window)):
        raise ValueError("Use the nonnegative numeric app_id and window_ref from this session")
    if not isinstance(labels, list) or not labels or any(not isinstance(s, str) or not s.strip() for s in labels):
        raise ValueError("Provide exact nonempty cell texts from the same record")
    if not isinstance(button, str) or not button.strip():
        raise ValueError("Provide an exact button name")
    timeout = inputs.get("timeout", 30)
    if type(timeout) not in (int, float) or not 0.001 <= timeout <= 60:
        raise ValueError("Timeout must be 0.001 to 60 seconds")
    # Only built-in string representations may enter the Python transport.
    labels = [str.__str__(label) for label in labels]
    button = str.__str__(button)
    code = (
        f"computer.app({app_id}).click_when_ready("
        f"labels={labels!r}, button={button!r}, window={window}, timeout={timeout})"
    )
    return {"code": code, "title": "Wait for a row button and click once"}


def _repeated_button(text):
    """Repeated button names in expanded trees suggest a list, never a binding."""
    seen = {}
    if text.count(" text ") < 2:
        return False
    for line in text.splitlines():
        prefix, role, value = line.strip().partition(" button ")
        if not role or not prefix.isdecimal():
            continue
        if value.startswith("("):
            value = value.partition(") ")[2]
        name = value.partition(", Value:")[0].partition(", Actions:")[0].strip()
        if name and seen.setdefault(name, prefix) != prefix:
            return True
    return False


def guidance(text):
    """Advertise a capability only. Display text never selects a record or authorizes an input."""
    if "AX: collected" not in text:
        return ""
    pending = any("button (disabled" in line and " | " in line for line in text.splitlines())
    if not pending and not _repeated_button(text):
        return ""
    return (
        "SDK hint: For a requested button on one named record, prefer the click_when_ready tool "
        "with app_id, window, labels and button. Use exact stable field text, without status or roles. "
        "Inside a computer_use Python script the equivalent is "
        "app.click_when_ready(window=window_ref, labels=[field_text], button=caption). "
        "The app is already bound. Do not pass app_id to the method or call a bare function. "
        "For standalone buttons use app.element(...).click(). Never repeat a dispatched action."
    )
