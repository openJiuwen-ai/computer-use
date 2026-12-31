"""Model syntax on top of the SDK's one-line action grammar."""

import json
import re

from computer_use.realtime_interface import parse

from .common import pack
from .windows import UnknownWindow

PAGE_NUMBER = r"(?:0?\.[0-9]+|1(?:\.0+)?)"
_TEXT = {
    "open": ("app", "application", "application name or bundle ID", "name"),
    "list_apps": ("query", "app"),
    "list_windows": ("query", "app"),
    "key": ("key", "keys"),
    "type": ("text",),
    "paste": ("text",),
    "select": ("text",),
    "replace": ("text", "value"),
}
_POINTER = {"click", "double", "right_click", "scroll"}


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate argument")
    return data


def _integer(value):
    if type(value) not in (int, str) or not re.fullmatch(r"0|[1-9][0-9]{0,8}", str(value)):
        raise ValueError("Expected a non-negative integer")
    return str(value)


def _take(row, *fields):
    for field in fields:
        if field in row:
            return row.pop(field)
    raise ValueError(f"Missing {fields[0]}")


def _target(row):
    if "num" in row:
        return _integer(row.pop("num"))
    value = _take(row, "ref", "target")
    # Quoted labels can consist entirely of digits.
    return pack(value) if isinstance(value, str) and value else _integer(value)


def _pointer(op, row):
    name = op.removesuffix("_xy")
    if name == "drag":
        return ["drag", *(_integer(_take(row, k)) for k in ("x1", "y1", "x2", "y2"))]
    if name == "click" and row.get("button") == "right":
        name = "right_click"
        row.pop("button")
    if op.endswith("_xy") or "x" in row or "y" in row:
        parts = [name + "_xy", _integer(_take(row, "x")), _integer(_take(row, "y"))]
    else:
        parts = [name, _target(row)]
    if name == "click" and row.get("button") == "left":
        parts.append(row.pop("button"))
    if name == "scroll":
        direction = _take(row, "direction")
        if direction not in ("up", "down", "left", "right"):
            raise ValueError("Expected a scroll direction")
        parts.append(direction)
        if "pages" in row:
            pages = str(row.pop("pages"))
            if not re.fullmatch(PAGE_NUMBER, pages) or not 0 < float(pages) <= 1:
                raise ValueError("Expected a page fraction")
            parts.append("pages=" + pages)
    return parts


def _arguments(op, row):
    if op.removesuffix("_xy") in _POINTER | {"drag"}:
        return _pointer(op, row)
    if not row and op in {"list_apps", "list_windows", "focus_window", "wait"}:
        return [op]
    if op == "wait":
        return [op, _integer(_take(row, "ms", "duration_ms"))]
    if op == "open" and ("handle" in row or "window" in row):
        handle = _take(row, "handle", "window")
        if not isinstance(handle, str) or not re.fullmatch(r"W[0-9]+", handle):
            raise ValueError("Expected a complete W reference")
        return [op, handle]
    if op not in _TEXT:
        raise ValueError("Unknown device command")
    result = [op]
    if op == "replace":
        result.append(_integer(_take(row, "num", "ref", "target")))
    value = _take(row, *_TEXT[op])
    if not isinstance(value, str) or op == "key" and not value.strip():
        raise ValueError(f"Unexpected {op} argument")
    result.append(value if op == "key" else pack(value))
    return result


def structured(row):
    """Translate a single complete invocation to the normal grammar without binding a target."""
    if isinstance(row, dict):
        if set(row) == {"type", "function"} and row["type"] == "function":
            row = row["function"]
            if not isinstance(row, dict) or set(row) != {"name", "arguments"}:
                raise ValueError("Expected one complete function invocation")
        if set(row) == {"cmd"} and isinstance(row["cmd"], str) and len(row["cmd"].splitlines()) == 1:
            return row["cmd"]
        if set(row) == {"name", "arguments"}:
            op, row = row["name"], row["arguments"]
            if isinstance(row, str):
                row = json.loads(row, object_pairs_hook=unique)
        elif "op" in row:
            row = row.copy()
            op = row.pop("op")
        elif len(row) == 1:
            op, row = next(iter(row.items()))
            if not isinstance(row, dict):
                return structured([op, row])
        else:
            raise ValueError("Expected a single device command")
    elif isinstance(row, list) and row and isinstance(row[0], str):
        op, *args = row
        if len(args) == 1 and isinstance(args[0], dict):
            row = args[0]
        else:
            fields = _positional(op)
            if len(args) > len(fields):
                raise ValueError("Extra tool arguments")
            row = dict(zip(fields, args, strict=False))
    else:
        raise ValueError("Expected a single device command")
    if not isinstance(op, str) or not op or not isinstance(row, dict):
        raise ValueError("Expected named tool arguments")
    row = row.copy()
    parts = _arguments(op, row)
    if row:
        raise ValueError("Unknown or extra tool arguments")
    return " ".join(parts)


