"""One device request per line. Agent messages and completion signals stay with the caller."""

from __future__ import annotations

import json
import math
import re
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


def _numbers(words: list[str]) -> list[int]:
    if not all(re.fullmatch(r"[0-9]+", w) for w in words):
        raise ValueError("Expected a non-negative integer AX reference or image pixels")
    return [int(w) for w in words]


def parse(line: str) -> Action:
    """Parse one complete command. Embedded newlines must be JSON escaped."""
    if "\n" in line or "\r" in line:
        raise ValueError("One command per line. Escape literal line breaks in a JSON string")
    parts = line.split(maxsplit=1)
    if len(parts) != 2:
        raise ValueError("Expected a command and its arguments")
    name, arg = parts[0].lower(), parts[1]
    if name in {"type", "paste", "open"}:
        text = json.loads(arg) if arg.lstrip().startswith('"') else arg
        if not isinstance(text, str) or not text:
            raise ValueError(f"Expected {name} followed by text or a JSON string")
        return Action(name, text=text)
    if name == "key":
        return Action(name, text=re.sub(r"\s*\+\s*", "+", arg.strip()))
    op = name.removesuffix("_xy")
    if op not in {"click", "double", "right_click", "scroll", "drag"}:
        raise ValueError(f"Unknown device command {name!r}")
    words = arg.split()
    direction, pages = "", 1.0
    if op == "scroll":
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
        return Action(op, ref=values[0], direction=direction, pages=pages)
    if len(values) == 2:
        return Action(op, xy=(values[0], values[1]), direction=direction, pages=pages)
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
