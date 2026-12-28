# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Replay local 16-bit PCM through the Windows worker, Electron bridge and dictation preview."""

import argparse
import asyncio
import json
import sys
import time
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import patch

from computer_use_native_tools.console import report


class FileInput:
    """Stand in for PortAudio only. Keep sending silence so follow-up expiry can be observed."""

    def __init__(self, callback, path):
        self.callback = callback
        with wave.open(path, "rb") as stream:
            self.samplerate = stream.getframerate()
            self.channels = stream.getnchannels()
            self.pcm = stream.readframes(stream.getnframes())
        self.stopped = Event()
        self.thread = Thread(target=self.play, daemon=True)
        self.thread.start()

    def play(self):
        frames = round(self.samplerate * 0.02)
        size = frames * self.channels * 2
        status = SimpleNamespace(input_overflow=False)
        start = time.monotonic()
        offset = 0
        while not self.stopped.is_set():
            end = offset + size
            data = self.pcm[offset:end].ljust(size, b"\0")
            offset = end
            if self.stopped.wait(max(0.0, start + 0.02 - time.monotonic())):
                break
            timing = SimpleNamespace(currentTime=time.monotonic(), inputBufferAdcTime=start)
            self.callback(data, frames, timing, status)
            start += 0.02

    def close(self):
        self.stopped.set()
        self.thread.join()


def replay(path, expected, *, dev):
    from windows_dictation import live, main

    command = live.desktop_command
    with wave.open(str(path), "rb") as audio:
        if audio.getsampwidth() != 2 or audio.getnchannels() not in (1, 2):
            raise ValueError("请使用 16 位 PCM 单声道或双声道 WAV")
        duration = audio.getnframes() / audio.getframerate()

    def window(**options):
        exe, root, *flags = command(**options)
        assert flags[-2:] == ["--native", sys.executable]
        # An unmatched spawn must fail instead of opening the physical microphone.
        script = Path(__file__).resolve()
        return [
            exe,
            str(script.with_suffix(".cjs")),
            root,
            str(report_path),
            sys.executable,
            str(script),
            str(path),
            *flags[:-1],
            "test-wav-only",
        ]

    with TemporaryDirectory() as folder:
        report_path = Path(folder) / "result.json"
        with (
            patch.object(live, "desktop_command", window),
            patch.object(live, "_normal_command", wraps=live._normal_command) as commands,
        ):
            asyncio.run(asyncio.wait_for(main(dev=dev), duration + 50))
        result = json.loads(report_path.read_text(encoding="utf-8"))
    assert not result.get("error"), result
    assert result["speaking"] and result["closed"], result
    assert 4.5 <= result["followUpSeconds"] <= 6.5, result
    messages = [call.args[1] for call in commands.await_args_list]
    assert messages[0]["type"] == "mic_open", messages
    spoken = [msg for msg in messages if msg["type"] == "speech"]
    assert spoken[0]["start"] and sum(bool(msg.get("start")) for msg in spoken) == 1
    finals = [msg for msg in spoken if msg["event"] == "final"]
    assert [msg["text"] for msg in finals] == expected, messages
    assert len({msg["utterance"] for msg in finals}) == len(expected)
    if dev:
        assert result["partial"], result
        assert result["reply"].splitlines()[1:] == expected, result
    else:
        assert not result["partial"] and not result["exposed"] and result["shown"], result
    report(f"已验证 {len(expected)} 句，界面显示、逐句提交和自动关麦均通过。")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        from computer_use_agent.cli import windows_voice

        windows_voice.open_microphone = lambda callback: FileInput(callback, sys.argv[2])
        windows_voice.main()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--release", action="store_true", help="验证正式版保留手打草稿，显示已提交任务，隐藏听写和回复正文")
        parser.add_argument("wav", type=Path)
        parser.add_argument("expected", nargs="+", help="按顺序提供每句预期文字，各句间停顿 2 至 4 秒")
        args = parser.parse_args()
        replay(args.wav.resolve(), args.expected, dev=not args.release)
