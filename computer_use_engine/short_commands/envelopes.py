# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Translate a complete, single model invocation to a candidate short command."""

from __future__ import annotations

import json
import re

# Only the outermost, exact envelope is eligible. Keep parameter data literal:
# no XML entity expansion, embedded markup, optional closing tags or second call.
_NAMESPACE = r"(?P<ns>(?:(?P<bars>｜{1,2})DSML(?P=bars) )?)"
_CALL = re.compile(
    rf'<{_NAMESPACE}(?P<tag>calls|tool_use)>\s*<(?P=ns)invoke name="(?P<op>[a-z]+)">'
    r"(?P<body>.*?)</(?P=ns)invoke>\s*</(?P=ns)(?P=tag)>",
    re.DOTALL,
)
_PARAM = re.compile(
    rf'<{_NAMESPACE}parameter name="(?P<key>[a-z]+)"(?: string="(?P<string>true|false)")?>'
    r"(?P<value>[^<]*)</(?P=ns)parameter>\s*"
)
_ADDRESS = re.compile(r"\[[0-9]+]|@w?[0-9]+|\([0-9]+,\s*[0-9]+\)")
_INVALID = "Expected one complete desktop action with unambiguous arguments, without tool tags."


def _parameters(call: re.Match[str]) -> dict[str, str]:
    body = call["body"].strip()
    result = {}
    pos = 0
    while pos < len(body):
        field = _PARAM.match(body, pos)
        if not field or field["ns"] != call["ns"] or field["key"] in result:
            raise ValueError(_INVALID)
        numeric = field["key"] in {"x", "y", "target", "num"} and re.fullmatch(r"[0-9]+", field["value"])
        if field["string"] == "false" and not numeric:
            raise ValueError(_INVALID)
        result[field["key"]] = field["value"]
        pos = field.end()
    return result


def _action(op: str, args: dict[str, str]) -> str:
    point = op in {"click", "double", "right"} and args.keys() == {"x", "y"}
    if point and all(re.fullmatch(r"[0-9]+", value) for value in args.values()):
        return f"{op}({args['x']},{args['y']})"
    if len(args) != 1:
        raise ValueError(_INVALID)
    key, value = next(iter(args.items()))
    if op == "computer" and key in {"action", "command", "code"}:
        return value.strip()
    if op in {"apps", "windows", "read"} and key == "command" and value == op:
        return op
    if op in {"open", "click", "read"} and key in {"target", "num"}:
        if re.fullmatch(r"[0-9]+", value):
            return f"{op} {value}"
        if key == "target" and _ADDRESS.fullmatch(value):
            return op + value
    if op == "open" and key in {"name", "string"}:
        return op + json.dumps(value, ensure_ascii=False)
    if op in {"type", "paste"} and key in {"text", "content"}:
        return op + json.dumps(value, ensure_ascii=False)
    if op == "key" and key in {"key", "code"} and re.fullmatch(r"[a-zA-Z0-9]+(?:\+[a-zA-Z0-9]+)*", value):
        return f"key{{{value}}}"
    raise ValueError(_INVALID)


def unwrap_action(source: str) -> str:
    """Require a matching envelope before handing the result to the normal parser."""
    if query := re.fullmatch(r"<tool_call>\s*<function=(read|apps|windows)>\s*</function>\s*</tool_call>", source):
        return query[1]
    if target := re.fullmatch(r"<target>(.*?)</target>", source, re.DOTALL):
        return target[1].strip()
    if direct := re.fullmatch(r"<(click|open|read)>([^<]+)</\1>", source):
        address = direct[2].strip()
        if _ADDRESS.fullmatch(address):
            return direct[1] + address
    call = _CALL.fullmatch(source)
    if not call or bool(call["ns"]) != (call["tag"] == "calls"):
        raise ValueError(_INVALID)
    return _action(call["op"], _parameters(call))
