# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows desktop resampling uses synthetic frames only."""

import random
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use import Frame
from computer_use.realtime_interface import desktop
from PIL import Image


def _frame(size):
    return Frame(
        "capture:1",
        10,
        10,
        True,
        "desktop",
        0,
        0,
        *size,
        (-10, 7),
        (1.5, 1.5),
        (),
        random.Random(81).randbytes(size[0] * size[1] * 4),
    )


@pytest.mark.parametrize("size,side", [((2560, 1600), 1600), ((547, 829), 517), ((4801, 207), 1200)])
def test_windows_thumbnail_matches_full_rgb_and_jpeg_exactly(monkeypatch, size, side):
    frame = _frame(size)
    expected = Image.frombytes("RGB", size, frame.pixels, "raw", "BGRX")
    thumb = expected.resize((96, 54), Image.Resampling.BOX).tobytes()
    expected.thumbnail((side, side), Image.Resampling.LANCZOS, reducing_gap=1.5 if max(size) >= 4800 else 2.0)
    buffer = BytesIO()
    expected.save(buffer, "JPEG", quality=85, subsampling=0)

    threads = set()
    thumbnail, save = Image.Image.thumbnail, Image.Image.save

    def resize(image, *args, **kwargs):
        threads.add(threading.get_ident())
        return thumbnail(image, *args, **kwargs)

    def checked_save(image, *args, **kwargs):
        assert image.mode == "RGB" and image.size == expected.size
        assert image.tobytes() == expected.tobytes()
        return save(image, *args, **kwargs)

    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(Image.Image, "thumbnail", resize)
    monkeypatch.setattr(Image.Image, "save", checked_save)
    camera = Mock()
    camera.watch.return_value.latest.return_value = frame
    screen = desktop.Screen(camera, side, thumbnail_size=(96, 54))
    try:
        shot = screen.read(10)
        assert shot.jpeg == buffer.getvalue()
        assert shot.thumbnail_rgb == thumb
        assert shot.source == size and (shot.width, shot.height) == expected.size
        assert shot.frame == replace(frame, pixels=b"")
        assert threading.get_ident() in threads and len(threads) > 1
    finally:
        screen.close()


def test_screen_reuses_resize_pool_and_preserves_static_confirmations(monkeypatch):
    pools = []

    def create_pool(*args, **kwargs):
        pool = ThreadPoolExecutor(*args, **kwargs)
        pools.append(pool)
        return pool

    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(desktop, "ThreadPoolExecutor", create_pool)
    frame = _frame((800, 600))
    camera = Mock()
    camera.watch.return_value.latest.side_effect = [
        frame,
        replace(frame, confirmed_at=11, changed=False),
        replace(frame, frame_id="capture:2", confirmed_at=12),
    ]
    screen = desktop.Screen(camera, 512)
    try:
        first = screen.read(10)
        second = screen.read(11)
        assert second.jpeg is first.jpeg and second.frame.confirmed_at == 11
        assert screen.read(12).frame.frame_id == "capture:2"
        assert len(pools) == 1
    finally:
        screen.close()
    with pytest.raises(RuntimeError):
        pools[0].submit(int)


@pytest.mark.parametrize(
    "platform,kind,side", [("darwin", "desktop", 512), ("win32", "window", 512), ("win32", "desktop", 800)]
)
def test_other_images_do_not_start_a_resize_pool(monkeypatch, platform, kind, side):
    monkeypatch.setattr(desktop, "sys", SimpleNamespace(platform=platform))
    pool = Mock()
    monkeypatch.setattr(desktop, "ThreadPoolExecutor", pool)
    camera = Mock()
    camera.watch.return_value.latest.return_value = replace(_frame((800, 600)), kind=kind)
    screen = desktop.Screen(camera, side)
    try:
        assert screen.read(10).jpeg
        pool.assert_not_called()
    finally:
        screen.close()
