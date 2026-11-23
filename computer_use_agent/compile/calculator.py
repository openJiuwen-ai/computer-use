# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compile integer arithmetic observed in the macOS Calculator into independently checked methods."""

import ast
import inspect
import re
from types import SimpleNamespace

from . import workflow

DISPLAY = [{"role": "scrollArea", "identifier": "StandardInputView"}, {"role": "staticText"}]
_NAMES = {"calculator", "计算器", "計算機", "計算器"}
_OBSERVATION = re.compile(r'^App: "([^"\n]+)"|^Window \d+: "([^"\n]*)"(?:, App: "([^"\n]+)")?', re.MULTILINE)
_EXPR = re.compile(r"(?<![\d.])(-?\d{1,9})\s*(\+|加上?|plus|−|-|减去?|minus)\s*(-?\d{1,9})(?![\d.])", re.IGNORECASE)
_OPERATOR = {"+": "+", "加": "+", "加上": "+", "plus": "+", "-": "-", "−": "-", "减": "-", "减去": "-", "minus": "-"}


def _plain(text):
    return re.sub(r"[\u061c\u200e\u200f\u2066-\u2069]", "", text).strip().replace("−", "-")


def _integer(text):
    value = _plain(text)
    if not re.fullmatch(r"-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", value):
        raise ValueError("Calculator display does not contain a complete integer")
    return int(value.replace(",", ""))


def _bind(computer, app_name, window_title, launch):
    windows = computer.list_windows(app_name=app_name).windows
    if not windows and launch:
        computer.app("com.apple.calculator").read()
        windows = computer.list_windows(app_name=app_name).windows
    matches = [row for row in windows if row.title == window_title]
    if len(matches) != 1:
        raise ValueError("No unique Calculator window matching the recorded layout")
    row = matches[0]
    return computer.app(row.app_id), row.window_ref


def _display(app, window, path):
    page = app.element(path, window=window, fresh=True).read_text()
    if page.next is not None:
        raise ValueError("Calculator display was truncated")
    return _plain(page.text)


# The bodies below are copied into the importable method revision, together with its literal bindings.
_READ = '''def read_display(computer):
    """Read the integer currently shown in the Calculator window."""
    app, window = _bind(computer, APP, WINDOW, False)
    return _integer(_display(app, window, DISPLAY))
'''
_CALCULATE = '''def calculate(computer, *, left, operator, right):
    """Enter a new expression and return its displayed integer result."""
    if type(left) is not int or type(right) is not int or operator != OPERATOR:
        raise ValueError("Use two integer operands and the published operator")
    lower = -999999999 if SIGNED else 0
    if not lower <= left <= 999999999 or not lower <= right <= 999999999:
        raise ValueError("Operands are outside this method's supported range")
    app, window = _bind(computer, APP, WINDOW, True)
    _display(app, window, DISPLAY)
    app.press_key("Escape", window=window)
    if _integer(_display(app, window, DISPLAY)) != 0:
        raise ValueError("Calculator did not clear the previous expression")
    symbol = operator if right >= 0 else ("-" if operator == "+" else "+")
    expression = f"{left}{symbol}{abs(right)}"
    app.type_text(expression, window=window)
    if _display(app, window, DISPLAY).replace(",", "") != expression:
        raise ValueError("Calculator did not show the requested expression before submission")
    app.press_key("Return", window=window)
    return _integer(_display(app, window, DISPLAY))
'''


def _code(step, inputs, signed):
    bindings = f"APP = {step['app']!r}\nWINDOW = {step['window']!r}\nDISPLAY = {DISPLAY!r}"
    functions = [inspect.getsource(function).rstrip() for function in (_plain, _integer, _bind, _display)]
    if inputs:
        bindings += f"\nOPERATOR = {inputs['operator']['value']!r}\nSIGNED = {signed!r}"
    return "\n\n".join(["import re", bindings, *functions, _CALCULATE if inputs else _READ])


def verify_step(metadata, inputs):
    spec = metadata["verify"]
    app, window = spec.get("app"), spec.get("window")
    if not isinstance(app, str) or app.casefold() not in _NAMES or not window:
        raise ValueError("Calculator verification requires the recorded application and window")
    return {"op": "read_text", "app": app, "window": window, "element": DISPLAY, "return_as": "integer"}


def verify_result(metadata, inputs, observed, returned):
    if type(returned) is not int:
        return False
    try:
        if _integer(observed) != returned:
            return False
    except ValueError:
        return False
    if metadata["method"] == "read_display":
        return True
    if inputs["operator"] == "+":
        return returned == inputs["left"] + inputs["right"]
    return inputs["operator"] == "-" and returned == inputs["left"] - inputs["right"]


