# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recover from consecutive failed scripts without changing SDK dispatch or replay policy."""

import ast
import re

_SCRIPT_POLICY = (
    "Not dispatched. Use valid Python with the existing computer and public desktop SDK only. "
    "Do not run other commands, access files or networks, import external modules, or inspect private attributes. "
    "Use computer.list_apps() and app.read() to locate the authorized target. "
    "If the SDK cannot perform the step, finish_task with blocked."
)
# This is a preflight for model-generated tool calls, not an isolation boundary
# for untrusted Python. The ordinary MCP worker keeps its native Python API.
_LOCAL_MODULES = {
    "base64",
    "bisect",
    "calendar",
    "collections",
    "collections.abc",
    "colorsys",
    "copy",
    "csv",
    "datetime",
    "decimal",
    "difflib",
    "enum",
    "fractions",
    "functools",
    "heapq",
    "html",
    "html.entities",
    "itertools",
    "json",
    "math",
    "operator",
    "pprint",
    "random",
    "re",
    "statistics",
    "string",
    "textwrap",
    "time",
    "unicodedata",
}
_SDK_MODULES = {"computer_use", "computer_use.types"}
_EXTERNAL_MODULES = {"builtins", "ctypes", "importlib", "os", "pathlib", "requests", "socket", "subprocess", "sys"}
_DATA_IMPORTS = {
    "io": {"BytesIO", "StringIO"},
    "urllib.parse": {"parse_qs", "quote", "unquote", "urlparse", "urlsplit"},
}
_BUILTINS = {
    "breakpoint",
    "compile",
    "delattr",
    "eval",
    "exec",
    "getattr",
    "globals",
    "help",
    "input",
    "locals",
    "open",
    "setattr",
    "type",
    "vars",
}
_INTERNALS = {
    *_EXTERNAL_MODULES,
    "Computer",
    "attrgetter",
    "client",
    "connection",
    "io",
    "methodcaller",
}


def _public(name):
    return not name.startswith("_") and name not in _INTERNALS


def _allowed_attribute(node):
    if isinstance(node.value, ast.Name) and node.value.id in _EXTERNAL_MODULES:
        return False
    return _public(node.attr)


def _allowed_import(node):
    if node.level or any(alias.name == "*" or not _public(alias.name) for alias in node.names):
        return False
    if node.module in _LOCAL_MODULES:
        return True
    if node.module in _SDK_MODULES:
        # Constructing another Computer would bypass the host's connection and permissions.
        return all(alias.name[0].isupper() for alias in node.names)
    return all(alias.name in _DATA_IMPORTS.get(node.module, ()) for alias in node.names)


def _public_lookup(node):
    if node.func.id == "help":
        return len(node.args) == 1 and isinstance(node.args[0], ast.Attribute)
    if node.func.id != "getattr" or len(node.args) < 2:
        return False
    attr = node.args[1]
    return isinstance(attr, ast.Constant) and isinstance(attr.value, str) and _public(attr.value)


def _script_key(code):
    """Return a formatting-independent identity, or None for unsupported realtime scripts."""
    try:
        tree = ast.parse(code)
        lookups = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(
                alias.name not in _LOCAL_MODULES and alias.name not in _SDK_MODULES for alias in node.names
            ):
                return None
            if isinstance(node, ast.ImportFrom) and not _allowed_import(node):
                return None
            if isinstance(node, ast.Attribute) and not _allowed_attribute(node):
                return None
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and _public_lookup(node):
                lookups.add(node.func)
            if not isinstance(node, ast.Name) or not isinstance(node.ctx, ast.Load) or node in lookups:
                continue
            if node.id.startswith("__") or node.id in _BUILTINS:
                return None
        return ast.dump(tree)
    except (SyntaxError, ValueError, RecursionError):
        return None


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
    "app_missing": _APPS
    + (
        "No matching entry was found. Check the actual localized display names against the user's request. "
        "Filter candidates before binding. Never assume next() will find a match or substitute another app. "
        "If the target remains unclear, ask via finish_task with needs_input."
    ),
    "missing_binding": _APPS
    + (
        "The previous assignment did not establish this handle. Bind the intended application and read it "
        "before using element or window IDs. Do not reuse a guessed reference."
    ),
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

    def refusal_kind(self, call):
        if call.name != "computer_use" or not isinstance(call.arguments, dict):
            return ""
        code = call.arguments.get("code")
        if not isinstance(code, str):
            return ""
        key = _script_key(code)
        if key is None:
            return "script_policy"
        if self._reason and key == self._last[0]:
            return "repeat"
        return ""

    def refusal(self, call):
        kind = self.refusal_kind(call)
        if kind == "script_policy":
            return _SCRIPT_POLICY
        return self._reason if kind else ""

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
        self._last = (_script_key(code), reason, failure.get("target"), error)
        advice = _ADVICE.get(diagnostic_kind(code, progress, raw), "")
        if self._last == previous:
            self._reason = f"{_REPLAN} {advice}".rstrip()
            return self._reason
        return advice
