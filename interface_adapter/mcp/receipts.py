# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Agent-facing failure summaries and structured evidence for the MCP host."""

import re
from collections.abc import Mapping

from computer_use.errors import confirmed_no_requested_input, failure_effect_lines


def receipt_summary(receipt):
    """Trimmed identity fields of one action receipt, safe for text and metadata."""
    summary = {
        "status": receipt["status"],
        "target": receipt["target"][:256],
        "intent": receipt.get("intent"),
        "detail": receipt["detail"][:400],
    }
    if receipt.get("scope_cleanup") is not None:
        summary["scope_cleanup"] = receipt["scope_cleanup"]
    control = receipt.get("observed_control")
    if control:
        summary["observed_control"] = plain(control)
    return summary


def plain(value):
    """Thaw FrozenRecord/Mapping evidence into JSON-safe plain data."""
    if isinstance(value, Mapping):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(item) for item in value]
    return value


def receipt_evidence(receipt):
    """Structured receipt for tool-result metadata: identity fields plus impact diagnostics."""
    evidence = receipt_summary(receipt)
    evidence["impact"] = plain(receipt.get("impact"))
    return evidence


def input_refusal(detail):
    """Classify a failed request's diagnostic only, never observation or receipt text."""
    if re.match(
        r"the point is (?:in a gap )?outside the "
        r"(?:selected window's captured scope|captured windows|confirmed visible)\b", detail, re.IGNORECASE
    ):
        return "outsideCapture"
    if re.search(r";\s*no requested (?:click|input|key|text|pointer input) (?:was )?sent\.?$", detail, re.IGNORECASE):
        if "outside the bounded preparation; no requested click sent" in detail.lower():
            return "outsideViewport"
        return "notDispatched"
    return None


def failure_evidence(error):
    evidence = {"code": error.code, "target": error.target[:256], "effect": error.effect}
    if error.impact is not None:
        evidence["impact"] = plain(error.impact)
    if error.action_receipt is not None:
        evidence["receipt"] = receipt_summary(error.action_receipt)
    elif error.effect in ("none", "possible"):
        confirmed = confirmed_no_requested_input(error.impact)
        if confirmed or not (error.impact or {}).get("attempts"):
            refusal = input_refusal(error.detail)
            if refusal or confirmed:
                evidence["inputRefusal"] = refusal or "notDispatched"
    if error.scope_cleanup is not None:
        evidence["scope_cleanup"] = error.scope_cleanup
    return evidence


def process_preparation(impact, previous=None):
    """Keep positive submission evidence, independent of the requested input and cleanup."""
    known = dict(previous or {})
    effects = impact.get("effects") if isinstance(impact, Mapping) else None
    if not isinstance(effects, (list, tuple)):
        return known
    for event in effects:
        if not isinstance(event, Mapping) or event.get("stage") != "preparation" or event.get("transport") != "process":
            continue
        device, state = event.get("device"), event.get("state")
        if device in ("mouse", "keyboard") and state in ("invoked", "possible") and known.get(device) != "invoked":
            known[device] = state
    return known


def process_preparation_lines(known):
    """A process-directed post does not confirm what the application did with it."""
    for device in ("mouse", "keyboard"):
        state = known.get(device) if isinstance(known, Mapping) else None
        if state in ("invoked", "possible"):
            delivery = "was sent" if state == "invoked" else "may have been sent"
            yield f"A {device} event {delivery} to the target process during preparation."


def _input_and_desktop_effects(error):
    """Project evidence that affects retrying input or using the desktop again."""
    desktop_events = set()
    preparation = {}
    for attempt in (error.impact or {}).get("attempts", ()):
        dispatch = attempt["dispatch"]
        missing_input_receipt = error.action_receipt is None and attempt.get("preparation_only") is False
        if missing_input_receipt and dispatch in ("partial", "dispatched") and (dispatch != error.effect):
            yield f"Requested input: {dispatch}."
        if attempt["cleanup"] in ("failed", "unknown"):
            yield f"Input cleanup: {attempt['cleanup']}."
        actual = attempt.get("actual") or {}
        preparation = process_preparation(actual, preparation)
        desktop_events.update(
            event["state"]
            for event in actual.get("effects", ())
            if event["stage"] == "input" and event["transport"] == "globalHID"
        )
        if actual.get("foreground_changed") == "yes":
            yield "Foreground changed: yes."
        for label, field in (("Foreground", "foreground_restoration"), ("Clipboard", "clipboard_restoration")):
            restored = actual.get(field)
            if restored and restored not in ("notNeeded", "notUsed", "restored"):
                yield f"{label} restoration: {restored}."
            elif label == "Foreground" and restored == "restored" and actual.get("foreground_changed") == "yes":
                yield "Foreground restoration: restored."
    yield from process_preparation_lines(preparation)
    if "invoked" in desktop_events:
        yield "A desktop input event was sent."
    elif "possible" in desktop_events:
        yield "A desktop input event may have been sent."


def failure_text(error, *, limit=4096, action_number=None):
    """Keep the reason and the facts that govern recovery within the displayed error budget."""
    state = vars(error)
    facts = failure_effect_lines(state)
    receipt = error.action_receipt
    if action_number is not None:
        facts.append(f"Related input: action #{action_number}.")
    elif receipt is not None:
        action = receipt_summary(receipt)
        facts.append(f"Action [{action['status']}]: {action['target']}. {action['detail']}")
    if error.window_lifecycle == "closed":
        if receipt is None and confirmed_no_requested_input(error.impact):
            facts.append("Requested input: not dispatched.")
        if error.observation_error is None:
            facts.append("Original window: closed.")
    if error.scope_cleanup == "unknown":
        facts.append("Scope cleanup: unknown.")
    facts.extend(_input_and_desktop_effects(error))

    method = state.get("_method")
    target = error.target[:256]
    prefix = "ComputerUseError: "
    if method:
        prefix += f"{method} [{target}]: "
    elif target != "request":
        prefix += f"[{target}]: "
    footer = "\n" + "\n".join(dict.fromkeys(facts))
    remaining = max(0, limit - len(prefix) - len(footer))
    detail = error.detail
    if len(detail) > remaining:
        detail = detail[: max(0, remaining - 1)] + ("…" if remaining else "")
    return prefix + detail + footer
