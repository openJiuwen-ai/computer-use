# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Deterministic harmonic signals exercise ordinary-mode overlap detection without models."""

import pytest

np = pytest.importorskip("numpy")


def _pcm(*pitches, ms=640):
    time = np.arange(16 * ms) / 16000
    signal = sum(np.sin(2 * np.pi * pitch * h * time) / h for pitch in pitches for h in range(1, 6))
    return (signal * 6800).astype("<i2").tobytes()


def test_single_pitch_and_changes_do_not_request_separation():
    from computer_use_agent.voice.overlap import OverlapDetector

    noise = np.random.default_rng(43).integers(-800, 800, 16000, dtype="<i2").tobytes()
    detector = OverlapDetector()
    for pcm in [bytes(640), _pcm(137), _pcm(219), _pcm(110, 220), noise]:
        assert not detector.feed(pcm)
    assert detector.start_sample is None and detector.last_sample is None


def test_broadband_noise_around_one_voiced_source_is_not_a_second_voice():
    from computer_use_agent.voice.overlap import OverlapDetector

    tone = np.frombuffer(_pcm(137, ms=2000), dtype="<i2")
    noise = np.random.default_rng(123).normal(0, 6800, len(tone))
    noisy = np.clip(tone + noise, -32768, 32767).astype("<i2").tobytes()
    assert not OverlapDetector().feed(noisy, final=True)


def test_loud_interjection_with_brief_pitch_evidence_does_not_require_a_full_vowel():
    from computer_use_agent.voice.overlap import OverlapDetector

    lead = (np.frombuffer(_pcm(137, ms=900), "<i2") * 0.4).astype("<i2").tobytes()
    loud = _pcm(137, ms=100)
    tail = _pcm(137, ms=120)
    for middle, expected in [(_pcm(137, ms=30), False), (_pcm(137, 219, ms=30), True)]:
        audio = lead + loud + middle + tail
        for packet in (640, 3200, len(audio)):
            detector = OverlapDetector()
            for offset in range(0, len(audio), packet):
                packet_end = offset + packet
                detector.feed(audio[offset:packet_end])
            assert (detector.start_sample is not None) == expected
            if expected:
                assert 0 < detector.start_sample < len(lead + loud) // 2 < detector.last_sample


@pytest.mark.parametrize("offset_ms", [0, 5, 10, 15])
def test_brief_overlap_triggers_before_first_preview_for_different_packet_phases(offset_ms):
    from computer_use_agent.voice.overlap import OverlapDetector

    first = np.frombuffer(_pcm(137), dtype="<i2")
    second = np.frombuffer(_pcm(219, ms=130), dtype="<i2")
    start = 16 * (200 + offset_ms)
    end = start + len(second)
    mixed = first.copy()
    mixed[start:end] += second // 2
    detector = OverlapDetector()
    for pos in range(0, len(mixed), 320):
        frame_end = pos + 320
        if detector.feed(mixed[pos:frame_end].tobytes()):
            break
    assert detector.start_sample == 0
    assert frame_end <= end + 320


@pytest.mark.parametrize("packet", [128, 640, 3200, 65536])
def test_simultaneous_onset_matches_unblocked_pcm_and_silence_does_not_extend_it(packet):
    from computer_use_agent.voice.overlap import OverlapDetector

    signal = bytes(320 * 10) + _pcm(137, 219, ms=430)
    expected = OverlapDetector()
    assert expected.feed(signal, final=True)
    detector = OverlapDetector()
    for start in range(0, len(signal), packet):
        packet_end = start + packet
        detector.feed(signal[start:packet_end])
    assert detector.start_sample == expected.start_sample == 0
    assert detector.last_sample == expected.last_sample
    assert 0 < detector.last_sample <= len(signal) // 2
    assert detector.feed(bytes(32000))
    end = detector.last_sample
    assert detector.feed(bytes(16000), final=True)
    assert detector.last_sample == end


def test_interjection_retains_clean_prefix_and_new_phrase_forgets_all_evidence():
    from computer_use_agent.voice.overlap import OverlapDetector

    detector = OverlapDetector()
    first = _pcm(137, ms=1400)
    assert not detector.feed(first)
    assert detector.feed(_pcm(137, 219, ms=310))
    assert 0 < detector.start_sample <= len(first) // 2 < detector.last_sample
    end = detector.last_sample
    assert detector.feed(_pcm(137, 219, ms=200))
    assert detector.last_sample > end
    detector.reset()
    assert detector.start_sample is None and detector.last_sample is None
    assert not detector.feed(_pcm(137, 219, ms=60))
    detector.reset()
    assert not detector.feed(_pcm(137, 219, ms=60), final=True)
    with pytest.raises(ValueError):
        detector.feed(b"x")
