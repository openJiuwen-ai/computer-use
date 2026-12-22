# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public session contracts. Capture times are producer timestamps, not wall-clock sleeps."""

import asyncio
import gc
import json
import weakref
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

import pytest

from computer_use_agent.realtime_context import (
    Budget,
    Config,
    Control,
    Frame,
    Goal,
    Observation,
    Pointer,
    Receipt,
    Scope,
    Speech,
    Text,
    open_session,
)

BOARD = Scope("display", "board", 1)
# Two distinct 256 x 144 PNGs, requiring no optional imaging library.
DARK = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAQAAAACQAQAAAADPGIg8AAAAG0lEQVR4nO3BMQEAAADCoPVPbQsvoAAAAADgZxKQAAHPDIgSAAAAAElFTkSuQmCC"
)
STRIPES = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAQAAAACQAQAAAADPGIg8AAAAKklEQVR4nO3KIQEAAAwCMErSvwoR"
    "bi43vfQQQRAEQRAEQRAEQRAEQfgLA6LF+kzuzuYNAAAAAElFTkSuQmCC"
)


def session(**settings):
    return open_session("board-demo", scope=BOARD, config=Config(**settings))


def publish(ctx, *events):
    for event in events:
        result = ctx.publish(event)
        assert result.accepted, (event, result.reason)


def phrase(**overrides):
    utterance = Speech(BOARD, 720, "u1", 2, "Open this card", (0, 540), (150, 210), final=True)
    return replace(utterance, **overrides)


def test_late_capture_and_transcript_bind_to_speaking_time_without_rewriting_a_request():
    ctx = session()
    reference = Frame(BOARD, 180, "f1", DARK)
    current = Frame(BOARD, 460, "f2", STRIPES)
    pointing = Pointer(BOARD, 180, 30, 40, "user")
    moved = Pointer(BOARD, 460, 220, 40, "user")
    publish(ctx, current, moved, reference, pointing, Pointer(BOARD, 180, 160, 100, "agent"), phrase())
    first = ctx.snapshot()
    assert not first.missing
    assert [(i.role, i.frame, i.pointer) for i in first.images] == [
        ("reference", reference, pointing),
        ("current", current, moved),
    ]
    request = first.content()
    urls = [part["image_url"]["url"] for part in request if part["type"] == "image_url"]
    assert [b64decode(url.split(",", 1)[1], validate=True) for url in urls] == [DARK, STRIPES]

    publish(ctx, Frame(BOARD, 910, "f3", STRIPES))
    later = ctx.snapshot(since=first.cut)
    assert later.images[-1].frame.frame_id == "f3"
    assert [change.frame_id for change in later.changes] == ["f3"]
    assert later.speech == first.speech
    assert first.content() == request
    assert ctx.is_current(first.basis)


@pytest.mark.parametrize(
    ("speech", "pointers", "problem"),
    [
        (phrase(aligned=False), [Pointer(BOARD, 180, 20, 20, "user")], "clock_uncertain"),
        (phrase(), [Pointer(BOARD, 180, 20, 20, actor) for actor in ("unknown", "agent")], "missing_pointer"),
        (phrase(), [Pointer(BOARD, 700, 20, 20, "user")], "missing_pointer"),
        (phrase(), [Pointer(BOARD, 180, 20, 20, "user", mapping="other")], "mapping_changed"),
        (
            phrase(focus=None),
            [Pointer(BOARD, 180, 20, 20, "user"), Pointer(BOARD, 460, 220, 20, "user")],
            "ambiguous_pointer",
        ),
    ],
)
def test_ambiguous_or_missing_evidence_preserves_current_view_only(speech, pointers, problem):
    ctx = session()
    latest = Frame(BOARD, 460, "f2", STRIPES)
    publish(ctx, Frame(BOARD, 180, "f1", DARK), latest, *pointers, speech)
    view = ctx.snapshot()
    assert problem in view.missing
    assert [(img.role, img.frame) for img in view.images] == [("current", latest)]


