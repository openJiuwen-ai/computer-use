# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise Windows local dictation without network, microphones or model downloads."""

import importlib.util
import io
import json
import struct
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from computer_use_agent.cli import desktop_build


@pytest.mark.parametrize("encoding", ["cp1252", "gbk"])
def test_voice_events_survive_windows_pipe_encoding(monkeypatch, encoding):
    from computer_use_agent.cli import dictation

    pipe = io.BytesIO()
    output = io.TextIOWrapper(pipe, encoding=encoding, newline="\r\n")
    monkeypatch.setattr(dictation, "sys", SimpleNamespace(stdout=output))
    events = [
        {"type": "transcript", "text": "打开飞书日历", "final": True},
        {"type": "failure", "error": "未听清，请重试。"},
    ]
    for event in events:
        dictation.send_event(event)
    assert [json.loads(line) for line in pipe.getvalue().decode("utf-8").splitlines()] == events


@pytest.mark.parametrize("dependency", ["numpy", "sherpa_onnx"])
def test_missing_dependency_reports_model_error_before_any_mic_command(monkeypatch, dependency):
    from computer_use_agent.cli import windows_voice as voice

    messages = []
    failure = Mock(side_effect=ImportError("private path"))
    if dependency == "numpy":
        monkeypatch.setattr(voice, "import_module", failure)
        monkeypatch.setattr(voice, "send_event", messages.append)
        monkeypatch.setattr(sys, "stdin", io.StringIO())
        voice.main()
    else:
        monkeypatch.setattr(voice, "load_recognizer", failure)
        worker = voice.Worker(messages.append)
        worker.stopped.set()
        worker.run()
    assert messages == [{"type": "voice_model", "downloading": False, "error": voice._COMPONENT_ERROR}]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows stdin and native module initialization")
