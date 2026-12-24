# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Paid, synthetic Qwen probe. No desktop toolkit, microphone or actual side effects."""

import argparse
import asyncio
import json
import os
import secrets
import wave
from pathlib import Path
from time import monotonic

from computer_use_native_tools.console import report

from computer_use_agent.realtime.dashscope_realtime import DEFAULT_MODEL, SILENT_CHUNK, DashScopeRealtime
from computer_use_agent.realtime.session import ToolSpec
from computer_use_agent.realtime.websocket_session import _completed

if __package__:
    from .qwen_realtime import circle
else:
    from qwen_realtime import circle

MODES = ("manual", "server_vad", "semantic_vad", "incremental")
PROMPT = """听到口令时立即调用 reserve 一次，word 是听到的中文口令，不要等用户说完。
若用户改口，即使 reserve 没有回执也要立刻调用 revise 一次。
old 和 new 是原口令、新口令，color 是最近画面的圆圈颜色，用英文小写。不要猜测，不要重复调用。"""


def tool(name, keys):
    schema = {"type": "object", "properties": {key: {"type": "string"} for key in keys}, "required": keys}
    return ToolSpec(name, name, schema)


def pcm(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) != (1, 16000, 2):
            raise ValueError("Expected 16 kHz mono PCM16 WAV")
        return wav.readframes(wav.getnframes())


class Probe(DashScopeRealtime):
    """Observe VAD auto-responses and manual responses on one wire without executing calls."""

    def __init__(self, mode):
        super().__init__(
            workspace_id=os.environ["DASHSCOPE_WORKSPACE_ID"],
            api_key=os.environ["DASHSCOPE_API_KEY"],
            instructions=PROMPT,
            tools=(tool("reserve", ["word"]), tool("revise", ["old", "new", "color"])),
        )
        self.auto = mode.endswith("_vad")
        if self.auto:
            self._options["turn_detection"] = {"type": mode}
        self.trace = {"mode": mode, "model": DEFAULT_MODEL, "events": [], "desktop_dispatches": 0}
        self.calls = asyncio.Queue(maxsize=12)
        self.commits = 0
        self.ids = set()

    def mark(self, event):
        ms = round((monotonic() - self.origin) * 1000)
        self.trace["events"].append({"event": event, "ms": ms})
        return ms

    async def listen(self):
        args = {}
        while True:
            event = await self._read_wire()
            kind = event["type"]
            if kind == "input_audio_buffer.committed":
                self.commits += 1
                self.mark(kind)
            elif kind in ("input_audio_buffer.speech_started", "input_audio_buffer.speech_stopped", "response.created"):
                self.mark(kind)
            elif kind == "response.function_call_arguments.done":
                args[event["call_id"]] = event
            elif kind == "response.done":
                at = self.mark(kind)
                reply = _completed(event["response"], args)
                args = {}
                for call in reply.calls:
                    if call.call_id in self.ids:
                        raise ValueError("Repeated call ID")
                    self.ids.add(call.call_id)
                    self._pending += (call.call_id,)
                    self.calls.put_nowait((at, call))

    async def feed(self, audio, *, split=None, image=None):
        # Continue sending the tail immediately after an intermediate commit.
        if self.auto:
            audio += SILENT_CHUNK * 16
        start = monotonic()
        for offset in range(0, len(audio), 3200):
            await asyncio.sleep(max(0, start + offset / 32000 - monotonic()))
            end = offset + 3200
            await self.push_audio(audio[offset:end])
            if offset == 0 and image:
                await self.push_frame(image)
                self.mark("image_sent")
            if offset + 3200 == split:
                await self.request()
        if not self.auto:
            await self.request()

    async def request(self):
        await self._send("input_audio_buffer.commit")
        self.mark("commit_sent")
        await self._send("response.create")

    async def expect(self, name, timeout):
        async with asyncio.timeout(timeout):
            while True:
                at, call = await self.calls.get()
                if call.name == name:
                    return at, call

    async def experiment(self, first, correction, options):
        self.origin = monotonic()
        self.mark("speech_start")
        split = options.split_ms * 32 if self.trace["mode"] == "incremental" else None
        await self.feed(first, split=split)
        at, call = await self.expect("reserve", 15)
        understood = call.arguments == {"word": options.old}
        self.trace.update(first_understood=understood, early_decision=understood and at < options.end_ms)
        color = secrets.choice(("red", "blue", "green", "purple", "orange"))
        self.mark("hold_started")
        commits = self.commits
        await self.feed(correction, image=circle(color))
        try:
            _, revision = await self.expect("revise", options.hold)
            fields = revision.arguments
            self.trace.update(
                response_before_receipt=True,
                semantic_continuity=fields.get("old") == options.old,
                correction_understood=fields.get("new") == options.new,
                frame_understood=fields.get("color") == color,
            )
            await self.send_tool_result(revision.call_id, '{"simulated":true}')
        except TimeoutError:
            self.trace["response_before_receipt"] = False
        expected = sum(row["event"] == "commit_sent" for row in self.trace["events"])
        self.trace["commit_observed_during_hold"] = self.commits > commits and self.commits >= expected
        await self.send_tool_result(call.call_id, '{"simulated":true}')
        self.mark("receipt_sent")
        if not self.trace["response_before_receipt"]:
            try:
                _, late = await self.expect("revise", 3)
                self.trace["late_revision"] = late.arguments.get("new") == options.new
                await self.send_tool_result(late.call_id, '{"simulated":true}')
            except TimeoutError:
                self.trace["late_revision"] = False


async def run(options):
    first, correction = pcm(options.first), pcm(options.correction)
    if not (0 < options.split_ms < options.end_ms <= len(first) / 32 and options.split_ms % 100 == 0 and correction):
        raise ValueError("Check WAV annotations and 100 ms split alignment")
    for mode in options.modes:
        probe = Probe(mode)
        try:
            async with probe, asyncio.TaskGroup() as group:
                reader = group.create_task(probe.listen())
                try:
                    await probe.experiment(first, correction, options)
                finally:
                    reader.cancel()
        except Exception as error:  # noqa: BLE001 - never expose keys, workspace, speech or provider messages
            while isinstance(error, ExceptionGroup):
                error = error.exceptions[0]
            probe.trace["failure"] = type(error).__name__
        report(json.dumps(probe.trace))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "correction"):
        parser.add_argument("--" + name, required=True, type=Path)
    for name in ("old", "new"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--split-ms", type=int, required=True)
    parser.add_argument("--end-ms", type=int, required=True)
    parser.add_argument("--hold", type=float, default=5.0)
    parser.add_argument("--modes", choices=MODES, nargs="+", default=MODES)
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
