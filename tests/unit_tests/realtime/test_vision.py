# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Offline tests for the synchronous SDK boundary and the image sent to Qwen."""

import asyncio
import base64
import io
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PIL import Image

from computer_use_agent.realtime.vision import FrameSampler, WindowSource, encode_jpeg


def png(size=(120, 80), color="red"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG", icc_profile=b"private profile")
    return out.getvalue()


@pytest.mark.parametrize("size", [(3000, 1800), (1350, 2400), (1600, 1600), (120, 80)])
def test_jpeg_respects_both_edges_without_upscaling_or_private_metadata(size):
    encoded = encode_jpeg(png(size))
    with Image.open(io.BytesIO(encoded)) as image:
        assert image.format == "JPEG"
        assert "icc_profile" not in image.info
        width, height = image.size
        assert max(image.size) <= 1920 and min(image.size) <= 1080
        assert width <= size[0] and height <= size[1]
        assert width / height == pytest.approx(size[0] / size[1], abs=0.002)
        if size == (120, 80):
            assert image.size == size


def test_transparent_pixels_do_not_expose_hidden_colors():
    out = io.BytesIO()
    Image.new("RGBA", (32, 32), (255, 0, 0, 0)).save(out, "PNG")
    with Image.open(io.BytesIO(encode_jpeg(out.getvalue()))) as image:
        assert image.getpixel((16, 16)) == (255, 255, 255)


def test_noisy_image_fits_the_base64_wire_budget():
    out = io.BytesIO()
    Image.effect_noise((1920, 1080), 120).save(out, "PNG")
    encoded = encode_jpeg(out.getvalue())
    assert len(base64.b64encode(encoded)) <= 256 * 1024
    with Image.open(io.BytesIO(encoded)) as image:
        image.load()
        assert image.width / image.height == pytest.approx(16 / 9, abs=0.005)


def window(app_id=0, ref=0, title="Report"):
    return SimpleNamespace(app_id=app_id, window_ref=ref, title=title)


class Desktop:
    """No desktop read method. Any widening of the capture scope fails."""

    def __init__(self):
        self.windows = (window(), window(ref=4, title="Report copy"))
        self.stop_reasons = ()
        self.image = bytearray(png())
        self.captures = []
        self.thread = threading.get_ident()

    def list_windows(self, *, app_name):
        assert app_name == "Editor" and threading.get_ident() != self.thread
        return SimpleNamespace(windows=self.windows, stop_reasons=self.stop_reasons)

    def app(self, app_id):
        assert app_id == 0
        return self

    def read(self, *, window, view):
        assert window == 0 and view == "image" and threading.get_ident() != self.thread
        self.captures.append(window)
        return SimpleNamespace(screenshot=self.image)


def test_frame_uses_exact_window_and_preserves_input_and_wire_dimensions():
    async def scenario():
        desktop = Desktop()
        desktop.image = png((2400, 1350))
        source = WindowSource(desktop, "Editor", "Report")
        before = time.monotonic()
        frame = await source.capture()
        assert before <= frame.captured_at <= time.monotonic()
        assert frame.binding == (0, 0)
        assert frame.source_size == (2400, 1350)
        assert frame.size == (1920, 1080)
        with Image.open(io.BytesIO(frame.jpeg)) as image:
            assert frame.size == image.size
        desktop.image = png((2400, 1350), "blue")
        await source.check_target()
        desktop.image = png((2400, 1320))
        with pytest.raises(RuntimeError, match="size"):
            await source.check_target()

    asyncio.run(scenario())


@pytest.mark.parametrize("choices", [(), (window(title="Report 2"),), (window(), window(ref=2))])
def test_missing_or_ambiguous_title_never_captures(choices):
    desktop = Desktop()
    desktop.windows = choices
    with pytest.raises(RuntimeError):
        asyncio.run(WindowSource(desktop, "Editor", "Report").capture())
    assert not desktop.captures


@pytest.mark.parametrize("replacement", [window(app_id=1), window(ref=1), window(title="Other")])
def test_cannot_rebind_a_window_during_capture_or_action(replacement):
    async def scenario():
        desktop = Desktop()
        source = WindowSource(desktop, "Editor", "Report")
        await source.capture()
        desktop.windows = (replacement,)
        with pytest.raises(RuntimeError):
            await source.check_target()
        with pytest.raises(RuntimeError):
            await source.capture()
        assert desktop.captures == [0]

    asyncio.run(scenario())


def test_window_replaced_while_reading_never_returns_an_image():
    desktop = Desktop()
    read = desktop.read

    def replace_window(**kwargs):
        pixels = read(**kwargs)
        desktop.windows = (window(ref=9),)
        return pixels

    desktop.read = replace_window
    with pytest.raises(RuntimeError, match="during capture"):
        asyncio.run(WindowSource(desktop, "Editor", "Report").capture())


def test_missing_pixels_and_incomplete_discovery_never_fall_back_to_desktop():
    async def scenario():
        desktop = Desktop()
        source = WindowSource(desktop, "Editor", "Report")
        desktop.stop_reasons = ("catalogue truncated",)
        with pytest.raises(RuntimeError):
            await source.capture()
        assert not desktop.captures
        desktop.stop_reasons = ()
        desktop.image = None
        with pytest.raises(RuntimeError):
            await source.capture()
        assert desktop.captures == [0]

    asyncio.run(scenario())


def test_sampler_skips_busy_or_early_calls_and_deduplicates(monkeypatch):
    async def scenario():
        desktop = Desktop()
        source = WindowSource(desktop, "Editor", "Report")
        sampler = FrameSampler(source)
        clock = [0.0]
        monkeypatch.setattr("computer_use_agent.realtime.vision.monotonic", lambda: clock[0])
        first, concurrent = await asyncio.gather(sampler.sample(force=True), sampler.sample(force=True))
        assert first is not None and concurrent is None
        clock[0] = 0.99
        assert await sampler.sample() is None
        assert desktop.captures == [0]
        clock[0] = 1.0
        assert await sampler.sample() is None
        assert desktop.captures == [0, 0]
        desktop.image = png(color="blue")
        clock[0] = 2.0
        changed = await sampler.sample()
        assert changed is not None and changed.jpeg != first.jpeg
        assert await sampler.sample(force=True) is not None

    asyncio.run(scenario())


@pytest.mark.parametrize("fps", [0, -1, float("nan"), float("inf")])
def test_sampling_requires_positive_finite_rate(fps):
    with pytest.raises(ValueError):
        FrameSampler(None, fps)


@pytest.mark.parametrize("check_only", [False, True])
def test_cancel_drains_sdk_read_before_returning_or_reusing_source(check_only):
    async def scenario():
        desktop = Desktop()
        source = WindowSource(desktop, "Editor", "Report")
        sampler = FrameSampler(source)
        await sampler.sample(force=True)
        original = desktop.read
        started = asyncio.Event()
        release = threading.Event()
        loop = asyncio.get_running_loop()

        def blocked_read(**kwargs):
            loop.call_soon_threadsafe(started.set)
            assert release.wait(5)
            return original(**kwargs)

        desktop.read = blocked_read
        desktop.image = png((180, 120))
        pending = asyncio.create_task(source.check_target() if check_only else sampler.sample(force=True))
        try:
            await asyncio.wait_for(started.wait(), 2)
            for _ in range(2):
                pending.cancel()
                await asyncio.sleep(0)
                assert not pending.done()
            if not check_only:
                assert await sampler.sample(force=True) is None
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await pending
        # The discarded capture must not silently change the previous frame's dimensions.
        desktop.read = original
        with pytest.raises(RuntimeError, match="size"):
            await source.check_target()
        assert await sampler.sample(force=True) is not None

    asyncio.run(scenario())


def test_target_check_uses_the_submitted_frame_even_after_an_unsent_capture():
    async def scenario():
        desktop = Desktop()
        source = WindowSource(desktop, "Editor", "Report")
        submitted = await source.capture()
        desktop.image = png((180, 120))
        latest = await source.capture()
        await source.check_target()
        with pytest.raises(RuntimeError, match="size"):
            await source.check_target(reference=submitted)
        with pytest.raises(RuntimeError, match="window"):
            await source.check_target(reference=replace(latest, window_ref=9))
        desktop.image = png()
        await source.check_target(reference=submitted)

    asyncio.run(scenario())


def test_final_sample_ignores_interval_but_still_omits_duplicate_pixels(monkeypatch):
    async def scenario():
        desktop = Desktop()
        sampler = FrameSampler(WindowSource(desktop, "Editor", "Report"), fps=0.5)
        monkeypatch.setattr("computer_use_agent.realtime.vision.monotonic", lambda: 1.0)
        assert sampler.interval == 2.0
        first = await sampler.sample(force=True)
        assert await sampler.sample(final=True) is None
        assert desktop.captures == [0, 0]
        desktop.image = png(color="blue")
        assert await sampler.sample() is None
        assert (await sampler.sample(final=True)).jpeg != first.jpeg
        assert await sampler.sample(force=True) is not None

    asyncio.run(scenario())