def _windows(content):
    app_name = None
    headers = list(_OBSERVATION.finditer(content))
    for index, header in enumerate(headers):
        app, title, explicit_app = header.groups()
        if app:
            app_name = app
            continue
        end = headers[index + 1].start() if index + 1 < len(headers) else len(content)
        yield title, explicit_app or app_name, content[header.end() : end]


def recorded_value(step, call):
    """Recover only the displayed value, excluding numbers in buttons and other windows."""
    content, code = call["content"], call["code"]
    readings = []
    for title, app, body in _windows(content):
        if (title, app) != (step["window"], step["app"]):
            continue
        matches = re.finditer(
            r"^(?!-)[^\n]*(?:scrollArea|scroll area|滚动区|捲動區)[^\n]*(?:StandardInputView|编辑字段|編輯欄位|input|entry)"
            r"[^\n]*\n[+~ ]?\s*(?:\d+\s+)?(?:text|staticText|静态文本)\s+([^\n]+)",
            body,
            re.IGNORECASE | re.MULTILINE,
        )
        for match in matches:
            try:
                readings.append(_integer(match[1]))
            except ValueError:
                readings.append(None)
    if readings:
        return readings[-1]
    if ".read_text(" in code:
        # MCP expression values can be displayed as a repr rather than stdout.
        for line in reversed(content.splitlines()):
            raw = line.strip()
            if raw[:1] in {"'", '"'}:
                try:
                    raw = ast.literal_eval(raw)
                except (SyntaxError, ValueError):
                    continue
            if isinstance(raw, str):
                try:
                    return _integer(raw)
                except ValueError:
                    continue
    return None


def _binding(calls):
    for call in reversed(calls):
        for title, app, _ in _windows(call["content"]):
            if app and app.casefold() in _NAMES:
                return {"app": app, "window": title}
    return None


def _requested_expression(request):
    matches = list(_EXPR.finditer(request))
    if len(matches) != 1:
        return None
    left, operator, right = matches[0].groups()
    return {"left": int(left), "operator": _OPERATOR[operator.casefold()], "right": int(right)}


def _whole_task_request(instruction):
    # Wording about saving the entire task adds no new desktop semantics. A
    # remaining action, object or modifier goes through scope-aware inference.
    residue = re.sub(
        r"请|帮我|麻烦|刚才|刚刚|刚|之前|上次|上一步|刚完成|完成|这个|那个|这次|一下|一起|"
        r"全部|整个|完整|可复用|可重复|常用|编译|封装|整理|生成|提炼|保存|变成|作为|成|为|到|"
        r"独立|一个|一份|函数库|应用包|程序|函数|方法|任务|操作|流程|工作|记录|做|你|我|了|把|将|的|它|这|并|"
        r"\b(?:please|compile|package|save|turn|make|create|convert|store|as|into|a|an|the|"
        r"this|that|it|last|previous|entire|whole|just|completed|task|work|steps|operation|workflow|"
        r"reusable|function|method|program|library)\b|[\W_]+",
        "",
        instruction.casefold(),
    )
    return not residue


def _only_read_display(instruction):
    return (
        re.fullmatch(
            r"(?:请|只|仅|把|将|编译|提取|刚才的)*"
            r"(?:读|读取|读出)(?:当前|计算器|屏幕|上的|的|显示|显示的|数字|值|整数)+"
            r"(?:这一步|这个步骤|这一段|这部分|这个操作|编译|一下|成方法)*"
            r"|(?:compile )?(?:only )?(?:the )?read(?:ing)? (?:the )?(?:current )?(?:calculator )?display(?: step)?",
            instruction.strip().rstrip("。.!！"),
            re.IGNORECASE,
        )
        is not None
    )