def test_input_time_survives_late_asr_delivery_for_cross_modal_corrections():
    def request_state(start):
        ctx = session()
        # Delivery order is identical. Only the actual speaking time changes.
        publish(
            ctx,
            Goal(BOARD, 20, 1, "work with the active card"),
            Text(BOARD, 500, "open card"),
            Speech(BOARD, 720, "u1", 1, "copy link", (start, start + 50), final=True),
        )
        message = ctx.snapshot().content()[0]["text"]
        return json.loads(message[message.index("{") :])

    spoken_first = request_state(100)
    typed_first = request_state(600)
    assert spoken_first["spoken_span"][1] < spoken_first["text_at_ms"]
    assert typed_first["spoken_span"][0] > typed_first["text_at_ms"]
    assert spoken_first["goal_at_ms"] == typed_first["goal_at_ms"] == 20


@pytest.mark.parametrize("captured", [60, 360])
def test_capture_at_word_tolerance_boundary_is_eligible(captured):
    ctx = session(tolerance_ms=150)
    publish(ctx, Frame(BOARD, captured, "f", DARK), Pointer(BOARD, 210, 20, 30, "user"), phrase())
    assert ctx.snapshot().images[0].role == "reference"


def test_pointer_and_frame_alignment_cannot_stack_two_tolerance_windows():
    ctx = session(tolerance_ms=150)
    # The reference word ends at 210 ms. The pointer is 130 ms later and the
    # image is 140 ms after that: each adjacent pair passes, but 270 ms is stale.
    publish(ctx, Frame(BOARD, 480, "late", DARK), Pointer(BOARD, 340, 20, 30, "user"), phrase())
    view = ctx.snapshot()
    assert "missing_reference" in view.missing
    assert [i.role for i in view.images] == ["current"]


def test_temporally_ineligible_nearest_frame_does_not_hide_a_valid_same_mapping_match():
    ctx = session(tolerance_ms=150)
    # The word ends at 210. The 380 ms image is closest to the pointer but
    # outside the word window. The 260 ms image is close to both.
    publish(
        ctx,
        Frame(BOARD, 260, "valid", DARK),
        Frame(BOARD, 380, "latest", STRIPES),
        Pointer(BOARD, 340, 20, 30, "user"),
        phrase(),
    )
    view = ctx.snapshot()
    assert not view.missing
    assert [(i.role, i.frame.frame_id) for i in view.images] == [("reference", "valid"), ("current", "latest")]


def test_equal_time_distance_prefers_the_prior_frame_and_tolerates_small_hand_movement():
    ctx = session(radius_px=5)
    publish(
        ctx,
        Frame(BOARD, 190, "next", STRIPES),
        Frame(BOARD, 170, "before", DARK),
        Pointer(BOARD, 180, 30, 40, "user"),
        Pointer(BOARD, 195, 33, 44, "user"),
        phrase(),
    )
    view = ctx.snapshot()
    assert not view.missing
    assert view.images[0].frame.frame_id == "before"
    assert view.images[0].pointer.at_ms == 180


def test_mapping_change_does_not_fall_back_to_a_slightly_older_compatible_capture():
    ctx = session()
    publish(
        ctx,
        Frame(BOARD, 170, "f1", DARK, mapping="before"),
        Frame(BOARD, 180, "f2", STRIPES, mapping="after"),
        Pointer(BOARD, 180, 20, 40, "user", mapping="before"),
        phrase(),
    )
    view = ctx.snapshot()
    assert "mapping_changed" in view.missing
    assert len(view.images) == 1 and view.images[0].pointer is None


