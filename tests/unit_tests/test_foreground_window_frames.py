# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Foreground window frames still go through native capture and scope validation."""

import asyncio
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use.client.watch import ensure_capture_frames, ensure_observation_frames, frame_controller
from computer_use.frames.ring import FrameRing
from computer_use.interaction.agent.requests import ObserveUI
from computer_use.native.contracts import Binding
from computer_use.protocol.captures import capture_metadata, capture_source, decode_capture
from computer_use.protocol.execution import decode_capture_request
from computer_use.protocol.png import validate_png
from PIL import Image


def test_exact_window_capture_does_not_replace_watch_for_each_companion(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    wire = SimpleNamespace(
        platform="macos",
        capabilities={"nativeFrameStreamV1", "nativeWindowFrameV1"},
        request=AsyncMock(),
    )
    state = SimpleNamespace(selection=None, name="App", selector="App")
    controller = SimpleNamespace(transport=wire, state=lambda _: state, input_mode="foreground")
    monkeypatch.setattr(FrameRing, "open", Mock(side_effect=FileNotFoundError))

    async def run():
        with frame_controller(controller):
            await ensure_observation_frames(controller, ObserveUI(object(), "both", False, None))
            await ensure_capture_frames(kind="window", target=Binding("session", "app", "main", "window"))
            wire.request.assert_not_awaited()
            controller.input_mode = "default"
            await ensure_observation_frames(controller, ObserveUI(object(), "image", False, None))
            assert [call.args[1]["action"] for call in wire.request.await_args_list] == ["start", "stop"]

    asyncio.run(run())


@pytest.mark.parametrize("features", [set(), {"nativeVisualSurfaceQuery"}])
@pytest.mark.parametrize("mode", ["default", "foreground"])
def test_known_session_without_frame_stream_keeps_the_original_connection(monkeypatch, features, mode):
    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    wire = SimpleNamespace(
        session="negotiated", platform="windows", capabilities=features, connect=AsyncMock(), request=AsyncMock(),
    )
    state = SimpleNamespace(selection=None, name="App", selector="App")
    controller = SimpleNamespace(transport=wire, state=lambda _: state, input_mode=mode)

    async def run():
        with frame_controller(controller):
            await ensure_observation_frames(controller, ObserveUI(object(), "image", False, None))
            await ensure_capture_frames(kind="window", target=Binding("negotiated", "app", "main", "window"))

    asyncio.run(run())
    wire.connect.assert_not_awaited()
    wire.request.assert_not_awaited()


def test_frame_request_is_scoped_and_ocr_keeps_the_original_capture():
    target = {"session": "s", "instance": "a", "rootWindow": "w", "surface": "surf", "node": None, "capture": None}
    request = {
        "operation": "op",
        "kind": "window",
        "target": target,
        "maxDimension": 512,
        "windowFrame": "cua0123456789abcdef",
    }
    assert decode_capture_request(request) == request
    with pytest.raises(ValueError):
        decode_capture_request(dict(request, visualText=True))
    with pytest.raises(ValueError):
        decode_capture_request(dict(request, windowFrame="../some-file"))
    with pytest.raises(ValueError):
        decode_capture_request(
            dict(request, kind="desktop", target=dict(target, rootWindow=None, instance=None, surface=None))
        )


def test_shared_window_frame_keeps_stream_provenance_and_validates_before_opening():
    key = "cua0123456789abcdef"
    source = {
        "kind": "stream", "pid": 82, "windowId": 9, "frameId": "b" * 64 + ":47",
        "capturedNs": "300", "confirmedNs": "400", "capturedMonotonicNs": "100", "confirmedMonotonicNs": "200",
    }
    item = {
        "id": "capture", "scope": "s", "kind": "window", "width": 1, "height": 1,
        "startedAt": 1, "completedAt": 2, "windowFrame": key, "pixelSource": source,
    }
    load = Mock(return_value=bytes([50, 60, 70, 255]))
    png = decode_capture(item, "window", "s", window_frame=(key, load))
    assert capture_source(png)["pixelSource"] == source
    assert "windowFrame" not in capture_metadata(png)
    invalid = {**item, "pixelSource": {**source, "confirmedMonotonicNs": "90"}}
    with pytest.raises(ValueError, match="confirmation precedes"):
        decode_capture(invalid, "window", "s", window_frame=(key, load))
    load.assert_called_once_with(key, 1, 1)


def test_only_the_requested_frame_becomes_a_fresh_capture():
    key = "cua0123456789abcdef"
    pixels = bytes([255, 0, 15, 255, 20, 12, 45, 128])
    item = {
        "id": "one",
        "scope": "s",
        "kind": "window",
        "width": 2,
        "height": 1,
        "startedAt": 1,
        "completedAt": 2,
        "windowFrame": key,
    }
    loader = Mock(return_value=pixels)

    def read(**changes):
        return decode_capture(dict(item, **changes), "window", "s", window_frame=(key, loader))

    first = read()
    second = read(id="two")
    assert validate_png(first) == (2, 1)
    assert bytes(first) == bytes(second)
    assert Image.open(BytesIO(first)).tobytes() == pixels
    assert first is not second
    assert capture_metadata(first)["id"] == "one" and capture_metadata(second)["id"] == "two"
    first[0] = 0
    assert second[0] == 137
    with pytest.raises(ValueError):
        decode_capture(item, "window", "s")
    with pytest.raises(ValueError):
        read(windowFrame="cua1234567890abcdef")
    with pytest.raises(ValueError):
        read(scope="wrong")
    with pytest.raises(ValueError):
        read(png="untrusted")
    assert loader.call_count == 2
    loader.return_value = pixels[:-1]
    with pytest.raises(ValueError):
        read()


def test_reinitialized_png_uses_the_regular_renderer(monkeypatch):
    from computer_use.protocol.png import rgba_png
    from computer_use.session.image_coordinates import ImageCoordinates
    from computer_use.visual import rulers

    png = rgba_png(1, 1, bytes([1, 2, 3, 255]))
    replacement = BytesIO()
    Image.new("RGBA", (2, 2), (10, 20, 30, 255)).save(replacement, format="PNG")
    png.__init__(replacement.getvalue())
    coordinates = ImageCoordinates((2, 2), (4, 4), (0, 0))
    fast_encoder = Mock(wraps=rgba_png)
    monkeypatch.setattr(rulers, "rgba_png", fast_encoder)
    assert validate_png(rulers.render_screenshot(png, coordinates)) == (4, 4)
    fast_encoder.assert_not_called()


def test_presenting_local_frame_retains_pixels_and_skips_the_slow_png_encoder(monkeypatch):
    from computer_use.protocol.png import rgba_png
    from computer_use.session.image_coordinates import ImageCoordinates
    from computer_use.visual.rulers import MARGINS, render_screenshot

    pixels = bytes([3, 8, 255, 13]) * 200 * 100
    original = rgba_png(200, 100, pixels)
    coordinates = ImageCoordinates((200, 100), (200 + MARGINS[0], 100 + MARGINS[1]), MARGINS)
    monkeypatch.setattr(Image.Image, "save", Mock(side_effect=AssertionError("expensive second encoding")))
    presented = render_screenshot(original, coordinates)
    assert validate_png(presented) == coordinates.delivered_size
    assert Image.open(BytesIO(presented)).crop((0, 0, 200, 100)).tobytes() == pixels


def test_local_frame_accepts_only_the_requested_payload_from_a_page_rounded_mapping(monkeypatch):
    import mmap
    import struct

    data = bytearray(mmap.PAGESIZE)
    data[:8] = struct.pack("<II", 2, 1)
    data[64:72] = b"original"
    monkeypatch.setattr(FrameRing, "open", lambda name, track: FrameRing(name, memoryview(data), shm=Mock()))
    assert FrameRing.read_window("cua0123456789abcdef", 2, 1) == b"original"
    with pytest.raises(ValueError):
        FrameRing.read_window("cua0123456789abcdef", 1, 2)


def test_repeated_frame_checks_reuse_only_byte_identical_pixels(monkeypatch):
    from computer_use.protocol.png import rgba_png
    from computer_use.session import images

    source = rgba_png(2, 1, bytes(range(8)))
    digest = Mock(wraps=images.hashlib.sha256)
    monkeypatch.setattr(images.hashlib, "sha256", digest)
    images.register_image(source, {"kind": "window"}, lambda image: "window")
    for _ in range(4):
        assert images.is_coordinate_screenshot(source)
    assert digest.call_count == 1
    # Memoryview mutations bypass PNG.__setitem__.
    memoryview(source)[31] ^= 1
    assert not images.is_coordinate_screenshot(source)


def test_joint_read_starts_the_exact_window_catalogue_alongside_accessibility(monkeypatch):
    from computer_use.interaction.read.acquisition.components.support import catalogue_options

    monkeypatch.setenv("COMPUTER_USE_LIVE_OBSERVATION", "1")
    port = SimpleNamespace(
        platform="macos",
        capabilities={"nativeWindowCaptureCatalogueV1", "nativeCapture", "nativeWindowFrameV1"},
    )
    with frame_controller(SimpleNamespace(input_mode="foreground", transport=port)):
        assert catalogue_options(port, combined=True) == {"window_capture_catalogue": True}
        assert catalogue_options(port, combined=False) == {}


def test_presentation_checks_the_frozen_pixels_and_disallows_a_changed_view(monkeypatch):
    from computer_use.session import images
    from computer_use.session.image_coordinates import ImageCoordinates

    key = "cua0123456789abcdef"
    item = {
        "id": "one",
        "scope": "s",
        "kind": "window",
        "width": 2,
        "height": 1,
        "startedAt": 1,
        "completedAt": 2,
        "windowFrame": key,
    }
    source = decode_capture(item, "window", "s", window_frame=(key, lambda *_: bytes(range(8))))
    images.register_image(source, {"kind": "window"}, lambda _: "window")
    digest = Mock(wraps=images.hashlib.sha256)
    monkeypatch.setattr(images.hashlib, "sha256", digest)
    view = images.screenshot_presentation(source, bytes(source), ImageCoordinates((2, 1), (2, 1), (0, 0)))
    assert images.is_coordinate_screenshot(view)
    assert images.is_coordinate_screenshot(bytes(view))
    assert not digest.called
    memoryview(view)[20] ^= 1
    assert not images.is_coordinate_screenshot(view)


def test_repeated_rulers_keep_only_the_blank_template(monkeypatch):
    from computer_use.protocol.png import rgba_png
    from computer_use.session.image_coordinates import ImageCoordinates
    from computer_use.visual import rulers

    width, height = 302, 147
    coordinates = ImageCoordinates((width, height), (width + 64, height + 38), rulers.MARGINS)
    draw = Mock(wraps=rulers.frame_screenshot)
    monkeypatch.setattr(rulers, "frame_screenshot", draw)
    for pixel in (b"\xfe\x00\x00\xff", b"\x00\x00\xfb\x00"):
        content = pixel * width * height
        rendered = rulers.render_screenshot(rgba_png(width, height, content), coordinates)
        with Image.open(BytesIO(rendered)) as image:
            assert image.crop((0, 0, width, height)).tobytes() == content
    assert draw.call_count == 1


def test_equal_live_frames_reuse_drawing_without_reusing_delivery_authority(monkeypatch):
    from computer_use.interaction.read.delivery import screenshot
    from computer_use.session import images

    key = "cua0123456789abcdef"
    item = {
        "scope": "scope", "kind": "window", "width": 100, "height": 80,
        "startedAt": 1, "completedAt": 2, "windowFrame": key,
    }
    seen = []
    draw = Mock(wraps=images.render_screenshot)
    monkeypatch.setattr(images, "render_screenshot", draw)

    def read(token, previous=None, color=32):
        def loader(*_):
            return bytes([color, 0, 128, 255]) * 100 * 80

        source = decode_capture(dict(item, id=token), "window", "scope", window_frame=(key, loader))
        images.image_digest(source, previous=previous)
        binding = {"kind": "window", "delivered": lambda *_: seen.append(token)}
        images.register_image(source, binding, lambda _: token)
        pixels, coordinates = screenshot.prepare_pixels(source)
        view = images.screenshot_presentation(source, pixels, coordinates)
        return source, view

    first, original = read("one")
    second, repeated = read("two", first)
    assert draw.call_count == 1
    assert repeated == original and bytes(repeated) is not bytes(original)
    assert images.presented_capture(repeated) is second
    assert images.presented_capture(bytes(original)) is first
    images.image_delivered(repeated)
    assert seen == ["two"]
    memoryview(original)[40] ^= 1
    assert not images.is_coordinate_screenshot(original)
    assert images.is_coordinate_screenshot(repeated)
    _, changed = read("three", second, color=33)
    assert changed != repeated and draw.call_count == 2
    _, scaled = screenshot.prepare_pixels(second, budget=(80, 6400))
    assert scaled.delivered_size[0] <= 80 and draw.call_count == 3
