# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The controller follows the measured object rather than assuming pointer motion."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest
from computer_use.types import DragFeedback
from computer_use.visual.tracking.servo import DragSample, DragServo, ServoConfig, run_servo


def sample(seq, position, x=200):
    return DragSample(seq, "editor/window-7/v3/clip-2", (x, 50), position, 600)


def status():
    return {"state": "holding", "remainingMs": 3000, "gestureId": "drag-1", "position": {"x": 900, "y": 800}}


class Gesture:
    def __init__(self, *samples):
        self.samples = iter(samples)
        self.native = status()
        self.targets = []
        self.reads = 0
        self.releases = 0
        self.release_receipt = {"status": "dispatched"}

    def status(self):
        return self.native

    def observe(self):
        self.reads += 1
        return next(self.samples)

    def move_and_observe(self, point):
        self.targets.append(point)
        return DragFeedback({"status": "dispatched"}, next(self.samples), self.status())

    def release(self):
        self.releases += 1
        return self.release_receipt

    def run(self, measure=lambda view: view, **options):
        return run_servo(self, observe=self.observe, measure=measure, **options)


def test_snap_response_recomputes_from_measured_position_in_original_input_space():
    gesture = Gesture(
        sample(1, 570),
        sample(2, 594, 212),
        sample(3, 598, 216),
        sample(4, 599, 216),
        sample(5, 600, 216),
    )
    result = gesture.run()
    assert result.success and result.reason == "verified"
    assert gesture.targets == [(212, 50), (216, 50)]
    assert [feedback.observation.position for feedback in result.moves] == [594, 598]
    assert result.final.position == 600
    assert result.release_receipt is gesture.release_receipt
    assert gesture.reads == 3 and gesture.releases == 1


def test_step_mode_is_host_driven_and_uses_vertical_axis():
    servo = DragServo(ServoConfig(axis="y"))
    decision = servo.update(sample(1, 700))
    assert decision.action == "move" and decision.target == (200, 38)
    assert servo.update(sample(2, 601)).action == "read"
    assert servo.update(sample(2, 600)).reason == "stale_frame"
    assert servo.update(sample(3, 599)).action == "release"
    assert servo.update(sample(4, 599)).action == "stop"
    assert servo.verify(sample(4, 599)) == "verified"


def test_pending_motion_spends_read_budget_only_and_refuses_late_success():
    servo = DragServo(ServoConfig(max_reads=1))
    assert servo.update(sample(1, 580)).action == "move"
    pending = servo.update(sample(2, 580, 212))
    assert (pending.action, pending.reason, pending.target) == ("read", "awaiting_response", None)
    exhausted = servo.update(sample(3, 580, 212))
    assert (exhausted.action, exhausted.reason) == ("stop", "read_limit")
    assert servo.verify(sample(4, 600)) == "not_aligned"


def test_an_intervening_correction_requires_two_new_aligned_samples():
    servo = DragServo(ServoConfig(max_moves=1))
    assert servo.update(sample(1, 600)).reason == "confirm_alignment"
    assert servo.update(sample(2, 590)).action == "move"
    assert servo.update(sample(3, 599)).reason == "confirm_alignment"
    assert servo.update(sample(4, 600)).action == "release"
    assert servo.verify(sample(5, 600)) == "verified"


def test_no_motion_replay_on_delayed_response_duplicate_or_older_image():
    gesture = Gesture(
        sample(3, 590),
        sample(4, 590, 206),
        sample(4, 599, 206),
        sample(1, 530),
        sample(5, 599, 206),
        sample(6, 600, 206),
        sample(7, 600, 206),
    )
    result = gesture.run(config=ServoConfig(max_reads=4))
    assert result.success
    assert gesture.targets == [(206, 50)]
    assert gesture.releases == 1


@pytest.mark.parametrize(
    ("observations", "moves", "reason"),
    [
        ([sample(1, 580), sample(2, 570), sample(3, 560)], 2, "diverging"),
        ([sample(i, 570 + i) for i in range(7)], 6, "move_limit"),
        ([sample(i, 570) for i in range(5)], 1, "read_limit"),
        ([sample(1, 570), sample(2, None)], 1, "target_lost"),
        ([sample(1, 570), replace(sample(2, 590), scope="other")], 1, "scope_changed"),
        ([replace(sample(1, 600), goal=None)], 0, "target_lost"),
    ],
)
def test_bounded_cleanup_never_reports_success_on_late_alignment(observations, moves, reason):
    gesture = Gesture(*observations, sample(100, 600))
    result = gesture.run()
    assert not result.success and result.reason == reason
    assert len(gesture.targets) == moves and gesture.releases == 1
    assert result.final.position == 600


