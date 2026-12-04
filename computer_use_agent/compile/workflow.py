# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Named desktop functions and their independently observed outcomes."""

import ast
import asyncio
import builtins
import hashlib
import json
import keyword
import re
import symtable
from dataclasses import asdict, dataclass
from functools import partial
from io import TextIOWrapper
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from computer_use.client.execution import session_executor
from computer_use.errors import ComputerUseError

from . import locators, source_evidence, workbook
from .artifact import Artifact, canonical, fingerprint
from .model import Check, Selection, conclude
from .pipeline import ProgramContext, execute

ACCEPTANCE = "desktop-function-result"
SCOPE = "_workflow"
_FILE_READS = {"read_file", "read_workbook"}
_READS = {"read", "read_text", "list_apps", "list_windows"} | _FILE_READS
_HANDLES = {"app", "element"}
_WRITES = {
    "click",
    "scroll",
    "drag",
    "type_text",
    "paste",
    "press_key",
    "focus",
    "open_menu",
    "perform_action",
    "close_window",
}
_IMPORTS = {"datetime", "json", "math", "re", "time"}
_BLOCKED = {"__import__", "__builtins__", "eval", "exec", "compile", "open", "globals", "locals", "vars"}
_METADATA = "\n\n# Compile metadata and execution entry point.\nCOMPILED_FUNCTION = "


def revision(metadata=None):
    path = Path(__file__)
    digest = hashlib.sha256(path.read_bytes())
    digest.update(path.with_name("workbook.py").read_bytes())
    if metadata and _calculator_method(metadata):
        digest.update(path.with_name("calculator.py").read_bytes())
    return digest.hexdigest()


def _text(value, field, limit=2048):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected text for {field}")
    if len(value) > limit:
        raise ValueError(f"{field} has {len(value)} characters, maximum {limit}")


def _check_entry_returns(entry):
    pending = list(entry.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue  # Local helpers can use arbitrary intermediate values.
        if isinstance(node, ast.Return) and isinstance(node.value, (ast.Dict, ast.DictComp)):
            raise TypeError("The entry must return the independently observed value directly. Raise on failure.")
        pending.extend(ast.iter_child_nodes(node))


def _validate_code(code, method, parameters, *, choices=()):
    """Adapt the original Compile's static initialization and name checks to synchronous SDK code."""
    _text(code, "Python function module", 32000)
    tree = ast.parse(code, filename="program.py")
    declared = set()
    entry = None
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [item.asname or item.name for item in node.names]
            if isinstance(node, ast.Import):
                allowed = all(item.name in _IMPORTS for item in node.names)
            else:
                allowed = not node.level and (
                    node.module in _IMPORTS or (node.module == "__future__" and names == ["annotations"])
                )
            if not allowed or "*" in names:
                raise ValueError("Use only datetime, json, math, re, time or postponed annotations imports")
        elif isinstance(node, ast.FunctionDef):
            if node.decorator_list or getattr(node, "type_params", ()):
                raise ValueError("Functions must not run decorators or type initialization during import")
            for default in [*node.args.defaults, *filter(None, node.args.kw_defaults)]:
                _literal(default, "Function defaults")
            names = [node.name]
            if node.name == method:
                entry = node
        elif isinstance(node, ast.Assign) and all(isinstance(target, ast.Name) for target in node.targets):
            _literal(node.value, "Module constants")
            names = [target.id for target in node.targets]
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue
        else:
            raise ValueError("Use only functions, literal constants, docstrings and approved imports at module scope")
        for name in names:
            if name in declared or name in {"run", "COMPILED_FUNCTION"}:
                raise ValueError(f"Duplicate or reserved module name {name}")
            declared.add(name)
    if entry is None:
        raise ValueError(f"The module must define {method}(computer, *, ...)")
    args = entry.args
    positional = [arg.arg for arg in (*args.posonlyargs, *args.args)]
    keyword_only = {arg.arg for arg in args.kwonlyargs}
    has_defaults = bool(args.defaults) or any(default is not None for default in args.kw_defaults)
    has_variadic = args.vararg is not None or args.kwarg is not None
    if (positional, keyword_only) != (["computer"], set(parameters)) or has_defaults or has_variadic:
        raise ValueError(f"{method} must take computer and exactly the declared keyword-only inputs")
    _check_entry_returns(entry)

    postponed = any(isinstance(node, ast.ImportFrom) and node.module == "__future__" for node in tree.body)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in _BLOCKED:
            raise ValueError(f"{node.id} is outside the desktop function interface")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise ValueError("Use public SDK attributes")
        if isinstance(node, (ast.Import, ast.ImportFrom)) and node not in tree.body:
            raise ValueError("Keep imports at module scope")
        annotation = None
        if isinstance(node, ast.arg):
            annotation = node.annotation
        elif isinstance(node, ast.FunctionDef):
            annotation = node.returns
        if not postponed and annotation is not None:
            raise ValueError("Use from __future__ import annotations for function annotations")
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        argument = node.args[0] if node.args else None
        window = next((arg.value for arg in node.keywords if arg.arg == "window"), None)
        uses_numeric_app_or_close = node.func.attr in {"app", "close_window"} and _is_numeric_reference(argument)
        if uses_numeric_app_or_close or _is_numeric_reference(window):
            raise ValueError("Resolve application and window references from the current desktop")
    globals_allowed = declared | set(dir(builtins)) | {"__name__", "__doc__"}
    scopes = [symtable.symtable(code, "program.py", "exec")]
    while scopes:
        scope = scopes.pop()
        for symbol in scope.get_symbols():
            if symbol.is_referenced() and symbol.is_global() and symbol.get_name() not in globals_allowed:
                raise ValueError(f"{symbol.get_name()} is undeclared in the function module")
        scopes.extend(scope.get_children())
    locators.validate_program(tree, method, parameters, choices=choices)
    compile(code, "program.py", "exec")


def _is_numeric_reference(node):
    return isinstance(node, ast.Constant) and type(node.value) is int


def _literal(node, purpose):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError) as error:
        raise ValueError(f"{purpose} must be literal data") from error


