# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Incremental desktop command protocol. Only the explicit type~ form can commit partial text."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from .envelopes import unwrap_action


@dataclass(frozen=True, slots=True)
class Target:
    kind: str
    value: object = None


@dataclass(frozen=True, slots=True)
class DataRef:
    index: int


@dataclass(frozen=True, slots=True)
class Command:
    op: str
    target: Target | None = None
    value: object = None
    scope: Target | None = None
    save: int | None = None
    repeat: int = 1
    end: str = "|"


_STRING = r'"(?:[^"\\]|\\.)*"'
_SCOPE = re.compile(rf"@(?:w([0-9]+)|([0-9]+)|({_STRING}))")
_NUMBER = re.compile(r"\s+([0-9]+)")
_CONTROL = re.compile(rf"\[\s*({_STRING}|[0-9]+)?\s*]")
_POINT = re.compile(r"\(\s*(?:([0-9]+)\s*,\s*([0-9]+))?\s*\)")
_POINTER = {"click", "double", "right"}
_CHOICE = {"check", "uncheck", "select"}
_NUMBER_TARGETS = _CHOICE | {"open", "click", "read", "fill", "scroll"}
_TEXT = {"fill", "type", "paste"}
_TEXT_ESCAPES = str.maketrans({"\r": r"\r", "\n": r"\n", "\t": r"\t"})
_CLOSERS = {"[": "]", "(": ")", "{": "}", "<": ">"}
# Only plain narrative can precede a recoverable action. Never search through
# quoted examples, other directives, code, or a possible command fragment.
_AMBIGUOUS_INTRO = re.compile(
    r'[`|~@\[\]{}()<>$;=\\?？]|^["\']|^\s*(?:ASK|WAIT|BLOCKED|UNVERIFIED)\b'
    r"|^(?:fill|type|paste|memo)(?![a-z])"
    r"|\b(?:done|example|not|never|instead|avoid|cancel|skip|don[’\']t)\b"
    r"|示例|举例|例如|比如|不(?:要|应|能|可|会|需|执行|点击)|禁止|请勿|取消执行|无需执行|仅供|忽略以下"
    rf"|(?<![a-z])(?:{'|'.join(sorted(_NUMBER_TARGETS))}|wait)\s*[0-9]",
    re.IGNORECASE,
)


def _string(source: str) -> str:
    if not source.startswith('"'):
        raise ValueError("Expected a quoted string")
    value = json.loads(source)
    # A JSON decoder can leave unpaired UTF-16 surrogates in a Python str.
    return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le")


def _name(source: str) -> str:
    value = _string(source)
    if not value.strip():
        raise ValueError("Expected a nonempty name")
    return value


def _remainder(match: re.Match[str]) -> str:
    start = match.end()
    return match.string[start:].lstrip()


def _target(source: str) -> tuple[Target | None, str]:
    if match := _CONTROL.match(source):
        value = match[1]
        if value is None:
            target = Target("same")
        elif value.startswith('"'):
            target = Target("name", _name(value))
        else:
            target = Target("ref", int(value))
    elif source.startswith("["):
        raise ValueError("Use one control per bracket pair. Separate actions with | and use (x,y) for coordinates.")
    elif match := _POINT.match(source):
        target = Target("last_point") if match[1] is None else Target("point", (int(match[1]), int(match[2])))
    else:
        return None, source
    return target, _remainder(match)


