# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""One display per observation, including after crossing the virtual desktop origin."""

import time
import unittest
from dataclasses import replace
from unittest.mock import Mock, call, patch

from computer_use.realtime_interface import evidence
from computer_use.realtime_interface.desktop import Screen, Screenshot
from computer_use.realtime_interface.evidence import image_point
from computer_use.realtime_interface.tests.test_runtime import pixels, rig


def monitor(name, x, y, w, h, scale):
    return {"id": name, "x": x, "y": y, "width": w, "height": h, "pixelWidth": w * scale, "pixelHeight": h * scale}


def frame_stream(frame):
    def latest(**_):
        return replace(frame, confirmed_at=time.time())

    return Mock(latest=latest)


class DisplayTests(unittest.TestCase):
    def test_cross_display_resets_pixels_and_keeps_old_coordinates(self):
        left = monitor("left", -4, -2, 4, 2, 2)
        primary = monitor("main", 0, 0, 8, 4, 1)
        # Independent producers may both publish sequence 1 at the same resolution.
        stream1 = frame_stream(replace(pixels(1), origin=(-4, -2), scale=(2, 2)))
        stream2 = frame_stream(replace(pixels(1), origin=(0, 0), scale=(1, 1), pixels=bytes([255, 0, 0, 255]) * 32))
        computer = Mock(
            _frame_display=Mock(side_effect=[left, left, primary]),
            _watch_display=Mock(side_effect=[stream1, stream2]),
        )
        camera = Screen(computer, max_side=4)
        self.addCleanup(camera.close)
        camera.follow((-4, -2, 4, 2))
        first = camera.read(0)
        camera.follow((-3, -2, 3, 2))
        stream1.close.assert_not_called()
        camera.follow((0, 0, 8, 4))
        second = camera.read(0)
        stream1.close.assert_called_once()
        self.assertNotEqual(first.jpeg, second.jpeg)
        self.assertEqual(first.point(2, 1), (-2, -1))
        self.assertEqual(second.point(2, 1), (4, 2))
        rect = {"x": -3, "y": -2, "width": 2, "height": 2, "space": "macos:screen"}
        self.assertEqual(image_point({"geometry.bounds": rect}, first), [2, 1])
        self.assertIsNone(image_point({"geometry.bounds": rect}, second))

    def test_hybrid_replaces_speculative_primary_and_stability_follows_back(self):
        primary = monitor("primary", 0, 0, 4, 2, 2)
        above = monitor("above", 0, -4, 8, 4, 1)
        bounds = (1, -4, 6, 3)
        self.enterContext(patch.object(evidence, "window_bounds", return_value=bounds))
        with rig(interval=None) as (runtime, _, _, camera):
            p = replace(pixels(1), origin=(0, 0), scale=(2, 2))
            a = replace(pixels(1), origin=(0, -4), scale=(1, 1))
            streams = [frame_stream(frame) for frame in (p, a, p)]
            select = Mock(side_effect=[primary, above, primary])
            watch = Mock(side_effect=streams)
            camera.configure_mock(_frame_display=select, _watch_display=watch)
            with runtime:
                view = runtime.observe(timeout=3)
                self.assertEqual(view.state()["screen"]["display"], "above")
                self.assertEqual(view.window_bounds, bounds)
                self.assertEqual(view.image.point(2, 1), (4, -2))
                self.assertEqual(runtime.latest_image().origin, (0, 0))
                self.assertEqual(view.image.point(2, 1), (4, -2))
                self.assertEqual(select.call_args_list, [call(None), call(bounds), call(None)])
                self.assertEqual([c.args[0] for c in watch.call_args_list], ["primary", "above", "primary"])
            for stream in streams:
                stream.close.assert_called_once()

    def test_rescale_same_display_without_reusing_original_mapping(self):
        first = monitor("screen", 0, 0, 4, 2, 2)
        second = monitor("screen", 0, 0, 8, 4, 1)
        stream = frame_stream(replace(pixels(1), origin=(0, 0), scale=(2, 2)))
        computer = Mock(_frame_display=Mock(side_effect=[first, second]), _watch_display=Mock(return_value=stream))
        camera = Screen(computer, max_side=4)
        self.addCleanup(camera.close)
        camera.follow()
        camera.read(0)
        self.assertIsNotNone(camera.previous)
        self.assertTrue(camera.follow())
        self.assertIsNone(camera.previous)
        stream.close.assert_called_once()

    def test_same_frame_id_reuses_pixels_only_with_unchanged_geometry(self):
        original = pixels(1)
        changed = bytes([255, 0, 0, 255]) * 32
        for geometry in ({"origin": (0, 0)}, {"scale": (1, 1)}, {"width": 4, "height": 8}):
            with self.subTest(geometry=geometry):
                stream = Mock()
                stream.latest.side_effect = [original, original, replace(original, pixels=changed, **geometry)]
                camera = Screen(Mock(watch=Mock(return_value=stream)), max_side=4)
                self.addCleanup(camera.close)
                first = camera.read(0)
                self.assertIs(camera.read(0).jpeg, first.jpeg)
                self.assertNotEqual(camera.read(0).jpeg, first.jpeg)

    def test_windows_mixed_dpi_uses_physical_coordinates_once(self):
        # UIA and per-monitor-aware capture both report physical pixels even
        # when desktop scaling is 125% or 150%. JPEG downsampling is separate.
        for factor in (1.25, 1.5):
            width, height = int(1600 * factor), int(900 * factor)
            frame = replace(pixels(1), width=width, height=height, origin=(-width, -120), scale=(1, 1))
            shot = Screenshot(b"", 1600, 900, frame, source=(width, height))
            center = (-width / 2, height / 2 - 120)
            self.assertEqual(shot.point(800, 450), center)
            box = {"space": "windows:screen", "x": center[0] - 8, "y": center[1] - 5, "width": 16, "height": 10}
            self.assertEqual(image_point({"geometry.bounds": box}, shot), [800, 450])
