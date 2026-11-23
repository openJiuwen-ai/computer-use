# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recover candidate semantic paths from the observations preceding each recorded operation."""

import ast
import json
import re
from dataclasses import dataclass
from hashlib import sha256

from computer_use.protocol.element_path import element_path

_QUOTED = r'"(?:[^"\\]|\\.)*"'
_APP = re.compile(rf"^App: ({_QUOTED})")
_WINDOW = re.compile(rf"^Window (\d+):(?: ({_QUOTED}))?")
_SINGLE = re.compile(rf"^Window (\d+)(?:: ({_QUOTED}))?, App: ({_QUOTED})")
_ACTION = re.compile(r"^Action \[(dispatched|verified)\]: #(\d+) Window (\d+) / Element (\d+)\b")
_ROW = re.compile(r"^(\t*)[~+ ]?(\d+) (.+)$")
_RECEIVER = re.compile(r"Window (\d+) / Element (\d+)$")
_FIELDS = re.compile(r"(?:^|,? )(?:Value|ID|ID suffix|Secondary Actions|Actions|Help|URL|Description): ")
_NATIVE = re.compile(r'^\t"(role|name|identifier)": (".*")$')
# Only decode unambiguous public role words. Localised provider descriptions can
# still supply an ID or be refined by a captured native record.
_ROLES = (
    "standard window",
    "window",
    "group",
    "sheet",
    "button",
    "pop up button",
    "radio button",
    "check box",
    "menu bar item",
    "menu bar",
    "menu item",
    "menu",
    "combo box",
    "text area",
    "text field",
    "static text",
    "scroll area",
    "tab group",
    "toolbar",
    "table",
    "row",
    "cell",
    "link",
    "list",
    "tab",
)
_ROLE = re.compile(r"^(" + "|".join(_ROLES) + r")\b(?: \([^()]*\))?\s*:?\s*")


def delivered_text(raw):
    """Keep exact delivered text, including the middle of a long verification readback."""
    return "\n".join(block["text"] for block in raw.get("content", ()) if block.get("type") == "text")


def observation_metadata(raw):
    meta = raw.get("_meta", {}).get("computer-use", {})
    # Scope numeric references to their MCP session without opening a remote host's paths.
    identity = meta.get("logPath")
    result = {"session": sha256(identity.encode()).hexdigest()[:24]} if isinstance(identity, str) else {}
    if isinstance(raw.get("structuredContent"), dict):
        result["reported_result"] = raw["structuredContent"]
    if meta.get("receipts"):
        result["action_receipts"] = [
            {key: row[key] for key in ("status", "target", "intent") if key in row} for row in meta["receipts"]
        ]
    return result


def _numeric_references(code):
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return []
    refs = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "element"):
            continue
        first = node.args[0] if node.args else next((kw.value for kw in node.keywords if kw.arg == "target"), None)
        if isinstance(first, ast.Constant) and type(first.value) is int:
            refs.append(str(first.value))
    return refs


def _segment(body, prefix):
    label = _ROLE.match(body)
    segment = {}
    if label:
        words = label[1].split()
        segment["role"] = (
            "window" if words == ["standard", "window"] else words[0] + "".join(w.title() for w in words[1:])
        )
    if identifier := re.search(r"(?:^|,? )(ID|ID suffix): ([^,|]+)$", body):
        if identifier[1] == "ID" or prefix:
            segment["identifier"] = (prefix if identifier[1] == "ID suffix" else "") + identifier[2]
    elif label and segment["role"] not in ("window", "staticText"):
        name = _FIELDS.split(body[label.end() :], 1)[0].strip(", ")
        if name and " | " not in name and " > " not in name and not name.startswith(("(", "/", "file:")):
            segment["name"] = name
    return segment


@dataclass
class _Node:
    segment: dict
    parents: tuple
    observation: int


def _unquote(value):
    if value is None:
        return None
    try:
        return json.loads(value)
    except ValueError:
        return None


