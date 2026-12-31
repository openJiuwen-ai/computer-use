# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Guide browser reads without an additional model call."""

from itertools import pairwise
from urllib.parse import urlsplit

_AFTER_CHANGE = (
    "If more interactions remain, get current controls first. Do not repeat a possibly completed action. "
    "If the remaining goal is counting, "
    "ranking or aggregating records, switch to a records snapshot with recordQuery now. Check the returned "
    "URL and scope. Reuse the latest recordSchema for the same table, verify stats.columns. "
    "Discover only unknown layouts."
)
_TABLE = (
    "This snapshot contains repeated rows. Finish any requested interactions first. For a calculation on "
    "the current data, use snapshot with domWatch=records and recordQuery instead of counting AX text. "
    "Combine where, aggregate and sort with limit in one query. stats.count covers every matching row."
)


def query_guidance(action, receipt):
    """Use the current receipt only. Never infer success or a table index from an earlier page."""
    kind = action.get("kind")
    missing_base = "focusRefs" in action and "afterSnapshotId" not in action
    if kind == "snapshot" and receipt.get("reason") == "invalid_action" and missing_base:
        return "focusRefs requires afterSnapshotId from the same snapshot. Otherwise omit focusRefs."
    if receipt.get("reason") == "unresolved_write":
        return (
            "Further writes blocked. Only inspect the current view. If the requested scope is not verified, "
            "report incomplete, never substitute zero or use the wrong view."
        )
    if receipt.get("reason") == "document_changed":
        return "The document changed. Drop stale documentId and refs. " + _AFTER_CHANGE
    if (
        kind in ("click", "drag", "type")
        and receipt.get("status") in ("error", "timeout", "unknown")
        and any(item.get("dispatch") in ("unknown", "dispatched") for item in receipt.get("attempts", ()))
    ):
        return "Input outcome uncertain. " + _AFTER_CHANGE
    if receipt.get("status") != "ok":
        return ""
    if kind in ("click", "drag", "switch"):
        return _AFTER_CHANGE
    if kind != "snapshot" or action.get("mode") == "vision":
        return ""
    value = receipt.get("value")
    if not isinstance(value, dict):
        return ""
    if action.get("domWatch") == "records":
        if action.get("recordQuery") == {"limit": 0}:
            return (
                "Discovery only. Do not repeat it. For pending UI work use a plain snapshot for fresh controls. "
                "Otherwise use the returned columns in a filtered recordQuery with a positive limit now."
            )
        query = action.get("recordQuery") or {}
        if query.get("limit") == 0 and query.get("return"):
            return (
                "Zero limit suppresses every result row. Omit limit. To rank numeric values use min or max "
                "with count in one query. An unfiltered count includes rows missing the requested field."
            )
        stats = value.get("stats") or {}
        ranked = "min" in query or "max" in query
        complete = value.get("records") and not value.get("truncated")
        counted = "count" in stats and not stats.get("error")
        if ranked and complete and counted:
            return (
                "The first row is the requested numeric extremum. stats.count covers all rankable matches, "
                "not just returned rows. skipped excludes missing or ambiguous values. If scope and coverage "
                "meet the task, answer now without downloading the list."
            )
        if stats.get("error") == "unknown_or_ambiguous_field":
            return "Use the current unique column names or switch to indexed fields for ambiguous labels."
        if "recordQuery" not in action and len(value.get("records") or []) > 1:
            return _TABLE
        return ""
    text = value.get("text")
    if not isinstance(text, str) or value.get("delivery") in ("patch", "unchanged"):
        return ""
    roles = [line.strip().partition(" ")[0] for line in text.splitlines()]
    if roles.count("row") >= 3 or roles.count("listitem") >= 3 or roles.count("article") >= 3:
        return _TABLE
    return ""


