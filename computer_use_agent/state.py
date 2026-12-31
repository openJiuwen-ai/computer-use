# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep task progress, named facts and the latest surface of each window."""

import re

from .browser_state import BrowserProgress

STATE_MARK = "[computer-use task state]"
_MAX_RECEIPTS = 8
_MAX_FACTS = 12
_MAX_SURFACES = 8
_MAX_GOALS = 12
_PATH = re.compile(r"(?:[A-Za-z]:\\|\\\\)[^\s\"'，。；、：:]+")
_FILE = re.compile(r"\b[\w.-]+\.[A-Za-z0-9]{1,8}\b")
_QUOTED = re.compile(r"[\"“](.+?)[\"”]")
_WINDOW = re.compile(
    r'Window \d+[:,]\s*"([^"]*)"[^\n]*App: "([^"]+)"|App: "([^"]+)"[^\n]*Window \d+[:,]\s*"([^"]*)"'
)
_APP = re.compile(r'App: "([^"]+)"')
_TITLE = re.compile(r'Window \d+[:,]\s*"([^"]*)"')
_WINDOW_NUM = re.compile(r"Window (\d+)")
_WINDOW_APP = re.compile(r'Window (\d+)[:,]\s*App: "([^"]+)"')
_DOCUMENT = re.compile(r"Document text:\s*(.+)")
_FOREGROUND = re.compile(r'Foreground: "([^"]+)"')
_RECEIPT = re.compile(r"Action \[([^\]]+)\]:\s*(.+)")
_CHAR_COUNT = re.compile(r"(\d+)\s*个字符")
_SELECTED_ITEM = re.compile(r"列表项目 \(selected[^)]*\)\s+([^\s,]+)")
_DISPLAY = re.compile(r"(?:Display is|显示为)\s*[:：]?\s*([0-9,.\-]+)", re.IGNORECASE)


def window_identity(text):
    """Return a stable window identity that survives title changes.

    Saving, navigating or renaming changes the caption of the same window.
    App name plus window number stays put for that surface; title is only a
    fallback when the observation has no window number.
    """
    if not isinstance(text, str) or not text:
        return None
    header = "\n".join(text.splitlines()[:4])
    first = text.lstrip().splitlines()[0] if text.strip() else ""
    app = _APP.search(header)
    # An application-scope read lists several windows. The first listed
    # number is not the identity of that catalogue.
    if first.startswith('App: "') and app:
        return (app.group(1), "app")
    numbered = _WINDOW_NUM.search(header)
    if app and numbered:
        return (app.group(1), f"#{numbered.group(1)}")
    match = _WINDOW.search(header)
    if match:
        if match.group(1) is not None:
            title, named_app = match.group(1), match.group(2)
        else:
            title, named_app = match.group(4), match.group(3)
        if named_app and title:
            return (named_app, title)
    title = _TITLE.search(header)
    if app and title and title.group(1):
        return (app.group(1), title.group(1))
    numbered_app = _WINDOW_APP.search(header)
    if numbered_app:
        return (numbered_app.group(2), f"#{numbered_app.group(1)}")
    return None


def window_title(text):
    """Return the caption shown in an observation header, if any."""
    if not isinstance(text, str) or not text:
        return ""
    header = "\n".join(text.splitlines()[:4])
    match = _TITLE.search(header)
    if match and match.group(1):
        return match.group(1)
    return ""


def _unique(items, limit):
    seen, kept = set(), []
    for item in items:
        value = item.strip().rstrip("\\/")
        if not value or value in seen:
            continue
        seen.add(value)
        kept.append(value)
        if len(kept) >= limit:
            break
    return kept