def _positional(op):
    name = op.removesuffix("_xy")
    if name == "drag":
        return ("x1", "y1", "x2", "y2")
    if name in _POINTER:
        base = ("x", "y") if op.endswith("_xy") else ("ref",)
        if name == "scroll":
            return (*base, "direction", "pages")
        return (*base, "button") if name == "click" else base
    if op == "replace":
        return ("num", "text")
    if op == "wait":
        return ("ms",)
    return _TEXT.get(op, ())[:1]


def click_line(raw):
    """Only an explicit right button on one complete target is equivalent to right_click."""
    match = re.fullmatch(
        r'(click[ \t]+(?:[0-9]+|"(?:[^"\\]|\\.)*")|click_xy[ \t]+[0-9]+[ \t]+[0-9]+)[ \t]+(?:button=)?right',
        raw,
    )
    return "right_" + match[1] if match else raw


def decode(raw, port):
    """Return a public command record and its equivalent SDK line before target binding."""
    if raw.startswith("<｜｜DSML｜｜"):
        raise ValueError("Invalid or incomplete tool format. Output plain text commands directly, one per line.")
    if raw.startswith(("{", "[")):
        raw = structured(json.loads(raw, object_pairs_hook=unique))
    raw = click_line(raw)
    wait = re.fullmatch(r"(?i:wait)(?:\s+(?:ms=)?([0-9]+))?", raw)
    if wait:
        return ({"op": "wait", "ms": int(wait[1])} if wait[1] else {"op": "wait", "until": "stable"}), raw
    handle = re.fullmatch(r"(?i:open)[ \t]+(W[0-9]+)", raw)
    if handle:
        return {"op": "open", "handle": handle[1]}, raw
    # A JSON string containing a whole document stays literal. Unwrap once only.
    wrapper = re.match(r'^(type|select)[ \t]+(?=\{\s*"text"\s*:)', raw)
    if wrapper:
        arguments = json.loads(raw.removeprefix(wrapper[0]), object_pairs_hook=unique)
        if set(arguments) != {"text"} or not isinstance(arguments["text"], str):
            raise ValueError("Expected a single text string or a quoted literal document")
        raw = wrapper[1] + " " + pack(arguments["text"])
    scroll = re.fullmatch(r"scroll[ \t]+target(?:=|[ \t]+)([0-9]+)[ \t]+direction(?:=|[ \t]+)(up|down|left|right)", raw)
    if scroll:
        raw = f"scroll {scroll[1]} {scroll[2]}"
    if raw.startswith("key chord "):
        raw = "key " + raw[10:]
    if raw.startswith('key "'):
        raw = "key " + json.loads(raw[4:])
    # Parse a quoted label with a temporary operand. Only the actual binding
    # from the original decision frame is eligible for submission.
    label = None
    syntax = raw
    named = re.match(r'^(click|double|right_click|scroll)[ \t]+(?=")', raw)
    if named:
        label, end = json.JSONDecoder().raw_decode(raw, named.end())
        if not label or raw[end:] and not raw[end].isspace():
            raise ValueError("Expected a quoted AX label")
        syntax = named[1] + " 0" + raw[end:]
    action = parse(syntax)
    op = action.op
    command = {"op": op}
    if op == "open":
        if action.window is not None or action.text.startswith(("@window:", "window=")):
            raise UnknownWindow("请复制最新观察或窗口目录中的完整 W 引用。")
        command["app"] = action.text
    if op == "key":
        command["key"] = action.text
    if op in {"select", "type", "paste", "replace"}:
        if op in {"replace", "select"} and getattr(port, "scope", "desktop") != "desktop":
            raise ValueError("Targeted editing requires desktop scope")
        command["text"] = action.text
    if op in {"list_windows", "list_apps"} and action.text:
        command["query"] = action.text
    if action.ref is not None:
        command["ref"] = label if label is not None else action.ref
    if action.xy is not None:
        if op != "drag" and not raw.split()[0].lower().endswith("_xy"):
            raise ValueError(f"Use {op}_xy x y for image pixels")
        command["ref"] = {"pixel": list(action.xy)}
    if action.end is not None:
        command["end"] = list(action.end)
    if action.button:
        command["button"] = action.button
    if op == "scroll":
        if "ref" not in command:
            raise ValueError("Specify a scroll target")
        command["direction"] = action.direction
        if raw.split()[-1] != action.direction:
            if not re.fullmatch("pages=" + PAGE_NUMBER, raw.split()[-1]) or not 0 < action.pages <= 1:
                raise ValueError("Use pages=fraction with 0 < fraction <= 1")
            command["pages"] = action.pages
    return command, raw


def read_action(raw, cfg):
    return decode(raw, cfg)[0]
