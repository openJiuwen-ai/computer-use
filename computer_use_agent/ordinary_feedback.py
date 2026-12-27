# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep one display and report evidence from repeated desktop actions."""

import json
import re
from collections import deque
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from computer_use.interaction.read.acquisition.view_facts import captured_node
from computer_use.interaction.read.presentation.document import DisplayTree
from computer_use.short_commands import Command, Target

from .ordinary_display import CONTROL_HEADER, observation_parts
from .ordinary_prompt import visible_dropdowns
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
_DOCUMENT = re.compile(r"^[ \t]*\d+ window (Name: .+, Document: .+)$", re.MULTILINE)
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


_CURRENT_WINDOW = re.compile(r"^Window (\d+): .*\bcurrent\b.*$", re.MULTILINE)
_OTHER_WINDOW = re.compile(r"^(?:Window |Interface source )\d+:", re.MULTILINE)
_ROW_NUMBER = re.compile(r"^([ \t]*)\d+ (?=[a-zA-Z\[])", re.MULTILINE)


def _navigation_signature(view):
    """An advisory comparison, never authority to rebind or suppress an input."""
    if _control_view(view):
        text = view[0]["text"]
        current = _CURRENT_WINDOW.search(text)
        if current:
            app = next((s for s in text.splitlines() if s.startswith("App: ")), "")
            start = current.end()
            body = _OTHER_WINDOW.split(text[start:], 1)[0]
            if _ROW_NUMBER.search(body):
                return hash((app, current[1], _ROW_NUMBER.sub(r"\1", body)))
    return _signature(view)


def _focused_date(actions, view):
    if len(actions) != 1 or actions[0].op != "click" or not _control_view(view):
        return None
    target = actions[0].target
    if target and target.kind == "ref":
        text = view[0]["text"]
        prefix = f"{target.value} 日期时间（本机时区）"
        if prefix in text and re.search(rf"^[ \t]*{target.value} unknown \(reports focus\)", text, re.MULTILINE):
            return next((s for s in text.splitlines() if s.startswith(prefix)), None)
    return None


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


class _DropdownProgress:
    """A fresh opening may reset a list even after the keys moved its viewport."""

    def __init__(self):
        self._owner = None
        self._opening = None
        self._moves = deque(maxlen=8)

    def _reset(self, owner=None):
        self._owner = owner
        self._opening = None
        self._moves.clear()

    def check(self, decision, view):
        if decision.syntax_only:
            return None
        actions = decision.actions
        action = actions[0] if len(actions) == 1 else None
        toggle = action and action.op in {"click", "open"}
        keys = actions and all(
            step.op == "key" and step.value in {"Up", "Down", "PageUp", "PageDown", "Home", "End"} for step in actions
        )
        if decision.error or not _control_view(view):
            self._reset()
            return None
        if action and action.op == "key" and action.value == "Escape":
            self._moves.clear()
            return None
        dropdowns = list(visible_dropdowns(view[0]["text"])) if toggle or keys else []
        same_toggle = toggle and self._opening and self._opening[0] == action.target
        if not dropdowns and same_toggle:
            # Toggling the same control closed leaves its previous opening as evidence.
            self._moves.clear()
            return None
        if len(dropdowns) != 1:
            self._reset()
            return None
        owner, options = dropdowns[0]
        _, _, control = owner
        if any(
            step.target and step.target.kind == "ref" and not control.startswith(f"{step.target.value} ")
            for step in actions
        ):
            self._reset()
            return None
        if owner != self._owner:
            self._reset(owner)
        if toggle:
            self._moves.clear()
            opening = action.target, hash(options)
            repeated = self._opening == opening
            self._opening = opening
            if repeated:
                return (
                    "下拉控件和选项范围与上次展开时相同。不要反复点击展开按钮。"
                    "目标可见就点最新编号，否则保持展开，向目标方向移动后回读范围和高亮。"
                )
        else:
            move = tuple(actions), hash(options)
            repeated = move in self._moves
            self._moves.append(move)
            if repeated:
                return "下拉列表重复导航后回到相同范围。核对高亮和当前值，目标可见点最新编号，否则换翻页或小步移动。"
        return None