def test_worker_reports_ready_while_command_pipe_stays_open():
    """Do not close stdin to unblock loading NumPy. The live panel keeps it open for the entire capture."""
    if not all(importlib.util.find_spec(name) for name in ("numpy", "webrtcvad")):
        pytest.skip("requires the Windows live extra")
    script = """
from types import SimpleNamespace
from computer_use_agent.cli import windows_voice as voice

def microphone(callback):
    timing = SimpleNamespace(currentTime=0, inputBufferAdcTime=0)
    callback(bytes(640), 320, timing, SimpleNamespace(input_overflow=False))
    return SimpleNamespace(samplerate=16000, channels=1, close=lambda: None)

voice.load_recognizer = lambda: SimpleNamespace(create_stream=object)
voice.open_microphone = microphone
voice.main()
"""
    with (
        ThreadPoolExecutor(max_workers=1) as reader,
        subprocess.Popen(
            [sys.executable, "-u", "-X", "utf8", "-c", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as process,
    ):
        try:
            process.stdin.write(b'{"action":"listen","capture":"test"}\n')
            process.stdin.flush()
            line = reader.submit(process.stdout.readline).result(timeout=8)
            assert json.loads(line) == {"type": "ready", "capture": "test"}
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
        assert process.returncode == 0


def test_windows_voice_uses_the_installed_interpreter(monkeypatch):
    monkeypatch.setattr(desktop_build, "_prepare", lambda: ("desktop", "electron"))
    monkeypatch.setattr(sys, "platform", "win32")
    command = desktop_build.desktop_command()
    assert command[-2:] == ["--native", sys.executable]


def test_voice_dependencies_belong_to_the_windows_panel():
    project = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = project["optional-dependencies"]
    assert "openjiuwen-computeruse[agent,desktop]" in extras["live"]
    for package in ("sherpa-onnx", "sounddevice", "webrtcvad-wheels", "numpy", "onnxruntime"):
        assert any(item.startswith(package) and "win32" in item for item in extras["desktop"])
        assert not any(item.startswith(package) for item in project["dependencies"])


def test_offline_import_is_verified_reusable_and_repairable(tmp_path, monkeypatch, sensevoice_probe):
    from computer_use_agent.voice import model

    src = tmp_path / "本地模型"
    src.mkdir()
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(model, "voice_dir", lambda: cache)
    weights = src / "model.onnx"
    weights.write_bytes(b"custom model")
    tokens = src / "tokens.txt"
    tokens.write_bytes(b"bad")
    with pytest.raises(ValueError, match="校验"):
        model.import_sensevoice(src)
    assert not model.imported_sensevoice_dir().exists()
    tokens.write_bytes(b"custom tokens")
    root = model.import_sensevoice(src)
    weights.unlink()
    assert model.import_sensevoice(src) == root
    tokens.write_bytes(b"tokens.txt")
    with pytest.raises(ValueError, match="校验"):
        model.import_sensevoice(src)
    assert (root / tokens.name).read_bytes() == b"custom tokens"
    tokens.write_bytes(b"custom tokens")
    (root / tokens.name).write_bytes(b"bad")
    model.import_sensevoice(src)
    assert (root / tokens.name).read_bytes() == b"custom tokens"
    assert (root / weights.name).read_bytes() == b"custom model"
    assert model.ensure_sensevoice() == (root / weights.name, root / tokens.name)


class Decoder:
    rate = 16_000
    end_sample = 0
    progress_sample = timeout = turn_end = None
    reset_hypothesis = failed = False

    def __init__(self):
        self.audio = []
        self.frames = 0

    def feed(self, audio, *, final=False, pause=False):
        self.audio.append(audio)
        if final:
            self.frames = 0
            return "打开浏览器"
        self.frames += 1
        return "打开" if self.frames <= 2 else None


def phrase():
    from computer_use_agent.cli.windows_voice import Dictation

    events = []
    decoder = Decoder()
    return Dictation(decoder, events.append), events, decoder


def test_continuous_dictation_retains_onset_and_submits_once_after_pause():
    voice, events, decoder = phrase()
    for i in range(10):
        voice.accept(b"lead", False, i * 0.02)
    for i in range(10, 20):
        voice.accept(b"speech", True, i * 0.02)
    for i in range(20, 70):
        voice.accept(b"quiet", False, i * 0.02)
    assert [event["type"] for event in events] == ["activity", "transcript", "transcript", "pause", "pause"]
    assert not any(event.get("final") for event in events)
    assert b"lead" in b"".join(decoder.audio)
    for i in range(70, 100):
        voice.accept(b"quiet", False, i * 0.02)
    voice.finish()
    assert [event["text"] for event in events if event.get("final")] == ["打开浏览器"]
    for i in range(100, 110):
        voice.accept(b"more", True, i * 0.02)
    voice.finish()
    assert sum(bool(e.get("final")) for e in events) == 2


def test_follow_up_uses_capture_time_even_if_first_text_arrives_late():
    voice, events, _ = phrase()
    voice.deadline = 5
    for i in range(12):
        voice.accept(b"speech", True, 4.98 + i * 0.02)
    voice.finish()
    assert events[-1]["final"] and not any(e["type"] == "expired" for e in events)


def test_late_onset_cannot_start_a_task():
    voice, events, _ = phrase()
    voice.deadline = 5
    for i in range(12):
        voice.accept(b"late", True, 5 + i * 0.02)
    voice.finish()
    assert events == [{"type": "expired"}]


@pytest.fixture
def listening_worker(monkeypatch):
    from computer_use_agent.cli import windows_voice as voice

    pytest.importorskip("numpy")
    vad = Mock()
    monkeypatch.setitem(sys.modules, "webrtcvad", SimpleNamespace(Vad=lambda mode: vad))
    device = SimpleNamespace(samplerate=16000, channels=1, close=Mock())
    monkeypatch.setattr(voice, "open_microphone", lambda callback: device)
    monkeypatch.setattr(voice, "Decoder", lambda model, rate: Decoder())
    events = []
    worker = voice.Worker(events.append)
    worker.recognizer = object()
    worker.command({"action": "listen", "capture": "test"})
    worker.step()

    def feed(level, count, *, speech=True):
        block = struct.pack("<hh", level, -level) * 160
        vad.is_speech.return_value = speech
        for _ in range(count):
            worker.capture_block("test", block, vad.is_speech.call_count * 0.02)
            worker.step()
        return block

    return worker, events, feed


def test_distant_speech_does_not_start_dictation_or_extend_follow_up(listening_worker):
    worker, events, feed = listening_worker
    worker.voice.deadline = 0.5
    feed(120, 50)
    assert [event["type"] for event in events] == ["ready", "expired"]
    assert not worker.voice.decoder.audio


def test_quiet_room_requires_minus_36_dbfs_to_start_dictation(listening_worker):
    _, events, feed = listening_worker
    feed(412, 12)  # -38 dBFS
    assert [event["type"] for event in events] == ["ready"]
    feed(654, 3)  # -34 dBFS
    assert [event["type"] for event in events].count("activity") == 1


def test_room_noise_raises_onset_only_and_soft_syllables_survive(listening_worker):
    worker, events, feed = listening_worker
    feed(300, 50, speech=False)
    feed(654, 10)
    assert [event["type"] for event in events] == ["ready"]
    lead = feed(180, 3)
    near = feed(1800, 3)
    assert [event["type"] for event in events].count("activity") == 1
    tail = feed(100, 60)
    assert not any(event["type"] == "pause" or event.get("final") for event in events)
    assert b"".join(worker.voice.decoder.audio).endswith(lead * 3 + near * 3 + tail * 60)
    feed(0, 55, speech=False)
    assert sum(bool(event.get("final")) for event in events) == 1


def test_isolated_peak_does_not_start_speech_or_raise_the_quiet_room_threshold(listening_worker):
    _, events, feed = listening_worker
    feed(0, 20, speech=False)
    feed(12000, 1)
    feed(100, 10)
    assert [event["type"] for event in events] == ["ready"]
    feed(654, 3)
    assert any(event["type"] == "activity" for event in events)


def test_short_stressed_vowel_keeps_first_word_before_a_softer_frame(listening_worker):
    worker, events, feed = listening_worker
    lead = feed(120, 4)
    vowel = feed(620, 2)
    soft = feed(220, 1)
    assert any(event["type"] == "activity" for event in events)
    assert worker.voice.decoder.audio == [lead * 4 + vowel * 2 + soft]


def test_worker_closes_on_mute_and_drops_old_audio(monkeypatch):
    from computer_use_agent.cli import windows_voice as voice

    class Microphone:
        samplerate = 16000
        channels = 1
        closed = False

        def close(self):
            self.closed = True

    devices = []

    def open_device(callback):
        device = Microphone()
        devices.append(device)
        return device

    monkeypatch.setattr(voice, "open_microphone", open_device)
    monkeypatch.setattr(voice, "load_recognizer", object)
    monkeypatch.setattr(voice, "detector", lambda rate: lambda audio, *, check_level: True)
    monkeypatch.setattr(voice, "Decoder", lambda model, rate: Decoder())
    events = []
    worker = voice.Worker(events.append)
    worker.warm()
    assert not devices
    worker.command({"action": "listen", "capture": "one"})
    worker.step()
    assert not [e for e in events if e["type"] == "ready"]
    worker.capture_block("one", b"frame", 1.0)
    worker.step()
    assert events[-1] == {"type": "ready", "capture": "one"}
    worker.command({"action": "mute", "capture": "one"})
    worker.step()
    assert devices[0].closed
    worker.command({"action": "listen", "capture": "two"})
    worker.step()
    for i in range(5):
        worker.capture_block("one", b"speech", 2.0 + i * 0.02)
        worker.step()
    assert not [e for e in events if e["type"] == "transcript"]
    worker.close()
    assert devices[1].closed


def test_mute_during_warmup_never_opens_device(monkeypatch):
    from computer_use_agent.cli import windows_voice as voice

    worker = voice.Worker(lambda event: None)
    monkeypatch.setattr(voice, "open_microphone", lambda callback: pytest.fail("opened after cancellation"))
    worker.command({"action": "listen", "capture": "one"})
    worker.command({"action": "mute", "capture": "one"})
    worker.step()
    worker.step()


def test_capture_failure_does_not_leak_details_and_can_retry(monkeypatch):
    from computer_use_agent.cli import windows_voice as voice

    def denied(callback):
        raise OSError("private device name")

    monkeypatch.setattr(voice, "open_microphone", denied)
    monkeypatch.setattr(voice, "load_recognizer", object)
    events = []
    worker = voice.Worker(events.append)
    for capture in ("one", "two"):
        worker.command({"action": "listen", "capture": capture})
        worker.step()
        assert events[-1]["type"] == "failure" and events[-1]["capture"] == capture
        assert "麦克风" in events[-1]["error"] and "private" not in str(events)


def test_unavailable_default_input_reports_windows_permission_guidance(monkeypatch):
    from computer_use_agent.cli import windows_voice as voice

    class DeviceError(Exception):
        pass

    def no_device(kind):
        raise DeviceError("private device")

    driver = SimpleNamespace(query_devices=no_device, PortAudioError=DeviceError)
    monkeypatch.setitem(sys.modules, "sounddevice", driver)
    monkeypatch.setattr(voice, "load_recognizer", object)
    events = []
    worker = voice.Worker(events.append)
    worker.command({"action": "listen", "capture": "test"})
    worker.step()
    assert "隐私设置" in events[-1]["error"]


def test_speech_activity_and_final_share_a_phrase_id():
    voice, events, _ = phrase()
    for i in range(5):
        voice.accept(b"voice", True, i * 0.02)
    voice.finish()
    assert [event["utterance"] for event in events] == ["1"] * 4


@pytest.mark.parametrize(
    ("second_frames", "preview"), [(28, False), (36, True)], ids=["turn-on-drain", "turn-on-preview"]
)
def test_speaker_change_finishes_each_utterance_once_on_the_same_audio_clock(monkeypatch, second_frames, preview):
    from computer_use_agent.cli import windows_voice as voice

    device = SimpleNamespace(channels=1, samplerate=16000, close=Mock())
    monkeypatch.setattr(voice, "open_microphone", lambda callback: device)
    monkeypatch.setattr(voice, "detector", lambda rate: lambda audio, *, check_level: any(audio))
    events = []
    worker = voice.Worker(events.append)
    asr = Mock()
    asr.transcribe.side_effect = lambda pcm, rate: "取消" if pcm[0] == 1 else "保存"
    worker.recognizer = asr
    worker.command({"action": "listen", "capture": "a"})
    worker.step()
    # Keep the real Decoder and its pause/turn timing, substituting only the speaker comparison.
    worker.voice.decoder.selector = SimpleNamespace(different_voice=lambda left, right: True)
    first, second = b"\x01\x00" * 320, b"\x02\x00" * 320
    frames = [first] * 20 + [bytes(640)] * 10 + [second] * second_frames
    for i, frame in enumerate(frames):
        worker.capture_block("a", frame, i * 0.02)
        worker.step()
    # 560 ms is enough to compare voices at drain. At 720 ms the second preview already did so.
    assert any(e.get("final") for e in events) is preview
    if preview:
        assert events[-1] == {
            "type": "transcript",
            "capture": "a",
            "utterance": "2",
            "text": "保存",
            "endSample": (30 + 32) * 320,
            "final": False,
        }
    worker.command({"action": "drain", "capture": "a"})
    worker.step()
    assert [
        (e["type"], e.get("utterance"), e.get("text"), e.get("endSample"))
        for e in events
        if e["type"] in ("activity", "drained") or e.get("final")
    ] == [
        ("activity", "1", None, None),
        ("transcript", "1", "取消", 30 * 320),
        ("activity", "2", None, None),
        ("transcript", "2", "保存", len(frames) * 320),
        ("drained", None, None, None),
    ]
    assert all(e["capture"] == "a" for e in events)
    asr.transcribe.assert_called_with(second * second_frames, 16000)
    device.close.assert_called_once()


def test_microphone_falls_back_to_device_format_and_keeps_started_handle(monkeypatch):
    from computer_use_agent.cli.windows_voice import open_microphone

    class DeviceError(Exception):
        pass

    class Input:
        def __init__(self, **options):
            if options["samplerate"] != 44100 or options["channels"] != 2:
                raise DeviceError
            self.blocksize = options["blocksize"]
            self.started = False

        def start(self):
            self.started = True

    driver = SimpleNamespace(
        query_devices=lambda kind: {"max_input_channels": 2, "default_samplerate": 44100},
        PortAudioError=DeviceError,
        RawInputStream=Input,
    )
    monkeypatch.setitem(sys.modules, "sounddevice", driver)
    device = open_microphone(lambda *args: None)
    assert device.started and device.blocksize == 882


def test_native_callback_failure_closes_device_and_notifies_panel(monkeypatch):
    from computer_use_agent.cli import windows_voice as voice

    class NativeError(Exception):
        pass

    events = []
    worker = voice.Worker(events.append)
    worker.requested = worker.capture = "one"
    monkeypatch.setattr(worker, "warm", lambda: None)

    def fail_step():
        raise NativeError("driver internals")

    monkeypatch.setattr(worker, "step", fail_step)
    with pytest.raises(NativeError):
        worker.run()
    assert events[-1]["type"] == "failure" and events[-1]["capture"] == "one"
    assert "driver internals" not in str(events) and not worker.capture


def test_short_pauses_and_equal_decoder_steps_are_visible_before_final():
    voice, events, _ = phrase()
    for i in range(26):
        voice.accept(b"audio", i < 5 or i == 25, i * 0.02)
    assert [event["quietMs"] for event in events if event["type"] == "pause"] == [200, 400, 0]
    assert len([event for event in events if event.get("text") == "打开"]) >= 2
    assert all(not event.get("final") and event["utterance"] == "1" for event in events)


def test_worker_drains_queued_audio_before_reopen(monkeypatch):
    from computer_use_agent.cli import windows_voice as voice

    devices = []

    def open_mock(callback):
        device = SimpleNamespace(channels=1, samplerate=16000, close=Mock())
        devices.append(device)
        return device

    monkeypatch.setattr(voice, "load_recognizer", object)
    monkeypatch.setattr(voice, "open_microphone", open_mock)
    monkeypatch.setattr(voice, "detector", lambda rate: lambda audio, *, check_level: True)
    monkeypatch.setattr(voice, "Decoder", lambda model, rate: Decoder())
    events = []
    worker = voice.Worker(events.append)
    worker.command({"action": "listen", "capture": "a"})
    worker.step()
    for i in range(4):
        worker.capture_block("a", b"voice", i * 0.02)
    worker.command({"action": "drain", "capture": "a"})
    worker.command({"action": "listen", "capture": "b"})
    worker.capture_block("a", b"late", 0.1)
    worker.capture_block("b", b"new", 0.2)
    for _ in range(8):
        worker.step()
    assert [(e["type"], e["capture"]) for e in events[-3:]] == [("transcript", "a"), ("drained", "a"), ("ready", "b")]
    assert events[-3]["final"] and events[-3]["text"] == "打开浏览器"
    devices[0].close.assert_called_once()
    assert worker.capture == "b"
    worker.close()