def _prefix(source: str, end: str) -> tuple[Command, str]:
    verb = re.match(r"[a-z]+", source)
    if not verb:
        raise ValueError("Expected a desktop action")
    op = verb[0]
    if op in _NUMBER_TARGETS and (number := _NUMBER.match(source, verb.end())):
        if (op in _CHOICE or op == "scroll") and len(source.splitlines()) != 1:
            raise ValueError("Keep the action and its arguments on one line.")
        if op == "scroll" and not source.startswith((" ", "\t"), number.end()):
            raise ValueError("Use scroll <control ID> <direction> [pages] on one line.")
        # Only the executor knows which catalogue or control tree the caller last saw.
        return Command(op, Target("number", int(number[1])), end=end), _remainder(number)
    rest = _remainder(verb)
    scope = None
    if match := _SCOPE.match(rest):
        window, app_id, name = match.groups()
        if window is not None:
            scope = Target("window", int(window))
        else:
            scope = Target("app", int(app_id) if app_id is not None else _name(name))
        rest = _remainder(match)
    if op in {"open", "close", "windows"} and scope and not rest:
        return Command(op, scope, end=end), ""
    target, rest = _target(rest)
    if target and target.kind in ("point", "last_point") and op in _CHOICE | _TEXT | {"read", "wait"}:
        raise ValueError(f"{op} requires a control instead of a screenshot point")
    return Command(op, target, scope=scope, end=end), rest


def _open_target(source: str) -> Target:
    if source.startswith('"'):
        return Target("literal", _name(source))
    if re.fullmatch(r"<[^\s<>]+>", source):
        url = source[1:-1]
        parsed = urlsplit(url)
        if parsed.scheme in ("http", "https") and parsed.hostname:
            return Target("url", url)
    raise ValueError("Expected an open target, quoted name or <HTTP(S) URL>")


def _arguments(command: Command, rest: str) -> Command:
    op, target = command.op, command.target
    if op == "memo" and target is None and command.scope is None:
        return replace(command, value=_name(rest))
    if op == "open" and not target:
        return replace(command, target=_open_target(rest))
    if op == "drag" and target:
        destination, tail = _target(rest)
        if destination and not tail:
            return replace(command, value=destination)
    if op == "key" and (key := re.fullmatch(r"\{([^{}]+)}", rest)) and key[1].strip():
        return replace(command, value=key[1].strip())
    if op == "select" and target and rest:
        return replace(command, value=_name(rest))
    if op in _TEXT and (target or op != "fill"):
        data = re.fullmatch(r"\$([1-9][0-9]*)", rest)
        return replace(command, value=DataRef(int(data[1])) if data else _string(rest))
    if op == "scroll" and (scroll := re.fullmatch(r"(up|down|left|right)(?:\s+([0-9]+(?:\.[0-9]+)?))?", rest)):
        pages = float(scroll[2] or 1)
        if math.isfinite(pages) and pages > 0:
            return replace(command, value=(scroll[1], pages))
    if op == "read" and target and (save := re.fullmatch(r">\s*\$([1-9][0-9]*)", rest)):
        return replace(command, save=int(save[1]))
    if op == "wait" and not target and re.fullmatch(r"[0-9]+", rest):
        return replace(command, value=int(rest))
    if not rest:
        if op in _POINTER | _CHOICE | {"open", "close", "wait"} and target:
            return command
        if op == "read":
            return command
        if op == "apps" and not target and not command.scope:
            return command
        if op == "windows" and (not target or target.kind == "app"):
            return command
    raise ValueError(f"Invalid arguments or unknown desktop action: {op}")


def _parse(source: str, end: str) -> Command:
    command, rest = _prefix(source, end)
    if count := re.search(r"\*([1-9][0-9]*)$", rest):
        if command.op not in _POINTER | {"key", "scroll", "drag"}:
            raise ValueError(f"Repetition not supported for {command.op}")
        command = replace(command, repeat=int(count[1]))
        repeat_start = count.start()
        rest = rest[:repeat_start].rstrip()
    return _arguments(command, rest)


def _repair_text(source: str, end: str) -> Command:
    """Only the final quoted text argument can contain literal line breaks or tabs."""
    command, rest = _prefix(source, end)
    prefix = source[: len(source) - len(rest)]
    if command.op not in _TEXT or not rest.startswith('"') or re.search(r"[\r\n]", prefix):
        raise ValueError("Expected one quoted text argument. Escape line breaks and tabs.")
    # Strict JSON decoding still checks the closing quote, extra arguments, escapes and Unicode.
    return _arguments(command, rest.translate(_TEXT_ESCAPES))


