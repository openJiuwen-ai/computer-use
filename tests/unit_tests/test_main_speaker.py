# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Regressions for selecting a single speaker before an actionable snapshot."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest


def test_conflicting_commands_reach_mac_as_one_track_before_any_preview():
    from computer_use_agent.cli.dictation import Decoder

    target, other = b"\x20\x00", b"\x10\x00"
    mixed = b"\x30\x00" * 10240
    asr = Mock()
    asr.transcribe.side_effect = lambda pcm, rate: "取消。" if pcm == target * (len(pcm) // 2) else "把文件保存到桌面。"
    dec = Decoder(asr, 16000)
    dec.detector = SimpleNamespace(feed=lambda *a, **kw: True, reset=lambda: None, start_sample=0, last_sample=10240)
    dec.selector = Mock()
    dec.selector.select.side_effect = lambda audio, *a, **kw: SimpleNamespace(
        pcm=target * (len(audio) // 2), uncertain=False
    )
    assert dec.feed(mixed) == "取消。"
    assert dec.feed(mixed[:10240]) == "取消。"
    assert dec.feed(b"", final=True) == "取消。"
    assert all(other not in call.args[0] and call.args[1] == 16000 for call in asr.transcribe.call_args_list)


def test_active_level_recovers_real_gain_and_tracks_permutation():
    np = pytest.importorskip("numpy")
    from computer_use_agent.voice.speaker import choose_track

    t = np.arange(16000) / 16000
    target, other = np.sin(2 * np.pi * 225 * t), np.sin(2 * np.pi * 317 * t)
    # Arbitrary output scales and polarity cannot be compared directly.
    choice, uncertain = choose_track(target + 0.4 * other, np.stack([other * 4, -target / 3]))
    assert not uncertain and np.corrcoef(choice, target)[0, 1] > 0.99
    choice, uncertain = choose_track(target + 2 * other, np.stack([-target, other]), reference=target[:8000])
    assert not uncertain and np.corrcoef(choice, target)[0, 1] > 0.99
    _, uncertain = choose_track(target + other, np.stack([target, other]))
    assert uncertain


def test_decoder_uses_fixed_rate_and_flushes_short_packet():
    pytest.importorskip("numpy")
    from computer_use_agent.cli.dictation import Decoder

    asr = Mock()
    dec = Decoder(asr, 44100)
    dec.feed(bytes(44100 * 2))
    dec.feed(bytes(882), final=True)
    assert [(len(c.args[0]) // 2, c.args[1]) for c in asr.transcribe.call_args_list] == [(10240, 16000), (16160, 16000)]


@pytest.fixture
def tied(monkeypatch):
    from computer_use_agent.cli import dictation

    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(dictation, "time", SimpleNamespace(monotonic=lambda: clock.now))
    asr = Mock()
    asr.transcribe.side_effect = lambda pcm, rate: "取消。"
    dec = dictation.Decoder(asr, 16000)
    dec.detector = SimpleNamespace(feed=lambda *a, **kw: True, reset=lambda: None, start_sample=0, last_sample=10240)
    dec.selector = Mock()
    dec.selector.select.side_effect = lambda pcm, *a: SimpleNamespace(pcm=b"\x20\x00" * (len(pcm) // 2), uncertain=True)
    return dec, clock


@pytest.mark.parametrize("ms", [100, 319, 321])
def test_selection_reuses_first_deadline_and_original_snapshot(tied, ms):
    decoder, clock = tied
    assert decoder.feed(bytes(20480)) is None
    assert decoder.timeout == 0.320
    clock.now = ms / 1000
    assert decoder.feed(bytes(3200)) == "取消。"
    assert decoder.timeout is None
    assert decoder.end_sample == 10240
    assert decoder.selector.select.call_count == (1 if ms > 320 else 2)
    assert all(call.args[-1] == 0.320 for call in decoder.selector.select.call_args_list)
    assert decoder.feed(bytes(7040)) == "取消。"
    assert decoder.end_sample == 15360
    assert [len(c.args[0]) for c in decoder.recognizer.transcribe.call_args_list] == [20480, 30720]


def test_expiry_precedes_a_later_pause_and_does_not_require_more_input(tied):
    decoder, clock = tied
    decoder.feed(bytes(20480))
    clock.now = 0.321
    assert decoder.feed(bytes(6400), pause=True) == "取消。"
    assert decoder.end_sample == 10240
    assert decoder.timeout == 0
    assert decoder.feed(b"") == "取消。"
    assert decoder.end_sample == 13440
    assert decoder.timeout is None


def test_mac_idle_timer_and_cancel_never_release_another_phrase(tied):
    import base64

    from computer_use_agent.cli.mac_voice import recognize

    decoder, clock = tied
    raw = base64.b64encode(bytes(20480)).decode()

    def messages():
        yield {"phrase": "old", "pcm": raw}
        yield {"phrase": "old", "cancel": True}
        yield None
        yield {"phrase": "new", "pcm": raw}
        clock.now += 0.320
        yield None
        yield {"phrase": "new", "final": True}
        yield None

    result = list(recognize(messages(), decoder))
    assert [(x["phrase"], x["final"], x["text"]) for x in result] == [("new", False, "取消。"), ("new", True, "取消。")]


def test_failed_separator_never_falls_through_to_mixed_audio(tied):
    decoder, _ = tied
    decoder.selector.select.side_effect = None
    decoder.selector.select.return_value = None
    assert decoder.feed(bytes(20480)) is None
    assert decoder.feed(bytes(640), final=True) == ""
    assert decoder.failed
    decoder.recognizer.transcribe.assert_not_called()
    decoder.detector.start_sample = None
    assert decoder.feed(bytes(640), final=True) == "取消。"
    assert not decoder.failed


def test_failed_selection_is_distinct_from_an_empty_final_on_both_platforms(tied):
    import base64

    from computer_use_agent.cli.dictation import SELECTION_ERROR
    from computer_use_agent.cli.mac_voice import recognize
    from computer_use_agent.cli.windows_voice import Dictation

    decoder, _ = tied
    decoder.selector.select.side_effect = None
    decoder.selector.select.return_value = None
    pcm = bytes(20480)
    frames = [{"phrase": "1", "pcm": base64.b64encode(pcm).decode()}, {"phrase": "1", "final": True}]
    assert list(recognize(frames, decoder)) == [{"phrase": "1", "skipped": SELECTION_ERROR, "selectionFailed": True}]

    events = []
    voice = Dictation(decoder, events.append)
    for i in range(32):
        voice.accept(bytes(640), True, i * 0.02)
    voice.finish()
    assert events[-1] == {"type": "skipped", "utterance": "1", "error": SELECTION_ERROR, "selectionFailed": True}
    decoder.recognizer.transcribe.assert_not_called()


def test_early_finish_has_one_final_and_never_restores_a_stale_choice(tied):
    decoder, clock = tied
    decoder.feed(bytes(20480))
    clock.now = 0.05
    assert decoder.feed(bytes(300), final=True) == "取消。"
    assert decoder.timeout is None and decoder.end_sample == 10390
    assert decoder.recognizer.transcribe.call_count == 1
    assert decoder.feed(b"") is None


@pytest.mark.parametrize("changed", [True, False])
def test_change_of_voice_after_short_pause_splits_only_confirmed_turns(changed):
    from computer_use_agent.cli.dictation import Decoder

    dec = Decoder(Mock(), 16000)
    dec.recognizer.transcribe.side_effect = lambda pcm, rate: (
        "甲乙" if len(pcm) > 32000 else ("甲" if pcm[0] == 1 else "乙")
    )
    dec.selector = SimpleNamespace(different_voice=lambda a, b: changed)
    assert dec.feed(b"\x01\x00" * 16000, pause=True) == "甲"
    assert dec.feed(b"\x02\x00" * 9000, final=True) == ("乙" if changed else "甲乙")
    assert dec.turn_end == ((16000, "甲") if changed else None)
    assert dec.end_sample == 25000
    dec.feed(b"")
    assert dec.turn_end is None


def test_new_utterance_can_pause_earlier_than_last_final():
    from computer_use_agent.cli.dictation import Decoder

    asr = Mock()
    asr.transcribe.return_value = "停。"
    decoder = Decoder(asr, 16000)
    decoder.feed(bytes(64000), final=True)
    assert decoder.end_sample == 32000
    assert decoder.feed(bytes(12800), pause=True) == "停。"
    assert decoder.end_sample == 6400


def test_combined_first_packet_already_contains_context(tied):
    dec, _ = tied
    dec.feed(bytes(25600))
    assert dec.timeout == 0
    assert dec.feed(b"") == "取消。"
    assert dec.end_sample == 10240


def test_expired_choice_can_keep_a_silent_tail_but_not_mixed_words(tied):
    dec, clock = tied
    dec.feed(bytes(20480))
    clock.now = 0.321
    assert dec.feed(bytes(320), final=True) == "取消。"
    assert dec.recognizer.transcribe.call_args.args[0] == b"\x20\x00" * 10240 + bytes(320)
    dec.feed(bytes(20480))
    clock.now += 0.321
    assert dec.feed(b"\x30\x00" * 160, final=True) == ""
    assert dec.failed