def proposal(evidence, *, revision=None):
    """Recognize a recorded Calculator outcome. Other tasks keep the ordinary inference route."""
    calls = [c for c in evidence["calls"] if not c["is_error"] and c["progress"].get("completion") == "finished"]
    scope = _binding(calls)
    if scope is None:
        return None
    request = evidence["request"]
    scope_request = evidence.get("instruction", "")
    read_only_scope = bool(scope_request) and _only_read_display(scope_request)
    if scope_request and not read_only_scope and not revision and not _whole_task_request(scope_request):
        return None  # Let the model resolve other explicit partial or compound instructions.
    values = None if read_only_scope else _requested_expression(request)
    signed = False
    if revision:
        previous = revision.get("previous") or {}
        if revision.get("id") != "calculator.calculate" or previous.get("method") != "calculate":
            return None
        if not re.search(r"负数|負數|negative|signed", revision.get("instruction", ""), re.IGNORECASE):
            return None
        values = {name: item["value"] for name, item in previous["inputs"].items()}
        signed = True
    elif not any(name in request.casefold() for name in _NAMES) and not re.search(
        r"显示|显示值|display", request, re.IGNORECASE
    ):
        return None
    step = {"op": "read_text", **scope, "element": DISPLAY, "return_as": "integer"}
    writes = [i for i, c in enumerate(calls) if workflow.had_input(c)]
    last_write = writes[-1] if writes else 0
    values_seen = [v for c in calls[last_write:] if (v := recorded_value(step, c)) is not None]
    if not values_seen:
        return None
    method = "calculate" if values else "read_display"
    if values:
        if not writes or not verify_result({"method": method}, values, str(values_seen[-1]), values_seen[-1]):
            return None
        signed |= min(values["left"], values["right"]) < 0
    elif not read_only_scope and (
        writes or not re.search(r"读|显示|顯示|read|display|shown|show|what", request, re.IGNORECASE)
    ):
        return None
    inputs = {name: {"value": value, "meaning": f"Calculator {name}"} for name, value in (values or {}).items()}
    purpose = "Read the current integer displayed by Calculator / 读取计算器显示的整数"
    if values:
        bounds = "signed integers (including negative operands)" if signed else "non-negative integers"
        purpose = f"Use Calculator / 计算器 to compute two {bounds} with {values['operator']!r}, updating its display"
    return {
        "package": "calculator",
        "method": method,
        "title": f"Calculator {method}",
        "intent": purpose,
        "inputs": inputs,
        "code": _code(step, inputs, signed),
        "verify": step,
        "source_execution_ids": [
            call["progress"]["executionId"] for call in (calls[last_write:] if read_only_scope else calls)
        ],
    }


def admission_cases(candidate):
    """Keep the demonstrated example when expanding to either negative operand."""
    if candidate["method"] == "read_display":
        return [{}]
    original = {key: spec["value"] for key, spec in candidate["inputs"].items()}
    cases = [original]
    if "SIGNED = True" in candidate["code"].splitlines():
        cases.extend([{**original, "left": -17, "right": 8}, {**original, "left": 17, "right": -8}])
    return cases


class _CaseDesktop:
    """An isolated Calculator display for deterministic candidate regression, never a live acceptance."""

    def __init__(self, step, case):
        self.app_name, self.window_title = step["app"], step["window"]
        self.reference = case
        self.text = "56"  # Independent prior result; the candidate must clear and enter its new expression.
        self.submits = 0

    def list_windows(self, *, app_name):
        row = SimpleNamespace(title=self.window_title, window_ref=self.reference, app_id=self.reference)
        return SimpleNamespace(windows=[row] if app_name == self.app_name else [])

    def app(self, selector):
        if selector != self.reference:
            raise ValueError("Calculator regression case selected the wrong application")
        return self

    def element(self, path, *, window, fresh):
        if path != DISPLAY or window != self.reference or not fresh:
            raise ValueError("Calculator regression case selected the wrong display")
        return self

    def read_text(self, **_):
        return SimpleNamespace(text=self.text, next=None)

    def type_text(self, value, *, window):
        if window != self.reference or self.text != "0":
            raise ValueError("Calculator regression case entered into the wrong window or uncleared expression")
        self.text = value
        return SimpleNamespace(status="dispatched")

    def press_key(self, key, *, window):
        if window != self.reference:
            raise ValueError("Calculator regression case selected the wrong window")
        if key == "Escape":
            self.text = "0"
        elif key == "Return":
            self.submits += 1
            match = re.fullmatch(r"(-?[0-9]+)([+-])([0-9]+)", self.text)
            if not match:
                raise ValueError("Calculator regression case received an invalid expression")
            left, symbol, right = match.groups()
            self.text = str(int(left) + int(right) if symbol == "+" else int(left) - int(right))
        else:
            raise ValueError(f"Calculator regression case received unsupported key {key}")
        return SimpleNamespace(status="dispatched")


async def check_revision(artifact, metadata, candidate):
    """Exercise actual immutable candidate bytes on the original and newly supported inputs."""
    checks = []
    for index, inputs in enumerate(admission_cases(candidate), start=101):
        desktop = _CaseDesktop(verify_step(metadata, inputs), index)
        values = {**inputs, workflow.SCOPE: artifact.definition["id"]}
        result = await workflow._run(desktop, artifact, values, metadata)
        if not workflow.confirmed(artifact, values, result) or desktop.submits != 1:
            raise ValueError(f"Calculator revision regression failed for {inputs}: {result['detail']}")
        checks.append(
            {
                "kind": "isolated_calculator",
                "parameters": inputs,
                "value": result["value"],
                "definition": result["definition"],
                "execution_id": result["execution_id"],
                "acceptance": result["acceptance"],
            }
        )
    return checks
