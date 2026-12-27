# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Ordinary panel input for a single conversation in the standard Agent loop."""

import asyncio
from contextlib import aclosing
from uuid import uuid4

from .panel_input import SpeechInput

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

    def __init__(self, agent, publish, *, report=None, trace=None, stream_text=True):
        self.agent = agent
        self.warmup = None
        self.publish = publish
        self.report = report
        self.trace = trace
        self.stream_text = stream_text
        self.conversation = uuid4().hex
        self.worker = self.current = self.pending = None
        self.signal = asyncio.Event()
        self.closed = False
        self.unconfirmed = False
        self.revision = 0
        self.recovery = None
        self.inputs = SpeechInput()
        self._answer = None

    @property
    def busy(self):
        # A final and the next microphone guard can arrive in one read, before
        # the worker gets to resume WAIT or publish the pending outcome.
        return bool(
            self.current or self.pending or self._answer is not None or self.inputs.changed or self.inputs.unfinished
        )

    async def receive(self, event):
        if self.closed:
            return
        if event.get("start") is True:
            if event.get("id") != str(self.revision + 1) or event.get("event") not in ("update", "final"):
                return
            inputs = SpeechInput()
            if not inputs.receive(event):
                return
            guards = event.get("guards", [])
            if not isinstance(guards, list) or not all(isinstance(k, str) and k for k in guards):
                return
            for capture in guards:
                inputs.gate(capture, True)
            self.submit("", inputs=inputs)
            return
        if event.get("id") != str(self.revision) or not self.revision:
            return
        if event.get("type") == "speech_gate":
            capture = event.get("capture")
            if self.busy and isinstance(capture, str) and capture:
                self.inputs.gate(capture, event.get("waiting") is True)
                self._start_worker()
            return
        if event.get("type") != "speech":
            return
        accepted = self.inputs.receive(event)
        if accepted is None:
            return
        if accepted:
            self._start_worker()
        if self.report:
            self.report(
                {
                    "type": "speech",
                    "id": str(self.revision),
                    "utterance": event.get("utterance"),
                    "accepted": accepted,
                    "text": "已收到补充，正在继续处理。" if accepted else "未收到完整指令，本句未追加。",
                }
            )

    def submit(self, text, *, inputs=None):
        if self.closed:
            return
        if text is None and self.warmup:
            self.warmup.stop()
        self.revision += 1
        self._answer = None
        self.inputs.release()
        self.inputs = inputs or SpeechInput(text or "")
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
            return revision, self.inputs.take() or text
        text = self.inputs.take()
        if self.stream_text and self._answer and self._answer != "WAIT":
            text += f"\n上次结果（仅供核对）：{self._answer}"
        return self.revision, text

    async def _consume(self):
        while not self.closed and not self.inputs.held:
            resume = self.inputs.confirmed and self._answer == "WAIT"
            if not (self.pending or self.inputs.changed or resume):
                if self._answer is not None and not self.inputs.unfinished:
                    result, self._answer = self._answer, None
                    if result == "WAIT":
                        result = "ASK 请补充下一步需要执行的操作。"
                    if self.trace:
                        status = "unconfirmed" if self.unconfirmed else "returned"
                        if getattr(self.agent, "exhausted", False) is True:
                            status = "iteration_limit"
                        self.trace.finish_task(status)
                    self.publish(result, False)
                return
            if self.pending and self.inputs.phrases and self.warmup:
                # Keep collecting corrections before consuming the first snapshot.
                pending = self.pending
                await self.warmup.wait_first()
                if self.closed or self.inputs.held or self.pending is not pending:
                    continue
            # The old worker can still deliver its last receipt after submit() requests a stop.
            # Advance the trace only after that worker and its native cleanup have returned.
            if self.trace and self.pending:
                self.trace.finish_task("cancelled")
                if self.pending[1] is not None:
                    self.trace.reset(self.revision)
            revision, text = self._next()
            self.unconfirmed = False
            result = _STOPPED
            if text is not None:
                if self.trace:
                    self.trace.record("turn", query=text, source="speech" if self.inputs.phrases else "text")
                self.recovery = None
                self.publish("正在处理…", True, True)
                self.signal = asyncio.Event()
                self.current = asyncio.create_task(self.run(text, revision))
                try:
                    result = await self.current
                except asyncio.CancelledError:
                    pass
                except Exception as exc:  # noqa: BLE001 - model and transport errors are private to the host
                    if self.trace:
                        self.trace.record("turn_error", error_type=type(exc).__name__)
                    self.unconfirmed = True
                    result = self.recovery or _UNCONFIRMED
                finally:
                    self.current = None
            if revision == self.revision and not self.closed:
                self._answer = result.strip()

    async def run(self, text, revision=None):
        from computer_use_agent.connection import interruption, turn_updates

        token = interruption.set(self.signal)
        updates = turn_updates.set(self.inputs)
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
                    if self.stream_text:
                        self.publish("".join(fragments), True)
                elif chunk.type == "answer":
                    answer = content
        result = answer or ("".join(fragments) if self.stream_text else "")
        current_result = result and revision == self.revision
        if self.trace and current_result and self.trace.round == start_round:
            self.trace.response(start_round + 1, result, ())
        self.unconfirmed = not result
        return result or self.recovery or _UNCONFIRMED

    def event(self, kind, data):
        if self.closed or self.pending or not self.current:
            return
        if kind == "tool_call":
            self.publish(data.get("arguments", {}).get("title") or "正在操作…", True, True)
        elif kind == "preview_changed" and data["same_target"]:
            self.publish("画面已更新，正在核对…", True, True)
        elif kind == "desktop_recovery" and data.get("reason") in _RECOVERY:
            self.recovery = _RECOVERY[data["reason"]]
            self.publish(self.recovery, True, True)
        elif kind == "tool_result":
            result = data.get("result") or {}
            meta = (result.get("_meta") or {}).get("computer-use") or {}
            if any(item.get("status") == "verified" for item in meta.get("receipts", ())):
                self.recovery = None
            self.publish("正在核对操作结果…", True, True)

    async def close(self):
        self.closed = True
        self.inputs.release()
        self.pending = None
        if self.current and not self.current.done() and not self.current.cancelling():
            self.signal.set()
            self.current.cancel()
        if self.warmup:
            await self.warmup.close()
        if self.worker:
            await self.worker
        if self.trace:
            self.trace.finish_task("cancelled")