class TableLayout:
    """One toolkit-local layout. Never cache rows, snapshot IDs or action refs."""

    def __init__(self):
        self.key = self.fields = None

    def describe(self, value, columns):
        url = urlsplit(value.get("url") or "")
        key = (value.get("targetId"), url.scheme, url.netloc, tuple(columns))
        if key[0] and url.netloc and self.key == key:
            return {"table": 0, "fields": self.fields, "layoutReused": True}
        self.key = key
        self.fields = {str(i): label for i, label in enumerate(columns)}
        return {"table": 0, "fields": self.fields}


def _labels(header):
    """Prefer the displayed title over the accessible name including a sort instruction."""
    labels = []
    for i, item in enumerate(header):
        if not item.startswith("columnheader "):
            continue
        label = item.partition(" ")[2]
        if i + 1 < len(header) and header[i + 1].startswith("StaticText "):
            label = header[i + 1].partition(" ")[2]
        labels.append(label)
    return labels


def _summarize(body):
    roles = [line.strip() for line in body]
    starts = [i for i, role in enumerate(roles) if role == "row"]
    if len(starts) < 5 or any(role != "rowgroup" for role in roles[:starts[0]]):
        return None
    columns = _labels(roles[starts[0]:starts[1]])
    if not columns:
        return None
    end = len(body)
    footer = roles[starts[-1]:]
    if _labels(footer) == columns and all(item.startswith(("columnheader ", "StaticText ")) for item in footer[1:]):
        end = starts.pop()
    data = roles[starts[1]:end]
    if len(starts) < 5 or any(item.partition(" ")[0] not in {"rowgroup", "row", "cell", "StaticText"} for item in data):
        return None
    boundaries = starts[1:] + [end]
    for start, stop in pairwise(boundaries):
        if sum(role.partition(" ")[0] == "cell" for role in roles[start:stop]) != len(columns):
            return None
    return columns, body[:starts[2]], len(starts) - 1


def _compact_lines(lines):
    """Omit only a direct text child repeating the full accessible label."""
    for i, line in enumerate(lines):
        child = line.lstrip()
        if i and child.startswith("StaticText "):
            parent = lines[i - 1].lstrip()
            if parent.startswith("["):
                parent = parent.partition(" ")[2]
            depth = len(line) - len(child)
            if (depth == len(lines[i - 1]) - len(lines[i - 1].lstrip()) + 2
                    and parent.partition(" ")[2] == child.partition(" ")[2]):
                continue
        yield line


def table_preview(action, receipt, layout=None):
    """Shorten a complete table even when unrelated content below it was paginated."""
    if action.get("kind") != "snapshot" or receipt.get("status") != "ok":
        return None
    if any(k in action for k in ("cursor", "domWatch", "afterSnapshotId", "focusRefs")):
        return None
    value = receipt.get("value")
    if not isinstance(value, dict) or value.get("delivery"):
        return None
    text = value.get("text")
    if not isinstance(text, str) or len(text) < 2000:
        return None
    lines = text.splitlines()
    tables = [i for i, line in enumerate(lines) if line.strip() == "table"]
    output = []
    offset = 0
    schema = None
    for start in tables:
        if start < offset:
            continue
        prefix = lines[start][:-5] + "  "
        end = start + 1
        while end < len(lines) and lines[end].startswith(prefix):
            end += 1
        if end == len(lines) and value.get("truncated"):
            continue
        summary = _summarize(lines[start + 1:end])
        if not summary:
            continue
        columns, sample, count = summary
        single = len(tables) == 1 and len(columns) == value.get("singleTableWidth")
        named = len(set(columns)) == len(columns) and all(0 < len(label) <= 128 for label in columns)
        if layout and single and named:
            schema = layout.describe(value, columns)
            schema["dataRows"] = count
        output.extend(lines[offset:start + 1])
        output.extend(sample)
        output.append(prefix + "[additional data rows omitted from preview]")
        offset = end
    if not offset:
        return None
    output.extend(lines[offset:])
    preview = {**value, "text": "\n".join(_compact_lines(output)), "previewOnly": True}
    if schema:
        preview["recordSchema"] = schema
    return {**receipt, "value": preview}