def test_identical_pixels_keep_two_distinct_cursor_positions_in_one_image():
    ctx = session()
    publish(
        ctx,
        Frame(BOARD, 180, "f1", DARK),
        Pointer(BOARD, 180, 20, 30, "user"),
        Frame(BOARD, 460, "f2", DARK),
        Pointer(BOARD, 460, 210, 30, "user"),
        phrase(),
    )
    view = ctx.snapshot(budget=Budget(images=1, image_bytes=len(DARK)))
    assert not view.missing
    (image,) = view.images
    assert (image.frame.frame_id, image.same_as_current.frame_id) == ("f1", "f2")
    assert (image.pointer.x, image.current_pointer.x) == (20, 210)
    assert sum(part["type"] == "image_url" for part in view.content()) == 1


@pytest.mark.parametrize("budget", [Budget(images=1), Budget(image_bytes=len(DARK) + len(STRIPES) - 1)])
def test_budget_is_per_reader_and_prioritizes_the_pointed_frame(budget):
    ctx = session()
    publish(
        ctx,
        Frame(BOARD, 180, "f1", DARK),
        Pointer(BOARD, 180, 20, 20, "user"),
        Frame(BOARD, 460, "f2", STRIPES),
        phrase(),
    )
    small = ctx.snapshot(budget=budget)
    assert [img.role for img in small.images] == ["reference"]
    assert "current_budget" in small.missing
    text_only = ctx.snapshot(budget=Budget(images=0))
    assert not text_only.images and "reference_budget" in text_only.missing
    complete = ctx.snapshot(budget=Budget(image_bytes=len(DARK) + len(STRIPES)))
    assert complete.cut == small.cut == text_only.cut
    assert len(complete.images) == 2 and not complete.missing


@pytest.mark.parametrize("settings", [{"frames": 2}, {"frame_bytes": len(DARK) + len(STRIPES)}])
def test_utterance_holds_reference_and_journal_does_not_pin_discarded_frames(settings):
    ctx = session(**settings)
    publish(ctx, Frame(BOARD, 180, "f1", DARK), Pointer(BOARD, 180, 35, 40, "user"), phrase(revision=1, final=False))
    middle = Frame(BOARD, 340, "unused", STRIPES)
    old = weakref.ref(middle)
    publish(ctx, middle, Frame(BOARD, 460, "f2", STRIPES), phrase())
    del middle
    gc.collect()
    view = ctx.snapshot()
    assert old() is None
    assert [image.frame.frame_id for image in view.images] == ["f1", "f2"]
    assert all(change.event is None for change in view.changes if change.kind == "frame")


def test_evicted_reference_is_reported_and_newest_frame_is_retained_at_hard_limit():
    ctx = session(frames=1, frame_bytes=len(STRIPES), tolerance_ms=5)
    publish(ctx, Frame(BOARD, 180, "f1", DARK), Pointer(BOARD, 180, 5, 7, "user"), phrase())
    publish(ctx, Frame(BOARD, 600, "f2", STRIPES))
    assert not ctx.publish(Frame(BOARD, 610, "oversize", STRIPES + b"x")).accepted
    view = ctx.snapshot()
    assert "missing_reference" in view.missing
    assert [(i.role, i.frame.frame_id) for i in view.images] == [("current", "f2")]


def test_later_final_has_anchor_priority_over_an_unfinished_earlier_utterance():
    ctx = session(frames=2, tolerance_ms=5)
    publish(
        ctx,
        Frame(BOARD, 10, "early", DARK),
        Pointer(BOARD, 10, 10, 10, "user"),
        Speech(BOARD, 20, "early", 0, "draft", (10, 20)),
        Frame(BOARD, 70, "ref", DARK),
        Pointer(BOARD, 70, 100, 10, "user"),
        Speech(BOARD, 80, "final", 0, "this item", (70, 80), final=True),
        Frame(BOARD, 90, "later", STRIPES),
    )
    assert [i.frame.frame_id for i in ctx.snapshot().images] == ["ref", "later"]


