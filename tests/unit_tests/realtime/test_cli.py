# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the command entry without uploading media or invoking the desktop."""

import asyncio
import base64
import io
import json
import wave
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from peer import Peer
from PIL import Image

from computer_use_agent.cli import realtime
from computer_use_agent.live.vision import window_frame
from computer_use_agent.realtime import DashScopeRealtime


@pytest.fixture
def audio(tmp_path):
    path = tmp_path / "test.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "none"))
        stream.writeframes(b"ab" * 1700)
    return str(path)


@pytest.fixture(scope="module")
def toolkit():
    # MCP binds its default stderr at import time. Per-test capsys streams close after each test.
    pytest.importorskip("openjiuwen")
    from computer_use_agent import ComputerUseToolkit

    return ComputerUseToolkit


@pytest.fixture
def peer(monkeypatch):
    client = Peer(monkeypatch)

    def answer():
        client.reply("response.text.delta", delta="answer")
        client.complete()

    client.on_request = answer
    return client


def audio_uploads(peer):
    return [base64.b64decode(e["audio"]) for e in peer.outgoing if "audio" in e]


def frames(peer):
    return [base64.b64decode(e["image"]) for e in peer.outgoing if "image" in e]


def test_observe_only_image_and_wav(audio, peer, tmp_path, capsys):
    path = tmp_path / "reference.png"
    Image.new("RGB", (80, 60)).save(path)
    assert realtime.cli(["--audio", audio, "--image", str(path), "--model", "demo"]) == 0
    assert capsys.readouterr().out == "answer\n"
    assert peer.connect.await_args.args[0].endswith("model=demo")
    assert not peer.outgoing[0]["session"].get("tools")
    assert [data for data in audio_uploads(peer) if any(data)] == [b"ab" * 1600, b"ab" * 100]
    (frame,) = frames(peer)
    assert Image.open(io.BytesIO(frame)).format == "JPEG"
    assert peer.closed and peer.requests.qsize() == 1


@pytest.mark.parametrize("typed", [False, True])
def test_window_sample_and_tool_scope(audio, monkeypatch, peer, capsys, typed, toolkit):
    import computer_use

    def frame(color):
        data = io.BytesIO()
        Image.new("RGB", (80, 60), color).save(data, format="PNG")
        return window_frame(data.getvalue(), realtime.monotonic(), 1, 2)

    def answer():
        if "id" not in peer.outputs():
            peer.complete(("computer_use", "id", {"code": "pass"}))
        else:
            fields = {"status": "completed", "message": "answer", "evidence": "FRAME: updated window"}
            peer.complete(("finish_task", "end", fields))

    source = SimpleNamespace(check_target=AsyncMock(), close=AsyncMock())
    initial, final = frame("red"), frame("blue")
    sampler = SimpleNamespace(interval=10, cursor=MagicMock(), sample=AsyncMock(side_effect=[initial, final]))
    monkeypatch.setattr(computer_use, "Computer", MagicMock())
    monkeypatch.setattr(realtime, "WindowSource", lambda *_args, **kwargs: source)
    monkeypatch.setattr(realtime, "FrameSampler", lambda src, rate: sampler)
    peer.on_request = answer

    async def call(self, name, inputs, *, before_dispatch):
        assert not self.config.allow_global_input
        assert self.connection._turn.get() is not None
        source.check_target.assert_awaited_once_with(initial)
        assert before_dispatch()
        return SimpleNamespace(data={"content": "done"}, success=True, error=None)

    monkeypatch.setattr(toolkit, "call", call)
    task = ["--task", "test task"] if typed else ["--audio", audio]
    assert realtime.cli([*task, "--app", "App", "--window", "Title", "--mode", "execute", "--metrics"]) == 0
    stats = json.loads(capsys.readouterr().err)
    assert stats["completed"] and stats["responses"] == 3 and stats["receipt_continuations"] == 1
    assert stats["outcome"] == "completed" and stats["corrections"] == 0
    assert stats["tool_calls"] == 1 and stats["frames_sent"] == 2
    assert stats["first_tool_ms"] >= 0 and stats["frame_ages_ms"][0] >= 0
    assert stats["input_tokens"] is None
    assert frames(peer) == [initial.jpeg, final.jpeg]
    assert peer.outputs()["id"] == {"content": "done", "success": True}
    assert peer.outputs()["end"]["success"] and peer.closed
    assert [data for data in audio_uploads(peer) if any(data)] == ([] if typed else [b"ab" * 1600, b"ab" * 100])


def test_pipe_pcm(monkeypatch, peer):
    monkeypatch.setattr(realtime.sys, "stdin", SimpleNamespace(isatty=lambda: False, buffer=io.BytesIO(bytes(120))))
    assert realtime.cli(["--audio", "-"]) == 0
    assert audio_uploads(peer) == [bytes(120)] and peer.closed


@pytest.mark.parametrize(
    "options", [["--window", "name"], ["--app", "app"], ["--allow-global-input"], ["--max-calls", "0"]]
)
def test_invalid_options_do_not_connect(audio, peer, options):
    with pytest.raises(SystemExit):
        realtime.cli(["--audio", audio, *options])
    peer.connect.assert_not_called()


