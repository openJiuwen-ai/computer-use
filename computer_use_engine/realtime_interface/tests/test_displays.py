# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""One display per observation, including after crossing the virtual desktop origin."""

import time
from dataclasses import replace
from unittest.mock import Mock

from computer_use.realtime_interface.desktop import Screen
from computer_use.realtime_interface.evidence import image_point
from computer_use.realtime_interface.tests.test_runtime import pixels


def monitor(name, x, y, w, h, scale):
    return {"id": name, "x": x, "y": y, "width": w, "height": h, "pixelWidth": w * scale, "pixelHeight": h * scale}


def test_cross_display_resets_pixels_and_keeps_old_coordinates():
    computer = Mock()
    camera = Screen(computer, max_side=4)
    left = monitor("left", -4, -2, 4, 2, 2)
    primary = monitor("main", 0, 0, 8, 4, 1)
    computer._frame_display.side_effect = [left, left, primary]
    stream1, stream2 = Mock(), Mock()
    computer._watch_display.side_effect = [stream1, stream2]
    # Independent producers may both publish sequence 1 at the same resolution.
    stream1.latest.return_value = replace(pixels(1), origin=(-4, -2), scale=(2, 2))
    stream2.latest.return_value = replace(pixels(1), origin=(0, 0), scale=(1, 1), pixels=bytes([255, 0, 0, 255]) * 32)
    camera.follow((-4, -2, 4, 2))
    first = camera.read(0)
    camera.follow((-3, -2, 3, 2))
    stream1.close.assert_not_called()
    camera.follow((0, 0, 8, 4))
    second = camera.read(0)
    stream1.close.assert_called_once()
    assert first.jpeg != second.jpeg
    assert first.point(2, 1) == (-2, -1)
    assert second.point(2, 1) == (4, 2)
    rect = {"x": -3, "y": -2, "width": 2, "height": 2, "space": "macos:screen"}
    assert image_point({"geometry.bounds": rect}, first) == [2, 1]
    assert image_point({"geometry.bounds": rect}, second) is None
    camera.close()


def test_hybrid_replaces_speculative_primary_and_stability_follows_back(monkeypatch):
    from computer_use.realtime_interface import evidence
    from computer_use.realtime_interface.tests.test_runtime import rig

    primary = monitor("primary", 0, 0, 4, 2, 2)
    above = monitor("above", 0, -4, 8, 4, 1)
    bounds = (1, -4, 6, 3)
    monkeypatch.setattr(evidence, "window_bounds", lambda capture, native: bounds)
    with rig(interval=None) as (runtime, _, _, camera):
        p = replace(pixels(1), origin=(0, 0), scale=(2, 2))
        a = replace(pixels(1), origin=(0, -4), scale=(1, 1))
        streams = [Mock(), Mock(), Mock()]
        for stream, frame in zip(streams, (p, a, p), strict=True):
            stream.latest.side_effect = lambda frame=frame, **_: replace(frame, confirmed_at=time.time())
        camera._watch_display.side_effect = streams
        camera._frame_display.side_effect = [primary, above, primary]
        with runtime:
            view = runtime.observe(timeout=3)
            assert view.state()["screen"]["display"] == "above"
            assert view.window_bounds == bounds
            assert view.image.point(2, 1) == (4, -2)
            assert runtime.latest_image().origin == (0, 0)
            assert view.image.point(2, 1) == (4, -2)
            assert [call.args[0] for call in camera._frame_display.call_args_list] == [None, bounds, None]
            assert [call.args[0] for call in camera._watch_display.call_args_list] == ["primary", "above", "primary"]
        for stream in streams:
            stream.close.assert_called_once()


def test_rescale_same_display_without_reusing_original_mapping():
    computer = Mock()
    camera = Screen(computer, max_side=4)
    first = monitor("screen", 0, 0, 4, 2, 2)
    second = monitor("screen", 0, 0, 8, 4, 1)
    computer._frame_display.side_effect = [first, second]
    camera.follow()
    camera.start()
    assert camera.follow()
    assert camera.previous is None
    computer._watch_display.return_value.close.assert_called_once()


def test_windows_mixed_dpi_uses_physical_coordinates_once():
    from computer_use.realtime_interface.desktop import Screenshot

    # UIA and per-monitor-aware capture both report physical pixels even
    # when desktop scaling is 125% or 150%. JPEG downsampling is separate.
    for factor in (1.25, 1.5):
        width, height = int(1600 * factor), int(900 * factor)
        frame = replace(pixels(1), width=width, height=height, origin=(-width, -120), scale=(1, 1))
        shot = Screenshot(b"", 1600, 900, frame, source=(width, height))
        center = (-width / 2, height / 2 - 120)
        assert shot.point(800, 450) == center
        box = {"space": "windows:screen", "x": center[0] - 8, "y": center[1] - 5, "width": 16, "height": 10}
        assert image_point({"geometry.bounds": box}, shot) == [800, 450]
