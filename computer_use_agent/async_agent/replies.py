"""Parse a complete public reply. The trace always keeps the original."""

import json
import re

from .commands import PAGE_NUMBER, click_line, decode, read_action, structured, unique
from .common import pack

_OPEN = "<｜｜DSML｜｜ calls>"
_CLOSE = "</｜｜DSML｜｜ calls>"
_INVOKE = re.compile(r'<｜｜DSML｜｜ invoke name="([^"]+)">(.*?)</｜｜DSML｜｜ invoke>', re.DOTALL)
_PARAM = re.compile(
    r'<｜｜DSML｜｜ parameter name="([^"]+)"(?: string="(true|false)")?>'
    r"(.*?)</｜｜DSML｜｜(?: parameter)?>",
    re.DOTALL,
)


def tool_rows(block):
    """Read explicit calls only. Preserve literal text, including spaces and newlines."""
    body = block.removeprefix(_OPEN).removesuffix(_CLOSE).strip()
    result = []
    while body:
        call = _INVOKE.match(body)
        if not call:
            raise ValueError("incomplete tool invocation")
        name, args = call.groups()
        body = body.removeprefix(call[0]).strip()
        args = args.strip()
        if args and not args.startswith("<"):
            # A positional JSON value can have only the closing parameter tag.
            value = json.loads(
                args.removesuffix("</｜｜DSML｜｜ parameter>").strip(),
                object_pairs_hook=unique,
            )
            result.append([name, value])
            continue
        fields = [("op", name)]
        while args:
            param = _PARAM.match(args)
            if not param:
                raise ValueError("incomplete tool parameter")
            key, literal, value = param.groups()
            if literal == "false":
                value = json.loads(value, object_pairs_hook=unique)
            fields.append((key, value))
            args = args.removeprefix(param[0]).strip()
        result.append(unique(fields))
    if not result:
        raise ValueError("empty tool invocation")
    return result


# Only whole, unambiguous commands. In particular, "click 2 END" can be a
# literal label, "key END" is a real key, and bare text may end in " END".
_CLOSED = (
    r'(?:click [0-9]+|click_xy [0-9]+ [0-9]+) (?:button=)?right|'
    r"(?:open W[0-9]+|wait(?: [0-9]+)?|(?:click|double|right_click)_xy [0-9]+ [0-9]+"
    rf"|(?:scroll [0-9]+|scroll_xy [0-9]+ [0-9]+) (?:up|down|left|right)(?: pages={PAGE_NUMBER})?"
    r'|(?:type|open|select|replace [1-9][0-9]*) "(?:[^"\\\n]|\\.)*")'
)
_COMMAND = (
    _CLOSED + r"|(?:click|double|right_click) [0-9]+|key [A-Za-z0-9_+.=-]+"
    r"|list_windows|list_apps"
)
_TOOL = re.compile(r"<tool_call>\s*<function=(" + _COMMAND + r")>\s*</function>\s*</tool_call>")
# One coordinate command echoed in a provider wrapper on the very same line.
# Require agreement on the verb and both numbers, including a complete close.
_ECHO = re.compile(
    r"((click_xy|double_xy|right_click_xy) ([0-9]+) ([0-9]+))<tool_call>\s*"
    r"<function=\2>\s*<parameter=\3,\s*\4[>}]\s*</parameter>\s*</function>\s*</tool_call>"
)
_ARROWS = {"key 上": "key up", "key 下": "key down", "key 左": "key left", "key 右": "key right"}
_RESULT = re.compile(
    r"(?:(?:观察(?:结果)?|observation|tool result)\s*[:：。.]?\s*<tool_call>"
    r"|<tool_response>|<observation>)",
    re.IGNORECASE,
)
_TURN = re.compile(
    r"^[ \t]*(?:(?:user[ \t]*)?实际回执[ \t]*[:：]|用户[ \t]*[:：]|user(?:[ \t]*[:：]|[ \t]*\r?$))",
    re.MULTILINE | re.IGNORECASE,
)
_ANSWER = re.compile(r"\s*(?:fact[ :：][^\n]*\n\s*)?done(?:\s|[:：]|$)")


def _decision(output):
    """Only the command protocol has turn boundaries. Answers may quote a transcript."""
    boundary = _TURN.search(output)
    if boundary and not _ANSWER.match(output):
        return output[:boundary.start()].rstrip()
    return output


def _unwrap(block):
    """Wrappers are accepted only as a single complete payload, never in prose."""
    match = _TOOL.fullmatch(block)
    if match:
        return [match[1]]
    if block.startswith("<｜｜DSML｜｜ calls>") and block.endswith("</｜｜DSML｜｜ calls>"):
        try:
            rows = tool_rows(block)
            commands = [structured(row) for row in rows]
            if all("\n" not in cmd and "\r" not in cmd for cmd in commands):
                return commands
        except (ValueError, RecursionError):
            pass
    return None


