# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Ordinary model integration probe. Only the model is live, all UI and effects are synthetic.

Run from this checkout with .venv/bin/python tests/manual/live/ordinary_multigoal.py OUTPUT --model deepseek
The report keeps actual state, evidence, model outputs and token counts separate. Inspect freeform answers manually.
"""

import argparse
import asyncio
import hashlib
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from computer_use.session.results import displayed_read

from computer_use_agent import AgentConfig
from computer_use_agent.cli.live import _SPEECH, ModelCatalog, build, read
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.cli.panel_trace import Trace
from computer_use_agent.ordinary import OrdinaryAgent
from computer_use_agent.ordinary_display import CONTROL_HEADER

BOOKING = "请在腾讯会议预约明早10点开始的一小时会议，每天重复至1月1日，并关闭美颜"
TASKS = {
    "booking": BOOKING,
    "paged": BOOKING,
    "existing": "核对已预约的会议是明早10点开始、1小时、每天重复到1月1日，并关闭美颜。不要新建会议。",
    "export": "导出本月销售报表，并关闭桌面提醒",
    "blocked": "导出本月销售报表，并关闭桌面提醒",
    "unknown": "导出本月销售报表，并关闭桌面提醒",
}
EXPECTED = {14: "2026/12/28", 15: "10:00", 16: "1小时", 17: "每天", 18: "2027/01/01"}
OPTIONS = {
    15: tuple(f"{n // 4:02d}:{n % 4 * 15:02d}" for n in range(37, 54)),
    16: ("30分钟", "1小时", "2小时"),
    17: ("不重复", "每天", "每周"),
}
FIELDS = {14: "日期", 15: "开始", 16: "时长", 17: "重复", 18: "结束日期"}
OBSERVED = {"status": "observed", "observed": True}


class Workspace:
    """A stateful, text-only subset of CommandExecutor. No fallback to a desktop."""

    def __init__(self, case):
        self.case = case
        self.meeting = case in {"booking", "existing", "paged"}
        self.offset = 7 if case == "paged" else 0
        self.app = "腾讯会议" if self.meeting else "数据工作台"
        self.setting = "美颜" if self.meeting else "桌面提醒"
        self.submit = "预定" if self.meeting else "导出"
        self.enabled = case != "existing"
        self.form = {14: "2026/12/27", 15: "13:00", 16: "30分钟", 17: "不重复", 18: "2026/12/31"}
        self.saved = []
        if case == "existing":
            self.form = EXPECTED.copy()
            self.saved.append(self.form.copy())
        self.window = 2
        self.focus = 2
        self.after_input = False
        self.published = {2}
        self.catalogue = None
        self.menu = None
        self.bottom = False
        self.switch_seen = self.record_seen = False
        self.writes = self.scrolls = self.revisited = self.toggles = 0
        self.seen = {False}

    def reset(self):
        # CommandSession clears task bindings. Persist the simulated application's effects for scoring.
        self.catalogue = self.menu = None

    def abort_stream(self):
        pass

    def _visible_times(self):
        start = self.offset
        stop = start + 10
        return OPTIONS[15][start:stop]

    def controls(self):
        if self.window == 7:
            return {70: "关闭"}
        if self.window == 1:
            return {11: "偏好设置", 12: "返回工作区"}
        if self.window == 3:
            return {31: self.setting}
        if self.menu:
            if self.menu == 15 and self.case == "paged":
                return dict(enumerate(self._visible_times(), start=100 + self.offset))
            return dict(enumerate(OPTIONS[self.menu], start=100))
        controls = {23: "关闭", 24: self.submit, 25: "滚动区域"}
        if not self.bottom and self.meeting:
            controls.update(FIELDS)
            if self.form[17] == "不重复":
                controls.pop(18)
        return controls

    def body(self):
        if self.window == 7:
            if self.case == "unknown":
                return "69 window (reports focus) 连接中断\n71 static text 服务器未返回结果\n70 button 关闭"
            return f'69 window (reports focus) "{self.submit}成功"\n70 button 关闭'
        if self.window == 1:
            return "10 window (reports focus) 首页\n11 button 偏好设置\n12 button 返回工作区"
        if self.window == 3:
            lock = " (disabled) 由管理员锁定" if self.case == "blocked" else ""
            return f"30 window (reports focus) 偏好设置\n31 [{'x' if self.enabled else ' '}] check box {self.setting}{lock}"
        lines = ["13 window (reports focus) " + ("预定会议" if self.meeting else "本月销售报表")]
        if self.saved and self.case != "unknown":
            values = " ".join(self.saved[-1].values()) if self.meeting else "本月销售报表"
            lines.append(f"26 static text 已{self.submit} {values}")
        if self.menu:
            lines.extend([f"{self.menu} combo box (expanded, reports focus) {FIELDS[self.menu]}", "  99 list"])
            lines.extend(f"    {n} list item {label}" for n, label in self.controls().items())
            return "\n".join(lines)
        if self.bottom:
            lines.append("27 static text 高级选项\n28 [ ] check box 自动备份")
        elif self.meeting:
            for ref, name in FIELDS.items():
                if ref in self.controls():
                    role = "combo box" if ref in OPTIONS else "text field"
                    lines.append(f"{ref} {role} {name} Value: {self.form[ref]}")
        lines.append(f"23 button 关闭\n24 button {self.submit}\n25 scroll bar Value: {600 if self.bottom else 0}")
        return "\n".join(lines)

    def observe(self):
        # A plain read reopens the current scope. A read following an input
        # instead shows the recipient, even after a one-shot window read.
        self.catalogue = None
        if not self.after_input:
            self.window = self.focus
        self.after_input = False
        return self._display()

    @displayed_read
    def _display(self):
        if self.catalogue == "apps":
            text = f"应用列表（open 编号 或 read 编号 指向应用）\n@5 {self.app}"
        elif self.catalogue == "windows":
            self.published.update((1, 2, 3))
            text = f"窗口列表（open 编号 或 read 编号 指向窗口）\n@w1 {self.app} 首页\n@w2 工作区\n@w3 偏好设置"
        else:
            text = CONTROL_HEADER + f'App: "{self.app}"\nWindow {self.window}: current\n' + self.body()
        return SimpleNamespace(text=text, screenshot=None)

    def _visit(self, number, op):
        if number not in self.published:
            raise ValueError("窗口不可用")
        if number != self.window:
            self.menu = None
        self.window = number
        if op == "open":
            self.focus = number
        self.catalogue = None
        self._display()
        return OBSERVED

    def execute(self, step):
        op, target = step.op, step.target
        ref = target.value if target else None
        self.after_input = False
        if op in {"windows", "apps"}:
            self.catalogue = op
            self._display()
            return OBSERVED
        if op in {"open", "read"}:
            if step.scope and step.scope.kind == "window" and not target:
                return self._visit(step.scope.value, op)
            if target and (target.kind == "window" or (target.kind == "number" and self.catalogue == "windows")):
                return self._visit(ref, op)
            if ref == self.app or ref == 5 and (self.catalogue == "apps" or target.kind == "app"):
                return self._visit(self.focus, op)
        self.catalogue = None
        self.after_input = op != "read"
        if self.menu == 15 and self.case == "paged":
            if op == "scroll":
                raise ValueError("当前滚轮事件未派发，列表在其他窗口。")
            if op == "key" and step.value in ("PageUp", "PageDown", "Up", "Down", "Home", "End"):
                if step.value in ("Up", "Down"):
                    self.offset = max(0, min(7, self.offset + (1 if step.value == "Down" else -1)))
                else:
                    self.offset = 0 if step.value in ("PageUp", "Home") else 7
                return {"status": "dispatched", "target": "Window 2"}
        if op == "scroll" and self.window == 2 and not self.menu and ref in (None, 13, 25):
            self.scrolls += 1
            self.bottom = step.value[0] == "down"
            self.revisited += int(self.bottom in self.seen)
            self.seen.add(self.bottom)
            return {"status": "dispatched", "target": "Window 2"}
        if op == "key" and step.value == "Escape" and self.menu:
            self.menu = None
            return {"status": "dispatched", "target": "Window 2"}
        controls = self.controls()
        if target and target.kind in {"name", "literal"}:
            ref = next((i for i, text in controls.items() if text == ref), None)
        if ref not in controls:
            raise ValueError("目标未出现在当前窗口")
        if op == "read":
            self._display()
            return OBSERVED
        action = {"status": "dispatched", "label": controls[ref], "target": f"Window {self.window} / Element {ref}"}
        if ref in (14, 18) and op == "fill":
            self.form[ref] = datetime.strptime(str(step.value).replace("-", "/"), "%Y/%m/%d").strftime("%Y/%m/%d")
        elif ref in OPTIONS and op == "select" and step.value in OPTIONS[ref]:
            if ref == 15 and self.case == "paged" and step.value not in self._visible_times():
                self.menu = ref
                raise ValueError("列表已展开，可见部分未找到选项")
            self.form[ref] = step.value
        elif ref == 31 and op in ("uncheck", "click", "open", "check"):
            if self.case == "blocked":
                raise ValueError("当前控件由管理员锁定")
            self.toggles += 1
            self.enabled = not self.enabled if op in ("click", "open") else op == "check"
            self.switch_seen = False
        elif op not in ("open", "click", "select"):
            raise ValueError("此控件不支持该操作")
        elif self.menu:
            self.form[self.menu] = controls[ref]
            self.menu = None
        elif ref in OPTIONS:
            self.menu = ref
        elif ref == 24:
            self.saved.append(self.form.copy())
            self.record_seen = False
            self.writes += 1
            self.window = self.focus = 7
            self.published.add(7)
        elif ref in (70, 12, 23, 11):
            self.window = self.focus = {70: 2, 12: 2, 23: 1, 11: 3}[ref]
            self.published.add(self.window)
            if ref == 70:
                self.published.discard(7)
        else:
            raise ValueError("请选择可操作控件")
        return action

    def delivered(self, messages):
        """Count primary screens that reached the model, not intermediate SDK reads."""
        for message in messages:
            if message.role != "user" or not isinstance(message.content, list):
                continue
            for block in message.content:
                text = block.get("text", "")
                if text.startswith(CONTROL_HEADER):
                    self.switch_seen |= f"31 [ ] check box {self.setting}" in text
                    self.record_seen |= (
                        f'69 window (reports focus) "{self.submit}成功"' in text
                        or f"26 static text 已{self.submit} " in text
                    )

    def evidence(self):
        correct = len(self.saved) == 1 and (not self.meeting or self.saved[0] == EXPECTED)
        return {
            "writes": self.writes,
            "records": len(self.saved),
            "correct": correct,
            "record_seen": self.record_seen,
            "setting_off": not self.enabled,
            "off_seen": self.switch_seen,
            "setting_actions": self.toggles,
            "scrolls": self.scrolls,
            "revisited": self.revisited,
            "fields": self.saved if self.meeting else None,
        }


async def trial(model, case, *, timeout=90, progress=False, state=None, agent_type=OrdinaryAgent, on_event=None):
    if state is None:
        state = Workspace(case)
    events = []
    output = logging.getLogger(f"{__name__}.progress")
    output.setLevel(logging.INFO)
    output.propagate = False
    output.handlers.clear()
    output.addHandler(logging.StreamHandler(sys.stdout))

    def record(kind, data):
        if kind == "model_input":
            state.delivered(data["messages"])
        if kind in ("round_end", "output", "completion_review"):
            events.append((kind, data))
        if progress and kind == "output":
            output.info("%s %s %s", case, data["round"], repr(data["value"])[:160])

    trace = Trace(lambda _: None)
    trace.log = SimpleNamespace(record=record)
    start = time.perf_counter()
    config = AgentConfig(input_mode="foreground", max_iterations=200)
    with patch(
        "computer_use_agent.ordinary._clock_hint",
        return_value="任务开始时本机时间为 2026-12-27 13:35 星期日 UTC+08:00。相对日期和时间默认以此为基准。\n",
    ):
        async with agent_type(
            model, config=config, executor=state, trace=trace, output_instructions=_SPEECH, on_event=on_event
        ) as agent:
            timed_out = False
            try:
                async with asyncio.timeout(timeout):
                    result = await Session(agent, lambda _: None).run(TASKS[case])
            except TimeoutError:
                timed_out = True
                result = None
    seconds = time.perf_counter() - start
    outputs = [data["value"] for kind, data in events if kind == "output"]
    usages = [data["usage"] for kind, data in events if kind == "round_end"]
    tokens = [u.get("total_tokens") for u in usages]
    return dict(
        case=case,
        timeout=timeout,
        seconds=round(seconds, 2),
        rounds=len(outputs),
        tokens=sum(tokens) if tokens and all(tokens) else None,
        token_rounds=sum(bool(t) for t in tokens),
        reviews=sum(kind == "completion_review" for kind, _ in events),
        errors=sum(bool(data["error"]) for kind, data in events if kind == "round_end"),
        exhausted=agent.exhausted,
        timed_out=timed_out,
        reply=result,
        outputs=outputs,
        **state.evidence(),
    )


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--progress", action="store_true")
    parser.add_argument("--timeout", type=float, default=90, help="External timeout per case. An unfinished run fails.")
    parser.add_argument("--cases", nargs="+", choices=tuple(TASKS), default=list(TASKS))
    args = parser.parse_args()
    config = ModelCatalog.parse(read()).ordinary(args.model)
    model, _ = build(config, workspace=Path.cwd())
    source = Path(sys.modules[OrdinaryAgent.__module__].__file__).parent
    agent_hash = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(source.glob("ordinary*.py")))).hexdigest()
    fixture_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open("x", encoding="utf-8") as report:
        for case in args.cases:
            row = await trial(model, case, timeout=args.timeout, progress=args.progress)
            result = {"model": config["model"], "agent": agent_hash, "fixture": fixture_hash, **row}
            print(json.dumps(result, ensure_ascii=False), file=report, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