def prepare(proposal, *, read_only, choice_paths=()):
    required = {"method", "title", "intent", "inputs", "code", "verify", "source_execution_ids"}
    if not isinstance(proposal, dict) or set(proposal) - {"package"} != required:
        raise ValueError("Expected a named Python function, inputs, verification and source execution IDs")
    method = proposal["method"]
    if not isinstance(method, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,79}", method) or keyword.iskeyword(method):
        raise ValueError("Use a descriptive snake_case function name")
    _text(proposal["title"], "title", 180)
    _text(proposal["intent"], "matching task", 2048)
    inputs = proposal["inputs"]
    if not isinstance(inputs, dict):
        raise TypeError("Function inputs must be an object")
    examples, parameters = {}, {}
    for name, spec in inputs.items():
        valid_name = re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name) and name != "computer" and not keyword.iskeyword(name)
        valid_spec = isinstance(spec, dict) and set(spec) == {"value", "meaning"}
        if not valid_name or not valid_spec:
            raise ValueError("Each input needs a name, original scalar value and meaning")
        _text(spec["meaning"], f"meaning of {name}", 512)
        value = spec["value"]
        kind = {str: "string", bool: "boolean", int: "integer", float: "number"}.get(type(value))
        if kind is None:
            raise ValueError("Function inputs must be scalar values")
        examples[name], parameters[name] = value, {"type": kind, "description": spec["meaning"]}
    _validate_code(
        proposal["code"],
        method,
        parameters,
        choices=[path for path in choice_paths if path[-1].get("name") in examples.values()],
    )
    metadata = {
        "method": method,
        "title": proposal["title"],
        "intent": proposal["intent"],
        "parameters": parameters,
        "verify": proposal["verify"],
        "read_only": read_only,
    }
    if "package" in proposal:
        package = proposal["package"]
        if (
            not isinstance(package, str)
            or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", package)
            or keyword.iskeyword(package)
        ):
            raise ValueError("Use a snake_case Python package name")
        metadata["package"] = package
        if _calculator_method(metadata):
            metadata["read_only"] = method == "read_display"
    return metadata, examples


def _calculator_method(metadata):
    return metadata.get("package") == "calculator" and metadata["method"] in {"calculate", "read_display"}


