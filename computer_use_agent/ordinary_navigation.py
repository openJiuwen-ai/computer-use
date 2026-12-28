# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Task-local readbacks and review of repeated, read-only window switches."""

import re
from collections import deque
from dataclasses import dataclass

from .ordinary_display import CONTROL_HEADER
from .ordinary_prompt import requested_revisits

_CURRENT_WINDOW = re.compile(r"^Window (\d+): .*\bcurrent\b.*$", re.MULTILINE)
_SINGLE_WINDOW = re.compile(r'^Window (\d+)(?:: ".*")?, App: ("(?:[^"\\\n]|\\.)*").*$', re.MULTILINE)
_OTHER_WINDOW = re.compile(r"^(?:Window |Interface source )\d+:", re.MULTILINE)
_ROW_NUMBER = re.compile(r"^([ \t]*)\d+ (?=[a-zA-Z\[])", re.MULTILINE)
_VALUE = re.compile(
    r"(?:^[ \t]*| \| )\d+ (?:static text|text area|text field|link|heading|cell) "
    r"(?:\(reports focus\) )?(?:Value: )?([^\r\n|]+)",
    re.MULTILINE,
)
_TERM = re.compile(r"[a-z0-9]{2,}|(?=([\u3400-\u9fff]{2}))")


def _clip(text):
    return text if len(text) <= 512 else text[:511] + "…"


def _terms(text):
    return {match[1] or match[0] for match in _TERM.finditer(text.lower())}


@dataclass(frozen=True)
class WindowRead:
    app: str
    ref: str
    body: str

    @property
    def scope(self):
        return self.app, self.ref

    def signature(self):
        # Advisory only. Reallocated control numbers never justify stopping an input.
        return hash((self.scope, _ROW_NUMBER.sub(r"\1", self.body)))

    def excerpt(self, terms):
        """Keep one relevant passage from displayed values, without the tree's addressing syntax."""
        values = []
        best = start = 0
        for match in _VALUE.finditer(self.body):
            value = match[1].strip().removesuffix(", Enabled: ?").removesuffix(', Value: ""')
            if value in ('""', "") or (values and value == values[-1]):
                continue
            value = _clip(value)
            overlap = len(_terms(value) & terms)
            if overlap > best:
                best, start = overlap, len(values)
            values.append(value)
        if not best:
            return None
        end = start + 12
        passage = "\n".join(values[start:end])
        return {
            "app": self.app.split(" (computer.app(")[0].strip('"'),
            "excerpt": _clip(passage),
        }


def current_window(view):
    """Read only the current window from the published control tree."""
    if not view or not view[0]["text"].startswith(CONTROL_HEADER):
        return None
    text = view[0]["text"]
    single = _SINGLE_WINDOW.search(text)
    current = single or _CURRENT_WINDOW.search(text)
    if not current:
        return None
    start = current.end()
    body = _OTHER_WINDOW.split(text[start:], 1)[0]
    if not _ROW_NUMBER.search(body):
        return None
    app = single[2] if single else next((line[5:] for line in text.splitlines() if line.startswith("App: ")), "")
    return WindowRead(app, current[1], body)


def _single_read(decision):
    if decision.error or len(decision.receipts) != 1 or not decision.history_output:
        return None
    row = decision.receipts[0]
    if row.get("status") != "observed" or "saved" in row:
        return None
    return row if row["op"] in {"open", "read", "observe"} else None


class Navigation:
    """A switch can carry historical evidence. Only pure reads can form a review cycle."""

    def __init__(self, task):
        self._terms = _terms(task)
        self._explicit = requested_revisits(task)
        self._recent = {}
        self._current = None
        self._reads = deque(maxlen=10)
        self.elsewhere = []
        self.count = 0

    def _switch(self, window):
        previous, self._current = self._current, window
        if not window or not window.app:
            return
        self._recent.pop(window.scope, None)
        if previous and previous.app and previous.scope != window.scope:
            excerpt = previous.excerpt(self._terms)
            if excerpt:
                self._recent[previous.scope] = excerpt
                if len(self._recent) > 2:
                    del self._recent[next(iter(self._recent))]
        self.elsewhere = list(self._recent.values())

    def record(self, decision, window, view, evidence):
        self.elsewhere = []
        self.count = 0
        # A rejected output with no receipts adds no turn to compact and no
        # observation. Show the repair alone and resume from the same scope.
        if decision.syntax_only and not decision.receipts:
            return
        self._switch(window)
        row = _single_read(decision) if window and window.app else None
        if self._explicit or evidence or not row:
            self._reads.clear()
            return

        # Keep exact text for folding. The weaker navigation signature can only prompt.
        key = (window.scope, row["op"], row.get("target"), hash(view[0]["text"]))
        pixels = tuple(hash(block["image_url"]["url"]) for block in view[1:] if block["type"] == "image_url")
        if self._reads and self._reads[-1][0][0] == window.scope:
            self._reads.clear()
        if len(self._reads) >= 2 and self._reads[-2][0] != key:
            self._reads.clear()
        self._reads.append((key, pixels))
        self.count = len(self._reads)

    @property
    def reviewing(self):
        return self.count >= 4

    @property
    def exhausted(self):
        # A changing visual surface can carry evidence that is absent from the tree.
        return self.count == self._reads.maxlen and all(self._reads.count(item) > 1 for item in list(self._reads)[-2:])

    def fold(self, turns):
        # Only complete, adjacent command/feedback pairs from the repeated reads qualify.
        if self.count == 4:
            del turns[-6:-2]
        elif self.count > 4:
            del turns[-4:-2]