_MENU_ITEM = re.compile(r"^([ \t]*)(\d+) menu item\b(.*)$")
_CONTAINER_TIME = re.compile(
    r"^([ \t]*(\d+) container [^\n]*?, Value: )(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3,6}\+00:00)(?=,|$)",
    re.MULTILINE,
)


def _failure_view(text, ref):
    """A parent can report the sampling instant while the target and all labels stay unchanged."""

    def stable(match):
        if match[2] != ref:
            try:
                if abs((datetime.now(UTC) - datetime.fromisoformat(match[3])).total_seconds()) < 5:
                    return match[1] + match[3][:10] + " <clock>"
            except ValueError:
                pass
        return match[0]

    return hash(_CONTAINER_TIME.sub(stable, _TEMPORARY_SOURCE.sub(r"Interface source \2", text)))


def _menu_rows(text, ref):
    """Keep the window, opener and consecutive sibling menu items around a failed target."""
    if " menu item " not in text:
        return ()
    app = window = ""
    group, rows = [], []
    for line in text.splitlines() + [""]:
        item = _MENU_ITEM.match(line)
        if item and (not rows or item[1] == rows[0][1]):
            rows.append(item)
            continue
        if any(row[2] == ref for row in rows):
            return (app, window, *group, *(row[0] for row in rows))
        if line.startswith("App: "):
            app, window = line, ""
        elif line.startswith(("Window ", "Interface source ")):
            window = line
        group = [*group[-1:], line]
        rows = [item] if item else []
    return ()


def _menu_hint(rows, ref):
    items = [item for line in rows if (item := _MENU_ITEM.match(line))]
    selected = [i for i, item in enumerate(items) if item[3].startswith(" (selected)")]
    if len(selected) != 1:
        return None
    target = next(i for i, item in enumerate(items) if item[2] == ref)
    lo, hi = sorted((selected[0], target))
    if lo == hi or any("(disabled)" in items[i][3] for i in range(lo, hi + 1)):
        return None
    key = "Down" if target == hi else "Up"
    suffix = f"*{hi - lo}" if hi - lo > 1 else ""
    return (
        f"菜单项点击未派发。目标与当前选中项相距 {hi - lo} 行，若该菜单仍接收键盘可用 key{{{key}}}{suffix}。"
        "先回读高亮，匹配后再用 key{Enter}。"
    )


def control_input(command):
    """Compare alternate spellings of a control input without changing the SDK's address space."""
    if command.target and command.target.kind == "number":
        return replace(command, target=Target("ref", command.target.value))
    return command