class TaskState:
    """Conversation-scoped board of task goals, receipts and latest surfaces."""

    def __init__(self):
        self.task = ""
        self.goals = []
        self.receipts = []
        self.facts = []
        self.surfaces = {}
        self.order = []
        self.progress = {}
        self.browser = BrowserProgress()
        self._desktop_effect = False

    def set_task(self, task):
        text = task.strip() if isinstance(task, str) else ""
        if not text or text == self.task:
            return
        self.task = text
        self.browser = BrowserProgress()
        self._desktop_effect = False
        goals = []
        goals.extend(_PATH.findall(text))
        goals.extend(_FILE.findall(text))
        goals.extend(_QUOTED.findall(text))
        self.goals = _unique(goals, _MAX_GOALS)
        self.progress = {goal: [] for goal in self.goals}

    def observe_browser(self, args, receipt):
        host = self.browser.observe(args, receipt, self.task)
        for goal in self.goals:
            if goal.lower() == host:
                self._note_progress(goal, "browser host observed")

    def observe_tool(self, content, receipts=()):
        text = content if isinstance(content, str) else ""
        for receipt in receipts or ():
            if not isinstance(receipt, dict):
                continue
            status = receipt.get("status") or "unknown"
            target = receipt.get("target") or ""
            intent = receipt.get("intent") or ""
            if status in ("verified", "dispatched") and intent in (
                "insert", "paste", "replace", "key", "click", "drag",
            ):
                self._desktop_effect = True
            detail = receipt.get("detail") or ""
            line = " ".join(part for part in (status, intent, target, detail) if part)
            self._add_receipt(line)
        if not receipts:
            for match in _RECEIPT.finditer(text):
                self._add_receipt(f"{match.group(1)}: {match.group(2).strip()}")
        self._observe_surfaces(text)
        self._observe_facts(text)
        self._observe_progress(text)

    def render(self):
        lines = [
            STATE_MARK,
            "Use this board for task progress, named artifacts and document text after switching apps.",
            (
                "Latest window trees stay in history for element references. "
                "Re-read a window when the next decision needs fresh element IDs "
                "or a fact this board and the latest tree do not contain."
            ),
        ]
        if self.task:
            lines.append(f"Task: {self.task}")
        if self.goals:
            lines.append("Named items: " + "; ".join(self.goals))
        if self.progress:
            lines.append("Progress:")
            for goal in self.goals:
                missing = "no artifact evidence yet" if self.browser.facts else "not yet observed"
                notes = self.progress.get(goal) or [missing]
                lines.append(f"- {goal}: {'; '.join(notes)}")
        if self.browser.facts:
            if not self._desktop_effect:
                lines.append(
                    "No desktop write is evidenced in this task. Existing matching content may predate the task. "
                    "Do not claim creation from reads. If a new item is required, create it and verify its contents. "
                    "Never retry a write with unknown outcome."
                )
            lines.append("Browser history (last observed page, not proof of completion):")
            lines.extend(f"- {fact}" for fact in self.browser.facts.values())
        if self.facts:
            lines.append("Observed facts:")
            lines.extend(f"- {fact}" for fact in self.facts[-_MAX_FACTS:])
        if self.receipts:
            lines.append("Recent actions:")
            lines.extend(f"- {receipt}" for receipt in self.receipts[-_MAX_RECEIPTS:])
        if self.order:
            lines.append("Latest surfaces:")
            for identity in self.order[-_MAX_SURFACES:]:
                surface = self.surfaces[identity]
                detail = f"- {surface['app']} / {surface['title'] or identity[1]}"
                if surface.get("document"):
                    detail += f" | document: {surface['document']}"
                if surface.get("chars"):
                    detail += f" | {surface['chars']} chars"
                if surface.get("saved") is True:
                    detail += " | saved"
                elif surface.get("saved") is False:
                    detail += " | unsaved"
                if surface.get("foreground"):
                    detail += " | foreground"
                lines.append(detail)
        return "\n".join(lines)

    def _add_receipt(self, line):
        if line and (not self.receipts or self.receipts[-1] != line):
            self.receipts.append(line)
            self.receipts = self.receipts[-_MAX_RECEIPTS:]

    def _add_fact(self, line):
        value = " ".join(line.split())
        if value and value not in self.facts:
            self.facts.append(value[:200])
            self.facts = self.facts[-_MAX_FACTS:]

    def _note_progress(self, goal, note):
        if goal not in self.progress:
            return
        notes = self.progress[goal]
        if note not in notes:
            notes.append(note)
            self.progress[goal] = notes[-4:]

    def _observe_facts(self, text):
        for match in _DOCUMENT.finditer(text):
            document = match.group(1).strip()
            if document:
                self._add_fact(f"Document text: {document[:160]}")
        for match in _CHAR_COUNT.finditer(text):
            self._add_fact(f"{match.group(1)} chars")
        for match in _DISPLAY.finditer(text):
            self._add_fact(f"Display: {match.group(1)}")
        for match in _SELECTED_ITEM.finditer(text):
            name = match.group(1).strip()
            if name:
                self._add_fact(f"Selected: {name}")
        for goal in self.goals:
            if goal and goal in text:
                self._add_fact(f"Seen: {goal}")

    def _observe_progress(self, text):
        titles = [surface["title"] for surface in self.surfaces.values() if surface.get("title")]
        documents = [surface.get("document") or "" for surface in self.surfaces.values()]
        for goal in self.goals:
            names = [goal]
            leaf = goal.rsplit("\\", 1)[-1]
            if leaf and leaf != goal:
                names.append(leaf)
            if any(name in title for title in titles for name in names):
                self._note_progress(goal, "open in a window title")
            if any(name in document for document in documents for name in names):
                self._note_progress(goal, "present in document text")
            named_in_text = any(name in text for name in names)
            folder_view = "文件资源管理器" in text or "explorer" in text.lower() or "列表项目" in text
            if named_in_text and folder_view:
                self._note_progress(goal, "listed in a folder view")

    def _observe_surfaces(self, text):
        foreground = None
        match = _FOREGROUND.search(text)
        if match:
            foreground = match.group(1)
        current = None
        document = None
        chars = None
        saved = None
        for line in text.splitlines():
            identity = window_identity(line)
            if identity is not None:
                if current is not None:
                    self._store_surface(current, document, chars, saved, foreground)
                current = identity
                document = None
                chars = None
                saved = None
                title = window_title(line)
                slot = self.surfaces.setdefault(current, {})
                if title:
                    slot["title"] = title
            doc = _DOCUMENT.search(line)
            if doc:
                document = doc.group(1).strip()[:160]
            count = _CHAR_COUNT.search(line)
            if count:
                chars = count.group(1)
            if "未修改" in line:
                saved = True
            if "已修改" in line:
                saved = False
            display = _DISPLAY.search(line)
            if display:
                document = document or display.group(1)
        if current is not None:
            self._store_surface(current, document, chars, saved, foreground)

    def _store_surface(self, identity, document, chars, saved, foreground):
        previous = self.surfaces.get(identity, {})
        app, _ = identity
        surface = {
            "app": app,
            "title": previous.get("title") or identity[1],
            "document": document or previous.get("document"),
            "chars": chars or previous.get("chars"),
            "saved": previous.get("saved") if saved is None else saved,
            "foreground": bool(foreground and (foreground == previous.get("title") or foreground == app)),
        }
        self.surfaces[identity] = surface
        if identity in self.order:
            self.order.remove(identity)
        self.order.append(identity)
        if len(self.order) > _MAX_SURFACES:
            stale = self.order.pop(0)
            self.surfaces.pop(stale, None)


def publish_state(messages, state):
    """Keep one task-state card at the end of the model context."""
    if state is None or not any((state.task, state.facts, state.receipts, state.surfaces, state.browser.facts)):
        return False
    from openjiuwen.core.foundation.llm.schema.message import UserMessage

    card = state.render()
    kept = []
    changed = False
    for message in messages:
        content = getattr(message, "content", None)
        if getattr(message, "role", "") == "user" and isinstance(content, str) and content.startswith(STATE_MARK):
            changed = True
            continue
        kept.append(message)
    kept.append(UserMessage(content=card))
    if not changed and messages and getattr(messages[-1], "content", None) == card:
        return False
    messages[:] = kept
    return True
