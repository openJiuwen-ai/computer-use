# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Interpret follow-up audio without borrowing the desktop connection's response stream."""

import asyncio
import base64
from collections import deque

from .session import ToolSpec, read_response

_MESSAGES = {
    "ignore": "未识别到任务指令，继续执行。",
    "progress": "",
    "append": "已收到补充要求，当前操作结束后更新计划。",
    "correct": "已收到纠正，正在重新规划。已派发的操作可能生效。",
    "stop": "收到停止指令，正在停止…",
}
_TOOL = ToolSpec(
    "voice_control",
    "Classify the speaker's request to the running desktop assistant.",
    {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": list(_MESSAGES)}},
        "required": ["action"],
        "additionalProperties": False,
    },
)
_PROMPT = """
Return exactly one voice_control call and nothing else. Never execute or answer the audio yourself.
ignore: default for uncertain intent, background speech, conversations, quoted commands, noise or filler.
progress: asks how the current task is going without changing it.
append: clearly adds requirements to the assistant's ongoing task, preserving the current step.
correct: explicitly changes the goal, replaces a step or forbids an action, possibly giving a new instruction.
stop: unambiguous request to stop the assistant's whole task now, with no replacement request.
Do not treat mentioning a stop, negated stops or merely speaking as a stop request.
"""
_FAILED = "未能判断这段语音，原任务继续。需要立即停止请按 Esc。"
_STAGES = {"executing": "执行中", "checking": "核对中", "responding": "回复中", "thinking": "思考中"}


def _decision(reply):
    if len(reply.calls) != 1:
        raise ValueError("Expected a single control call")
    call = reply.calls[0]
    action = call.arguments.get("action")
    if call.name != _TOOL.name or set(call.arguments) != {"action"}:
        raise ValueError("Invalid control call")
    if not isinstance(action, str) or action not in _MESSAGES:
        raise ValueError("Invalid control call")
    return action


class VoiceControl:
    """One panel request owns all its temporary audio sessions and approved updates."""

    def __init__(self, connect, metrics, report):
        self.connect = connect
        self.metrics = metrics
        self.report = report
        self.owner = asyncio.current_task()
        self.stage = "ready"
        self.active_tool = None
        self.updates = deque()
        self.stopping = False
        self._ordered = asyncio.Lock()
        self._jobs = set()
        self._recording = None
        self._closed = False

    def receive(self, event):
        if self._closed or self.owner.cancelling() or self.stopping:
            return
        action = event["action"]
        if action == "speech_start":
            if self._recording:
                return
            if len(self._jobs) >= 2:
                self.report("speech", decision="error", text=_FAILED)
                return
            queue = asyncio.Queue(64)
            job = asyncio.create_task(self._listen(queue))
            self._recording = job, queue
            self._jobs.add(job)
            job.add_done_callback(self._jobs.discard)
        elif self._recording:
            job, queue = self._recording
            try:
                if action == "speech_abort":
                    job.cancel()
                    self._recording = None
                elif action == "speech_audio":
                    queue.put_nowait(base64.b64decode(event["pcm"], validate=True))
                elif action == "speech_finish":
                    queue.put_nowait(None)
                    self._recording = None
            except (asyncio.QueueFull, ValueError):
                job.cancel()
                self._recording = None
                self.report("speech", decision="error", text=_FAILED)

    async def _listen(self, queue):
        decided = False
        try:
            # Serialize consecutive phrases, never the desktop task.
            async with (
                self._ordered,
                asyncio.timeout(75),
                self.connect(instructions=_PROMPT, tools=(_TOOL,)) as session,
            ):
                chunks = []
                size = 0
                while (chunk := await queue.get()) is not None:
                    size += len(chunk)
                    if size > 61 * 32000:
                        raise ValueError("Oversized utterance")
                    await session.push_audio(chunk)
                    chunks.append(chunk)
                if not chunks:
                    raise ValueError("Empty utterance")
                async with asyncio.timeout(8):
                    await session.commit()
                    reply = await read_response(session, lambda _: None, self.metrics.record, set())
                if not self._closed and not self.owner.cancelling() and not asyncio.current_task().cancelling():
                    self._apply(_decision(reply), tuple(chunks))
                    decided = True
        except Exception:  # noqa: BLE001 - a failed control connection must not end the desktop task
            if not decided and not self._closed and not self.owner.cancelling():
                self.report("speech", decision="error", text=_FAILED)
        finally:
            if self._recording and self._recording[1] is queue:
                self._recording = None

    def _apply(self, action, chunks):
        text = _MESSAGES[action]
        if action == "progress":
            stage = _STAGES.get(self.stage, "处理中")
            text = f"{stage}，已发起 {len(self.metrics.actions)} 次工具调用，已发送 {self.metrics.frames} 帧画面。"
        elif action in ("append", "correct"):
            if len(self.updates) >= 4:
                self.report("speech", decision="error", text="待处理语音过多，本句未采用。需要立即停止请按 Esc。")
                return
            self.updates.append(chunks)
            if action == "correct" and self.active_tool:
                self.active_tool.cancel()
        elif action == "stop":
            self.stopping = True
            self.owner.cancel()
        self.report("speech", decision=action, text=text)

    def take(self):
        self.report("replanning")
        return self.updates.popleft()

    async def close(self):
        self._closed = True
        self._recording = None
        self.updates.clear()
        for job in self._jobs:
            job.cancel()
        if self._jobs:
            await asyncio.gather(*self._jobs, return_exceptions=True)
