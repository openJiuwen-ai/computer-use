# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public failure categories, execution facts and native protocol failures."""

from __future__ import annotations

from typing import Any, Mapping

WINDOW_CLOSE_CONTROL_REPLACED = "window_close_control_replaced"


def confirmed_no_requested_input(impact: Mapping[str, Any] | None) -> bool:
    """Require complete evidence that no attempt invoked the requested input."""
    attempts = (impact or {}).get("attempts", ())
    if not attempts:
        return False
    for attempt in attempts:
        if not attempt["dispatch"] == "notDispatched":
            return False
        actual = attempt.get("actual")
        if actual is None or not actual["coverage"] == "complete" or not actual["omitted_effects"] == 0:
            return False
        if not all(effect["stage"] != "input" or effect["state"] == "notInvoked" for effect in actual["effects"]):
            return False
    return True


def failure_effect_lines(failure: Mapping[str, Any]) -> list[str]:
    """Describe the known effect of the operation, including preparation-only effects."""
    impact = failure.get("impact")
    attempts = (impact or {}).get("attempts", ())
    receipt = failure.get("action_receipt")
    effect = failure["effect"]
    lines = []
    if effect == "possible" and receipt is None and failure.get("scope_cleanup") is None:
        if (
            failure.get("window_lifecycle") != "closed"
            and confirmed_no_requested_input(impact)
            and all(attempt["cleanup"] == "complete" for attempt in attempts)
        ):
            if any(
                event["stage"] in ("preparation", "cleanup") and event["state"] != "notInvoked"
                for attempt in attempts for event in attempt["actual"]["effects"]
            ):
                lines.append("Requested input was not dispatched.")
                effect += " (preparation or cleanup)"
    lines.append(f"Effect: {effect}")
    decisions = (impact or {}).get("decisions")
    if decisions:
        final = decisions[-1]
        lines.append(f"Stopped at {final['stage']} ({final['address']}, {final['reason']}).")
        if final.get("address_issue"):
            lines.append(f"Original address unavailable ({final['address_issue']}).")
        if final.get("selection_issue") == "ancestorWindow":
            lines.append("The element shares its ancestor's window and has no separate Edit address.")
        if final.get("remaining"):
            lines.append("Unresolved mechanisms: " + ", ".join(final["remaining"]) + ".")
        no_input_evidence = not attempts and effect == "none" and receipt is None
        if no_input_evidence and final.get("dispatch") == "notDispatched":
            lines.append("Requested input was not dispatched.")
    for attempt in attempts:
        for counts in (attempt.get("actual") or {}).get("system_input", ()):
            detail = (
                f"SendInput {counts['stage']} accepted {counts['accepted']}/{counts['offered']} events"
                f" ({counts['returned']}/{counts['entered']} calls returned)."
            )
            if counts["uncertain"]:
                detail += " Additional input is unknown."
            if counts["last_error"] is not None:
                detail += f" Windows error {counts['last_error']}."
            lines.append(detail)
        progress = attempt.get("input_progress")
        if progress is not None:
            detail = (
                f"Accepted at least {progress['accepted_at_least']}/{progress['planned']} {progress['unit']} units, "
                f"confirmed at least {progress['confirmed_at_least']}."
            )
            if progress["stop_reason"]:
                detail += f" Stopped ({progress['stop_reason']})."
            if progress["more_may_have_run"]:
                detail += " More input may have run."
            lines.append(detail)
    return lines


def format_failure(failure: Mapping[str, Any], method: str | None = None) -> str:
    prefix = f"{method} [{failure['target']}]: " if method else ""
    lines = [prefix + failure["detail"], *failure_effect_lines(failure)]
    receipt = failure.get("action_receipt")
    if receipt is not None:
        lines.append(f"Action [{receipt['status']}]: {receipt['target']}. {receipt['detail']}")
    if failure.get("scope_cleanup") == "unknown":
        lines.append("Scope cleanup: unknown.")
    for index, attempt in enumerate((failure.get("impact") or {}).get("attempts", ()), start=1):
        lines.append(f"Attempt {index}: input={attempt['dispatch']}; cleanup={attempt['cleanup']}.")
        if attempt.get("preparation"):
            lines.append("Preparation: " + "; ".join(attempt["preparation"]))
        actual = attempt.get("actual")
        if actual:
            effects = [
                f"{effect['stage']}/{effect['device']}={effect['state']}"
                for effect in actual.get("effects", ())
                if effect["transport"] == "globalHID"
            ]
            if effects:
                lines.append("Global input: " + "; ".join(effects))
            restoration = actual.get("foreground_restoration")
            if actual.get("foreground_changed") == "yes":
                lines.append("Foreground changed: yes")
            if restoration and (
                restoration not in ("notUsed", "notNeeded") or actual.get("foreground_changed") == "yes"
            ):
                lines.append("Foreground restoration: " + restoration)
    return "\n".join(lines)


class ComputerUseError(Exception):
    """Operation failure with structured effects and related observations."""

    def __init__(self, failure: Mapping[str, Any], *, method: str | None = None, cause: BaseException | None = None):
        super().__init__(format_failure(failure, method))
        self.name = "ComputerUseError"
        self._method = method
        self._window_close_control_replaced = failure["code"] == WINDOW_CLOSE_CONTROL_REPLACED
        self.code = "stale_target" if self._window_close_control_replaced else failure["code"]
        self.effect = failure["effect"]
        self.target = failure["target"]
        self.detail = failure["detail"]
        self._failure_context = None
        # A concrete state conflict can request a read suffix without changing
        # the public error category or replaying any input.
        self._observation_reason = None
        # A read-only suffix may enrich a write failure without changing its
        # identity, effect, recovery category, cause, or native failure context.
        self.observation = None
        self.observation_status = "not_requested"
        self.observation_error = None
        self.observed_menu_window = None
        self.window_lifecycle = "unknown"
        self.choices = ()
        self.impact = failure.get("impact")
        self.action_receipt = None
        self.scope_cleanup = None
        self._invoked_menu_target = None
        # Host-only feedback may identify this PNG and public window reference.
        self._pending_point_image = None
        if cause is not None:
            self.__cause__ = cause

    def __str__(self) -> str:
        """Render the failure's recorded effects and details."""
        return format_failure(vars(self), self._method)

    def __repr__(self) -> str:
        # Effects may be reconciled after construction. Containers also need the final facts.
        return f"{type(self).__name__}({str(self)!r})"


def public_error_code(code: str) -> str:
    if code in {
        "stale_target",
        "outside_window_scope",
        "snapshot_expired",
        "ambiguous_target",
        "blocked_by_modal",
        "element_not_found",
        "observation_incomplete",
        "input_unavailable",
        "permission_required",
        "unsupported_operation",
        "desktop_unavailable",
        "invalid_request",
        "execution_failed",
        "execution_unknown",
    }:
        return code
    return {
        WINDOW_CLOSE_CONTROL_REPLACED: "stale_target",
        "session_mismatch": "stale_target",
        "capture_access_unavailable": "desktop_unavailable",
        "version_mismatch": "invalid_request",
        "request_conflict": "invalid_request",
        "busy": "invalid_request",
        "request_expired": "execution_unknown",
        "in_progress": "execution_unknown",
    }.get(code, "execution_failed")
