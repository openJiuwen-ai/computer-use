"""Model syntax on top of the SDK's one-line action grammar."""

import json
import re

from computer_use.realtime_interface import parse

from .common import pack
from .windows import UnknownWindow

PAGE_NUMBER = r"(?:0?\.[0-9]+|1(?:\.0+)?)"
_ARGUMENTS = {
    "open": ("app", "application", "application name or bundle ID", "name"),
    "list_apps": ("query", "app"),
    "list_windows": ("query", "app"),
    "key": ("key", "keys"),
    "type": ("text",),
    "select": ("text",),
    "wait": ("ms", "duration_ms"),
    "click": ("target", "ref"),
    "double": ("target", "ref"),
    "right_click": ("target", "ref"),
    "scroll": ("target", "ref"),
}


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate argument")
    return data


def _structured(raw):
    """Accept a single explicit tool invocation. Preserve string labels, including digits."""
    row = json.loads(raw, object_pairs_hook=unique)
    if isinstance(row, dict):
        if set(row) == {"cmd"} and isinstance(row["cmd"], str) and len(row["cmd"].splitlines()) == 1:
            return row["cmd"]
        op = row.pop("op", None)
        if op is None and len(row) == 1:
            row = list(next(iter(row.items())))
        else:
            args = [op]
            for key in _ARGUMENTS.get(op, ()):
                if key in row:
                    args.append(row.pop(key))
                    break
            extra = "direction" if op == "scroll" else "button"
            if op in {"click", "scroll"} and extra in row and len(args) == 2:
                args.append(row.pop(extra))
            if row:
                raise ValueError("Unknown or extra tool arguments")
            row = args
    if not isinstance(row, list) or not row or row[0] not in _ARGUMENTS:
        raise ValueError("Expected a single device command")
    op, *args = row
    if not args and op in {"list_apps", "list_windows", "wait"}:
        return op
    if not args:
        raise ValueError("Missing tool argument")
    value, *extra = args
    if op in {"click", "double", "right_click", "scroll"}:
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError("Expected a single AX target")
        if extra and (len(extra) != 1 or extra[0] not in {"up", "down", "left", "right"}):
            raise ValueError("Expected a single AX target")
        return " ".join([op, pack(value), *extra])
    if extra or isinstance(value, bool) or not isinstance(value, int if op == "wait" else str):
        raise ValueError(f"Unexpected {op} argument")
    return op + " " + (value if op == "key" else pack(value))


def click_line(raw):
    """Only an explicit right button on one complete target is equivalent to right_click."""
    match = re.fullmatch(
        r'(click[ \t]+(?:[0-9]+|"(?:[^"\\]|\\.)*")|click_xy[ \t]+[0-9]+[ \t]+[0-9]+)[ \t]+(?:button=)?right',
        raw,
    )
    return "right_" + match[1] if match else raw


def decode(raw, port):
    """Return a public command record and its equivalent SDK line before target binding."""
    if raw.startswith(("{", "[")):
        raw = _structured(raw)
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
