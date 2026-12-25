# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""SDK failure classification and corrective guidance for any desktop model."""

import re
from typing import NamedTuple

from computer_use.protocol.primitives import is_exact_type

from .outcome import ExecutionFacts
from .prompt import APP_DISCOVERY, AUTHORIZED_LAUNCH, WINDOW_BINDING

_ADVICE = {
    "apps": APP_DISCOVERY + "\n" + WINDOW_BINDING,
    "app_missing": APP_DISCOVERY
    + " "
    + (
        "No matching entry was found. Check the actual localized display names against the user's request. "
        "Filter candidates before binding. Never assume next() will find a match or substitute another app. "
        "If the target remains unclear, ask the user for clarification."
    ),
    "missing_binding": APP_DISCOVERY
    + " "
    + (
        "The previous assignment did not establish this handle. Bind the intended application and read it "
        "before using element or window IDs. Do not reuse a guessed reference."
    ),
    "windows": WINDOW_BINDING,
    "import": "Use the existing computer directly, without importing or constructing it. Try computer.list_apps().",
    "launch": APP_DISCOVERY + "\n" + AUTHORIZED_LAUNCH,
    "show_window": "Use computer.show_window(window=w) only if the intended window needs to be shown.",
    "application": APP_DISCOVERY + "\n" + WINDOW_BINDING,
    "read_view": (
        'Read text with obs=app.read(window=w, view="tree") and inspect obs.text. '
        'Use view="both", visual="always" for OCR. full must be a bool.'
    ),
    "stale_target": "Refresh stale handles in this session. " + APP_DISCOVERY + "\n" + WINDOW_BINDING,
    "element": (
        "Check the latest frame and inspect the relevant rows in obs=app.read(window=w). "
        "Visible text can be a Value rather than a name. Verify the actionable control or parent, "
        "then use app.element(observed_id, window=w). Never guess an ID."
    ),
}


def terminal_diagnostic(meta, blocks):
    """Only the producer identifies the diagnostic inside the printed text."""
    diagnostic = meta.get("terminalDiagnostic")
    if diagnostic:
        return diagnostic
    chars = meta.get("terminalSuffixChars")
    tail = blocks[-1].get("text", "") if blocks else ""
    return tail[-chars:] if is_exact_type(chars, int) and 0 < chars <= len(tail) else ""


def _python_kind(code, error):
    if error.startswith("StopIteration:"):
        if ".list_apps(" in code or ".display_name" in code:
            return "app_missing"
        if ".list_windows(" in code or ".windows" in code:
            return "windows"
    if error.startswith("NameError:"):
        missing = re.match(r"NameError: name '(\w+)' is not defined", error)
        if missing:
            name = re.escape(missing[1])
            if re.search(rf"\bwindow\s*=\s*{name}\b", code):
                return "windows"
            if re.search(rf"\b{name}\s*\.\s*(?:read|element|reopen|click|press_key|type_text|scroll)\(", code):
                return "missing_binding"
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


def _diagnostic_kind(code, failure, error, raw):
    """Classify worker diagnostics once for both local reporting and model recovery."""
    code = code or ""
    if not failure:
        return _python_kind(code, error)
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


class Diagnosis(NamedTuple):
    kind: str = ""
    advice: str = ""
    identity: tuple | None = None


def diagnose(code: str, facts: ExecutionFacts, raw: dict) -> Diagnosis:
    """Never infer a retry from UI text or a successful return after a possible write."""
    if not facts.failed_without_input:
        return Diagnosis()
    failure = facts.failure
    meta = raw.get("_meta", {}).get("computer-use", {})
    diagnostic = terminal_diagnostic(meta, raw.get("content") or ()) if not failure else ""
    error = diagnostic.partition("\n")[0]
    reason = failure.get("code")
    if not reason and not error:
        return Diagnosis()
    kind = _diagnostic_kind(code, failure, error, raw)
    return Diagnosis(kind, _ADVICE.get(kind, ""), (reason, failure.get("target"), error))
