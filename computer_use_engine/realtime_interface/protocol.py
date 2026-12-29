"""One device request per line. Agent messages and completion signals stay with the caller."""

from __future__ import annotations

import json
import math
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

DIRECTIONS = ("up", "down", "left", "right")


@dataclass(frozen=True, slots=True)
class Action:
    op: str
    text: str = ""
    ref: int | None = None
    xy: tuple[int, int] | None = None
    end: tuple[int, int] | None = None
    direction: str = ""
    pages: float = 1.0
    button: str = ""
    window: int | None = None
    alternate: str | None = None


def _numbers(words: list[str]) -> list[int]:
    if not all(re.fullmatch(r"[0-9]+", w) for w in words):
        raise ValueError("Expected a non-negative integer AX reference or image pixels")
    return [int(w) for w in words]


def _unique(pairs):
    data = dict(pairs)
    if len(pairs) != len(data):
        raise ValueError("Duplicate application name")
    return data


def _open(arg):
    """A catalogue reference and a window in the AX observation are different namespaces."""
    match = re.fullmatch(r'(?:(?:app[ \t]+)?("(?:[^"\\]|\\.)+")[ \t]+)?window=([0-9]+)', arg)
    if match:
        return Action("open", text=json.loads(match[1]) if match[1] else "", window=int(match[2]))
    if arg.startswith("window="):
        raise ValueError("Expected open window=N from this observation")
    if arg.startswith("{"):
        obj = json.loads(arg, object_pairs_hook=_unique)
        name = obj.get("app", obj.get("name"))
        if len(obj) != 1 or not isinstance(name, str) or not name.isprintable():
            raise ValueError("Expected a single application name")
        name = name.strip()
        if not name or name.startswith(("@", "window=", "{")):
            raise ValueError("Expected a single application name")
        return Action("open", text=name)
    if arg.startswith('app "'):
        arg = arg[4:]
    text = json.loads(arg) if arg.startswith('"') else arg
    if not text.strip():
        raise ValueError("Expected an application name")
    alt = None
    match = re.fullmatch(r"“([\w-]+(?: [\w-]+)*)”|app[ \t]+(.+)", arg)
    if match:
        alt = match[1] or match[2]
    return Action("open", text=text.strip(), alternate=alt)


def _text_argument(arg: str) -> str:
    try:
        return json.loads(arg)
    except json.JSONDecodeError:
        # Only recover a complete literal drive path with single separators.
        # Never reinterpret valid JSON, mixed escaping or arbitrary quoted prose.
        token = arg.rstrip()
        if sys.platform == "win32" and re.fullmatch(r'"[a-zA-Z]:(?:\\[^\\/:*?"<>|\x00-\x1f]+)+\\?"', token):
            return token[1:-1]
        raise


def parse(line: str) -> Action:
    """Parse one complete command. Embedded newlines must be JSON escaped."""
    if "\n" in line or "\r" in line:
        raise ValueError("One command per line. Escape literal line breaks in a JSON string")
    parts = line.split(maxsplit=1)
    if parts and parts[0] in {"list_apps", "list_windows"}:
        query = parts[1].removeprefix("query=") if len(parts) == 2 else ""
        return Action(parts[0], text=json.loads(query) if query.startswith('"') else query)
    if parts == ["focus_window"]:
        return Action("focus_window")
    if len(parts) != 2:
        raise ValueError("Expected a command and its arguments")
    name, arg = parts[0].lower(), parts[1]
    if name == "open":
        return _open(arg.strip())
    if name in {"select", "replace"}:
        ref = None
        if name == "replace":
            match = re.fullmatch(r"([1-9][0-9]*)[ \t]+(.+)", arg)
            if not match:
                raise ValueError('Expected replace ID "value"')
            ref, arg = int(match[1]), match[2]
        text = _text_argument(arg) if name == "replace" else json.loads(arg)
        if not isinstance(text, str) or (name == "select" and not text):
            raise ValueError(f"Expected a JSON string for {name}")
        return Action(name, ref=ref, text=text)
    if name in {"type", "paste"}:
        text = _text_argument(arg) if arg.lstrip().startswith('"') else arg
        if not isinstance(text, str) or not text:
            raise ValueError(f"Expected {name} followed by text or a JSON string")
        return Action(name, text=text)
    if name == "key":
        key = re.sub(r"\s*\+\s*", "+", arg.strip()).lower()
        modifiers, sep, last = key.rpartition("+")
        prefix = "+".join(
            {"command": "cmd", "option": "alt", "control": "ctrl"}.get(k, k) for k in modifiers.split("+")
        )
        return Action(name, text=prefix + sep + {"return": "enter", "grave": "\x60", "comma": ","}.get(last, last))
    op = name.removesuffix("_xy")
    if op not in {"click", "double", "right_click", "scroll", "drag"}:
        raise ValueError(f"Unknown device command {name!r}")
    words = arg.split()
    button = ""
    if op == "click" and words[-1] in ("left", "right"):
        button = words.pop()
    direction, pages = "", 1.0
    if op == "scroll":
        match = re.fullmatch(r"target(?:=|[ \t]+)([0-9]+)[ \t]+direction(?:=|[ \t]+)(up|down|left|right)", arg)
        if match:
            words = list(match.groups())
        if words[-1] not in DIRECTIONS:
            pages = float(words.pop().removeprefix("pages="))
            if not math.isfinite(pages) or pages <= 0:
                raise ValueError("Expected a positive page count")
        if not words or words[-1] not in DIRECTIONS:
            raise ValueError("Expected scroll [ID | x y] up/down/left/right [pages]")
        direction = words.pop()
        if not words and name == op:
            return Action(op, direction=direction, pages=pages)
    values = _numbers(words)
    if op == "drag":
        if len(values) != 4:
            raise ValueError("Expected drag x1 y1 x2 y2 in image pixels")
        return Action(op, xy=(values[0], values[1]), end=(values[2], values[3]))
    if len(values) == 1 and name == op:
        return Action(op, ref=values[0], direction=direction, pages=pages, button=button)
    if len(values) == 2:
        return Action(op, xy=(values[0], values[1]), direction=direction, pages=pages, button=button)
    raise ValueError(f"Expected {name} with an AX reference or two image pixels")


def lines(chunks: Iterable[str]) -> Iterator[str]:
    """Emit immediately at LF. An exception in the source never commits its unfinished tail."""
    pending = []
    for chunk in chunks:
        if not isinstance(chunk, str):
            raise TypeError("Expected text deltas")
        parts = chunk.split("\n")
        for part in parts[:-1]:
            pending.append(part)
            line = "".join(pending).removesuffix("\r")
            pending.clear()
            if line.strip():
                yield line
        pending.append(parts[-1])
    tail = "".join(pending)
    if tail.strip():
        yield tail