def test_failure_redacts_credentials(peer, audio, monkeypatch, capsys):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "fake-secret")
    peer.on_request = lambda: peer.incoming.put_nowait(ValueError("fake-secret"))
    assert realtime.cli(["--audio", audio]) == 1
    assert "fake-secret" not in capsys.readouterr().err
    assert peer.closed


def test_cancel_stops_one_session(peer, audio):
    async def run():
        peer.on_request = None
        task = asyncio.create_task(realtime._run(realtime.parse_args(["--audio", audio])))
        await asyncio.wait_for(peer.requests.get(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert sum(e["type"] == "response.cancel" for e in peer.outgoing) == 1
    assert peer.closed


def test_task_requires_no_audio_file_or_microphone(monkeypatch, peer, tmp_path):
    path = tmp_path / "reference.png"
    Image.new("RGB", (80, 60)).save(path)
    monkeypatch.setattr(wave, "open", MagicMock(side_effect=AssertionError))
    assert realtime.cli(["--task", "图中有什么？", "--instructions", "精简", "--image", str(path)]) == 0
    options = peer.outgoing[0]["session"]
    assert "图中有什么？" in options["instructions"] and "精简" in options["instructions"]
    assert not options.get("tools")
    assert len(frames(peer)) == 1 and peer.closed


@pytest.mark.parametrize("argv", [[], ["--task", "  "], ["--task", "hello", "--audio", "-"]])
def test_invalid_task_input(argv, peer):
    with pytest.raises(SystemExit):
        realtime.cli(argv)
    peer.connect.assert_not_called()


def test_panel_audio_is_consumed_live_after_ready_without_stdin(monkeypatch, peer, capsys):
    events = []
    monkeypatch.setattr(realtime, "_audio", MagicMock(side_effect=AssertionError("Unexpected local audio access")))

    async def chunks():
        assert events == ["ready"]
        yield bytes(3200)
        async with asyncio.timeout(2):
            while not audio_uploads(peer):
                await asyncio.sleep(0)
        assert peer.requests.empty()
        yield bytes(480)

    def reply():
        peer.reply("response.text.delta", delta="早")
        peer.reply("response.text.delta", delta="安")
        peer.complete()

    peer.on_request = reply
    args = realtime.parse_args(["--audio", "-"])
    metrics = realtime.RealtimeMetrics()
    asyncio.run(realtime.run_turn(args, metrics, audio_chunks=chunks(), on_text=events.append, on_status=events.append))
    assert events == ["ready", "thinking", "responding", "早", "安"]
    assert audio_uploads(peer) == [bytes(3200), bytes(480)] and peer.closed
    assert metrics.responses == 1 and metrics.committed is not None
    assert not capsys.readouterr().out


def test_panel_empty_audio_closes_without_commit(peer):
    async def chunks():
        for chunk in ():
            yield chunk

    states = []
    args = realtime.parse_args(["--audio", "-"])
    metrics = realtime.RealtimeMetrics()
    with pytest.raises(ValueError, match="audio"):
        asyncio.run(realtime.run_turn(args, metrics, audio_chunks=chunks(), on_status=states.append))
    assert states == ["ready"] and metrics.committed is None
    assert peer.closed and peer.requests.empty()


def test_panel_cancellation_while_uploading_releases_the_audio_source(monkeypatch, peer):
    async def scenario():
        uploading = asyncio.Event()
        closed = asyncio.Event()

        async def chunks():
            try:
                yield bytes(3200)
                await asyncio.Event().wait()
            finally:
                closed.set()

        async def block(_session, _pcm):
            uploading.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(DashScopeRealtime, "push_audio", block)
        interrupt = AsyncMock()
        monkeypatch.setattr(DashScopeRealtime, "interrupt", interrupt)
        args = realtime.parse_args(["--audio", "-"])
        source = chunks()
        task = asyncio.create_task(realtime.run_turn(args, realtime.RealtimeMetrics(), audio_chunks=source))
        await asyncio.wait_for(uploading.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert closed.is_set() and peer.closed
        interrupt.assert_awaited_once()

    asyncio.run(scenario())


def test_panel_text_reports_each_dispatch_and_streams_only_deltas(monkeypatch, peer, capsys, toolkit):
    events = []
    dispatches = []

    async def call(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        dispatches.append(name)
        return SimpleNamespace(data={"content": "done"}, success=True, error=None)

    def response():
        if not peer.outputs():
            peer.reply("response.text.delta", delta="checking")
            peer.complete(*[("computer_use", key, {"code": "pass"}) for key in ("a", "b")])
        else:
            peer.reply("response.text.delta", delta="done")
            fields = {"status": "needs_input", "message": "Which item?"}
            peer.complete(("finish_task", "end", fields))

    monkeypatch.setattr(toolkit, "call", call)
    peer.on_request = response
    args = realtime.parse_args(["--task", "test", "--mode", "execute"])
    metrics = realtime.RealtimeMetrics()
    answer = asyncio.run(realtime.run_turn(args, metrics, on_text=events.append, on_status=events.append))
    assert answer == "Which item?" and metrics.outcome == "needs_input"
    assert events == [
        "ready",
        "thinking",
        "responding",
        "checking",
        "executing",
        "tool_finished",
        "executing",
        "tool_finished",
        "thinking",
        "responding",
        "done",
    ]
    assert len(dispatches) == len(metrics.actions) == 2
    assert not capsys.readouterr().out
