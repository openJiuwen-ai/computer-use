# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise real panel frame boundaries with a deterministic offline recognizer."""

import base64
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize("failure", ["missing_helper", "lookup_error"])
def test_speaker_model_lookup_failure_keeps_ordinary_dictation(monkeypatch, failure):
    from computer_use_agent.cli import dictation
    from computer_use_agent.voice import model

    recognizer = Mock()
    recognizer.transcribe.return_value = "打开日历。"
    events = []
    monkeypatch.setattr(dictation, "LocalDictation", Mock(return_value=recognizer))
    monkeypatch.setattr(dictation, "send_event", events.append)
    if failure == "missing_helper":
        monkeypatch.delattr(model, "speaker_models")
    else:
        monkeypatch.setattr(model, "speaker_models", Mock(side_effect=RuntimeError("lookup failed")))

    models = dictation.load_recognizer()
    assert models.selector is None
    assert "仍可使用普通听写" in events[-1]["notice"]
    assert dictation.Decoder(models, 16000).feed(bytes(640), final=True) == "打开日历。"


@pytest.mark.parametrize("rate", [16000, 44100, 48000])
def test_partial_decodes_use_cumulative_audio_on_the_device_clock(rate):
    from computer_use_agent.cli.dictation import Decoder

    if rate != 16000:
        pytest.importorskip("numpy")
    model = Mock()
    model.transcribe.side_effect = ["打开。", "打开日历。", "打开日历。", "打开日历。"]
    decoder = Decoder(model, rate)
    frame = b"\x03\x00" * (rate // 50)
    results = []
    for i in range(1, 66):
        text = decoder.feed(frame)
        if text is not None:
            results.append((i, text))
    # A symmetric resampling filter needs a little right context. With 20 ms
    # device callbacks this is one packet, not a change of the ASR sample grid.
    lag = int(rate != 16000)
    assert results == [(32 + lag, "打开。"), (48 + lag, "打开日历。"), (64 + lag, "打开日历。")]
    assert decoder.feed(frame, final=True) == "打开日历。"
    assert [c.args for c in model.transcribe.call_args_list] == [
        (b"\x03\x00" * 320 * n, 16000) for n in (32, 48, 64, 66)
    ]
    assert decoder.feed(b"", final=True) == ""
    assert decoder.feed(frame) is None


def test_pause_forces_a_new_snapshot_and_cancel_discards_old_samples():
    from computer_use_agent.cli.dictation import Decoder
    from computer_use_agent.cli.mac_voice import recognize

    model = Mock()
    model.transcribe.side_effect = ["日记。", "日历。", "日历。", "继续。"]
    chunk = b"\x04\x00" * 3200
    pcm = base64.b64encode(chunk).decode()
    frames = [
        {"phrase": "old", "pcm": pcm, "pause": True},
        {"phrase": "old", "cancel": True},
        {"phrase": "a", "pcm": pcm},
        {"phrase": "a", "pcm": pcm, "pause": True},
        {"phrase": "a", "pcm": pcm, "pause": True},
        {"phrase": "a", "pcm": pcm, "final": True},
    ]
    assert [r["text"] for r in recognize(frames, Decoder(model, 16000))] == ["日记。", "日历。", "日历。", "继续。"]
    assert [c.args[0] for c in model.transcribe.call_args_list] == [chunk, chunk * 2, chunk * 3, chunk * 4]


def test_windows_short_pause_refreshes_the_actual_audio_before_final():
    from computer_use_agent.cli.dictation import Decoder
    from computer_use_agent.cli.windows_voice import Dictation

    model = Mock()
    model.transcribe.return_value = "打开日历。"
    events = []
    voice = Dictation(Decoder(model, 16000), events.append)
    for i in range(30):
        voice.accept(bytes(640), i < 10, i * 0.02)
    assert [len(c.args[0]) for c in model.transcribe.call_args_list] == [20 * 640, 30 * 640]
    assert [e["final"] for e in events if e["type"] == "transcript"] == [False, False]
    voice.finish()
    assert events[-1]["final"] and events[-1]["text"] == "打开日历。"


def test_mac_and_windows_take_identical_snapshots_despite_different_audio_block_sizes():
    from computer_use_agent.cli.dictation import Decoder
    from computer_use_agent.cli.mac_voice import recognize
    from computer_use_agent.cli.windows_voice import Dictation

    frames = [bytes([i, 0]) * 320 for i in range(100)]
    mac_model, windows_model = Mock(), Mock()
    for model in (mac_model, windows_model):
        model.transcribe.side_effect = lambda data, rate: f"预览{len(data)}"
    messages = []
    for start in range(0, len(frames), 5):
        end = start + 5
        mac_block = b"".join(frames[start:end])
        messages.append({"phrase": "m", "pcm": base64.b64encode(mac_block).decode()})
    messages.append({"phrase": "m", "final": True})
    mac = list(recognize(messages, Decoder(mac_model, 16000)))
    windows = []
    voice = Dictation(Decoder(windows_model, 16000), windows.append)
    for i, frame in enumerate(frames):
        voice.accept(frame, True, i * 0.02)
    voice.finish()
    assert mac_model.transcribe.call_args_list == windows_model.transcribe.call_args_list
    assert [(e["text"], e["final"]) for e in windows if "text" in e] == [(e["text"], e["final"]) for e in mac]
    assert [e["text"] for e in mac] == [f"预览{n * 32}" for n in (640, 960, 1280, 1600, 1920, 2000)]


def test_slow_decode_does_not_build_a_queue_of_obsolete_pause_requests(monkeypatch):
    from computer_use_agent.cli import dictation

    model = Mock()
    model.transcribe.side_effect = ["初稿", "终稿"]
    monkeypatch.setattr(dictation.time, "monotonic", Mock(side_effect=[0, 0.8]))
    decoder = dictation.Decoder(model, 16000)
    assert decoder.feed(bytes(20480)) == "初稿"
    assert not decoder.feed(bytes(6400), pause=True)
    assert not decoder.feed(bytes(6400), pause=True)
    assert decoder.feed(bytes(640), final=True) == "终稿"
    assert len(model.transcribe.call_args.args[0]) == 33920
