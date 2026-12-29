# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Long ordinary-mode snapshots must preserve every sample without inserting mixed speech."""

from unittest.mock import Mock

import pytest

np = pytest.importorskip("numpy")


@pytest.fixture
def selector(monkeypatch):
    from computer_use_agent.voice import speaker

    instance = speaker.SpeakerSelector.__new__(speaker.SpeakerSelector)
    instance.extractor = None
    instance.session = Mock()

    def separate(_, inputs):
        # Known signal in every sample, with arbitrary separator gain.
        block = inputs["mixture"]
        assert block.shape[1] <= 3 * speaker.RATE
        assert block.shape[1] % 16 == 0
        return [np.stack((block * 2, np.zeros_like(block)), axis=1)]

    instance.session.run.side_effect = separate
    monkeypatch.setattr(speaker, "monotonic", lambda: 0.0)
    return instance


@pytest.mark.parametrize("prior_samples", [0, 10_240])
def test_long_gap_never_returns_a_raw_prefix_or_drops_samples(selector, prior_samples):
    from computer_use_agent.voice.speaker import RATE, Selection

    count = 7 * RATE + 257
    active = np.full(count, 3000, dtype="<i2").tobytes()
    tail = bytes(2 * 111)
    previous = Selection(np.full(prior_samples, 6000, dtype="<i2").tobytes(), False) if prior_samples else None
    result = selector._select(active + tail, 0, count, previous, 0.320)
    assert result is not None
    assert len(result.pcm) == len(active) + len(tail)
    active_end = len(active)
    assert result.pcm[active_end:] == tail
    assert np.all(np.frombuffer(result.pcm[:active_end], dtype="<i2") > 3000)
    assert selector.session.run.call_count >= 3


@pytest.mark.parametrize(("cost", "calls"), [(0.321, 1), (0.110, 3)])
def test_window_catchup_stops_at_original_deadline(selector, monkeypatch, cost, calls):
    from computer_use_agent.voice import speaker

    run = selector.session.run
    monkeypatch.setattr(speaker, "monotonic", lambda: run.call_count * cost)
    pcm = b"\x20\x00" * (7 * speaker.RATE)
    assert selector._select(pcm, 0, len(pcm) // 2, None, 0.320) is None
    assert run.call_count == calls


def test_rolling_window_reuses_available_history_and_final_silence(selector):
    from computer_use_agent.voice.speaker import RATE, Selection

    prior = Selection(b"\x40\x00" * (4 * RATE), False)
    mixed = b"\x20\x00" * (4 * RATE + 5120)
    result = selector._select(mixed, 0, len(mixed) // 2, prior, 0.320)
    assert result is not None and result.pcm == b"\x40\x00" * (len(mixed) // 2)
    final = selector._select(mixed + bytes(38), 0, len(mixed) // 2, result, 0.320)
    assert final is not None and final.pcm == result.pcm + bytes(38)
    assert selector.session.run.call_count == 1


def test_late_interjection_preserves_the_existing_clean_lead_in(selector):
    from computer_use_agent.voice.speaker import RATE

    # The detector marks the overlap at 4 s. Selection backs up by the original
    # 300 ms plus 100 ms before blending the separated audio into the prefix.
    first = 4 * RATE
    clean_end = first - RATE * 4 // 10
    count = 8 * RATE
    pcm = b"\x20\x00" * count
    result = selector._select(pcm, first, count, None, 0.320)
    assert result is not None and len(result.pcm) == len(pcm)
    assert result.pcm[: 2 * clean_end] == pcm[: 2 * clean_end]
    first_byte = 2 * first
    assert result.pcm[first_byte:] == b"\x40\x00" * (count - first)
    assert selector.session.run.call_count == 2
