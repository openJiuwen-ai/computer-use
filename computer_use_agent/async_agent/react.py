"""Serial ReAct. One public transcript regardless of thinking effort."""

import asyncio
import re
import sys

from computer_use.realtime_interface import MENU_SETTLE_MS

from .common import pack
from .device import Device
from .history import SUMMARY
from .progress import Progress
from .wire import Trace, View

BASE = """你是操作电脑的助手。依据用户要求和已发生的真实记录完成任务。历史图均为过去，只用最后的当前观察定位。已派发表示输入已发出，效果以实际界面为准。保留用户已有的内容和约束。"""
CONTROL = """每轮输出能根据当前界面确定的一批操作，每行一项。需要看结果时结束本批。
click_xy x y 或 double_xy x y，按当前截图左上角起算的原始整数像素，选控件中心。
scroll_xy x y down，方向也可用 up left right。
key 组合键，修饰键以 + 连接。type 后接一个 JSON 字符串，按原样输入。
{open_command}
wait 毫秒数。仅写实际需要的指令，无代码围栏。"""
SYSTEM = {
    "role": "system",
    "content": "\n".join(
        [
            BASE,
            CONTROL.format(
                open_command=(
                    'open "应用名" 打开应用。当前观察列出的窗口用 open window=N。'
                    'list_windows 查找其他窗口，返回的引用用 open "@window:N"。两套编号独立，原样照抄。'
                )
            ),
            "只在当前有截图时使用坐标。当前有无障碍树时用 click 编号 激活控件，显式鼠标左键用 click 编号 left。也可用 double 编号、scroll 编号 down。",
            "你始终是同一个助手，深度档和快速档都可以直接操作或作答。依据最新观察核实进展。",
            "每轮只选一种纯文本格式，首词后用空格，不用冒号、XML、工具标记或代码块。末行写 END。不要代写回执或观察。",
            "快速档操作时可在首行写 fact 加简短笔记，随后每行一条命令。",
            "操作后默认快速档。快速档若需深入判断，单独写 think 加具体问题，暂不操作，以深度档继续。",
            "答复时只写 done 加给用户的准确回答。",
            "禁止做某件事不等于授权做相反的事。只有用户明确要求才丢弃工作，否则让成果保持可用。",
        ]
    ),
}


WINDOWS = """
当前是 Windows 桌面。按 Windows 习惯使用快捷键，如 key ctrl+a、key alt+tab、key win+e。
open "应用名" 使用开始菜单名称，list_windows 查询正在运行的窗口。切换应用后看新观察再定位。
树显示 unchanged 或 patch 时沿用该窗口上次未变的编号。无障碍信息不可用时只根据当前截图定位。
type 输入文字，需要保留复杂格式时可能使用系统剪贴板。"""


def observation(frame, events, deep, previous=None):
    parts = []
    for event in events:
        if event.kind in {"question", "user"}:
            text = "用户：" + event.value["text"]
        elif event.kind == "receipt":
            text = "实际回执：" + event.data
        elif event.kind == "observation_error":
            text = "观察失败：" + event.data
        elif event.kind in {"stopped", "error"}:
            text = "上轮已停止" if event.kind == "stopped" else "上轮运行异常：" + event.data
        else:
            continue
        parts.append({"type": "text", "text": text})
    if frame.image:
        parts.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + frame.image}})
    parts.append(
        {
            "type": "text",
            "text": pack(
                {
                    "观察": frame.seq,
                    "毫秒": round(frame.observed_ms),
                    "界面": frame.view.state(after=previous.view) if previous else frame.view.state(),
                    "本轮": "深度档。深度档操作时首行写 fact 加简短笔记，记录已确定的可直接采用的结果、适用对象和未决条件，保留原文要求。随后每行一条命令。"
                    if deep
                    else "快速档",
                }
            ),
        }
    )
    return {"role": "user", "content": parts}


def has_menu(frame):
    # AX role on a numbered tree line, never a match on a document title.
    tree = frame.view.state().get("tree") or ""
    return re.search(r"(?m)^[ \t]*\d+ menu item\b", tree)


