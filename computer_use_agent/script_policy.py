# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Opt-in SDK-only preflight and retry checks for desktop scripts."""

import ast
from typing import NamedTuple

from .diagnosis import Diagnosis

_SCRIPT_POLICY = (
    "Not dispatched. Use valid Python with the existing computer and public desktop SDK only. "
    "Do not run other commands, access files or networks, import external modules, or inspect private attributes. "
    "Use computer.list_apps() and app.read() to locate the authorized target. "
    "Report the blocker if the SDK cannot perform the step."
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
    """Return a formatting-independent identity, or None for unsupported scripts."""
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
    "Inspect the current target or correct the code. Report the blocker if no safe route remains."
)


class ScriptRefusal(NamedTuple):
    kind: str
    message: str


class SDKScriptPolicy:
    """Check SDK-only source without depending on provider calls or task protocols."""

    def __init__(self):
        self._last = None
        self._reason = ""

    def check(self, code: str) -> ScriptRefusal | None:
        key = _script_key(code)
        if key is None:
            return ScriptRefusal("script_policy", _SCRIPT_POLICY)
        if self._reason and key == self._last[0]:
            return ScriptRefusal("repeat", self._reason)
        return None

    def observe(self, code: str, diagnosis: Diagnosis) -> str:
        previous = self._last
        self._last = None
        self._reason = ""
        if not code or not diagnosis.identity:
            return ""
        self._last = (_script_key(code), diagnosis.identity)
        if self._last == previous:
            self._reason = f"{_REPLAN} {diagnosis.advice}".rstrip()
            return self._reason
        return diagnosis.advice
