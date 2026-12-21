# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the command entry without uploading media or invoking the desktop."""

import asyncio
import io
import json
import wave
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from PIL import Image

from computer_use_agent.cli import realtime
from computer_use_agent.realtime import FunctionCall, Response


@pytest.fixture
def audio(tmp_path):
    path = tmp_path / "test.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "none"))
        stream.writeframes(bytes(3400))
    return str(path)


class Session:
    def __init__(self, **kwargs):
        self.options = kwargs
        self.events = []
        self.continued = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        self.events.append("close")

    async def push_audio(self, data):
        self.events.append(len(data))

    async def push_frame(self, data):
        self.events.append(Image.open(io.BytesIO(data)).format)

    async def commit(self):
        self.events.append("commit")

    async def response(self):
        if self.options["tools"] and not self.continued:
            yield Response((FunctionCall("id", "computer_use", {"code": "pass"}),))
        else:
            yield "answer"
            yield Response()

    async def submit_results(self, outputs, *, frames=()):
        self.outputs = outputs
        self.events.extend(frames)
        self.events.append(tuple(outputs))
        self.continued = True


@pytest.fixture
def sessions(monkeypatch):
    result = []

    def connect(**kwargs):
        session = Session(**kwargs)
        result.append(session)
        return session

    monkeypatch.setattr(realtime, "DashScopeRealtime", connect)
    return result


def test_observe_only_image_and_wav(audio, sessions, tmp_path, capsys):
    path = tmp_path / "reference.png"
    Image.new("RGB", (80, 60)).save(path)
    assert realtime.cli(["--audio", audio, "--image", str(path), "--model", "demo"]) == 0
    assert capsys.readouterr().out == "answer\n"
    assert sessions[0].options["model"] == "demo"
    assert sessions[0].options["tools"] == ()
    assert sessions[0].events == [3200, "JPEG", 200, "commit", "close"]


@pytest.mark.parametrize("typed", [False, True])
def test_window_sample_and_tool_scope(audio, monkeypatch, sessions, capsys, typed):
    import computer_use

    source = SimpleNamespace(check_target=AsyncMock())
    initial = SimpleNamespace(jpeg=b"jpeg", captured_at=realtime.monotonic())
    sampler = SimpleNamespace(
        interval=1,
        sample=AsyncMock(
            side_effect=[
                initial,
                *([] if typed else [None]),
                SimpleNamespace(jpeg=b"new", captured_at=realtime.monotonic()),
            ]
        ),
    )
    monkeypatch.setattr(computer_use, "Computer", MagicMock())
    monkeypatch.setattr(realtime, "WindowSource", lambda *_args: source)
    monkeypatch.setattr(realtime, "FrameSampler", lambda src, rate: sampler)
    monkeypatch.setattr(Session, "push_frame", AsyncMock())
    tool = SimpleNamespace(card=SimpleNamespace(name="computer_use", description="test", input_params={}))
    inside = []

    @asynccontextmanager
    async def scope():
        async def run(response):
            inside.append(True)
            await response
            inside.pop()

        yield SimpleNamespace(run=run)

    async def call(*_args):
        assert inside
        source.check_target.assert_awaited_once_with(initial)
        return SimpleNamespace(data={"content": "done"}, success=True, error=None)

    @asynccontextmanager
    async def desktop(global_input):
        assert not global_input
        yield SimpleNamespace(
            tools=[tool], system_prompt="prompt", call=call, connection=SimpleNamespace(activity_turn=scope)
        )

    monkeypatch.setattr(realtime, "_desktop", desktop)
    task = ["--task", "test task"] if typed else ["--audio", audio]
    assert realtime.cli([*task, "--app", "App", "--window", "Title", "--mode", "execute", "--metrics"]) == 0
    stats = json.loads(capsys.readouterr().err)
    assert stats["completed"] and stats["responses"] == 2
    assert stats["tool_calls"] == 1 and stats["frames_sent"] == 2
    assert stats["first_tool_ms"] >= 0 and stats["frame_ages_ms"][0] >= 0
    assert stats["input_tokens"] is None
    Session.push_frame.assert_awaited_once_with(b"jpeg")
    expected_audio = [3200] if typed else [3200, 200]
    assert sessions[0].events == [*expected_audio, "commit", b"new", ("id",), "close"]
    result = {"content": "done", "success": True}
    if typed:
        result = {"task": "test task", "tool_call_number": 1, "result": result}
    assert json.loads(sessions[0].outputs["id"]) == result


def test_pipe_pcm(monkeypatch, sessions):
    monkeypatch.setattr(realtime.sys, "stdin", SimpleNamespace(isatty=lambda: False, buffer=io.BytesIO(bytes(120))))
    assert realtime.cli(["--audio", "-"]) == 0
    assert sessions[0].events == [120, "commit", "close"]


@pytest.mark.parametrize(
    "options", [["--window", "name"], ["--app", "app"], ["--allow-global-input"], ["--max-calls", "0"]]
)
def test_invalid_options_do_not_connect(audio, sessions, options):
    with pytest.raises(SystemExit):
        realtime.cli(["--audio", audio, *options])
    assert not sessions


def test_failure_redacts_credentials(sessions, audio, monkeypatch, capsys):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "fake-secret")
    monkeypatch.setattr(Session, "commit", AsyncMock(side_effect=ValueError("fake-secret")))
    assert realtime.cli(["--audio", audio]) == 1
    assert "fake-secret" not in capsys.readouterr().err
    assert sessions[0].events[-1] == "close"


def test_cancel_stops_one_session(sessions, audio, monkeypatch):
    monkeypatch.setattr(Session, "commit", AsyncMock(side_effect=asyncio.CancelledError))
    interrupt = AsyncMock()
    monkeypatch.setattr(Session, "interrupt", interrupt, raising=False)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(realtime._run(realtime.parse_args(["--audio", audio])))
    interrupt.assert_awaited_once()
    assert sessions[0].events[-1] == "close"


def test_task_requires_no_audio_file_or_microphone(monkeypatch, sessions, tmp_path):
    path = tmp_path / "reference.png"
    Image.new("RGB", (80, 60)).save(path)
    monkeypatch.setattr(wave, "open", MagicMock(side_effect=AssertionError))
    assert realtime.cli(["--task", "图中有什么？", "--instructions", "精简", "--image", str(path)]) == 0
    assert "图中有什么？" in sessions[0].options["instructions"]
    assert "精简" in sessions[0].options["instructions"]
    assert sessions[0].options["tools"] == ()
    assert sessions[0].events == [3200, "JPEG", "commit", "close"]


@pytest.mark.parametrize("argv", [[], ["--task", "  "], ["--task", "hello", "--audio", "-"]])
def test_invalid_task_input(argv, sessions):
    with pytest.raises(SystemExit):
        realtime.cli(argv)
    assert not sessions