class _StreamText:
    """Decode a JSON string without ever releasing half an escape or surrogate pair."""

    def __init__(self, prefix: str):
        command, rest = _prefix(prefix, "|")
        if command.op != "type" or rest:
            raise ValueError("Only type accepts ~ before a quoted string")
        self.command = replace(command, op="type_part")
        self.opened = False
        self.closed = False
        self._escape = ""
        self._high = ""
        self._ready = []

    def take(self, char: str) -> None:
        if not self.opened:
            if char != '"':
                raise ValueError("Expected a quoted string after ~")
            self.opened = True
            return
        if self._escape:
            self._escape += char
            if self._escape[1] == "u" and len(self._escape) < 6:
                return
            char = json.loads('"' + self._escape + '"')
            self._escape = ""
        elif char == "\\":
            self._escape = char
            return
        elif char == '"':
            if self._high:
                raise ValueError("Unfinished Unicode pair in text")
            self.closed = True
            return
        elif ord(char) < 32:
            raise ValueError("Escape control characters in text")
        if self._high:
            if not "\udc00" <= char <= "\udfff":
                raise ValueError("Invalid Unicode pair in text")
            char = chr(0x10000 + (ord(self._high) - 0xD800) * 1024 + ord(char) - 0xDC00)
            self._high = ""
        elif "\ud800" <= char <= "\udbff":
            self._high = char
            return
        elif "\udc00" <= char <= "\udfff":
            raise ValueError("Unpaired low surrogate in text")
        self._ready.append(char)

    def flush(self) -> Iterator[Command]:
        if self._ready:
            text = "".join(self._ready)
            self._ready.clear()
            yield replace(self.command, value=text)