class AnswerPreview:
    """One-way preview of an unambiguous public answer. Never used to parse actions."""

    def __init__(self):
        self.prefix = ""
        self.mode = "prefix"
        self.newline = False

    def feed(self, chunk):
        if self.mode == "closed":
            return ""
        result = []
        self.prefix += chunk
        while self.prefix:
            line, sep, tail = self.prefix.partition("\n")
            if self.mode in ("prefix", "after_note"):
                start = line.lstrip()
                if not start:
                    self.prefix = tail
                    continue
                if self.mode == "prefix" and re.match(r"^fact[ :：]", start):
                    if not sep:
                        break
                    self.mode, self.prefix = "after_note", tail
                    continue
                done = re.match(r"^done(?:\s+|[:：]\s*)", start)
                if not done and not (start == "done" and sep):
                    if not sep and ("done".startswith(start) or "fact".startswith(start)):
                        break
                    self.mode, self.prefix = "closed", ""
                    break
                line = start[done.end():] if done else ""
                self.mode = "first"
            if self.mode in ("first", "line"):
                line = line.lstrip()
                # Hold E / EN / END across chunk boundaries until the terminator is certain.
                if self.mode == "line" and line and "END".startswith(line.rstrip()):
                    if not sep:
                        break
                    if line.rstrip() == "END":
                        self.mode, self.prefix = "closed", ""
                        break
                if line:
                    if self.newline:
                        result.append("\n")
                    self.mode = "body"
            if line:
                result.append(line)
                self.newline = True
            if sep:
                self.mode = "line"
            self.prefix = tail
        return "".join(result)


def output_lines(output):
    output = _decision(output)
    # Unlike str.splitlines(), LF never splits a literal Unicode separator.
    lines = [s.strip() for s in output.split("\n") if s.strip()]
    if "END" in lines:
        lines = lines[: lines.index("END")]
    if not lines:
        return []
    lines[0] = re.sub(r"^(fact|think|done)[:：]\s*(?=\S)", r"\1 ", lines[0])
    note = lines[:1] if lines[0].startswith("fact ") else []
    body = lines[1:] if note else lines
    if not body or body[0].split()[0] in ("think", "done"):
        return lines
    if "<tool_call>" in body[0]:
        echo = _ECHO.fullmatch("\n".join(body))
        if echo:
            return note + [echo[1]]
    if body[0] in ("```", "```text", "```plaintext") and body[-1] == "```":
        # Do not rescue a command prefix of an incomplete or mixed example.
        if len(body) > 2 and all(re.fullmatch(_COMMAND, s) for s in body[1:-1]):
            return note + body[1:-1]
        return lines
    if body[0].startswith("<"):
        # DSML text arguments can span multiple lines, with significant
        # leading/trailing spaces. Never reassemble them from stripped lines.
        block = output.strip().split("\n", len(note))[-1].strip().removesuffix("\nEND").strip()
        commands = _unwrap(block)
        if commands:
            return note + commands
        # Broken markup represents one rejected response, not a batch of tag fragments.
        return note + [block] if block.startswith(_OPEN) else lines
    for i, line in enumerate(body):
        if i and _RESULT.match(line):
            # End of the action list. Never read later commands or accept a
            # self-authored result as a device observation.
            body = body[:i]
            break
    match = re.fullmatch(f"({_CLOSED})[ \t]+END", body[-1])
    if match:
        body[-1] = match[1]
    # Repeated arrow names are separate strokes, never a single chord.
    # Preserve the modifier on each stroke and the normal per-input receipts.
    result = list(note)
    for line in body:
        repeated = re.fullmatch(r"key ((?:shift\+)?(left|right|up|down))((?:\+\2)+)", line, re.IGNORECASE)
        if repeated:
            result.extend(["key " + repeated[1]] * (1 + repeated[3].count("+")))
            continue
        page = re.fullmatch(r"key page[+ _-](up|down)", line, re.IGNORECASE)
        result.append("key page" + page[1].lower() if page else _ARROWS.get(line, line))
    return result


def history_content(output, lines, cfg):
    """Project this reply once, before it enters any model's history."""
    output = _decision(output)
    skip = int(bool(lines and lines[0].startswith("fact ")))
    if not lines[skip:] or lines[skip].split()[0] in ("think", "done"):
        return output
    raw = [s.strip() for s in output.split("\n") if s.strip()]
    end = raw[-1:] == ["END"]
    if end:
        raw.pop()
    clean = lines.copy()
    try:
        for i in range(skip, len(lines)):
            line = lines[i]
            if line.startswith(("{", "[")) or re.match(r"^(?:type|select|open)[ \t]+\{", line):
                command, candidate = decode(line, cfg)
                if re.match(r"^open[ \t]+\{", candidate):
                    candidate = "open " + pack(command["app"])
                if read_action(candidate, cfg) == command:
                    clean[i] = candidate
            else:
                clean[i] = click_line(line)
        if clean != raw:
            for line in clean[skip:]:
                read_action(line, cfg)
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
        # The device path reports the actual failure, including partial batches.
        return output
    if clean == raw:
        return output
    text = "\n".join(clean) + ("\nEND" if end else "")
    return text if output_lines(text) == clean else output
