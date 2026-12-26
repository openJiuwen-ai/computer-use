# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Ordinary panel input for a single conversation in the standard Agent loop."""

import asyncio
from contextlib import aclosing
from uuid import uuid4

_RECOVERY = {
    "stale_view": "原目标已失效，正在核对窗口和控件。",
    "desktop_point": "缺少有效的桌面截图，本次定位未生效。请核对目标窗口。",
    "repeated_cycle": "检测到重复操作，尚未确认页面变化。请核对目标窗口，避免重复提交。",
    "still_frame": "目标窗口画面没有变化，操作结果尚未确认。",
}
_STOPPED = "已停止。已派发的操作可能生效，请核对窗口。"
_UNCONFIRMED = "未能确认结果，请核对窗口状态和模型服务。"


class Session:
    """Keep one conversation and at most one running tool producer across updates."""

    def __init__(self, agent, publish, *, report=None, trace=None):
        self.agent = agent
        self.publish = publish
        self.report = report
        self.trace = trace
        self.conversation = uuid4().hex
        self.worker = self.current = self.pending = None
        self.signal = asyncio.Event()
        self.closed = False
        self.unconfirmed = False
        self.revision = 0
        self.recovery = None
        self._updates = []
        self._seen = set()
        self._goal = self._answer = ""

    @property
    def busy(self):
        return bool(self.current or self.pending or self._updates)

    async def receive(self, event):
        # Closing the microphone stops capture only. Final phrases already accepted still belong to this task.
        if self.closed or event.get("type") != "speech":
            return
        key, text = event.get("utterance"), event.get("text")
        if event.get("id") != str(self.revision):
            return
        if not isinstance(key, str) or not key or key in self._seen:
            return
        self._seen.add(key)
        accepted = bool(self._goal and isinstance(text, str) and text.strip())
        if accepted:
            self._updates.append(text.strip())
            self._start_worker()
        if self.report:
            self.report(
                {
                    "type": "speech",
                    "id": str(self.revision),
                    "utterance": key,
                    "accepted": accepted,
                    "text": "已收到补充，正在继续处理。" if accepted else "未收到完整指令，本句未追加。",
                }
            )

    def submit(self, text):
        if self.closed:
            return
        if self.trace:
            self.trace.calls.clear()
            self.trace.round = 0
        self.revision += 1
        self._goal = text or ""
        self._answer = ""
        self._updates = []
        self._seen.clear()
        self.pending = self.revision, text
        if self.current and not self.current.done() and not self.current.cancelling():
            self.signal.set()
            self.current.cancel()
        self._start_worker()

    def _start_worker(self):
        if not self.worker or self.worker.done():
            self.worker = asyncio.create_task(self._consume())

    def _next(self):
        if self.pending:
            revision, text = self.pending
            self.pending = None
            return revision, text
        # The previous response was already final when the extra input arrived.
        extra = "\n".join(self._updates)
        self._updates.clear()
        return self.revision, (
            f"用户补充：{extra}\n原任务：{self._goal}\n上次答复（仅供核对）：{self._answer}\n"
            "先核对原任务结果，结合已有操作继续处理。不要重复已生效的操作。"
        )

    async def _consume(self):
        while (self.pending or self._updates) and not self.closed:
            revision, text = self._next()
            self.unconfirmed = False
            result = _STOPPED
            if text is not None:
                self.recovery = None
                self.publish("正在处理…", True)
                self.signal = asyncio.Event()
                self.current = asyncio.create_task(self.run(text, revision))
                try:
                    result = await self.current
                except asyncio.CancelledError:
                    pass
                except Exception:  # noqa: BLE001 - model and transport errors are private to the host
                    self.unconfirmed = True
                    result = self.recovery or _UNCONFIRMED
                finally:
                    self.current = None
            if revision == self.revision and not self.closed:
                self._answer = result
                if not self._updates:
                    self.publish(result, False)

    async def run(self, text, revision=None):
        from computer_use_agent.connection import interruption, turn_updates

        token = interruption.set(self.signal)
        updates = turn_updates.set(self._updates)
        try:
            return await self._stream(text, revision)
        finally:
            turn_updates.reset(updates)
            interruption.reset(token)

    async def _stream(self, text, revision):
        start_round = self.trace.round if self.trace else 0
        fragments = []
        answer = ""
        async with aclosing(self.agent.stream({"query": text, "conversation_id": self.conversation})) as chunks:
            async for chunk in chunks:
                if self.closed or (revision is not None and self.revision != revision):
                    break
                payload = getattr(chunk, "payload", None)
                if not isinstance(payload, dict):
                    continue
                content = payload.get("content") or payload.get("output")
                if chunk.type == "answer" and payload.get("result_type") == "error":
                    raise RuntimeError(_UNCONFIRMED)
                if not isinstance(content, str):
                    continue
                if chunk.type == "llm_output":
                    fragments.append(content)
                    self.publish("".join(fragments), True)
                elif chunk.type == "answer":
                    answer = content
        result = answer or "".join(fragments)
        current_result = result and revision == self.revision
        if self.trace and current_result and self.trace.round == start_round:
            self.trace.response(start_round + 1, result, ())
        self.unconfirmed = not result
        return result or self.recovery or _UNCONFIRMED

    def event(self, kind, data):
        if self.closed or self.pending or not self.current:
            return
        if kind == "tool_call":
            self.publish(data.get("arguments", {}).get("title") or "正在操作…", True)
        elif kind == "preview_changed" and data["same_target"]:
            self.publish("画面已更新，正在核对…", True)
        elif kind == "desktop_recovery" and data.get("reason") in _RECOVERY:
            self.recovery = _RECOVERY[data["reason"]]
            self.publish(self.recovery, True)
        elif kind == "tool_result":
            result = data.get("result") or {}
            meta = (result.get("_meta") or {}).get("computer-use") or {}
            if any(item.get("status") == "verified" for item in meta.get("receipts", ())):
                self.recovery = None
            self.publish("正在核对操作结果…", True)

    async def close(self):
        self.closed = True
        self._updates.clear()
        self.pending = None
        if self.current and not self.current.done() and not self.current.cancelling():
            self.signal.set()
            self.current.cancel()
        if self.worker:
            await self.worker