def program(code, metadata):
    method = metadata["method"]
    kwargs = "".join(f", {name}=parameters[{name!r}]" for name in sorted(metadata["parameters"]))
    before = ""
    if not metadata["read_only"] and not _calculator_method(metadata):
        before = "    if await ctx.step('observe initial outcome', ctx.observe_environment):\n        return\n"
    entry = (
        "\n\nasync def run(ctx, computer, parameters):\n"
        f"{before}"
        f"    value = await ctx.step({method!r}, lambda: {method}(computer{kwargs}))\n"
        "    ctx.event('function_return', value=value)\n"
    )
    return (code.strip() + _METADATA + repr(canonical(metadata)) + entry).encode()


def function_from(artifact):
    code, separator, tail = artifact.source.decode().rpartition(_METADATA)
    if not separator:
        raise ValueError("The desktop function metadata is missing")
    metadata = json.loads(ast.literal_eval(tail.splitlines()[0]))
    if artifact.manifest["constraints"] != revision(metadata):
        raise ValueError("The desktop function runtime has changed. Compile the task again.")
    if program(code, metadata) != artifact.source:
        raise ValueError("Invalid desktop function entry point")
    return metadata


def readme(metadata):
    args = "".join(f", {name}=..." for name in metadata["parameters"])
    parameters = "".join(
        f"- `{name}` ({spec['type']}) — {spec['description']}\n" for name, spec in metadata["parameters"].items()
    )
    if package := metadata.get("package"):
        class_name = "".join(part.capitalize() for part in package.split("_"))
        usage = (
            "Add the Compile library root to PYTHONPATH, then bind the published class to the current Computer session.\n\n"
            f"```python\nfrom compiled_apps.{package} import {class_name}\n\n"
            f"{class_name}(computer).{metadata['method']}({args.removeprefix(', ')})\n```"
        )
    else:
        usage = (
            f"Import `program.py` and call `{metadata['method']}(computer{args})` with the current Computer session."
        )
    return f"# {metadata['title']}\n\n{metadata['intent']}\n\n{usage}\n\n{parameters}"


def _resolve(value, inputs):
    if isinstance(value, dict):
        if set(value) in ({"input"}, {"file_uri"}):
            field, name = next(iter(value.items()))
            if not isinstance(name, str) or name not in inputs:
                raise ValueError("Verification references an undeclared input")
            return Path(inputs[name]).as_uri() if field == "file_uri" else inputs[name]
        return {key: _resolve(child, inputs) for key, child in value.items()}
    if isinstance(value, list):
        return [_resolve(child, inputs) for child in value]
    return value


def verification(metadata, inputs):
    if _calculator_method(metadata):
        from .calculator import verify_step

        step = verify_step(metadata, inputs)
    else:
        step = _resolve(metadata["verify"], inputs)
    if not isinstance(step, dict) or step.get("op") not in _READS:
        raise ValueError("Verification must independently read the requested outcome")
    op = step["op"]
    if op == "read_workbook":
        return workbook.verification(step)
    fields = {"op", "contains", "absent", "equals", "return_as", "mode"}
    if "return_as" in step and step["return_as"] not in {"text", "integer"}:
        raise ValueError("Unknown return value projection")
    if op == "read" and "window" in step and "element" not in step and "integer_after" in step:
        fields.add("integer_after")
        _text(step["integer_after"], "observed integer label", 128)
        if step.get("return_as", "integer") != "integer":
            raise ValueError("A labeled integer returns an integer")
    field_read = op == "read" and "element" in step and "field" in step
    if field_read:
        fields.add("field")
        if step["field"] not in source_evidence.CONTROL_FIELDS:
            raise ValueError("Read a named control's value, document_text or description")
    supports_ensure = (
        not metadata["read_only"] and (op in {"read_text", "read_file"} or field_read) and "equals" in step
    )
    if "mode" in step and (step["mode"] != "ensure" or not supports_ensure):
        raise ValueError("Ensure requires an exact target element or file value on a write method")
    if op in {"read", "read_text", "list_windows"}:
        _text(step.get("app"), "verification application")
        fields.add("app")
    if op in {"read", "read_text"}:
        fields.add("window")
        if "window" in step:
            _text(step["window"], "verification window title")
    if op == "read_text" or (op == "read" and "element" in step):
        fields.add("element")
        locators.named_path(step.get("element"))
    if op == "read_file":
        fields.add("path")
        if step.get("field") == "last_line":
            fields.add("field")
        _text(step.get("path"), "verification path", 4096)
        if not Path(step["path"]).is_absolute():
            raise ValueError("File verification needs an absolute path")
    if op == "list_apps":
        fields.add("running_only")
        if not isinstance(step.get("running_only", False), bool):
            raise ValueError("running_only must be boolean")
    for field in ("contains", "absent"):
        markers = step.get(field, [])
        if not isinstance(markers, list):
            raise TypeError(f"{field} must list observed text")
        for marker in markers:
            _text(marker, f"{field} marker")
    if "equals" in step and (not isinstance(step["equals"], str) or len(step["equals"]) > 12000):
        raise ValueError("Exact verification needs at most 12000 characters")
    if set(step) - fields:
        raise ValueError(f"Unknown verification fields for {op}")
    if not metadata["read_only"] and not _has_check(step) and not _calculator_method(metadata):
        raise ValueError("A function that changes the desktop needs an observable result check")
    return step