class Serial:
    def __init__(self, port, http, journal, goal, cancelled, notify, *, history, provider, scope):
        self.t = Trace(http, provider)
        self.j, self.history, self.notify = journal, history, notify
        journal.begin(self.t)
        self.t.log.update(
            format="serial-react-1",
            observation="hybrid",
            scope=scope,
            context_limit=history.limit,
            fast_storage="inline",
            high_reasoning_replay=False,
        )
        journal.add("user", "user", text=goal)
        self.device = Device(port, journal, cancelled)
        self.system = SYSTEM
        if scope == "desktop" and sys.platform == "win32":
            self.system = dict(SYSTEM, content=SYSTEM["content"] + WINDOWS)
        self.previous = None
        self.progress = Progress(self.t, journal)

    @property
    def issued(self):
        return self.device.issued

    def user(self, text, *, question=False):
        event = self.j.add("user", "question" if question else "user", text=text)
        self.notify("accepted", seq=event.seq, question=question)

    async def summarize(self, old):
        messages = [
            {"role": "system", "content": SUMMARY},
            *old,
            {"role": "user", "content": "仅压缩以上历史，保留用户委托原意及约束。"},
        ]
        view = View("summary", self.j.cut, self.device.current, messages)
        call = await self.t.call(self.j, view)
        return call["text"]

    def snapshot(self, deep, *, full=False):
        frame, cut = self.device.current, self.j.cut
        events = self.j.events(cut, self.history.through)
        deep = deep or any(e.kind in {"user", "question"} for e in events)
        current = observation(frame, events, deep, None if full else self.previous)
        return View(
            "think" if deep else "fast",
            cut,
            frame,
            self.history.request(self.system, current),
        )

    async def settle_menu(self, old, new):
        # A highlighted entry can outlive the input that accepted it. One
        # extra sample only while both views show a menu, never a retry.
        if not (has_menu(old) and has_menu(new)):
            return
        last = next(
            (e["end"] for e in reversed(self.t.log["events"]) if e["kind"] == "dispatch"),
            None,
        )
        if last is None or last < old.observed_ms:
            return
        remaining = last + MENU_SETTLE_MS - self.t.now()
        if remaining > 0:
            self.t.event("menu_sample", frame=new.seq, delay_ms=remaining)
            await asyncio.sleep(remaining / 1000)
            await self.device.refresh()

    async def next_view(self, deep):
        # Inputs and failures already refresh. First turn, handbacks and
        # expired waits may not. An identical view still has a new Frame.
        if self.device.current is self.previous:
            await self.device.refresh()
        elif self.previous is not None:
            await self.settle_menu(self.previous, self.device.current)
        view = self.snapshot(deep)
        if await self.history.prepare(view.messages[-1], self.summarize, self.t.event):
            await self.device.refresh()
            # The summary may have removed the full base of a chain of patches.
            view = self.snapshot(deep, full=True)
        await self.progress.route(view, self.j.events(view.cut, self.history.through))
        self.previous = view.frame
        return view

    async def decide(self, view):
        calls = self.t.log["calls"]
        cid = len(calls)
        try:
            return await self.t.call(self.j, view)
        except (Exception, asyncio.CancelledError) as exc:
            # Keep the sent prefix even when the user stops before the first token.
            # Never parse or dispatch an incomplete response.
            if cid < len(calls) and (calls[cid].get("status") is not None or calls[cid].get("body_sent") is not None):
                call = calls[cid]
                status = call.get("status") or "未收到"
                text = call["text"]
                self.history.commit(view, text, call.get("prompt_tokens"))
                self.j.add(
                    view.actor,
                    "receipt",
                    call=cid,
                    request=text,
                    status="error",
                    effect="none",
                    reason=f"响应未完成（HTTP {status}，{type(exc).__name__}，"
                    f"finish={call.get('finish')}），本次未派发任何操作。",
                )
            raise

    @staticmethod
    def output_lines(output):
        lines = [s.strip() for s in output.splitlines() if s.strip() and s.strip() != "END"]
        if lines:
            lines[0] = re.sub(r"^(fact|think|done)[:：]\s*(?=\S)", r"\1 ", lines[0])
        return lines

    async def loop(self):
        deep = True
        while True:
            view = await self.next_view(deep)
            call = await self.decide(view)
            output = call["text"]
            self.history.commit(view, output, call.get("prompt_tokens"))
            cid = call["id"]
            lines = self.output_lines(output)
            if lines and lines[0].startswith("fact "):
                self.j.add(view.actor, "fact", call=cid, text=lines.pop(0)[5:])
            verb = lines[0].split()[0] if lines else ""
            if verb == "done" and (len(lines[0]) > 4 or len(lines) > 1):
                if any(e.kind in {"user", "question"} for e in self.j.events(self.j.cut, view.cut)):
                    deep = True
                    continue
                return "\n".join(lines)[4:].strip()
            deep = verb == "think"
            if deep:
                self.progress.acknowledge(view.actor, cid)
                continue
            if lines:
                await self.device.execute(view.actor, cid, view.frame, lines)
            else:
                self.j.add(
                    view.actor,
                    "receipt",
                    call=cid,
                    status="error",
                    request=output,
                    reason="没有可执行指令或最终答复",
                    effect="none",
                )
                await self.device.refresh()

    async def run(self):
        try:
            answer = await self.loop()
            self.notify("closing")
            return {
                "status": "reported",
                "answer": answer,
                "issued": self.issued,
                "elapsed": self.t.now(),
            }
        finally:
            await self.progress.close()
            await self.history.close_turn(self.t.event)