class _Tree:
    def __init__(self, rows, execution):
        self.rows = rows
        self.execution = execution
        self.parents = []
        self.group = None
        self.prefix = ""

    def line(self, line):
        stripped = line.strip()
        if stripped.startswith("ID prefix (prepend to ID suffix): "):
            self.prefix = stripped.partition("): ")[2]
            return
        if heading := re.fullmatch(r"(\t*)Elements \[([^\]]+)\]:", line):
            self.group = len(heading[1]), heading[2]
            return
        match = _ROW.match(line)
        if not match:
            return
        indent, ref, body = match.groups()
        depth = len(indent)
        if self.group is not None and depth == self.group[0] + 1:
            depth, body = self.group[0], f"{self.group[1]} {body}"
        else:
            self.group = None
        self.parents = [(n, r) for n, r in self.parents if n < depth]
        parents = tuple(r for _, r in self.parents)
        self.rows[ref] = _Node(_segment(body, self.prefix), parents, self.execution)
        self.parents.append((depth, ref))


class _Observations:
    def __init__(self):
        self.windows = {}
        self.titles = {}

    def _window(self, app, window, title, execution):
        rows = {}
        self.windows[app, window] = rows
        self.titles[app, window] = title
        return _Tree(rows, execution)

    def ingest(self, text, execution):
        app = single = tree = None
        active = False
        native = None
        for line in text.splitlines():
            if match := _SINGLE.match(line):
                app, single = _unquote(match[3]), (match[1], _unquote(match[2]))
                active, tree = False, None
            elif match := _APP.match(line):
                app, single, tree = _unquote(match[1]), None, None
                active = False
            elif line.startswith("Tree: "):
                active = line.startswith(("Tree: full", "Tree: diff"))
                tree = self._window(app, *single, execution) if app and single else None
                if not active:
                    tree = None
            elif match := _WINDOW.match(line):
                tree = self._window(app, match[1], _unquote(match[2]), execution) if active and app else None
            elif line.startswith(("Native notes", "Application menu:", "Full tree for this scope:")):
                tree = None
            elif match := re.fullmatch(r"(\d+) native element", line):
                # The SDK's captured-element page carries normalized JSON field
                # values. Only refine a ref already attributed to one known scope.
                candidates = [rows[match[1]] for rows in self.windows.values() if match[1] in rows]
                native = candidates[0] if len(candidates) == 1 else None
                tree = None
                continue
            elif native and (match := _NATIVE.match(line)):
                if value := _unquote(match[2]):
                    native.segment[match[1]] = value
                    if "identifier" in native.segment:
                        native.segment.pop("name", None)
                continue
            elif tree:
                tree.line(line)
            native = None if not line.startswith("\t") else native

    def hint(self, ref, receiver_window=None):
        matches = [
            (scope, rows)
            for scope, rows in self.windows.items()
            if ref in rows and (receiver_window is None or scope[1] == receiver_window)
        ]
        if len(matches) != 1:
            return None
        scope, rows = matches[0]
        node = rows[ref]
        if not node.segment:
            return None

        # Expansion is local to the original window. Ancestors participate only
        # when two observed leaves have indistinguishable selectors.
        def chain(item):
            return [rows[r].segment for r in item.parents if r in rows] + [item.segment]

        lineage = chain(node)
        candidates = [chain(item) for item in rows.values() if item.segment == node.segment]
        for size in range(1, min(16, len(lineage)) + 1):
            path = lineage[-size:]
            if not path[0] or path[0].get("role") == "window":
                break
            if sum(other[-size:] == path for other in candidates) != 1:
                continue
            try:
                element_path(path)
            except ValueError:
                break
            return {
                "ref": int(ref),
                "path": [dict(part) for part in path],
                "app": scope[0],
                "window_title": self.titles[scope],
                "observation_execution_id": node.observation,
            }
        return None