@pytest.mark.parametrize(
    ("last", "reason"),
    [
        (sample(2, 600), "stale_verification"),
        (sample(3, 603), "changed_after_release"),
        (sample(3, None), "target_lost"),
        (replace(sample(3, 600), scope="other"), "scope_changed"),
    ],
)
def test_release_is_not_alignment_evidence(last, reason):
    gesture = Gesture(sample(1, 598), sample(2, 601), last)
    result = gesture.run()
    assert not result.success and result.reason == reason
    assert result.final == last
    assert gesture.releases == 1 and not gesture.targets


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"remainingMs": 100}, "expiring"),
        ({"remainingMs": None}, "expiring"),
        ({"gestureId": "new"}, "gesture_changed"),
        ({"state": "expired"}, "hold_lost"),
    ],
)
def test_check_native_deadline_and_identity_after_measuring(change, reason):
    gesture = Gesture(sample(1, 500), sample(2, 500))

    def measure(view):
        gesture.native.update(change)
        return view

    assert gesture.run(measure).reason == reason
    assert not gesture.targets and gesture.releases == 1


def test_duck_feedback_waits_for_independent_confirmation():
    gesture = Gesture(sample(1, 590), sample(3, 599), sample(4, 600))

    def move(point):
        gesture.targets.append(point)
        return SimpleNamespace(observation=sample(2, 598), gesture=status())

    gesture.move_and_observe = move
    result = gesture.run()
    assert result.success and len(result.moves) == 1
    assert result.final.seq == 4 and gesture.releases == 1


@pytest.mark.parametrize("reason", ["hold_lost", "observation_incomplete"])
def test_feedback_gap_preserves_dispatched_move_and_prevents_another(reason):
    gesture = Gesture(sample(1, 550), sample(3, 557))
    feedback = DragFeedback(
        {"status": "dispatched"},
        sample(2, 557),
        dict(status(), state="unknown") if reason == "hold_lost" else status(),
        observation_error=ValueError("no screenshot") if reason == "observation_incomplete" else None,
    )

    def move(point):
        gesture.targets.append(point)
        return feedback

    gesture.move_and_observe = move
    result = gesture.run()
    assert not result.success and result.reason == reason
    assert result.moves == (feedback,) and gesture.releases == 1


def test_user_stop_during_measurement_skips_motion_and_post_release_queries():
    gesture = Gesture(sample(1, 570))
    stop = False

    def measure(view):
        nonlocal stop
        stop = True
        return view

    result = gesture.run(measure, cancelled=lambda: stop)
    assert result.reason == "cancelled" and result.final is None
    assert gesture.reads == 1 and gesture.releases == 1 and not gesture.targets


def test_user_stop_after_one_move_releases_without_another_read_or_move():
    gesture = Gesture(sample(1, 570), sample(2, 582))
    result = gesture.run(cancelled=lambda: bool(gesture.targets))
    assert result.reason == "cancelled" and result.final is None
    assert len(result.moves) == 1 and gesture.targets == [(212, 50)]
    assert gesture.reads == 1 and gesture.releases == 1


def test_release_error_propagates_without_retry_or_verification():
    gesture = Gesture(sample(1, 600), sample(2, 600))

    def release():
        gesture.releases += 1
        raise TimeoutError("release timeout")

    gesture.release = release
    with pytest.raises(TimeoutError, match="release timeout"):
        gesture.run()
    assert gesture.reads == 2 and gesture.releases == 1


def test_unknown_native_hold_never_attempts_observation_while_held_or_motion():
    gesture = Gesture(sample(1, 600))
    gesture.native.pop("gestureId")
    result = gesture.run()
    assert result.reason == "gesture_changed" and not result.success
    assert not gesture.targets and gesture.releases == 1 and gesture.reads == 1


def test_interrupt_and_cleanup_failure_preserve_original_exception_and_move_receipt():
    gesture = Gesture(sample(1, 570))
    failure = asyncio.CancelledError()
    feedback = DragFeedback({"status": "dispatched"}, None, None)
    failure.drag_feedback = feedback

    def move(target):
        gesture.targets.append(target)
        raise failure

    def release():
        gesture.releases += 1
        raise RuntimeError("release failed")

    gesture.move_and_observe = move
    gesture.release = release
    with pytest.raises(asyncio.CancelledError) as caught:
        gesture.run()
    assert caught.value is failure and caught.value.drag_feedback is feedback
    assert "release failed" in caught.value.__notes__[0]
    assert gesture.targets == [(212, 50)] and gesture.releases == 1 and gesture.reads == 1


def test_cancellation_during_release_is_not_hidden_by_an_earlier_measurement_error():
    gesture = Gesture(sample(1, 570))

    def measure(_):
        raise ValueError("invalid measurement")

    def release():
        gesture.releases += 1
        raise asyncio.CancelledError

    gesture.release = release
    with pytest.raises(asyncio.CancelledError) as caught:
        gesture.run(measure=measure)
    assert isinstance(caught.value.__context__, ValueError)
    assert gesture.releases == 1 and not gesture.targets


@pytest.mark.parametrize(
    "config",
    [{"max_step": 0}, {"gain": float("nan")}, {"tolerance": -1}, {"axis": "z"}, {"max_moves": False}],
)
def test_reject_invalid_limits(config):
    with pytest.raises(ValueError):
        ServoConfig(**config)
