# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Task-local evidence for repeated viewport transitions in the ordinary agent."""

import re
from collections import deque
from dataclasses import dataclass
from itertools import pairwise

from .ordinary_display import CONTROL_HEADER
from .ordinary_prompt import long_dropdown

_WINDOW = re.compile(r"Window (\d+)(?: / Element (\d+))?")
_ROOT = re.compile(r"^(\d+) window(?: |$)", re.MULTILINE)
_BAR = re.compile(r"^\s*(\d+) scroll bar Value: [\d.]+", re.MULTILINE)
_REQUESTED = re.compile(r"滚动|滚轮|滑动|翻页|\bscroll\w*\b", re.IGNORECASE)


def _area(target, resolved, text):
    """Only combine point/root/bar routes when one visible scrollbar identifies their window."""
    fallback = target, resolved
    if not text.startswith(CONTROL_HEADER) or not target or target.kind not in ("ref", "point"):
        return fallback
    window = _WINDOW.fullmatch(resolved or "")
    if not window or not re.search(rf"^Window {window[1]}: .*\bcurrent\b", text, re.MULTILINE):
        return fallback
    roots, bars = _ROOT.findall(text), _BAR.findall(text)
    if len(roots) != 1 or len(bars) != 1:
        return fallback
    if target.kind == "ref" and (str(target.value) not in (roots[0], bars[0]) or window[2] != str(target.value)):
        return fallback
    return window[1], roots[0], bars[0]


@dataclass(frozen=True)
class _Move:
    direction: str
    signature: int
    target: object
    pages: tuple[float, ...]


class ScrollProgress:
    """A warning needs two passes. With three, defer a demonstrated repeat for replanning."""

    _scope: tuple | None
    _start: int | None
    _dispatched: int
    period: int
    dropdown: bool
    skipped: int
    _loop: set[int]

    def __init__(self, task):
        self.explicit = bool(_REQUESTED.search(task))
        self._moves = deque(maxlen=12)
        self.clear()

    def clear(self):
        self._moves.clear()
        self._scope = None
        self._start = None
        self._dispatched = 0
        self.period = 0
        self.dropdown = False
        self.skipped = 0
        self._loop = set()

    def record(self, actions, rows, view, signature):
        # Only the final screen of a batch was observed.
        first = actions[0]
        direction = first.value[0]
        resolved = rows[0].get("target")
        for step, row in zip(actions, rows):
            if (step.scope, step.target, step.value[0], row.get("target")) != (
                first.scope,
                first.target,
                direction,
                resolved,
            ):
                self.clear()
                return None
        scope = first.scope, _area(first.target, resolved, view[0]["text"]), direction in {"up", "down"}
        if self._scope != scope or (self._loop and signature not in self._loop):
            self.clear()
            self._scope = scope
        self._moves.append(_Move(direction, signature, first.target, tuple(step.value[1] for step in actions)))
        trail = [(move.direction, move.signature) for move in self._moves]
        self.period = 0
        for size in range(1, min(4, len(trail) // 2) + 1):
            cycle = trail[-size:]
            previous = -2 * size
            if cycle == trail[previous:-size]:
                self.period = size
                earliest = -3 * size
                if not self._loop and trail[earliest:] == cycle * 3:
                    self._loop = {state for _, state in cycle}
                evidence = "连续同向滚动后回读内容相同" if size == 1 else "反复滚动回到相同的几处内容"
                break
        else:
            if not self._loop:
                return None
            self.period = len(self._loop)
            evidence = "滚动仍在已反复看过的区域内"
        self.dropdown = long_dropdown(view[0]["text"])
        if self.dropdown:
            return f"{evidence}。下拉列表仍展开，核对选项范围后改用其他定位方式。"
        return f"{evidence}。请换区域或入口查找，避免原处来回滚动。"

    def repeats(self, step):
        """Only the first input of a fresh decision has a known starting view."""
        if self.explicit or not self._loop or step.op != "scroll":
            return False
        if step.scope != self._scope[0] or not step.target or step.target.kind not in ("ref", "point"):
            return False
        # A turn at the boundary can disrupt the pattern without revealing any new
        # content. Only defer a move already seen from the same view inside this loop.
        current = self._moves[-1].signature
        return any(
            earlier.signature == current
            and move.signature in self._loop
            and move.target == step.target
            and move.direction == step.value[0]
            and len(move.pages) == step.repeat
            and all(pages == step.value[1] for pages in move.pages)
            for earlier, move in pairwise(self._moves)
        )

    def fold(self, turns, decision):
        """Collapse only successful scroll pairs from this area. Always retain the newest pair."""
        # A task-local save must remain paired with its reference in the model's history.
        can_fold = not self.explicit and self._moves and all(row["op"] != "memo" for row in decision.receipts)
        if not can_fold or not decision.actions or any(step.op != "scroll" for step in decision.actions):
            self._start = None
            return 0
        if self._start is None:
            self._start = len(turns)
            self._dispatched = 0
        previous = self._dispatched
        self._dispatched += len(decision.actions)
        if self.period:
            start = self._start
            del turns[start:]
            return previous
        return 0


def scroll_guidance(skipped, panel, *, dropdown=False):
    refusal = "与已验证的循环重复，本次滚动及后续动作未派发。请重新选择操作。\n" if skipped else ""
    blocked = "受阻用 BLOCKED，结果不确定用 UNVERIFIED。" if panel else "确实受阻才用双引号说明已完成和未完成项。"
    if dropdown:
        return (
            refusal + "若仍在选择下拉项，目标已出现就点其最新编号。目标在范围外就向目标方向翻一页并回读，"
            "核对选项是否变化。不要重复滚动或盲按回车。与目标无关时收起列表。" + blocked + "只输出一行。"
        )
    return (
        refusal + "不要在相同画面间来回滚动。核对还没有证据的要求，先处理可独立完成的事项，保留已填内容。"
        "区分当前表单和应用级设置。当前区域没有入口时，用 windows 列出当前应用窗口，"
        "按最新编号用 read@w编号 查看其他窗口，或 open@w编号 切换，再查主界面、菜单或偏好设置。"
        "不要为查找入口重做已成功的操作、再次提交或丢弃修改。" + blocked + "只输出一行。"
    )
