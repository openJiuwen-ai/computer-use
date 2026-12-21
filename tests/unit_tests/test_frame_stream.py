# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Latest-frame ring keeps only the newest published image."""

import pytest
from computer_use.frames.layout import dirty_regions
from computer_use.frames.ring import FrameRing, new_ring_name
from computer_use.frames.stream import FrameStream


def _pixels(width, height, value):
    return bytes([value, 0, 0, 255]) * (width * height)


def test_slow_reader_receives_only_the_latest_frame():
    name = new_ring_name()
    writer = FrameRing.create(name, width=2, height=2, kind="desktop")
    reader = FrameRing.open(name)
    try:
        first = _pixels(2, 2, 1)
        second = _pixels(2, 2, 2)
        third = _pixels(2, 2, 3)
        writer.publish(first)
        writer.publish(second, previous=first)
        writer.publish(third, previous=second)
        slot = reader.latest()
        assert slot is not None
        assert slot["seq"] == 3
        assert slot["pixels"] == third
    finally:
        reader.close()
        writer.unlink()


def test_unchanged_pixels_confirm_the_current_frame_without_a_new_sequence():
    name = new_ring_name()
    writer = FrameRing.create(name, width=2, height=1, kind="window")
    reader = FrameRing.open(name)
    stream = FrameStream(reader, lambda: None)
    try:
        pixels = _pixels(2, 1, 7)
        writer.publish(pixels)
        first = stream.latest()
        seq, published = writer.publish(pixels, previous=pixels)
        again = stream.latest()
        assert published is False
        assert seq == 1
        assert first.changed is True
        assert again.changed is False
        assert again.frame_id == first.frame_id
        assert again.confirmed_at >= first.captured_at
    finally:
        stream.close()
        writer.unlink()


def test_dirty_regions_cover_only_the_changed_pixels():
    width, height, stride = 4, 2, 16
    previous = _pixels(width, height, 0)
    current = bytearray(previous)
    current[0:4] = bytes([9, 0, 0, 255])
    dirty = dirty_regions(previous, bytes(current), width, height, stride, tile=2)
    assert dirty
    left, top, box_width, box_height = dirty[0]
    assert left == 0 and top == 0
    assert box_width >= 1 and box_height >= 1
    assert dirty_regions(previous, previous, width, height, stride) == ()


def test_watch_rejects_an_out_of_range_frame_rate():
    from computer_use.client.watch import watch
    from computer_use.errors import ComputerUseError

    class Controller:
        transport = None
        _executor = None

    with pytest.raises(ComputerUseError):
        import asyncio

        asyncio.run(watch(Controller(), kind="desktop", fps=0))
