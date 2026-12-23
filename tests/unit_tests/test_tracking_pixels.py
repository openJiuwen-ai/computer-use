# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Synthetic, deterministic frames exercise real OpenCV matching without a desktop."""

import pytest
from computer_use.visual.tracking import Box, PixelTracker, Target, TrackView, Transform, Watch

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

SEED = Box(48, 40, 48, 32)
FAR = Box(176, 121, 48, 32)
ICON = np.random.default_rng(42).integers(0, 256, (32, 48, 3), dtype=np.uint8)
LABEL = np.random.default_rng(77).integers(0, 256, (14, 24, 3), dtype=np.uint8)


def _png(*patches, size=(170, 250), background=224):
    image = np.empty((*size, 3), dtype=np.uint8)
    image[:] = background
    for box, patch in patches:
        image[box.y : box.y + box.height, box.x : box.x + box.width] = patch
    ok, data = cv2.imencode(".png", image)
    assert ok
    return data.tobytes()


def _tracker(**kwargs):
    return PixelTracker(_png((SEED, ICON)), SEED, **kwargs)


def test_flow_predicts_small_motion_and_discontinuity_bypasses_the_prior():
    tracker = _tracker()
    shifted = Box(52, 37, 48, 32)
    result = tracker.update(_png((shifted, ICON)))
    assert result.reason == "matched" and result.box == shifted
    assert result.flow_points >= 6 and result.search == "local"
    replay = tracker.update(_png((shifted, ICON)), discontinuity=True)
    assert replay.box == shifted and replay.flow_points == 0 and replay.search == "container"


def test_large_jump_and_missing_frame_never_continue_a_blind_prediction():
    tracker = _tracker()
    result = tracker.update(_png((FAR, ICON)))
    assert result.box == FAR and result.search == "container"
    lost = tracker.update(_png())
    assert lost.reason == "lost" and lost.box is None
    found = tracker.update(_png((SEED, ICON)))
    assert found.box == SEED and found.flow_points == 0


def test_distant_rival_competes_even_with_good_local_flow():
    result = _tracker().update(_png((SEED, ICON), (FAR, ICON)))
    assert result.flow_points >= 6
    assert result.reason == "ambiguous" and result.box is None
    assert set(result.alternatives) == {SEED, FAR}


def test_distinct_runner_up_below_threshold_still_matters_for_margin():
    noise = np.random.default_rng(21).normal(0, 1, ICON.shape)
    first = np.clip(ICON + 34 * noise, 0, 255).astype(np.uint8)
    second = np.clip(ICON + 45 * noise, 0, 255).astype(np.uint8)
    assert cv2.matchTemplate(second, ICON, cv2.TM_CCOEFF_NORMED).item() < 0.90
    tracker = _tracker()
    result = tracker.update(_png((SEED, first), (FAR, second)))
    assert result.reason == "ambiguous" and result.box is None
    # A unique noisy hit must not replace the original template and permit gradual drift.
    assert tracker.update(_png((SEED, first))).box == SEED
    assert cv2.matchTemplate(second, first, cv2.TM_CCOEFF_NORMED).item() > 0.95
    assert tracker.update(_png((FAR, second))).reason == "lost"


def test_overlapping_peaks_are_one_position():
    patch = np.full_like(ICON, 224)
    cv2.circle(patch, (23, 15), 10, (50, 90, 20), -1)
    patch = cv2.GaussianBlur(patch, (9, 9), 3)
    assert cv2.matchTemplate(np.roll(patch, 1, axis=1), patch, cv2.TM_CCOEFF_NORMED).item() > 0.95
    tracker = PixelTracker(_png((SEED, patch)), SEED)
    result = tracker.update(_png((FAR, patch)))
    assert result.box == FAR and result.alternatives == ()


@pytest.mark.parametrize("dx,dy", [(-32, -16), (2, 33)])
def test_anchor_follows_the_target_and_is_mandatory(dx, dy):
    anchor = Box(SEED.x + dx, SEED.y + dy, 24, 14)
    moved = Box(FAR.x + dx, FAR.y + dy, 24, 14)
    tracker = PixelTracker(_png((SEED, ICON), (anchor, LABEL)), SEED, anchor=anchor)
    result = tracker.update(_png((SEED, ICON), (FAR, ICON), (moved, LABEL)))
    assert result.box == FAR
    assert tracker.update(_png((FAR, ICON), (anchor, LABEL))).reason == "lost"


def test_container_remains_absolute_and_never_expands_to_find_a_copy():
    tracker = _tracker(container=Box(40, 20, 80, 70))
    assert tracker.update(_png((SEED, ICON), (FAR, ICON))).box == SEED
    assert tracker.update(_png((FAR, ICON)), discontinuity=True).reason == "lost"
    assert tracker.update(_png(size=(25, 45))).reason == "lost"


def test_solid_button_requires_color_shape_and_a_boundary():
    blue = (220, 60, 30)
    tracker = PixelTracker(_png((SEED, blue)), SEED)
    assert tracker.update(_png((FAR, (219, 60, 28)))).box == FAR
    assert tracker.update(_png((FAR, (30, 60, 220)))).reason == "lost"
    assert tracker.update(_png(background=blue)).reason == "lost"
    result = tracker.update(_png((SEED, blue), (FAR, blue)))
    assert result.reason == "ambiguous" and set(result.alternatives) == {SEED, FAR}


def test_invalid_inputs_cannot_silently_wrap_negative_indices():
    with pytest.raises(ValueError, match="target"):
        PixelTracker(_png(), Box(-1, 0, 10, 10))
    with pytest.raises(ValueError, match="anchor"):
        _tracker(anchor=Box(240, 4, 11, 5))
    with pytest.raises(ValueError, match="PNG"):
        _tracker().update(b"not a png")


def _view(at, *boxes, **kwargs):
    png = _png(*((box, ICON) for box in boxes))
    return TrackView("pane", 1, f"frame-{at}", at, png=png, **kwargs)


def test_watch_follows_the_new_position_but_recheck_refuses_a_new_duplicate():
    watch = Watch.bind(_view(0, SEED), Target(box=SEED))
    assert watch.latest.state == "wait"
    ready = watch.update(_view(110, FAR))
    assert ready.state == "ready" and ready.box == FAR and ready.score > 0.99
    result = watch.recheck(ready, _view(120, SEED, FAR))
    assert result.state == "handoff" and result.reason == "ambiguous"
    assert result.box is None and set(result.alternatives) == {SEED, FAR}


@pytest.mark.parametrize("change", [{"mapping": "cropped"}, {"transform": Transform(scale_x=2, scale_y=2)}])
def test_watch_hands_back_on_a_mapping_change_even_with_identical_pixels(change):
    watch = Watch.bind(_view(0, SEED), Target(box=SEED))
    ready = watch.update(_view(110, SEED))
    result = watch.recheck(ready, _view(120, SEED, **change))
    assert result.state == "handoff" and result.reason == "mapping_changed"
    assert result.box is None and not result.rechecked