class FailedInput:
    """Defer an identical failed first input only on the same published control view."""

    def __init__(self):
        self._last: tuple | None
        self._foldable: bool
        self._reset()

    @staticmethod
    def _key(command):
        target = command.target
        if command.op not in {"click", "open", "scroll"} or not target:
            return None
        if target.kind not in {"number", "ref", "point"}:
            return None
        # A separator or end of response does not change the input itself.
        return control_input(Command(command.op, target, command.value, command.scope, repeat=command.repeat))

    @staticmethod
    def _screen(key, view):
        ref = str(key.target.value)
        if key.op == "click" and key.target.kind == "ref" and (rows := _menu_rows(view[0]["text"], ref)):
            return rows
        if key.target.kind == "point":
            return _signature(view), tuple(hash(b["image_url"]["url"]) for b in view if b["type"] == "image_url")
        return _failure_view(view[0]["text"], ref)

    def repeats(self, command, view):
        if self.count < 2 or not _control_view(view):
            return False
        key = self._key(command)
        return key == self._last[0] and self._screen(key, view) == self._last[1]

    def record(self, decision, view, turns, evidence, previous=()):
        if decision.failure_deferred:
            self._foldable = False
            if not _control_view(view) or self._screen(self._last[0], view) != self._last[1]:
                self._reset()
            else:
                self.skipped += 1
            return "本次重复输入和后续动作未派发。已重新读取界面，请按新状态换路线，或先做独立的剩余要求。"
        rows = decision.desktop_receipts
        if not decision.error or not rows or not _control_view(view):
            self._reset()
            return None
        failed = rows[0]
        key = self._key(decision.first_command) if decision.first_command else None
        if not key or failed["ok"] or failed.get("action_receipt"):
            self._reset()
            return None
        code = failed.get("code")
        if code not in {"observation_incomplete", "input_unavailable", "invalid_request"}:
            self._reset()
            return None
        attempts = (failed.get("impact") or {}).get("attempts") or ()
        if attempts:
            undelivered = all(item.get("dispatch") == "notDispatched" for item in attempts)
        else:
            undelivered = failed.get("effect") == "none"
        if not undelivered:
            self._reset()
            return None
        current = key, self._screen(key, view), code, failed.get("target"), failed.get("error")
        if current != self._last:
            self._reset()
            self._last = current
        self.count += 1
        # Keep any saved prefix, application notices and their original receipts.
        foldable = len(rows) == len(decision.receipts) and not evidence
        if foldable and self._foldable:
            del turns[-2:]
        self._foldable = foldable
        screen = current[1]
        menu = key.target.kind == "ref" and isinstance(screen, tuple)
        unchanged_menu = menu and _control_view(previous) and screen == self._screen(key, previous)
        if unchanged_menu and (hint := _menu_hint(screen, str(key.target.value))):
            return hint
        if self.count < 2:
            return None
        if key.target.kind == "point":
            hint = "坐标未命中。改用控件编号，或根据最新截图和窗口边界重新定位。"
        elif code == "observation_incomplete":
            hint = "先让目标可见，或选可见的同义入口、键盘导航或截图内坐标。"
        else:
            hint = "先核对当前弹窗、窗口和焦点，改用当前可操作的控件或快捷键。"
        return f"同一输入已连续 {self.count} 次未派发，不要重试原命令。" + hint

    def _reset(self):
        self._last = None
        self._foldable = False
        self.count = self.skipped = 0


