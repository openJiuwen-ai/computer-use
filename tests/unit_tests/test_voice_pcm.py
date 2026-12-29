# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Capture-independent framing, resampling and sample positions for ordinary dictation."""

import struct
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


def test_mono_frame_boundaries_preserve_the_partial_mac_tap_exactly_once():
    from computer_use_agent.voice.pcm import PCMFrames

    frames = PCMFrames(16000)
    block = struct.pack("<1600h", *range(1600))
    packets = frames.feed(block)
    assert [len(packet) for packet in packets] == [640] * 5
    assert b"".join(packets) == block
    tail = struct.pack("<375h", *range(375))
    assert frames.feed(tail) == [tail[:640]]
    assert frames.feed(b"", final=True) == [tail[640:]]
    assert frames.feed(b"", final=True) == []
    assert frames.feed(tail[:110]) == []
    frames.reset()
    assert frames.feed(block[:64], final=True) == [block[:64]]


@pytest.mark.parametrize("rate", [8000, 16000, 22050, 32000, 44100, 48000, 96000])
def test_device_rate_conversion_is_independent_of_chunking_and_resets(rate):
    from computer_use_agent.voice.pcm import PCMFrames

    np = pytest.importorskip("numpy")
    size = rate + 113
    samples = np.random.default_rng(140).integers(-32768, 32768, size, dtype="<i2")
    stream = PCMFrames(rate)
    joined = stream.feed(samples.tobytes(), final=True)
    assert all(len(packet) == 640 for packet in joined[:-1])
    # On a tie, carry the half sample into the last frame instead of rounding to even.
    assert sum(map(len, joined)) == 2 * int(size * 16000 / rate + 0.5)
    packets = []
    start = 0
    for n in [1, 4, 7, 382, 16, rate // 50, 5, 11] * 60:
        end = start + n
        if end > size:
            break
        packets.extend(stream.feed(samples[start:end].tobytes()))
        start = end
    assert packets and all(len(packet) == 640 for packet in packets)
    packets.extend(stream.feed(samples[start:].tobytes(), final=True))
    assert packets == joined
    stream.feed(samples[:100].tobytes())
    stream.reset()
    assert b"".join(stream.feed(bytes(2 * rate), final=True)) == bytes(32000)


@pytest.mark.parametrize("rate", [44100, 48000])
def test_downsampling_retains_voice_frequencies_and_filters_out_aliases(rate):
    from computer_use_agent.voice.pcm import PCMFrames

    np = pytest.importorskip("numpy")
    t = np.arange(rate) / rate
    pcm = (10000 * (np.sin(t * 2 * np.pi * 1250) + np.sin(t * 2 * np.pi * 12000))).astype("<i2")
    frames = PCMFrames(rate)
    data = b"".join(frames.feed(pcm.tobytes(), final=True))
    target = 10000 * np.sin(np.arange(16000) * 2 * np.pi * 1250 / 16000)
    delta = np.frombuffer(data, dtype="<i2") - target
    assert np.max(abs(delta[64:-64])) < 50


def test_windows_progress_uses_the_consumed_prefix_and_pause_uses_the_device_clock():
    from computer_use_agent.cli.windows_voice import Dictation

    events = []
    decoder = SimpleNamespace(
        rate=44100,
        end_sample=0,
        progress_sample=None,
        turn_end=None,
        reset_hypothesis=False,
        feed=Mock(return_value=None),
    )
    voice = Dictation(decoder, events.append)
    audio = bytes(882 * 2)
    for i in range(10):
        voice.accept(audio, False, i * 0.02)
    decoder.end_sample = 3520
    decoder.feed.return_value = "打开"
    for i in range(10, 13):
        voice.accept(audio, True, i * 0.02)
    decoder.feed.assert_called_once_with(audio * 12, pause=False)
    assert events[-1]["endSample"] == 3520
    decoder.feed.return_value = None
    for i in range(13, 22):
        voice.accept(audio, False, i * 0.02)
    decoder.progress_sample = 6720
    voice.accept(audio, False, 0.44)
    assert events[-2:] == [
        {"type": "pause", "utterance": "1", "quietMs": 200, "endSample": 7040},
        {"type": "progress", "utterance": "1", "endSample": 6720},
    ]
    decoder.progress_sample = None
    decoder.end_sample = 7040
    decoder.feed.return_value = "打开文档。"
    voice.finish()
    assert events[-1]["endSample"] == 7040 and events[-1]["final"]
    decoder.feed.return_value = None
    for i in range(13):
        voice.accept(audio, i < 3, 0.46 + i * 0.02)
    assert events[-1] == {"type": "pause", "utterance": "2", "quietMs": 200, "endSample": 4160}
