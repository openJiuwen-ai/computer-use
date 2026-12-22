# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Unchanged screenshots describe visible pixels without refuting action evidence."""

import pytest

from computer_use_agent.rails import _STILL_MARKER, ComputerUseRail


def _rail():
    return ComputerUseRail(None)


def _frame(url, *, dispatched=True, scope="window:2", after_action=1):
    path = f"Image 1\nCaptured after Action #{after_action}." if after_action else "Image 1"
    return {
        "multimodal": [{
            "observation_scope": scope,
            "data_url": url,
            "source_path": path,
        }],
        "execution_progress": {"receipts": [{"status": "dispatched" if dispatched else "none"}]},
    }


def test_unchanged_frame_after_a_click_is_reported():
    rail = _rail()
    assert rail._frame_advisory(_frame("AAAA")) is None      # first frame: nothing to compare
    assert rail._frame_advisory(_frame("AAAA")) == _STILL_MARKER


@pytest.mark.parametrize("action, expected", [(1, None), (9, _STILL_MARKER)])
def test_truncated_receipts_keep_their_original_action_numbers(action, expected):
    rail = _rail()
    rail._frame_advisory(_frame("AAAA", after_action=None))
    frame = _frame("AAAA", after_action=action)
    frame["execution_progress"]["receipts"] = [
        {"number": number, "status": "dispatched"} for number in range(2, 10)
    ]
    assert rail._frame_advisory(frame) == expected


def test_a_frame_that_moved_says_nothing():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    assert rail._frame_advisory(_frame("BBBB")) is None


def test_a_read_without_an_action_is_not_a_still_frame():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    assert rail._frame_advisory(_frame("AAAA", dispatched=False)) is None


def test_the_streak_is_not_reported_on_every_turn():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    told = [rail._frame_advisory(_frame("AAAA")) for _ in range(7)]
    assert told.count(_STILL_MARKER) == 2       # the 1st and the 4th of the streak
    assert told[0] == _STILL_MARKER
    assert told[1] is None and told[2] is None


def test_moving_the_window_starts_the_count_again():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    assert rail._frame_advisory(_frame("AAAA")) == _STILL_MARKER
    assert rail._frame_advisory(_frame("BBBB")) is None
    assert rail._frame_advisory(_frame("BBBB")) == _STILL_MARKER


@pytest.mark.parametrize("scope", ["window:2", "window:9"])
def test_each_window_is_judged_on_its_own_frame(scope):
    rail = _rail()
    rail._frame_advisory(_frame("AAAA", scope=scope))
    assert rail._frame_advisory(_frame("BBBB", scope=scope)) is None


def test_a_result_without_images_is_ignored():
    rail = _rail()
    assert rail._frame_advisory({"multimodal": []}) is None
    assert rail._frame_advisory({}) is None


def test_an_unrelated_still_window_does_not_contradict_a_verified_change():
    rail = _rail()
    first = {
        "multimodal": [
            {
                "observation_scope": "window:A",
                "data_url": "AAAA",
                "source_path": "Image 1",
            },
            {
                "observation_scope": "window:B",
                "data_url": "BBBB",
                "source_path": "Image 2\nCaptured after Action #1.",
            },
        ],
        "execution_progress": {"receipts": [{"status": "verified"}]},
    }
    second = {
        "multimodal": [
            {
                "observation_scope": "window:A",
                "data_url": "AAAA",
                "source_path": "Image 1",
            },
            {
                "observation_scope": "window:B",
                "data_url": "CCCC",
                "source_path": "Image 2\nCaptured after Action #1.",
            },
        ],
        "execution_progress": {"receipts": [{"status": "verified"}]},
    }
    assert rail._frame_advisory(first) is None
    assert rail._frame_advisory(second) is None


@pytest.mark.parametrize("status", ["verified", "dispatched"])
def test_identical_pixels_do_not_refute_a_saved_or_nonvisual_effect(status):
    rail = _rail()
    rail._frame_advisory(_frame("AAAA", after_action=None))
    data = _frame("AAAA")
    data["execution_progress"]["receipts"] = [{"status": status, "intent": "key", "detail": "Save input"}]
    note = rail._frame_advisory(data)
    assert "pixels" in note and "receipt" in note
    assert "moved nothing" not in note
    assert "before the action" not in note
    assert "does not establish" in note


@pytest.mark.parametrize("ref, pixels, expected", [(7, "AA", True), (8, "AA", False), (7, "BB", False)])
def test_separate_read_matches_only_the_previously_clicked_window(ref, pixels, expected):
    rail = ComputerUseRail(None)

    def frame(data):
        item = _frame(data, scope=f"scope-{ref}", after_action=None)
        item["multimodal"][0]["source_path"] += f"\nWindow reference: {ref}\n"
        item["execution_progress"] = {"receipts": [], "completion": "finished"}
        return item

    assert rail._frame_advisory(frame("AA")) is None
    receipt = {"target": "Window 7", "intent": "click", "status": "dispatched"}
    assert rail._frame_advisory({"execution_progress": {"receipts": [receipt]}}) is None
    assert (rail._frame_advisory(frame(pixels)) == _STILL_MARKER) is expected
    assert rail._frame_advisory(frame(pixels)) is None