class ActionProgress:
    """Track the actual effects of repeated batches without inferring task completion."""

    def __init__(self, task=""):
        self._recent = deque(maxlen=2)
        self._views = deque(maxlen=8)
        self._documents = deque(maxlen=5)
        self._edits = deque(maxlen=32)
        self.failures = FailedInput()
        self.revisits = 0
        self._dialogs = {}
        self._dropdown = _DropdownProgress()
        self.scroll = ScrollProgress(task)
        self._last_view = None
        self._reopen = None
        self._warning = None
        self._click = None
        self._click_notices = ()
        self.click_count = 0

    def fold_click(self, turns, decision, view, evidence):
        """Compact only adjacent single-click pairs. SDK events and the current display stay intact."""
        rows = decision.receipts
        single_click = len(decision.actions) == 1 and decision.actions[0].op == "click"
        refreshed = len(rows) == 2 and rows[-1].get("automatic") and decision.observed_dispatch()
        comparable = _control_view(view) and evidence.keys() <= {"observed_notices"}
        if not single_click or not refreshed or not comparable:
            self._click = None
            self.click_count = 0
            return
        text = _TEMPORARY_SOURCE.sub("", _NOTICE.sub("", view[0]["text"])).replace("\n\n", "\n").strip()
        receipt = {key: value for key, value in rows[0].items() if key != "index"}
        current = decision.actions[0], receipt, hash(text)
        if self._click != current:
            self._click = current
            self._click_notices = ()
            self.click_count = 0
        # A new notice gets its own permanent pair. Its identical reappearance
        # between otherwise unchanged frames does not erase the first report.
        notices = evidence.get("observed_notices")
        if notices and notices != self._click_notices:
            self._click_notices = notices
            self.click_count = 0
            return
        if self.click_count:
            del turns[-2:]
        self.click_count += 1

    def click_guidance(self, image):
        visual = "对照最新截图的像素标尺、图标和悬浮提示，重新定位实际命中项。" if image else ""
        return (
            f"同一点击已派发 {self.click_count} 次，回读控件树相同。先核实效果，可能已生效的操作不要重放。"
            f"{visual}若仍未达成且用户未要求重复，请换其他控件、位置或入口，不要照抄上一条点击。"
        )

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

    @property
    def revisiting_documents(self):
        # A -> B -> A -> B -> A, independent of regenerated control IDs.
        return len(self._documents) == self._documents.maxlen and len(set(self._documents)) == 2

    def repeated_edit(self, decision, view):
        """Notice a repeated edit across recreated controls. Do not infer success from it."""
        key = None
        if _control_view(view) and len(decision.actions) == 1:
            step = decision.actions[0]
            if step.op in _EDIT and isinstance(step.value, str):
                row = next(r for r in decision.receipts if r.get("status") == "dispatched")
                text = view[0]["text"]
                app = next((s for s in text.splitlines() if s.startswith("App: ")), "")
                if app and step.value in text:
                    key = hash((app, step.op, row.get("label"), step.value))
        self._edits.append(key)
        if key is not None and self._edits.count(key) >= 3:
            return (
                "已在同一应用反复填写相同内容，回读仍能看到它。先核对已有记录和其他字段，避免重复新建。"
                "改用其他入口或键盘导航修正未满足的字段，受阻时先执行其他独立要求。"
            )
        return None

    def check(self, decision, view):
        rows = decision.desktop_receipts
        # A read, menu and failed click may alternate indefinitely while the
        # same few screens keep returning. This signal only guides the model.
        if view and not decision.syntax_only:
            screen = _navigation_signature(view)
            self.revisits = self.revisits + 1 if screen in self._views else 0
            self._views.append(screen)
            # Use a document only for a navigation hint. It cannot establish
            # unchanged content, a binding, or permission to skip an action.
            documents = _DOCUMENT.findall(view[0]["text"]) if _control_view(view) else []
            if len(documents) != 1 or any(a.op not in {"click", "open"} for a in decision.actions):
                self._documents.clear()
            elif not self._documents or self._documents[-1] != hash(documents[0]):
                self._documents.append(hash(documents[0]))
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
        dropdown = self._dropdown.check(decision, view)
        observed = view and not decision.error
        if dropdown or not observed or not _comparable_batch(actions, rows, scrolling):
            self._recent.clear()
            self.scroll.clear()
            self._last_view = signature if dropdown else None
            self._reopen = None
            self._warning = dropdown
            return self._warning

        self._last_view = signature
        if scrolling:
            self._recent.clear()
            self._reopen = None
            self._warning = self.scroll.record(actions, rows, view, signature)
            return self._warning
        self.scroll.clear()
        batch = (actions, tuple(row.get("target") for row in rows[:-1]))
        focused_date = _focused_date(actions, view)
        current = (batch, decision.field or focused_date or signature)
        # An overlay can have different option IDs every time it opens. If the
        # same coordinate led back to the same closed view, remind the model
        # about it when it reopens the overlay and can see the current options.
        if batch == self._reopen:
            self._reopen = None
        elif current in self._recent:
            if focused_date:
                self._warning = (
                    "该日期时间控件已有焦点，重复点击后值相同。请核对分段，尝试 key{Up} 或 key{Down} 一步后回读。"
                )
            else:
                self._warning = _hint(actions, decision.field)
            point = len(actions) == 1 and actions[0].op == "click" and actions[0].target.kind == "point"
            self._reopen = self._recent[-1][0] if point and current != self._recent[-1] else None
        else:
            self._reopen = self._warning = None
        self._recent.append(current)
        return self._warning
