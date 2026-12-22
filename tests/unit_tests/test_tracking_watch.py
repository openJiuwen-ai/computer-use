# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The SDK must separate identity, readiness, geometry and dispatch-time evidence."""

from dataclasses import replace

import pytest
from computer_use.visual.tracking import Box, Candidate, Motion, Target, TrackView, Transform, Watch, When

BUTTON = ("button", "Download")
ITEM = Target("D17", ("East", "November"), BUTTON)
DONE = Candidate("D17", ITEM.labels, BUTTON, Box(90, 170, 60, 30), "Done", True, True, 17)
OTHER = replace(DONE, key="D39", labels=("North", "November"), box=Box(90, 40, 60, 30), ref=1)
LATER = replace(DONE, box=OTHER.box, ref=1)
WHEN = When(status="Done", enabled=True)


def frame(t, *candidates, **options):
    return TrackView("queue", 1, f"F{t}", t, candidates, **options)


def watch():
    return Watch.bind(frame(0, OTHER, replace(DONE, enabled=False)), ITEM, when=WHEN)


def test_earlier_other_row_and_reordered_record():
    observer = watch()
    assert observer.latest.reason == "condition_false"
    assert observer.update(frame(80, LATER)).reason == "stabilizing"
    assert observer.update(frame(140, LATER, OTHER)).stable_ms == 60
    decision = observer.update(frame(190, LATER))
    assert decision.state == "ready" and not decision.rechecked
    assert observer.recheck(decision, frame(190, LATER)).reason == "stale_frame"
    verified = observer.recheck(decision, frame(200, DONE))
    assert verified.rechecked and verified.box == DONE.box and verified.candidate.ref == 17
    assert observer.recheck(decision, frame(201, LATER)).reason == "superseded"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"enabled": None}, "condition_unknown"),
        ({"enabled": False, "status": None}, "condition_false"),
        ({"visible": False}, "occluded"),
        ({"status": "Processing"}, "condition_false"),
        ({"child": None}, "missing_child"),
        ({"key": ""}, "missing_identity"),
        ({"labels": ()}, "missing_labels"),
    ],
)
def test_any_negative_or_missing_fact_interrupts_stability(change, reason):
    observer = watch()
    observer.update(frame(100, DONE))
    assert observer.update(frame(190, replace(DONE, **change))).reason == reason
    assert observer.update(frame(200, DONE)).stable_ms == 0
    assert observer.update(frame(300, DONE)).state == "ready"


@pytest.mark.parametrize(
    ("rows", "reason"),
    [
        ((DONE, DONE), "ambiguous"),
        ((DONE, replace(DONE, child=None)), "ambiguous"),
        ((replace(DONE, labels=("South",)),), "label_conflict"),
        ((replace(DONE, child=("button", "Delete")),), "action_changed"),
    ],
)
def test_handoff_on_conflict_is_terminal(rows, reason):
    observer = watch()
    d = observer.update(frame(80, *rows))
    assert d.state == "handoff" and d.reason == reason
    assert observer.update(frame(200, DONE)) is d


def test_duplicate_timestamps_ids_and_out_of_order_frames_do_not_extend_interval():
    observer = watch()
    first = observer.update(frame(40, DONE))
    assert observer.update(frame(30, OTHER)).reason == "stale_frame"
    assert observer.update(replace(frame(140, DONE), frame_id="F40")).reason == "stale_frame"
    assert observer.latest is first
    assert observer.update(frame(300, DONE)).reason == "stabilizing"
    assert observer.update(frame(405, DONE, discontinuity=True)).reason == "stabilizing"
    assert observer.update(frame(505, DONE)).state == "ready"


def test_timeout_and_scope_change():
    observer = watch()
    assert observer.update(frame(30000, DONE)).reason == "deadline"
    other = watch()
    assert other.update(replace(frame(45, DONE), generation=2)).reason == "window_changed"


def test_recheck_can_return_to_waiting():
    observer = watch()
    observer.update(frame(80, DONE))
    d = observer.update(frame(180, DONE))
    assert observer.recheck(d, frame(205, replace(DONE, enabled=False))).state == "wait"
    assert observer.update(frame(315, DONE)).reason == "stabilizing"


def test_projected_coordinates_require_recheck_exposure_and_room_for_motion():
    t = Transform(scale_x=0.5, scale_y=1, left=220, top=30)
    observer = watch()
    observer.update(frame(70, DONE))
    stable = observer.update(frame(180, DONE))
    bound = Motion(error_px=3, speed_px_s=100, delivery_ms=80)
    assert bound.safe_point(stable, now_ms=190, exposed=True) is None
    verified = observer.recheck(stable, frame(200, LATER, transform=t))
    assert verified.box == Box(265, 70, 30, 30)
    assert bound.safe_point(verified, now_ms=205, exposed=False) is None
    assert bound.safe_point(verified, now_ms=205, exposed=True) == (280, 85)
    assert bound.safe_point(verified, now_ms=240, exposed=True) is None
    assert bound.safe_point(verified, now_ms=192, exposed=True) is None


def test_label_fallback_needs_unique_record_even_when_only_one_button_matches():
    target = Target(labels=ITEM.labels, child=BUTTON)
    other = replace(DONE, key="D20", child=None)
    assert Watch.bind(frame(10, DONE, other), target).latest.reason == "ambiguous"
    assert Watch.bind(frame(10, DONE), target).latest.reason == "stabilizing"


def test_no_implicit_identity_or_motion_defaults_on_bad_inputs():
    with pytest.raises(ValueError):
        Target(child=BUTTON)
    with pytest.raises(ValueError):
        Watch.bind(frame(1, DONE), ITEM, timeout_ms=0)
    with pytest.raises(ValueError):
        Motion(error_px=float("nan"))
    with pytest.raises(ValueError):
        Transform(scale_x=-1)
    with pytest.raises(ValueError):
        When(max_gap_ms=0)
    with pytest.raises(ValueError):
        Box(1, 1, 0, 10)


def test_business_id_supplied_among_visible_cells_is_not_required_again_as_a_label():
    first = frame(10, OTHER, DONE)
    target = Target.from_cells(first, ("D17", "East", "November"), child=BUTTON)
    assert target == ITEM
    observer = Watch.bind(first, target, when=WHEN)
    assert observer.update(frame(130, LATER, OTHER)).state == "ready"
    with pytest.raises(ValueError):
        Target.from_cells(first, ("November",), child=BUTTON)
    with pytest.raises(ValueError):
        Target.from_cells(first, ("D17", "North"), child=BUTTON)
