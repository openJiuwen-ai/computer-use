# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep one display and report evidence from repeated desktop actions."""

import json
import re
from collections import deque
from dataclasses import dataclass

from computer_use.interaction.read.acquisition.view_facts import captured_node
from computer_use.interaction.read.presentation.document import DisplayTree

from .ordinary_display import CONTROL_HEADER, observation_parts
from .ordinary_scroll import ScrollProgress

_EDIT = {"type", "fill", "paste"}
_NOTICE = re.compile(r"^App notice \([^()\n]+, observed after input\) ([^\r\n]{1,256})$", re.MULTILINE)
_TOGGLE = re.compile(
    r"(?:^[ \t]*| [|;] )(\d+) \[([ x])\] (?:check box|toggle button|switch) "
    r"(?:\([^\n)]*\) )?([^,|;\r\n]{1,64})(?=$| [|;] )",
    re.MULTILINE,
)
_FOCUSED_TITLE = re.compile(r'^\d+ window \(reports focus\) (?:"([^"\r\n]{1,64})"|([^",\r\n]{1,64}))$', re.MULTILINE)
_BUTTON = re.compile(r"^[ \t]*(\d+) (?:button|按钮)\b", re.MULTILINE)
_ACTIONS = _EDIT | {"click", "key", "select", "check", "uncheck", "double", "right"}
_TEMPORARY_SOURCE = re.compile(
    r'^Interface source (\d+): "" (\((?:modal unknown, )?(?:parent unknown, )?not expanded\)); '
    r"window=\1 \(unclassified\)$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class _Field:
    ref: str
    identity: tuple
    value: str
    selected: str | None
    ranges: tuple


def _visible_field_text(value, observation):
    return isinstance(value, str) and len(value) <= 80 and value in observation.text


def edit_field(actions, observation):
    """Use a single unambiguous editor in the delivered read. Never query a live element."""
    edits = [step for step in actions if step.op in _EDIT]
    if not edits:
        return None
    target = edits[0].target
    if not target or target.kind != "ref" or any(step.target != target for step in edits):
        return None
    if any(step.target and step.target != target for step in actions):
        return None
    ref = str(target.value)
    trees = [p for p in observation_parts(observation) if isinstance(p, DisplayTree) and ref in p.prepared.refs]
    if len(trees) != 1:
        return None
    tree = trees[0]
    snapshot = tree.prepared.snapshot
    token = snapshot.refs.get(ref)
    node = captured_node(snapshot, token, "text", "value", "control_value", "states", "role", "role_detail")
    if (
        not node
        or (node.get("states") or {}).get("protected")
        or "password" in (node.get("role"), node.get("role_detail"))
    ):
        return None
    text = node.get("text") or {}
    value = text.get("content")
    if value is None:
        value = (node.get("control_value") or {}).get("value", node.get("value"))
    selected = text.get("selected_text")
    # The model must never learn hidden or truncated field content through a warning.
    if not _visible_field_text(value, observation):
        return None
    if selected and not _visible_field_text(selected, observation):
        return None
    ranges = tuple((item.get("start"), item.get("end")) for item in text.get("selections") or ())
    return _Field(ref, (tree.scope, snapshot.session, snapshot.surface, token), value, selected, ranges)


def latest_view(blocks):
    """Keep the latest text with its optional notice crop and primary image."""
    if not blocks:
        return ()
    start = len(blocks) - 1
    while start > 0 and blocks[start]["type"] == "image_url":
        start -= 1
    return tuple(blocks[start:])


def _read_source(step):
    """Name the requested source without exposing the contents of a read."""
    name = "read" if step.op == "observe" else step.op
    for target in (step.scope, step.target):
        if target is None:
            continue
        value = json.dumps(target.value, ensure_ascii=False)
        if target.kind == "window":
            name += "@w" + value
        elif target.kind == "app":
            name += "@" + value
        elif target.kind == "number":
            name += " " + value
        else:
            name += "[]" if target.kind == "same" else f"[{value}]"
    return name


def batch_extras(decision, current):
    """Pair earlier requested reads with their images. Only the final display owns live bindings."""
    end = len(decision.blocks) - len(current)
    sources = {offset: _read_source(step) for step, offset in decision.reads}
    earlier = []
    visible = set()
    notices = dict.fromkeys(match[1] for line in decision.notices if (match := _NOTICE.fullmatch(line)))
    for offset, block in enumerate(decision.blocks):
        if block["type"] != "text":
            continue
        text = block["text"]
        if text.startswith(CONTROL_HEADER) or notices:
            found = _NOTICE.findall(text)
            if text.startswith(CONTROL_HEADER):
                notices.update(dict.fromkeys(found))
            if offset in sources or offset == end:
                visible.update(found)
        if offset >= end or offset not in sources:
            continue
        earlier.append({"type": "text", "text": f"较早读取 {sources[offset]}（编号和坐标仅供参考）\n{text}"})
        for index in range(offset + 1, end):
            if decision.blocks[index]["type"] != "image_url":
                break
            earlier.append(decision.blocks[index])
    if earlier and current:
        source = sources.get(end, "自动观察")
        earlier.append({"type": "text", "text": f"最新结果 {source}（只使用此处的编号和坐标）"})
    return earlier, list(notices), [text for text in notices if text not in visible]


def _control_view(view):
    return bool(view) and view[0]["text"].startswith(CONTROL_HEADER)


def new_window_title(decision, previous, current):
    """Keep a short observed title as history, never a confirmation or live target."""
    if not current or not decision.actions or decision.actions[-1].op not in {"click", "open", "double", "key"}:
        return None
    if not current[0]["text"].startswith(CONTROL_HEADER):
        return None
    titles = _FOCUSED_TITLE.findall(current[0]["text"])
    if len(titles) == 1 and (not previous or titles[0] not in _FOCUSED_TITLE.findall(previous[0]["text"])):
        quoted, plain = titles[0]
        return quoted or plain
    return None


def observed_evidence(decision, previous, current, task):
    """Retain small, historical facts from delivered reads, separate from SDK receipts."""
    facts = {}
    if not _control_view(current):
        return facts
    if not decision.actions:
        # An already satisfied request may need no input at all. Only include a
        # unique switch the user named, never dump the surrounding settings.
        if task:
            matches = [(label, tick) for _, tick, label in _TOGGLE.findall(current[0]["text"]) if label in task]
            if len(matches) == 1:
                label, tick = matches[0]
                facts["observed_toggle"] = {"label": label, "checked": tick == "x"}
        return facts
    title = new_window_title(decision, previous, current)
    if title:
        facts["observed_window_title"] = title
    action = decision.actions[-1]
    if action.op not in {"check", "uncheck", "click", "open"}:
        return facts
    if action.target and action.target.kind == "ref" and _control_view(previous):
        ref = str(action.target.value)
        before, after = (
            [(label, tick) for number, tick, label in _TOGGLE.findall(view[0]["text"]) if number == ref]
            for view in (previous, current)
        )
        if len(before) == len(after) == 1 and before[0][0] == after[0][0]:
            label, tick = after[0]
            facts["observed_toggle"] = {"label": label, "checked": tick == "x"}
    return facts


def _signature(view):
    # Compare exact field text at matching steps. Image-only views also need the pixels,
    # as identical window headers alone say nothing about the contents.
    text = view[0]["text"]
    if text.startswith(CONTROL_HEADER):
        # Unexpanded anonymous windows can get new IDs on every read. Preserve all control IDs.
        return hash(_TEMPORARY_SOURCE.sub(r"Interface source \2", text))
    if len(view) == 1:
        return hash(text)
    return hash((text, view[-1]["image_url"]["url"]))


def _hint(actions, field):
    if field:
        selection = f"选中「{field.selected}」。" if field.selected else ""
        return (
            f"重复编辑控件 {field.ref} 后，当前值仍为「{field.value}」。{selection}核对目标，若未达成请改用其他操作。"
        )
    if any(step.op != "click" for step in actions):
        return "重复执行同一组操作后回读内容相同。核对目标值和选区，若未达成请改用其他操作。"
    target = actions[-1].target
    if target.kind == "point":
        x, y = target.value
        return (
            f"重复点击 ({x},{y}) 后回读内容相同。核对当前值和目标。若仍选错，改用其他位置或操作。"
            "列表上一行减一个行高，下一行加一个行高。"
        )
    return "重复点击后回读内容相同。核对当前值和目标。若还未达成，改用其他控件、坐标或键盘操作。"


def _undelivered_click(rows):
    single = len(rows) == 1 or len(rows) == 2 and rows[-1].get("automatic")
    return single and rows[0]["op"] == "click" and rows[0].get("effect") == "none"


def _comparable_batch(actions, rows, scrolling):
    # A trailing bare read publishes the same scope as automatic feedback.
    # Scoped reads and catalogues must not stand in for the action's view.
    if not actions or rows[-1].get("op") != "observe" or not rows[-1].get("observed"):
        return False
    if len(actions) != len(rows) - 1:
        return False
    if not scrolling and any(step.op not in _ACTIONS for step in actions):
        return False
    return not all(step.op == "key" and not step.target for step in actions)


class ActionProgress:
    """Track the actual effects of repeated batches without inferring task completion."""

    def __init__(self, task=""):
        self._recent = deque(maxlen=2)
        self._views = deque(maxlen=8)
        self.revisits = 0
        self._dialogs = {}
        self.scroll = ScrollProgress(task)
        self._last_view = None
        self._reopen = None
        self._warning = None

    def remember_dialog(self, decision, origin, view, evidence):
        """A button leading to a single-button dialog may already have had an effect."""
        title = evidence.get("observed_window_title")
        if not title or not origin or len(decision.actions) != 1:
            return
        action = decision.actions[0]
        if action.op not in {"click", "open"} or not action.target or action.target.kind != "ref":
            return
        if (
            not origin[0]["text"].startswith(CONTROL_HEADER)
            or str(action.target.value) not in _BUTTON.findall(origin[0]["text"])
            or len(_BUTTON.findall(view[0]["text"])) != 1
        ):
            return
        row = next(row for row in decision.receipts if row.get("status") == "dispatched")
        key = (_signature(origin), action.scope, action.target.value)
        self._dialogs[key] = {"label": row.get("label"), "observed_window_title": title}

    def take_repeat(self, command, view, reviewed):
        """A fresh decision after the review can explicitly retry. Never block a different screen."""
        if not self._dialogs or not view or command.op not in {"click", "open"}:
            return None
        if not command.target or command.target.kind not in {"ref", "number"}:
            return None
        key = (_signature(view), command.scope, command.target.value)
        prior = self._dialogs.get(key)
        if prior is not None and prior is reviewed:
            # Only the answer to this specific review can proceed without it.
            # Checking another window cannot authorize a much later replay.
            del self._dialogs[key]
            return None
        return prior

    def check(self, decision, view):
        rows = decision.receipts
        # A read, menu and failed click may alternate indefinitely while the
        # same few screens keep returning. This signal only guides the model.
        if view and not decision.syntax_only:
            screen = _signature(view)
            self.revisits = self.revisits + 1 if screen in self._views else 0
            self._views.append(screen)
        if _control_view(view) and (self.scroll.period or any(step.op == "scroll" for step in decision.actions)):
            # A disappearing, unexpanded directory entry is not new viewport content.
            signature = hash(_TEMPORARY_SOURCE.sub("", view[0]["text"]).replace("\n\n", "\n"))
        else:
            signature = _signature(view) if view else None
        unchanged = not view or signature == self._last_view
        # A rejected reply is not an action. Its optional refresh has no editor
        # binding, so compare screens even if the last action compared fields.
        if decision.syntax_only and unchanged and all(row["ok"] for row in rows):
            return self._warning
        # An undelivered click can still change focus. Keep the hint only for the same view.
        failed_after_warning = self._warning and not self.scroll.period and decision.error
        if failed_after_warning and _undelivered_click(rows) and unchanged:
            return self._warning + "刚才的点击未派发。若列表仍展开，请根据选中行定位目标行的中心。"
        actions = tuple(decision.actions)
        scrolling = all(step.op == "scroll" for step in actions)
        # Looking again or dismissing nothing does not undo the earlier evidence.
        same_view = view and unchanged
        if self.scroll.period and same_view and not decision.error:
            if not actions and rows and all(row["op"] == "observe" for row in rows):
                return self._warning
            if len(actions) == 1 and actions[0].op == "key" and actions[0].value == "Escape":
                return self._warning
        if not view or decision.error or not _comparable_batch(actions, rows, scrolling):
            self._recent.clear()
            self.scroll.clear()
            self._last_view = self._reopen = self._warning = None
            return None

        self._last_view = signature
        if scrolling:
            self._recent.clear()
            self._reopen = None
            self._warning = self.scroll.record(actions, rows, view, signature)
            return self._warning
        self.scroll.clear()
        batch = (actions, tuple(row.get("target") for row in rows[:-1]))
        current = (batch, decision.field or signature)
        # An overlay can have different option IDs every time it opens. If the
        # same coordinate led back to the same closed view, remind the model
        # about it when it reopens the overlay and can see the current options.
        if batch == self._reopen:
            self._reopen = None
        elif current in self._recent:
            self._warning = _hint(actions, decision.field)
            point = len(actions) == 1 and actions[0].op == "click" and actions[0].target.kind == "point"
            self._reopen = self._recent[-1][0] if point and current != self._recent[-1] else None
        else:
            self._reopen = self._warning = None
        self._recent.append(current)
        return self._warning