class Parser:
    """Parse one model response. Consume each iterator in order, including finish on normal EOF."""

    def __init__(self):
        self._buffer = []
        self._wrapped: list[str] = []
        self._closing = ""
        self._quoted = False
        self._escaped = False
        self._stream: _StreamText | None = None
        self._started = False
        self._sealed = False
        self._position = 0
        self.prefix_end = 0
        self.recovered: str | None = None
        self.repaired_text: Command | None = None
        self._literal_controls = False
        self._control_offsets: list[int] = []

    def history_text(self, source: str) -> str:
        """Escape only literal controls within a prefix already cut at its original wire offset."""
        if not self._control_offsets:
            return source
        offset = len(source) - len(source.lstrip())
        chars = list(source)
        for position in self._control_offsets:
            index = offset + position
            if index >= len(chars):
                break
            chars[index] = chars[index].translate(_TEXT_ESCAPES)
        return "".join(chars)

    def _explained(self, source: str) -> Command:
        """Accept one final action at clean EOF, never a suffix of an active stream."""
        *intro, line = (s.strip() for s in source.splitlines() if s.strip())
        for text in intro:
            if not text[0].isalpha() or _AMBIGUOUS_INTRO.search(text):
                raise ValueError("Ambiguous explanation. Send only the intended command.")
            # Some complete commands (e.g. scroll down) look like ordinary prose.
            try:
                _parse(text, "observe")
            except ValueError:
                continue
            raise ValueError("Found multiple action lines. Separate actions with |.")
        return self._recover_action(line)

    def _recover_action(self, line: str) -> Command:
        # Never recurse into a second wrapper, an explanation or a quoted answer.
        if not line or not line[0].islower() or len(line.splitlines()) != 1:
            raise ValueError("Expected a single desktop action.")
        parser = Parser()
        commands = [*parser.feed(line), *parser.finish()]
        if len(commands) == 1 and parser.repaired_text is None:
            command = commands[0]
            if command.end == "observe" and command.repeat == 1 and command.op != "type_end":
                self.recovered = line
                return command
        raise ValueError("Send one action without explanation. Send done or an answer alone.")

    def _commit(self, end: str) -> Iterator[Command]:
        if self._stream:
            stream, self._stream = self._stream, None
            if not stream.closed:
                raise ValueError("Expected a complete quoted string after ~")
            yield from stream.flush()
            command = replace(stream.command, op="type_end", end=end)
        else:
            source = "".join(self._buffer).strip()
            self._buffer.clear()
            if self._quoted or self._closing:
                raise ValueError("Expected a closing quote or bracket")
            if not source:
                raise ValueError("Expected an action. Separate actions with | and omit any trailing |.")
            multiline = "\n" in source or "\r" in source
            if self._literal_controls:
                # A broken quoted command is never an explanation for an unrelated last line.
                command = _repair_text(source, end)
                self.repaired_text = command
                self._literal_controls = False
            elif not self._started and end == "observe" and multiline:
                command = self._explained(source)
            elif source == "done" or source.startswith('"'):
                if self._started or end == "|":
                    raise ValueError("Send done or a quoted answer alone, without other actions.")
                if source == "done":
                    command = Command("finish", end="finish")
                else:
                    command = Command("answer", value=_string(source), end="finish")
            elif source == "read" and end == "observe":
                command = Command("observe", end=end)
            else:
                command = _parse(source, end)
        self._started = True
        if end == "|":
            self.prefix_end = self._position - 1
        yield command

    def _take(self, char: str) -> Iterator[Command]:
        if self._sealed:
            if not char.isspace():
                raise ValueError("Unexpected text after the terminal action")
            return
        if self._stream and not self._stream.closed:
            self._stream.take(char)
            return
        if self._quoted:
            if char in "\r\n\t":
                if self._escaped:
                    raise ValueError("Invalid escape before a literal line break or tab")
                self._literal_controls = True
                self._control_offsets.append(self._position - 1)
            if self._escaped:
                self._escaped = False
            elif char == "\\":
                self._escaped = True
            elif char == '"':
                self._quoted = False
        elif self._closing:
            if char == self._closing:
                self._closing = ""
            elif self._closing == "]" and char == '"':
                self._quoted = True
        elif char in "?!":
            raise ValueError(
                "Omit ? and !. Actions return feedback automatically. Finish with done or a quoted answer."
            )
        elif char == "|":
            yield from self._commit("|")
            return
        elif self._stream:
            if not char.isspace():
                raise ValueError("Expected | or the end of the response after streamed text")
            return
        elif char == '"':
            self._quoted = True
        elif char in _CLOSERS:
            self._closing = _CLOSERS[char]
        elif char == "~":
            self._stream = _StreamText("".join(self._buffer).strip())
            self._buffer.clear()
            return
        self._buffer.append(char)

    def feed(self, delta: str) -> Iterator[Command]:
        """Yield committed commands first, even if the rest of this same delta is malformed."""
        if not isinstance(delta, str):
            raise TypeError("Expected text deltas")
        if not any((self._sealed, self._started, self._buffer, self._stream)):
            if self._wrapped or delta.lstrip().startswith(("`", "<")):
                self._wrapped.append(delta)
                return
            delta = delta.lstrip()
        try:
            for char in delta:
                self._position += 1
                yield from self._take(char)
            if self._stream:
                yield from self._stream.flush()
        except ValueError:
            self._stream = None
            self._sealed = True
            raise

    def finish(self) -> Iterator[Command]:
        """Only a clean model stop commits the last action or standalone reply."""
        if not self._sealed:
            self._sealed = True
            if self._wrapped:
                source = "".join(self._wrapped).strip()
                if source.startswith("<"):
                    yield self._recover_action(unwrap_action(source))
                else:
                    yield from _parse_wrapped(source)
                return
            yield from self._commit("observe")


def _parse_wrapped(source: str) -> list[Command]:
    """Validate the whole Markdown response before releasing even its first action."""
    body = re.fullmatch(r"```(?:text|plaintext)?[ \t]*\r?\n([^\r\n]+)\r?\n```", source) or re.fullmatch(
        r"`([^`\r\n]+)`", source
    )
    if not body or body[1].lstrip().startswith(("`", "<")):
        raise ValueError("Expected a single line of desktop commands without additional text.")
    parser = Parser()
    commands = [*parser.feed(body[1]), *parser.finish()]
    if parser.repaired_text is not None:
        raise ValueError("Escape text controls in wrapped commands.")
    return commands