def _call_hints(index, call):
    progress = call["progress"]
    execution = progress.get("executionId")
    succeeded = execution is not None and progress.get("completion") == "finished" and not call["is_error"]
    receipts = call.get("action_receipts", progress.get("receipts", ()))
    targets = {
        row["target"] for row in receipts if row.get("status") in ("dispatched", "verified") and row.get("target")
    }
    hints = []

    def remember(ref, origin, window=None):
        hint = index.hint(ref, window)
        if hint is not None:
            hint["origin"] = origin
            if hint not in hints:
                hints.append(hint)

    if succeeded:
        # Read-only selections have no action receipt; use the pre-call capture
        # only. Receipts below can also identify values computed inside the script.
        receipt_refs = {matched[2] for target in targets if (matched := _RECEIVER.fullmatch(target))}
        for ref in _numeric_references(call["code"]):
            if ref not in receipt_refs:
                remember(ref, "source_literal")
    remaining = set(targets)
    text = call["content"]
    offset = 0
    for event in re.finditer(r"^Action \[.*$", text, re.MULTILINE):
        index.ingest(text[offset : event.start()], execution)
        if succeeded and (event_target := _ACTION.match(event[0])):
            window, ref = event_target[3], event_target[4]
            target = f"Window {window} / Element {ref}"
            if target in targets:
                remember(ref, "receipt", window)
                remaining.discard(target)
        offset = event.end()
    if succeeded:
        for target in sorted(remaining):
            if match := _RECEIVER.fullmatch(target):
                remember(match[2], "receipt", match[1])
    index.ingest(text[offset:], execution)
    return hints


def _excerpt(text, limit, needle=None):
    if len(text) <= limit:
        return text
    marker = "\n[excerpt omitted]\n"
    if needle and (offset := text.casefold().find(needle.casefold())) >= 0:
        start = min(max(0, offset - limit // 3), len(text) - limit)
        return (marker if start else "") + text[start : start + limit] + (marker if start + limit < len(text) else "")
    return text[: limit // 2] + marker + text[-(limit // 2) :]


def inspection(calls, requested):
    if not isinstance(requested, list) or not 1 <= len(requested) <= 4:
        raise ValueError("Inspect one to four source executions")
    ids = [call["progress"].get("executionId") for call in calls]
    details = {}
    for item in requested:
        needle = None
        if isinstance(item, dict) and set(item) == {"execution_id", "find"}:
            item, needle = item["execution_id"], item["find"]
            if not isinstance(needle, str) or not 1 <= len(needle) <= 256:
                raise ValueError("find expects a short substring from the source")
        if type(item) is not int or ids.count(item) != 1:
            raise ValueError("Inspect an execution ID from this task")
        details[item] = needle
    return details


def for_model(evidence, *, expand=None):
    """Add unverified locator candidates to model input; keep the recorded source immutable."""
    index = _Observations()
    previous = {}
    session = None
    last_execution = None
    calls = []
    expand = expand or {}
    ordinary_limit = max(256, min(4800, 32000 // max(1, len(evidence["calls"]))))
    for call in evidence["calls"]:
        execution = call["progress"].get("executionId")
        current_session = call.get("session")
        if session != current_session or (
            execution is not None and last_execution is not None and execution <= last_execution
        ):
            index = _Observations()
        session, last_execution = current_session, execution
        hints = _call_hints(index, call)
        row = {key: value for key, value in call.items() if key not in ("session", "action_receipts")}
        if hints:
            row["target_hints"] = hints
        content = call["content"]
        if len(content) > 500:
            digest = sha256(content.encode("utf-8", "surrogatepass")).digest()
            if digest in previous:
                row["content"] = f"[Same delivered text as call {previous[digest]}]"
            else:
                previous[digest] = len(calls) + 1
        limit = 16000 if execution in expand else ordinary_limit
        for key in ("code", "content"):
            if key == "content" and execution in expand:
                row[key] = content
            if len(row[key]) > limit:
                row[f"{key}_length"] = len(row[key])
                row[key] = _excerpt(row[key], limit, expand.get(execution))
        if "reported_result" in row:
            encoded = json.dumps(row["reported_result"], ensure_ascii=False)
            if len(encoded) > limit:
                row["reported_result_excerpt"] = _excerpt(encoded, limit, expand.get(execution))
                row["reported_result_length"] = len(encoded)
                del row["reported_result"]
        calls.append(row)
        if call["progress"].get("completion") == "unknown":
            index = _Observations()
    return {**evidence, "calls": calls}