def test_transcript_revisions_and_correction_change_only_the_active_intent():
    ctx = session()
    publish(ctx, phrase(final=False, revision=1, text="draft"))
    assert ctx.snapshot().partial.text == "draft"
    publish(ctx, phrase())
    committed = ctx.snapshot()
    assert committed.partial is None and committed.speech.text == "Open this card"
    assert not ctx.publish(phrase(final=False, revision=3)).accepted
    assert not ctx.publish(phrase(revision=1)).accepted
    assert ctx.is_current(committed.basis)
    publish(ctx, phrase(revision=3, text="Copy its link"))
    assert not ctx.is_current(committed.basis)
    assert ctx.snapshot().speech.text == "Copy its link"


def test_current_final_cannot_be_regressed_after_revision_history_rolls_over():
    ctx = session(history=1)
    latest = phrase(revision=4)
    publish(ctx, latest, Speech(BOARD, 800, "another", 0, "draft", (760, 800)))
    basis = ctx.snapshot().basis
    ctx.publish(phrase(at_ms=710, revision=1, text="superseded"))
    assert ctx.snapshot().speech == latest
    assert ctx.is_current(basis)


@pytest.mark.parametrize(
    "other", [Scope("remote", "board", 1), Scope("display", "inbox", 1), Scope("display", "board", 2)]
)
def test_window_identity_and_session_restart_isolate_readers(other):
    ctx = session()
    assert not ctx.publish(Text(other, 10, "different window")).accepted
    assert ctx.snapshot().cut == 0
    with pytest.raises(ValueError):
        ctx.snapshot(scope=other)
    assert not ctx.is_current(session().snapshot().basis)


def test_invalid_inputs_cannot_mutate_a_published_request_or_consume_history():
    ctx = session(max_text=4)
    publish(ctx, Text(BOARD, 10, "open"))
    with pytest.raises(TypeError):
        Frame(BOARD, 0, "mutable", bytearray(DARK))
    with pytest.raises(ValueError):
        phrase(focus=(110, 550))
    assert not ctx.publish(Text(BOARD, 9, "old")).accepted
    assert not ctx.publish(Text(BOARD, 11, "too long")).accepted
    view = ctx.snapshot()
    assert view.cut == 1 and view.text.text == "open"
    assert not view.images and "missing_current" in view.missing
    with pytest.raises(ValueError):
        ctx.snapshot(since=view.cut + 1)


def test_concurrent_retries_share_one_published_sequence_and_conflicting_id_cannot_replace_it():
    ctx = session()
    frame = Frame(BOARD, 0, "initial", DARK)
    ready = Barrier(4)

    def race(_):
        ready.wait(timeout=5)
        return ctx.publish(frame)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(race, range(4)))
    assert sum(result.accepted for result in results) == 1
    assert {result.seq for result in results} == {1}
    assert ctx.publish(replace(frame, data=STRIPES)).reason == "id_conflict"
    assert not ctx.publish(Frame(BOARD, 5, "initial", STRIPES)).accepted
    view = ctx.snapshot()
    assert view.cut == 1 and view.images[0].frame.data == DARK


def test_intent_is_invalidated_by_input_or_pause_and_resume_never_reactivates_old_work():
    ctx = session()
    publish(ctx, Goal(BOARD, 1, 1, "open the card"))
    initial = ctx.snapshot().basis
    publish(ctx, Observation(BOARD, 10, "latest"), Observation(BOARD, 5, "delayed"))
    assert ctx.snapshot().observation.text == "latest"
    assert ctx.is_current(initial)
    publish(ctx, Control(BOARD, 20, "pause"))
    assert not ctx.is_current(initial) and not ctx.is_current(ctx.snapshot().basis)
    assert not ctx.publish(Control(BOARD, 15, "resume")).accepted
    publish(ctx, Control(BOARD, 21, "resume"))
    resumed = ctx.snapshot().basis
    assert ctx.is_current(resumed) and not ctx.is_current(initial)
    publish(ctx, Text(BOARD, 22, "copy the link"))
    assert not ctx.is_current(resumed)
    changed = ctx.snapshot().basis
    publish(ctx, Goal(BOARD, 23, 2, "copy"))
    assert not ctx.is_current(changed)
    assert not ctx.publish(Goal(BOARD, 24, 1, "open")).accepted


