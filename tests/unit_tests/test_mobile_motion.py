# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Contracts shared only by the phone adapters."""

from computer_use.mobile.motion import contains, measured, stroke
from computer_use.mobile.observation import local_state


def test_local_state_sees_the_contact_and_ignores_aggregated_ancestor_values():
    def view(value, tick):
        return local_state(
            [(60, 80)],
            [
                ((0, 0, 320, 640), False, f"{tick}-{value}"),
                ((20, 60, 100, 110), False, value),
                ((220, 60, 280, 110), False, tick),
            ],
        )

    assert view("one", 1) == view("one", 2)
    assert view("one", 1) != view("two", 1)


def test_local_state_uses_each_finger_and_ignores_other_columns():
    def view(left, right, date):
        return local_state(
            [(50, 180), (245, 210)],
            [
                ((0, 0, 300, 600), False, date),
                ((10, 120, 100, 260), True, left),
                ((200, 120, 290, 260), True, right),
                ((101, 120, 199, 260), True, date),
            ],
        )

    assert view("a", "b", 1) == view("a", "b", 2)
    assert view("a", "b", 1) != view("a", "c", 1)


def test_automatic_strokes_keep_the_axis_usable_but_preserve_explicit_edges():
    display = (0, 0, 200, 400)
    args = {"direction": "left", "pages": 0.8}
    start, end = stroke(display, args)
    assert 0 < start[0] < end[0] < 200 and start[1] == end[1]
    assert stroke(display, args, at=(0, 4)) == ((0, 4), (160, 4))
    (track,) = measured(start, end)
    assert all(contains(display, event["point"]) for event in track if "point" in event)
    assert track[-1]["kind"] == "up" and track[-2]["kind"] == "hold"
    assert track[-1]["at"] - track[-3]["at"] == 120


def test_unavailable_touch_capability_does_not_start_desktop_input():
    import pytest
    from computer_use import Computer, ComputerUseError

    with Computer() as device:
        with pytest.raises(ComputerUseError) as error:
            device.gesture((1, 2))
        assert error.value.code == "unsupported_operation"
