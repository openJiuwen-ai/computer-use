# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recover from consecutive failed scripts without changing SDK dispatch or replay policy."""

_REPLAN = (
    "The same script failed twice. Do not repeat it unchanged. "
    "Inspect the current target or correct the code. If no safe route remains, use finish_task with blocked."
)
_WINDOWS = (
    "Use catalogue=computer.list_windows(app_name=display_name) with the exact name. "
    "Match the title in catalogue.windows. "
    "Never pick by position or call windows() on an app. Substitute values from the unique intended row:\n"
    "app=computer.app(row.app_id)\nw=row.window_ref\napp.read(window=w)"
)
_APPS = (
    "computer.list_apps() returns list[AppInfo] directly. Match info.display_name, check info.is_running and "
    "bind app=computer.app(info.id) for that app only. Do not assume the first item. "
)
_ADVICE = {
    "apps": _APPS + _WINDOWS,
    "windows": _WINDOWS,
    "import": "Use the existing computer directly, without importing or constructing it. Try computer.list_apps().",
    "launch": _APPS
    + (
        "For authorized launch, call app.read() without a window. Use app.reopen() only if already running "
        "without a window."
    ),
    "show_window": "Use computer.show_window(window=w) only if the intended window needs to be shown.",
    "application": _APPS + _WINDOWS,
    "read_view": (
        'Read text with obs=app.read(window=w, view="tree") and inspect obs.text. '
        'Use view="both", visual="always" for OCR. full must be a bool.'
    ),
    "stale_target": (
        "Refresh the intended target in this session. Use computer.list_apps() and "
        "computer.list_windows(app_name=display_name) to check app and window IDs. "
        "Rebind only stale references and read the current window before selecting an element."
    ),
    "element": (
        "Check the latest frame and inspect the relevant rows in obs=app.read(window=w). "
        "Visible text can be a Value rather than a name. Verify the actionable control or parent, "
        "then use app.element(observed_id, window=w). Never guess an ID."
    ),
}


def _python_error(raw):
    # The final text block can also include a tree or stdout. Only the worker
    # identifies the actual exception, which can be a suffix of that block.
    meta = raw.get("_meta", {}).get("computer-use", {})
    terminal = meta.get("terminalDiagnostic")
    if not terminal:
        blocks = raw.get("content") or ()
        tail = blocks[-1].get("text", "") if blocks else ""
        size = meta.get("terminalSuffixChars", 0)
        if not 0 < size <= len(tail):
            return ""
        terminal = tail[-size:]
    return terminal.partition("\n")[0]


def _python_kind(code, error):
    if error.startswith(("ModuleNotFoundError:", "ImportError:")):
        return "import"
    if error.startswith("AttributeError: 'App' object has no attribute 'open'"):
        return "launch"
    if error.startswith("TypeError: Computer.show_window("):
        return "show_window"
    if error.startswith("AttributeError: 'App' object has no attribute 'windows'"):
        return "windows"
    if ".list_apps(" in code and error.startswith("AttributeError: "):
        # Frozen records report only the missing field name.
        field = error.removeprefix("AttributeError: ")
        if field == "windows":
            return "windows"
        if field in ("'list' object has no attribute 'apps'", "apps", "name", "app_id", "running"):
            return "apps"
    catalogue = "list_windows" in error or "window_ref" in error or ".list_windows(" in code
    if catalogue and error.startswith(("AttributeError:", "TypeError:", "KeyError:", "IndexError:")):
        return "windows"
    return ""


def _invalid_view(raw):
    # Invalid requests also include stale scopes and malformed selectors. Only
    # the SDK's specific final diagnostic establishes misuse of read(view=...).
    blocks = raw.get("content") or ()
    tail = blocks[-1].get("text", "") if blocks else ""
    tail = raw.get("_meta", {}).get("computer-use", {}).get("terminalDiagnostic") or tail
    return (
        tail.rstrip()
        .removesuffix("Effect: none")
        .rstrip()
        .endswith("ComputerUseError: read expects view='tree'/'image'/'both' and a bool full")
    )


def diagnostic_kind(code, progress, raw):
    """Classify worker diagnostics once for both local reporting and model recovery."""
    code = code or ""
    failure = progress.get("failure") or {}
    if not failure:
        return _python_kind(code, _python_error(raw))
    reason = failure.get("code")
    if reason == "invalid_request" and _invalid_view(raw):
        return "read_view"
    if reason == "input_unavailable" and ".reopen(" in code:
        return "launch"
    if reason == "stale_target":
        return "stale_target"
    if reason in ("element_not_found", "ambiguous_target"):
        if failure.get("target") == "application":
            return "application"
        if ".element(" in code:
            return "element"
    return ""


class FailureRecovery:
    """Allow a retry. A different script, result or request breaks the consecutive failure sequence."""

    def __init__(self):
        self._last = None
        self._reason = ""

    def refusal(self, call):
        if self._reason and call.name == "computer_use" and call.arguments.get("code") == self._last[0]:
            return self._reason
        return ""

    def observe(self, code, result, uncertain):
        previous = self._last
        self._last = None
        self._reason = ""
        progress = result.data.get("execution_progress") or {}
        if not code or result.success or uncertain:
            return ""
        if progress.get("completion") != "finished":
            return ""
        if not progress.get("isError") or progress.get("receipts") or progress.get("receiptCount"):
            return ""
        failure = progress.get("failure") or {}
        if failure and (failure.get("effect") != "none" or failure.get("receipt")):
            return ""
        raw = result.data.get("mcp_result", {})
        error = "" if failure else _python_error(raw)
        reason = failure.get("code")
        if not reason and not error:
            return ""
        self._last = (code, reason, failure.get("target"), error)
        advice = _ADVICE.get(diagnostic_kind(code, progress, raw), "")
        if self._last == previous:
            self._reason = f"{_REPLAN} {advice}".rstrip()
            return self._reason
        return advice
