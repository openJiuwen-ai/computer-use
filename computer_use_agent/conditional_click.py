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
    if type(labels) is not list or not labels or any(type(s) is not str or not s.strip() for s in labels):
        raise ValueError("Provide exact nonempty cell texts from the same record")
    if type(button) is not str or not button.strip():
        raise ValueError("Provide an exact button name")
    timeout = inputs.get("timeout", 30)
    if type(timeout) not in (int, float) or not 0.001 <= timeout <= 60:
        raise ValueError("Timeout must be 0.001 to 60 seconds")
    code = (
        f"computer.app({app_id}).click_when_ready("
        f"labels={labels!r}, button={button!r}, window={window}, timeout={timeout})"
    )
    return {"code": code, "title": "Wait for a row button and click once"}


def guidance(text):
    """Advertise a capability only. Display text never selects a record or authorizes an input."""
    if "AX: collected" not in text:
        return ""
    if not any("button (disabled)" in line and " | " in line for line in text.splitlines()):
        return ""
    return (
        "SDK hint: For an outstanding request to wait for and click a button in a particular row, "
        "call the click_when_ready tool directly now, without sleep or a polling script. "
        "Use the observed app_id, window, stable labels (include the row ID, omit status and button), "
        "and button name. For standalone buttons use app.element(...).click(). "
        "Do not repeat an action already dispatched."
    )