def test_pending_effect_survives_history_loss_until_explicit_confirmation():
    ctx = session(history=2, pending=1)
    possible = Receipt(BOARD, 3, "a", "cancelled", "possible")
    another = Receipt(BOARD, 4, "b", "requested", "unknown")
    publish(ctx, Receipt(BOARD, 1, "a", "requested", "unknown"), Receipt(BOARD, 2, "a", "returned", "unknown"))
    assert len(ctx.snapshot().pending) == 1
    publish(ctx, possible, Frame(BOARD, 4, "f1", DARK), Frame(BOARD, 5, "f2", DARK))
    assert ctx.snapshot().gap
    assert not ctx.publish(another).accepted
    assert ctx.snapshot().pending == (possible,)
    publish(ctx, Receipt(BOARD, 6, "a", "returned", "confirmed"), another)
    assert ctx.snapshot().pending == (another,)
    assert not ctx.publish(replace(possible, event_id="late")).accepted


def test_late_no_effect_receipt_cannot_erase_a_newer_possible_dispatch():
    ctx = session()
    possible = Receipt(BOARD, 101, "a", "cancelled", "possible")
    publish(ctx, possible)
    ctx.publish(Receipt(BOARD, 100, "a", "cancelled", "none"))
    assert ctx.snapshot().pending == (possible,)


def test_independent_subscription_cursors_replay_changes_and_resync_after_overflow():
    async def exercise():
        ctx = session(history=2)
        publish(ctx, Goal(BOARD, 1, 1, "open"), Text(BOARD, 2, "hello"))
        cut = ctx.snapshot().cut
        stream = ctx.subscribe(after=cut, kinds={"speech.final", "control"})
        # A change between snapshot and the first iteration must not be lost.
        publish(ctx, phrase())
        notice = await anext(stream)
        assert not notice.gap and notice.kinds == {"speech.final"}
        slow = ctx.subscribe(after=0)
        missed = await anext(slow)
        assert missed.gap and missed.upto == notice.upto
        assert ctx.snapshot(since=0).goal.version == 1
        assert ctx.snapshot(since=notice.upto).changes == ()
        await stream.aclose()
        await slow.aclose()

    asyncio.run(asyncio.wait_for(exercise(), timeout=5))


def test_subscribers_can_wait_across_threads_and_close_releases_all_waiters():
    async def exercise():
        ctx = session()
        streams = [ctx.subscribe(kinds={"control"}) for _ in range(3)]
        waiting = [asyncio.create_task(anext(stream)) for stream in streams]
        await asyncio.sleep(0)
        waiting[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting[0]
        publish(ctx, Frame(BOARD, 1, "f1", DARK))
        await asyncio.sleep(0)
        assert not any(task.done() for task in waiting[1:])
        await asyncio.to_thread(publish, ctx, Control(BOARD, 2, "stop"))
        for task in waiting[1:]:
            assert (await task).kinds == {"control"}
        retained = ctx.snapshot()
        assert retained.basis.paused
        rest = [asyncio.create_task(anext(stream, None)) for stream in streams[1:]]
        await asyncio.sleep(0)
        await asyncio.to_thread(ctx.close)
        assert await asyncio.gather(*rest) == [None, None]
        ctx.close()
        assert not ctx.publish(Text(BOARD, 3, "late")).accepted
        assert not ctx.is_current(retained.basis)
        assert retained.images[0].frame.data == DARK
        with pytest.raises(RuntimeError):
            ctx.snapshot()

    asyncio.run(asyncio.wait_for(exercise(), timeout=5))
