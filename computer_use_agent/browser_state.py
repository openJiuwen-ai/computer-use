# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bounded historical observations for the task board. No page prose or raw field values."""

import json
import re
from datetime import date
from urllib.parse import urlsplit

_ROW = re.compile(r"^ *\[(e[0-9]+)\] (option|checkbox|radio|combobox|searchbox|textbox)\b(.*)$", re.MULTILINE)
_CHECKED = re.compile(r"\[checked\](?: \[[a-z=]+\])*$")
_DATE = re.compile(r"^ *([0-9]{4})[-/年]([0-9]{1,2})[-/月]([0-9]{1,2})(?![0-9])")


def _date(label):
    match = _DATE.match(label)
    if not match:
        return None
    try:
        return date(*map(int, match.groups())).isoformat()
    except ValueError:
        # Invalid calendar labels are ordinary toggles, never evidence of a selected date.
        return None


def _host(value):
    try:
        url = urlsplit(value) if isinstance(value, str) else None
        return url.hostname if url and url.scheme in ("https", "http") else None
    except ValueError:
        return None


class BrowserProgress:
    """Short-lived ref roles and facts from the last observed document."""

    def __init__(self):
        self._clear()

    def _clear(self):
        self.page = None
        self.snapshot = None
        self.options = set()
        self.task_term = None
        self.facts = {}

    def _snapshot(self, value):
        self.snapshot = value.get("snapshotId")
        self.options.clear()
        self.facts.pop("loading", None)
        if value.get("readiness") == "no_page_content_yet":
            self.facts["loading"] = "Page content not available yet."
            return
        text = value.get("text")
        self._controls(text if isinstance(text, str) else "")
        forms = value.get("forms")
        if isinstance(forms, list) and forms:
            self.facts["form"] = "Form submit control observed. Verify results separately."
            if any(isinstance(f, dict) and f.get("previousDestination") for f in forms):
                self.facts["destination"] = "Form action URL changed. Verify the intended destination."
        if value.get("afterSubmission"):
            self.facts["submission"] = "New document after submission. Verify results and filters."

    def _controls(self, text):
        checked = {}
        for ref, role, label in _ROW.findall(text):
            if role == "option":
                self.options.add(ref)
            elif role in ("checkbox", "radio"):
                # Calendar cells and unrelated toggles can both be checkboxes. A collapsed
                # calendar offers no new date evidence, even if other toggles are visible.
                day = _date(label)
                rows = checked.setdefault("date" if day else role, [])
                if _CHECKED.search(label):
                    rows.append(day)
            elif self.task_term and label.endswith(self.task_term):
                self.facts["input"] = "Text matched a displayed field. Verify the selected item separately."
        for key, rows in checked.items():
            if not rows:
                self.facts.pop(key, None)
            elif key == "date":
                self.facts[key] = "Dates last observed checked: " + ", ".join(rows[:4])
            else:
                self.facts[key] = f"Checked {key} rows last observed: {len(rows)}"

    def observe(self, args, receipt, task=""):
        """Only the SDK's structured receipt can update the board, never the model-facing tool text."""
        # The harness rail sees ToolCall.arguments, which may still be the original JSON.
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except (ValueError, RecursionError):
                return None
        if not isinstance(receipt, dict) or not isinstance(args, dict):
            return None
        kind, status = args.get("kind"), receipt.get("status")
        value = receipt.get("value")
        value = value if isinstance(value, dict) else {}
        tab = receipt.get("targetId") or value.get("targetId")
        document = value.get("documentId")
        changed_tab = tab and self.page and tab != self.page[0]
        changed_document = document and (tab, document) != self.page
        navigated = kind in ("navigate", "switch", "newPage", "closePage")
        changed_page = navigated or changed_tab or changed_document
        if receipt.get("terminal") or (status == "ok" and changed_page):
            self._clear()
        if status == "ok" and document:
            self.page = (tab, document)
            self.facts["page"] = "Page observed."
        if receipt.get("writesBlocked"):
            self.facts["blocked"] = "Writes blocked. Verify the prior outcome without retrying."
        if status == "ok" and kind == "snapshot":
            self._snapshot(value)
        elif kind in ("click", "type"):
            self._input(args, receipt, value, task)
        return _host(value.get("url")) if status == "ok" and document else None

    def _input(self, args, receipt, value, task):
        target = args.get("target")
        attempts = receipt.get("attempts") or []
        sent = any(isinstance(a, dict) and a.get("dispatch") == "dispatched" for a in attempts)
        ok = receipt.get("status") == "ok"
        if args.get("kind") == "type":
            matched = (ok and value.get("valueMatches") is True) or receipt.get("reason") == "value_already_set"
            if matched or (ok and sent):
                # Only compare literals already present in the caller's task. No page text
                # or unrelated field value is retained or promoted to a user message.
                text = args.get("text")
                self.task_term = None
                if isinstance(text, str) and 0 < len(text) <= 512 and text in task:
                    self.task_term = " [value=" + json.dumps(text, ensure_ascii=False) + "]"
                if not matched:
                    self.facts.pop("option", None)
            if matched:
                self.facts["input"] = "Text matched the requested input. Site acceptance not established."
            elif ok and sent:
                self.facts["input"] = "Text entry dispatched. Check the displayed value."
        elif ok and sent and self._current_option(target):
            self.facts["option"] = "Option click dispatched. Confirm outcome from the form or results."

    def _current_option(self, target):
        if not isinstance(target, dict) or not self.snapshot or target.get("snapshotId") != self.snapshot:
            return False
        ref = target.get("ref")
        return isinstance(ref, str) and ref in self.options