def _has_check(step):
    return bool(step.get("contains") or step.get("absent") or "equals" in step)


def _observed(step, text):
    if step.get("op") == "read_workbook":
        return text == canonical(step["cells"])
    return (
        all(marker in text for marker in step.get("contains", []))
        and all(marker not in text for marker in step.get("absent", []))
        and ("equals" not in step or text == step["equals"])
        and ("integer_after" not in step or _labeled_integer(text, step["integer_after"]) is not None)
    )


def _labeled_integer(text, label):
    # The label and integer belong on the same line, and the observation must identify one value.
    if text.count(label) != 1:
        return None
    match = re.match(r"[ \t]*([+-]?[0-9]+)(?!\w|[.,][0-9])", text.partition(label)[2])
    return int(match[1]) if match and len(match[1]) <= 32 else None


def _last_line(text):
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.removesuffix("\n").rsplit("\n", 1)[-1]


def _printed_file_lines(code, text, path):
    """Read complete file values actually printed by the source, including a labeled repr."""
    names = {}

    def from_file(node):
        if isinstance(node, ast.Name):
            return names.get(node.id) is True
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        if isinstance(func, ast.Name) and func.id == "open" and node.args:
            return path_value(node.args[0]) == path
        if isinstance(func, ast.Attribute):
            if func.attr == "read_text":
                return path_value(func.value) == path
            if func.attr in {"read", "decode"} and not (func.attr == "read" and (node.args or node.keywords)):
                return from_file(func.value)
        return False

    def path_value(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return names.get(node.id)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Path" and node.args:
            return path_value(node.args[0])
        return None

    try:
        nodes = sorted(ast.walk(ast.parse(code)), key=lambda node: getattr(node, "lineno", 0))
    except (SyntaxError, RecursionError):
        return
    for node in nodes:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            names[node.targets[0].id] = True if from_file(node.value) else path_value(node.value)
        if isinstance(node, ast.With):
            for item in node.items:
                if isinstance(item.optional_vars, ast.Name):
                    names[item.optional_vars.id] = from_file(item.context_expr)
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != "print":
            continue
        if not node.args or node.keywords or not all(isinstance(arg, ast.Constant) for arg in node.args[:-1]):
            continue
        arg = node.args[-1]
        prefix = "".join(str(arg.value) + " " for arg in node.args[:-1])
        if (
            isinstance(arg, ast.Call)
            and isinstance(arg.func, ast.Name)
            and arg.func.id == "repr"
            and len(arg.args) == 1
        ):
            if from_file(arg.args[0]):
                for line in text.splitlines():
                    candidate = line.removeprefix(prefix)
                    if not line.startswith(prefix) or not candidate.startswith(("b'", 'b"', "'", '"')):
                        continue
                    try:
                        value = ast.literal_eval(candidate)
                        if isinstance(value, bytes):
                            value = value.decode("utf-8")
                    except (SyntaxError, ValueError):
                        continue
                    if isinstance(value, str):
                        yield _last_line(value)
        elif (
            from_file(arg)
            and sum(isinstance(n, ast.Name) and n.id == "print" for n in nodes) == 1
            and text.startswith(prefix)
        ):
            # Only a single print can delimit an unquoted multiline file value in stdout.
            yield _last_line(text[len(prefix) :].removesuffix("\n"))


def had_input(call):
    return (
        any(row.get("status") in {"dispatched", "verified"} for row in call["progress"].get("receipts", []))
        or "\nLaunch: " in "\n" + call["content"]
    )


def check_history(metadata, examples, evidence, execution_ids):
    step = verification(metadata, examples)
    if not isinstance(execution_ids, list) or not execution_ids or any(type(item) is not int for item in execution_ids):
        raise ValueError("Name the successful source execution IDs that support the function")
    calls = []
    for call in evidence["calls"]:
        progress = call["progress"]
        if (
            progress.get("executionId") in execution_ids
            and progress.get("completion") == "finished"
            and not call["is_error"]
        ):
            calls.append(call)
    if {call["progress"]["executionId"] for call in calls} != set(execution_ids):
        raise ValueError("The function cites an incomplete or unsuccessful source execution")
    if not metadata["read_only"] and not any(had_input(call) for call in calls):
        raise ValueError("The selected source executions do not show the desktop action")
    start = max((index for index, call in enumerate(calls) if had_input(call)), default=0)
    if step["op"] == "read" and "element" in step:
        eligible = {call["progress"]["executionId"] for call in calls[start:]}
        rows = source_evidence.recorded_controls(evidence["calls"], step, eligible)
        values = (source_evidence.control_value(row, step["field"]) for row in rows) if "field" in step else rows
        if any(value is not None and _observed(step, value) for value in values):
            return
        raise ValueError(
            f"The selected source executions do not establish the read outcome on {step['element']} in {step['app']!r}"
        )
    for call in calls[start:]:
        if _calculator_method(metadata):
            from .calculator import recorded_value, verify_result

            value = recorded_value(step, call)
            if value is not None and verify_result(metadata, examples, str(value), value):
                return
            continue
        if _recorded_observation(step, call):
            return
    raise ValueError(f"The selected source executions do not establish the {step['op']} outcome")


def _recorded_observation(step, call):
    text, code, op = call["content"], call["code"], step["op"]
    if op == "read_workbook":
        return workbook.recorded(step, code, text)
    if op == "read_file":
        if step["path"] not in code and step["path"] not in text:
            return False
        observed_call = re.search(r"\bopen\s*\(|\.\s*read_text\s*\(", code)
    else:
        observed_call = re.search(rf"\.\s*{op}\s*\(", code) or (
            op == "read" and step["app"] in text and "Window " in text
        )
    if not observed_call:
        return False
    if op == "read_file" and step.get("field") == "last_line":
        return "\n…\n" not in text and any(
            _observed(step, line) for line in _printed_file_lines(code, text, step["path"])
        )
    if "\n…\n" in text and ("equals" in step or step.get("absent")):
        return False
    if "equals" in step:
        expected = step["equals"]
        if any(line.strip() in {repr(expected), repr(expected.encode())} for line in text.splitlines()):
            text = expected
    return bool(_observed(step, text) and (_has_check(step) or text.strip()))


class _Desktop:
    """Record actual SDK input attempts in a single invocation, including partial effects."""

    def __init__(self, target, writes, *, read_only=False, root=False, element=False):
        self._target, self._writes, self._read_only, self._root = target, writes, read_only, root
        self._element = element
        self._executor = getattr(target, "_executor", None)

    def __getattr__(self, name):
        if name in {"target", "point", "drag"} or (
            name in {"click", "scroll", "focus", "perform_action", "open_menu"} and not self._element
        ):
            raise ValueError("Address the control through a named semantic element path")
        if self._root and name in _WRITES:
            raise ValueError("Address the application window or a named semantic element path for input")
        if name not in _HANDLES | _READS | _WRITES or name in _FILE_READS:
            raise AttributeError(name)
        operation = getattr(self._target, name)
        read_only_app_lookup = self._root and name == "app" and self._read_only
        can_report_launch = name == "read" and not self._root and not self._read_only

        def invoke(*args, **kwargs):
            if name in _HANDLES:
                if name == "element":
                    locators.named_path(args[0] if args else kwargs.get("target"))
                if read_only_app_lookup and (args or "selector" in kwargs):
                    selector = args[0] if args else kwargs.pop("selector")
                    matches = [
                        row
                        for row in self._target.list_apps()
                        if row.is_running and selector in (row.id, row.display_name)
                    ]
                    if len(matches) != 1:
                        raise ValueError("No unique running application for the verification")
                    args = (matches[0].id,)
                return _Desktop(
                    operation(*args, **kwargs), self._writes, read_only=self._read_only, element=name == "element"
                )
            if name not in _WRITES:
                try:
                    value = operation(*args, **kwargs)
                except ComputerUseError as error:
                    if error.effect != "none":
                        self._writes.append({"method": name, "effect": error.effect})
                    raise
                if can_report_launch and "\nLaunch: " in "\n" + value.text:
                    self._writes.append({"method": "launch", "effect": "unknown"})
                return value
            if self._read_only:
                raise ValueError(f"Read-only function cannot dispatch {name}")
            attempt = {"method": name, "effect": "unknown"}
            self._writes.append(attempt)
            try:
                value = operation(*args, **kwargs)
            except ComputerUseError as error:
                attempt["effect"] = error.effect
                raise
            attempt["status"] = value.status
            return value

        return invoke


class _MissingTarget(ValueError):
    """The verifier's specific target is absent from its current scope."""


def _application(computer, name):
    matches = [row for row in computer.list_apps() if row.display_name == name and row.is_running]
    if not matches:
        raise _MissingTarget(f"No running application named {name}")
    if len(matches) != 1:
        raise ValueError(f"No unique running application named {name}")
    return computer.app(matches[0].id)


@dataclass(frozen=True)
class _Readback:
    value: str | list[str]
    complete: bool = True
    verified_file_text: str | None = None

    @property
    def text(self):
        return "\n".join(self.value) if isinstance(self.value, list) else self.value

    def matches(self, step):
        text = self.text
        if self.complete:
            return _observed(step, text)
        if any(marker in text for marker in step.get("absent", [])):
            return False
        if "equals" in step and not step["equals"].startswith(text):
            return False
        if step.get("absent") or "equals" in step or "integer_after" in step or not _observed(step, text):
            raise ValueError("The observation is incomplete; the outcome condition could not be decided")
        return True

    def returned_value(self, step):
        if not self.complete:
            raise ValueError("The observation is incomplete; the returned value could not be verified")
        if "integer_after" in step:
            value = _labeled_integer(self.text, step["integer_after"])
            if value is None:
                raise ValueError("The observation did not report a unique labeled integer")
            return value
        projection = step.get("return_as")
        if projection == "integer":
            if not re.fullmatch(r"[+-]?[0-9]+", self.text.strip()):
                raise ValueError("The observed text is not an integer")
            return int(self.text)
        return self.text if projection == "text" else self.value


def _saved_last_line(path, returned_text):
    # Seek near EOF for the common setter. Verify a full document return against the same open file.
    with path.open("rb") as stream:
        start = max(0, stream.seek(0, 2) - 48006)
        stream.seek(start)
        tail = stream.read()
        normalized = tail.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        _, boundary, line = normalized.removesuffix(b"\n").rpartition(b"\n")
        if start and not boundary:
            return _Readback("", False)
        value = line.decode("utf-8")
        verified = None
        if isinstance(returned_text, str) and returned_text != value:
            if not start:
                if normalized.decode("utf-8") == returned_text:
                    verified = returned_text
            else:
                stream.seek(0)
                offset = 0
                with TextIOWrapper(stream, encoding="utf-8") as reader:
                    for chunk in iter(lambda: reader.read(65536), ""):
                        if not returned_text.startswith(chunk, offset):
                            break
                        offset += len(chunk)
                    else:
                        if offset == len(returned_text):
                            verified = returned_text
        return _Readback(value[:12000], len(value) <= 12000, verified)


def _read(computer, step, *, returned_text=None):
    op = step["op"]
    if op == "read_workbook":
        return _Readback(workbook.read(step))
    if op == "read_file":
        if step.get("field") == "last_line":
            return _saved_last_line(Path(step["path"]), returned_text)
        with Path(step["path"]).open(encoding="utf-8") as stream:
            text = stream.read(12001)
        return _Readback(text[:12000], len(text) <= 12000)
    if op == "list_apps":
        return _Readback(
            [row.display_name for row in computer.list_apps() if row.is_running or not step.get("running_only")]
        )
    name = step["app"]
    if op == "list_windows" or "window" in step:
        catalogue = computer.list_windows(app_name=name)
        windows = catalogue.windows
        complete = not getattr(catalogue, "stop_reasons", ())
        if op == "list_windows":
            return _Readback([window.title or "" for window in windows], complete)
        matches = [window for window in windows if window.title == step["window"]]
        if not matches and complete:
            raise _MissingTarget(f"No window {step['window']!r} for {name}")
        if len(matches) != 1:
            raise ValueError(f"No unique current window {step['window']!r} for {name}")
        app, scope = computer.app(matches[0].app_id), {"window": matches[0].window_ref}
    else:
        app, scope = _application(computer, name), {}
    if op == "read_text":
        page = app.element(step["element"], fresh=True, **scope).read_text(length=12000)
        return _Readback(page.text, getattr(page, "next", None) is None)
    if "element" in step:
        if not scope:
            app.read()  # Establish the current application lookup scope for this new handle.
        row = source_evidence.element_row(app.element(step["element"], fresh=True, **scope).read().text)
        if "field" in step:
            value = source_evidence.control_value(row, step["field"])
            if value is None:
                raise _MissingTarget(f"The named control did not report its {step['field']}")
            return _Readback(value)
        return _Readback(row)
    return _Readback(app.read(full=True, **scope).text)


def _already_satisfied(computer, step):
    """Decide whether this command's declared business outcome predates its input."""
    try:
        before = _read(computer, step)
    except (FileNotFoundError, _MissingTarget):
        return False
    if not before.matches(step):
        return False
    if step.get("mode") == "ensure":
        return True
    raise ValueError("The requested outcome already matched before input; this check cannot distinguish a new change")


def confirmed(artifact, parameters, reply):
    acceptance = reply.get("acceptance") or {}
    evidence = acceptance.get("evidence") or {}
    scope, expected = artifact.expectation(parameters)
    if artifact.definition["acceptance"] == ACCEPTANCE and evidence.get("return_sha256") != fingerprint(
        reply.get("value")
    ):
        return False
    return (
        reply.get("status") == "succeeded"
        and reply.get("definition") == artifact.definition
        and reply.get("parameters") == parameters
        and acceptance.get("value") == "TRUE"
        and acceptance.get("scope") == scope
        and acceptance.get("condition") == artifact.definition["acceptance"]
        and bool(reply.get("execution_id"))
        and evidence.get("execution_id") == reply["execution_id"]
        and evidence.get("expected_sha256") == expected
    )


def _matches_return(metadata, verify, observed, value):
    if observed.verified_file_text is not None and value == observed.verified_file_text:
        return True
    if canonical(value) == canonical(observed.returned_value(verify)):
        return True
    # Older choice setters declare a single input marker and return the displayed scalar.
    # The complete value must be present on the fixed control, even when its children list every option.
    markers = metadata["verify"].get("contains", [])
    return (
        not metadata["read_only"]
        and verify["op"] == "read"
        and "element" in verify
        and "field" not in verify
        and "return_as" not in verify
        and len(markers) == 1
        and isinstance(markers[0], dict)
        and set(markers[0]) == {"input"}
        and verify["contains"] == [value]
        and source_evidence.control_value(observed.text) == value
    )


def _accept_output(metadata, parameters, verify, observed, returned, writes):
    if _calculator_method(metadata):
        from .calculator import verify_result

        if not observed.complete:
            raise ValueError("Incomplete Calculator display")
        if metadata["method"] == "calculate" and not any(w.get("status") in {"dispatched", "verified"} for w in writes):
            return "FALSE", "No Calculator input was dispatched."
        if not verify_result(metadata, parameters, observed.text, returned.get("value")):
            return "FALSE", "The returned or expected value disagrees with the independently read Calculator result."
    elif (metadata["read_only"] or returned) and (
        "value" not in returned or not _matches_return(metadata, verify, observed, returned["value"])
    ):
        return "FALSE", "The function return does not match the independently observed value."
    return ("TRUE" if observed.matches(verify) else "FALSE"), observed.text[:4000]


def _execution_timeout(verify):
    # Window selection, per-cell GUI input and saving share one absolute deadline.
    # The MCP host separately detects lack of native command progress.
    if verify["op"] == "read_workbook":
        return min(240, 40 + 8 * len(verify["cells"]))
    return 40


async def _run(computer, artifact, parameters, metadata):
    verify = verification(metadata, parameters)
    writes = []
    desktop = _Desktop(computer, writes, read_only=metadata["read_only"], root=True)
    returned = {}

    def capture(event):
        if event["kind"] == "function_return" and event["value"] is not None:
            returned["value"] = json.loads(canonical(event["value"]))

    result = await execute(
        artifact.path,
        desktop,
        parameters,
        partial(_already_satisfied, computer, verify),
        emit=capture,
        checkpoint=lambda: None,
        select=lambda definition: Selection(
            definition == artifact.definition, "Agent-selected revision", "selected", fingerprint(definition)
        ),
        timeout_s=_execution_timeout(verify),
    )
    detail = (result.failure or {}).get("detail", "")
    if result.status == "awaiting_acceptance":
        try:
            verifier = ProgramContext(
                artifact,
                parameters,
                result.deadline_at_s - monotonic(),
                lambda _: None,
                lambda: None,
                None,
                getattr(computer, "_executor", None),
            )
            async with asyncio.timeout_at(result.deadline_at_s):
                observed = await verifier.step(
                    verify["op"], partial(_read, computer, verify, returned_text=returned.get("value"))
                )
            value, detail = _accept_output(metadata, parameters, verify, observed, returned, writes)
        except Exception as error:  # noqa: BLE001 - the outcome can still be uncertain after successful dispatch
            value, detail = "UNKNOWN", str(error)
        result = conclude(
            result,
            Check(
                result.acceptance_condition,
                value,
                result.scope,
                {
                    "expected_sha256": result.expected_sha256,
                    "execution_id": result.execution_id,
                    "return_sha256": fingerprint(returned.get("value")),
                },
                monotonic(),
            ),
        )
    affected = any(write["effect"] != "none" for write in writes)
    effect = "none" if not affected else "confirmed" if result.status == "succeeded" else "unknown"
    return {
        "status": result.status,
        "effect": effect,
        "detail": detail,
        "definition": result.program,
        "execution_id": result.execution_id,
        "parameters": parameters,
        "duration_s": result.duration_s,
        "steps": result.steps,
        "input_attempts": writes,
        "failure": result.failure,
        "acceptance": asdict(result.acceptance) if result.acceptance else None,
        **(returned if result.status == "succeeded" else {}),
    }


async def _dispatch(computer, bundle, parameters):
    with TemporaryDirectory(prefix="computer-use-workflow-") as directory:
        path = Path(directory)
        (path / "manifest.json").write_text(canonical(bundle["manifest"]), encoding="utf-8")
        (path / "program.py").write_text(bundle["source"], encoding="utf-8")
        try:
            artifact = Artifact.read(path)
            if artifact.definition != bundle["definition"] or artifact.definition["acceptance"] != ACCEPTANCE:
                raise ValueError("Desktop function implementation differs on the MCP host")
            metadata = function_from(artifact)
            parameters = artifact.parameters(parameters)
            verification(metadata, parameters)
        except (ValueError, SyntaxError, TypeError, KeyError) as error:
            return {"status": "refused", "effect": "none", "detail": str(error)}
        return await _run(computer, artifact, parameters, metadata)


def run_worker(computer, bundle, parameters):
    executor = getattr(computer, "_executor", None) or session_executor()
    return executor.run(lambda: _dispatch(computer, bundle, parameters))


def script(artifact, parameters):
    bundle = {"manifest": artifact.manifest, "source": artifact.source.decode(), "definition": artifact.definition}
    return (
        "from computer_use_agent.compile.workflow import run_worker as _compile_function\n"
        f"report_result(_compile_function(computer, {bundle!r}, {parameters!r}))"
    )
