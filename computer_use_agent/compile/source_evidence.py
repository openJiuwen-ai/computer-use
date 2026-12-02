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
_PARENT_WINDOW = re.compile(r" \((?:[^(),]+, )*parent=(\d+)(?=, |\))")
_SINGLE = re.compile(rf"^Window (\d+)(?:: ({_QUOTED}))?, App: ({_QUOTED})")
_ACTION = re.compile(r"^Action \[(dispatched|verified)\]: #(\d+) Window (\d+) / Element (\d+)\b")
_ROW = re.compile(r"^([0-9]+) (.+)$")
_COLUMN = r"(?:C\d+|\(column unknown\)) "
_GRID_ROW = re.compile(r"^Row \d+: " + _COLUMN)
_ITEM = re.compile(r"^Item(?: \[(element|entry) (\d+)\])?: *")
_ROW_BREAK = re.compile(_QUOTED + r"|(?P<separator> +\| +)(?=\d+ )")
_GRID_BREAK = re.compile(_QUOTED + rf"|(?P<separator> +\| +{_COLUMN})")
_ITEM_BREAK = re.compile(_QUOTED + r"|(?P<separator> +\| +| {2,})(?=\d+ )")
CONTROL_FIELDS = {"value": "Value", "document_text": "Document text", "description": "Description"}
_RECEIVER = re.compile(r"Window (\d+) / Element (\d+)$")
_FIELDS = re.compile(
    _QUOTED + r"|(?:^|,? )(?P<key>Value|ID|ID suffix|Secondary Actions|Actions|Help|URL|Description|Minimum|Maximum|"
    r"Native value|Activate|Index(?: \(0-based\))?|Document text): "
)
_NATIVE = re.compile(r'^\t"(role|name|identifier)": (".*")$')
# Only decode unambiguous public role words. Localised provider descriptions can
# still supply an ID or be refined by a captured native record.
_ROLES = (
    "standard window",
    "window",
    "group",
    "container",
    "sheet",
    "button",
    "pop up button",
    "menu button",
    "list item",
    "radio button",
    "check box",
    "menu bar item",
    "menu bar",
    "menu item",
    "menu",
    "combo box",
    "text area",
    "text entry area",
    "text field",
    "static text",
    "text",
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
            {key: row[key] for key in ("status", "target", "intent", "selector") if key in row}
            for row in meta["receipts"]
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


def _row_fields(body):
    matches = [match for match in _FIELDS.finditer(body) if match["key"]]
    label = body[: matches[0].start()] if matches else body
    fields = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        value = body[match.end() : end].strip()
        fields[match["key"]] = _unquote(value) if value.startswith('"') else value
    return label, fields


def control_value(row, field=None):
    """Project a displayed property from the target's own row, preserving quoted values."""
    _, fields = _row_fields(row)
    if field is not None:
        return fields.get(CONTROL_FIELDS[field])
    # Some editable controls expose their text separately from an empty Value.
    return next((fields[label] for label in CONTROL_FIELDS.values() if fields.get(label)), None)


def _segment(body, fields, prefix):
    label = _ROLE.match(body)
    segment = {}
    if label:
        words = label[1].split()
        role = words[0] + "".join(w.title() for w in words[1:])
        segment["role"] = {
            "standardWindow": "window",
            "text": "staticText",
            "textEntryArea": "textArea",
            "container": "group",
        }.get(role, role)
    else:
        # A provider-localized role may precede a usable name. Leave its canonical role unspecified.
        label = re.match(r"^[^\s\x00-\x7f]+(?: \([^()]*\))?\s+", body)
    identifier = fields.get("ID") or (prefix + fields["ID suffix"] if prefix and fields.get("ID suffix") else None)
    if identifier:
        segment["identifier"] = identifier
    if label and segment.get("role") != "window":
        name = re.sub(r" \[text: \d+\]$", "", body[label.end() :]).strip(", ")
        if name.startswith('"'):
            name = _unquote(name) or ""
        if not name and segment.get("role") == "staticText":
            # On macOS a static option without a title can be named by its AXDescription.
            name = fields.get("Description") or ""
        if name and not name.startswith(("(", "/", "file:")):
            segment["name"] = name
    return segment


def _compact_rows(line):
    separator = _ROW_BREAK
    if grid := _GRID_ROW.match(line):
        line, separator = line[grid.end() :], _GRID_BREAK
    elif item := _ITEM.match(line):
        line, separator = line[item.end() :], _ITEM_BREAK
        if item[1] == "element" and line:
            line = f"{item[2]} {line}"  # The heading carries the owner's reference.
    else:
        line = line.removeprefix("Entry: ").removeprefix("Region: ").removeprefix("Toolbar: ")
    # Visual row/column labels are not controls. Separators inside a quoted name are data.
    start = 0
    for match in separator.finditer(line):
        if match.lastgroup == "separator":
            yield line[start : match.start()]
            start = match.end()
    yield line[start:]


def _element_body(line, ref):
    for part in _compact_rows(line.strip()):
        row = _ROW.fullmatch(part)
        if row and row[1] == ref:
            return row[2]
    return None


@dataclass
class _Node:
    segment: dict
    parents: tuple
    observation: int
    displayed: tuple
    body: str

    def selector(self, *, option=False):
        if option:
            return {key: self.segment[key] for key in ("role", "name") if key in self.segment}
        if "identifier" in self.segment:
            return {key: self.segment[key] for key in ("role", "identifier") if key in self.segment}
        role = self.segment.get("role")
        if (
            role in {"comboBox", "textArea", "textField", "popUpButton"}
            and self.segment.get("name") == self.displayed[1]
        ):
            # A provider may use the current contents as the editable control's title.
            return {"role": role}
        return self.segment


def _native_fields(fields):
    identity = {key: fields[key] for key in ("name", "identifier") if isinstance(fields.get(key), str) and fields[key]}
    role = fields.get("role")
    if isinstance(role, str):
        try:
            identity["role"] = element_path([{"role": role.replace("_", " ")}])[0]["role"]
        except ValueError:
            pass  # A provider role outside the public vocabulary can still have an exact name.
    return identity


def _unquote(value):
    if value is None:
        return None
    try:
        return json.loads(value)
    except ValueError:
        return None


class _Tree:
    def __init__(self, rows, execution, scope, diff):
        self.rows = rows
        self.execution = execution
        self.scope = scope
        self.diff = diff
        self.parents = []
        self.group = None
        self.prefix = ""

    def line(self, line):
        context = self.diff and line.startswith(" ")
        stripped = line.strip()
        if stripped.startswith("ID prefix (prepend to ID suffix): "):
            self.prefix = stripped.partition("): ")[2]
            return
        line = line.lstrip("~+ ")
        if heading := re.fullmatch(r"(\t*)Elements \[([^\]]+)\]:", line):
            self.group = len(heading[1]), heading[2]
            return
        if stripped.startswith("Removed element IDs:"):
            removed = set(re.findall(r"\d+", stripped))
            for ref, node in list(self.rows.items()):
                if ref in removed or removed.intersection(node.parents):
                    del self.rows[ref]
            return
        depth = len(line) - len(line.lstrip("\t"))
        content = line.lstrip("\t").lstrip("~+ ")
        # Packed label rows introduce a synthetic parent, followed by its sibling controls.
        label = re.match(r"^(\d+) [^:|]+: (?=\d+ )", content)
        if label:
            self._row(label[1], "", depth, context)
            content, depth = content[label.end() :], depth + 1
        parts = list(_compact_rows(content))
        if not _ROW.match(parts[0]):
            return
        group = None
        if self.group is not None and depth == self.group[0] + 1:
            depth, group = self.group
        else:
            self.group = None
        for part in parts:
            match = _ROW.match(part)
            if match:
                ref, body = match.groups()
                if group and not body.startswith(group + " "):
                    body = f"{group} {body}"
                self._row(ref, body, depth, context)

    def _row(self, ref, body, depth, context):
        self.parents = [(n, r) for n, r in self.parents if n < depth]
        if depth and (context or not self.parents) and ref in self.rows:
            # An unchanged context row can start a different branch whose toolbar was omitted from a diff.
            previous = self.rows[ref].parents
            self.parents = list(zip(range(depth - len(previous), depth), previous))
        parents = tuple(r for _, r in self.parents)
        label, fields = _row_fields(body)
        self.rows[ref] = _Node(
            _segment(label, fields, self.prefix),
            parents,
            self.execution,
            (fields.get("Description"), fields.get("Value")),
            body,
        )
        self.parents.append((depth, ref))


class _Observations:
    def __init__(self):
        self.windows = {}
        self.titles = {}
        self.parent_windows = {}
        self.partial = set()

    def _window(self, app, window, title, execution, diff):
        rows = self.windows.get((app, window), {}) if diff else {}
        self.windows[app, window] = rows
        if not diff:
            self.partial.discard((app, window))
            self.parent_windows.pop((app, window), None)
        if title is not None or not diff:
            self.titles[app, window] = title or None
        return _Tree(rows, execution, (app, window), diff)

    def ingest(self, text, execution):
        app = single = tree = None
        active = diff = False
        native = None
        element_ref = None
        for line in text.splitlines():
            if match := re.fullmatch(r"Element (\d+):", line):
                element_ref = match[1]
                app = single = tree = None
            elif match := _SINGLE.match(line):
                element_ref = None
                app, single = _unquote(match[3]), (match[1], _unquote(match[2]))
                active, tree = False, None
            elif match := _APP.match(line):
                element_ref = None
                app, single, tree = _unquote(match[1]), None, None
                active = False
            elif line.startswith("Tree: "):
                active = line.startswith(("Tree: full", "Tree: diff"))
                diff = line.startswith("Tree: diff")
                tree = self._window(app, *single, execution, diff) if active and app and single else None
                if not active:
                    tree = None
            elif match := _WINDOW.match(line):
                tree = self._window(app, match[1], _unquote(match[2]), execution, diff) if active and app else None
                if tree and (parent := _PARENT_WINDOW.match(line, match.end())):
                    self.parent_windows[tree.scope] = parent[1]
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
                    native.segment.update(_native_fields({match[1]: value}))
                continue
            elif element_ref and (body := _element_body(line, element_ref)) is not None:
                owners = [rows[element_ref] for rows in self.windows.values() if element_ref in rows]
                if len(owners) == 1:
                    node = owners[0]
                    label, fields = _row_fields(body)
                    node.segment.update(_segment(label, fields, ""))
                    node.body, node.observation = body, execution
                    node.displayed = fields.get("Description"), fields.get("Value")
                element_ref = None
            elif tree:
                if line.lstrip().startswith("Children:") and "partial;" in line:
                    self.partial.add(tree.scope)
                tree.line(line)
            native = None if not line.startswith("\t") else native

    def hint(self, ref, receiver_window=None, *, with_choice=True, selector=None):
        matches = [
            (scope, rows)
            for scope, rows in self.windows.items()
            if ref in rows and (receiver_window is None or scope[1] == receiver_window)
        ]
        if len(matches) != 1:
            return None
        scope, rows = matches[0]
        node = rows[ref]
        if selector:
            identity = _native_fields(selector)
            label = node.segment.get("name")
            if label and label != node.displayed[1] and not identity.get("name"):
                # The rendered accessible name can come from a provider description. A newly revealed
                # class-based ID may be shared by sibling actions such as Clear and Apply.
                identity.pop("identifier", None)
            node.segment.update(identity)
            parent = selector.get("parent") or {}
            if node.parents and parent.get("ref") == node.parents[-1] and parent["ref"] in rows:
                rows[parent["ref"]].segment.update(_native_fields(parent))
        if not node.segment:
            return None

        choice = self._choice(scope, rows, node) if with_choice else None
        leaf = node.selector(option=bool(choice))

        lineage = [rows[r] for r in node.parents if r in rows]
        segments = [parent.selector() for parent in lineage] + [leaf]
        lineage.append(node)
        for size in range(1, min(16, len(segments)) + 1):
            path = segments[-size:]
            if not path[0] or path[0].get("role") == "window":
                continue
            if not all(path) or not any(part.get("name") or part.get("identifier") for part in path):
                continue
            rooted = _rooted_path(rows, lineage, path) if scope in self.partial else None
            if not _unique_steps(rows, lineage[-size:], path):
                if not rooted:
                    continue
                path = rooted
            try:
                element_path(path)
            except ValueError:
                continue
            result = {
                "ref": int(ref),
                "path": [dict(part) for part in path],
                "app": scope[0],
                "window_title": self.titles[scope],
                "observation_execution_id": node.observation,
            }
            if (parent := self.parent_windows.get(scope)) is not None:
                result["parent_window"] = {"title": self.titles.get((scope[0], parent))}
            if rooted:
                result["rooted_path"] = rooted
            if choice:
                result["choice"] = choice
            return result
        return None

    def _choice(self, scope, rows, node):
        if not node.segment.get("name") or not node.parents:
            return None
        names = list(
            dict.fromkeys(
                other.segment["name"]
                for other in rows.values()
                if other.parents == node.parents
                and other.segment.get("role") == node.segment.get("role")
                and other.segment.get("name")
            )
        )
        if len(names) < 2:
            return None
        for ref in reversed(node.parents):
            owner = rows.get(ref)
            if not owner or not (owner.segment.get("name") or owner.segment.get("identifier")):
                continue
            is_picker = owner.segment.get("role") in {"comboBox", "popUpButton", "menuButton"}
            option_role = node.segment.get("role") in {
                "menuItem",
                "listItem",
                "row",
                "radioButton",
                "staticText",
                "cell",
            }
            if (is_picker and option_role) or any(value in names for value in owner.displayed):
                hint = self.hint(ref, scope[1], with_choice=False)
                if hint:
                    return {"control_path": hint["path"], "examples": names[:4]}
        return None


def _unique_steps(rows, lineage, path):
    # The SDK selects one anchor per step. A unique leaf cannot resolve an ambiguous earlier anchor.
    for index, (node, segment) in enumerate(zip(lineage, path)):
        if any(
            other is not node
            and (index == 0 or other.parents == node.parents)
            and all(other.segment.get(key) == value for key, value in segment.items())
            for other in rows.values()
        ):
            return False
    return True


def _rooted_path(rows, lineage, suffix):
    """A direct-child chain avoids searching unrelated incomplete subtrees."""
    if lineage[0].segment.get("role") != "window" or len(lineage) > 16:
        return None
    # Ancestor titles can change with the document or selected option. Prefer stable roles and identifiers.
    prefix = [
        {key: node.segment[key] for key in ("role", "identifier") if key in node.segment}
        for node in lineage[: len(lineage) - len(suffix)]
    ]
    path = prefix + list(suffix)
    return path if all(path) and _unique_steps(rows, lineage, path) else None


def _matching_control(index, app, path, window, execution):
    parts = element_path(path)
    matches = []
    for scope, rows in index.windows.items():
        if scope[0] != app or (window is not None and index.titles[scope] != window):
            continue
        for node in rows.values():
            lineage = [rows[ref].segment for ref in node.parents if ref in rows] + [node.segment]
            if len(lineage) < len(parts):
                continue
            pairs = zip(parts, lineage[-len(parts) :])
            # A localized rendered role may be unknown, but names and identifiers must be observed.
            if all(
                all(actual.get(k) == v or (k == "role" and actual and k not in actual) for k, v in part.items())
                for part, actual in pairs
            ):
                matches.append(node)
    if len(matches) == 1 and matches[0].observation == execution:
        return matches[0].body
    return None


def recorded_controls(calls, step, eligible):
    """Yield only fresh post-dispatch rows for the named control in the recorded scope."""
    for call, execution, index in _scoped_calls(calls):
        text = call["content"]
        if execution not in eligible:
            index.ingest(text, None)
            continue
        chunks = re.split(r"^Action \[(?:dispatched|verified)\]: [^\n]*", text, flags=re.MULTILINE)
        for previous in chunks[:-1]:
            index.ingest(previous, None)
        index.ingest(chunks[-1], execution)
        row = _matching_control(index, step["app"], step["element"], step.get("window"), execution)
        if row is not None:
            yield row


def element_row(text):
    """Element.read() may include descendants. Only the selected root establishes its displayed state."""
    header = re.search(r"^Element (\d+):", text, re.MULTILINE)
    if header:
        for line in text[header.end() :].splitlines():
            if (body := _element_body(line, header[1])) is not None:
                return body
    raise ValueError("The element observation did not include the selected control's row")


def _call_hints(index, call):
    progress = call["progress"]
    execution = progress.get("executionId")
    succeeded = execution is not None and progress.get("completion") == "finished" and not call["is_error"]
    receipts = call.get("action_receipts", progress.get("receipts", ()))
    targets = {}
    for row in receipts:
        if row.get("status") in ("dispatched", "verified") and (target := row.get("target")):
            selector = row.get("selector")
            # Reused numbers in one batch may identify different captures. Keep only agreed identity facts.
            targets[target] = selector if targets.get(target, selector) == selector else None
    hints = []

    def remember(ref, origin, window=None):
        hint = index.hint(ref, window, selector=targets.get(f"Window {window} / Element {ref}"))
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


def _scoped_calls(calls):
    index = _Observations()
    session = last_execution = None
    for call in calls:
        execution = call["progress"].get("executionId")
        current_session = call.get("session")
        if session != current_session or (
            execution is not None and last_execution is not None and execution <= last_execution
        ):
            index = _Observations()
        session, last_execution = current_session, execution
        yield call, execution, index
        if call["progress"].get("completion") == "unknown":
            index = _Observations()


def for_model(evidence, *, expand=None):
    """Add unverified locator candidates to model input; keep the recorded source immutable."""
    previous = {}
    calls = []
    expand = expand or {}
    ordinary_limit = max(256, min(4800, 32000 // max(1, len(evidence["calls"]))))
    for call, execution, index in _scoped_calls(evidence["calls"]):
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
    return {**evidence, "calls": calls}


def selected_choices(record, execution_ids):
    """Only selected source steps can bind a demonstrated option to a method input."""
    return [
        hint["path"]
        for call in record["calls"]
        if call["progress"].get("executionId") in execution_ids
        for hint in call.get("target_hints", ())
        if hint.get("choice")
    ]
