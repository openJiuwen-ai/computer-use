# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Public SDK read results preserve the capture facts behind the delivered PNG."""

import base64
from io import BytesIO
from types import SimpleNamespace

import pytest
from computer_use import ImageMetadata, ImageSpec
from computer_use.errors import ComputerUseError
from computer_use.frames.observation import WindowObservation
from computer_use.frames.output import render_image
from computer_use.protocol.captures import capture_metadata, decode_capture
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import register_image, screenshot_presentation
from computer_use.session.observation import bind_observation_presentation, lazy_observation
from PIL import Image


class _Document:
    @property
    def text(self):
        pytest.fail("Reading screenshot metadata must not render the observation document")


def _png(size):
    buffer = BytesIO()
    with Image.new("RGB", size) as image:
        image.save(buffer, format="PNG")
    return buffer.getvalue()


def _observation(source=None, **options):
    packet = {
        "id": "image-1",
        "kind": "window",
        "scope": "surface-1",
        "startedAt": 10250,
        "completedAt": 11750,
        "width": 40,
        "height": 20,
        "png": base64.b64encode(_png((40, 20))).decode("ascii"),
    }
    if source:
        packet["pixelSource"] = source
    return lazy_observation(_Document(), decode_capture(packet, "window", **options))


def test_screenshot_metadata_keeps_the_public_record_lazy_and_unchanged():
    assert lazy_observation(_Document()).screenshot_metadata is None
    observation = _observation()
    metadata = observation.screenshot_metadata
    assert set(observation) == {"text", "screenshot", "preparation"}
    assert metadata.source == "unknown"
    assert (metadata.started_at, metadata.completed_at) == (10.25, 11.75)
    assert metadata.captured_at is metadata.confirmed_at is None
    assert metadata.source_size == metadata.output_size == (40, 20)
    with pytest.raises(AttributeError):
        metadata.source = "stream"


def test_native_screenshot_metadata_maps_only_the_delivered_content():
    observation = _observation({"kind": "native", "pid": 91, "windowId": 73})
    coordinates = ImageCoordinates((40, 20), (22, 11), margins=(2, 1))
    bind_observation_presentation(observation, _Document(), _png((22, 11)), coordinates=coordinates)
    metadata = observation.screenshot_metadata
    assert (metadata.source, metadata.pid, metadata.window_id) == ("native", 91, 73)
    assert metadata.captured_at is metadata.confirmed_at is metadata.frame_id is None
    assert metadata.source_size == (40, 20)
    assert metadata.output_size == (22, 11)
    assert metadata.source_rect == (0, 0, 40, 20)
    assert metadata.source_point((10, 5)) == (20, 10)
    with pytest.raises(ComputerUseError, match="ruler margin"):
        metadata.source_point((20, 5))


@pytest.fixture
def stream_source():
    return {
        "kind": "stream",
        "pid": 91,
        "windowId": 73,
        "frameId": "a" * 64 + ":1",
        "capturedNs": "8000000000",
        "confirmedNs": "11000000000",
        "capturedMonotonicNs": "1000000000",
        "confirmedMonotonicNs": "4000000000",
    }


def test_read_can_reuse_pixels_captured_before_the_read_and_confirmed_during_it(stream_source):
    observation = _observation(stream_source)
    metadata = observation.screenshot_metadata
    assert isinstance(metadata, ImageMetadata)
    assert "pixelSource" not in capture_metadata(observation.source_screenshot)
    assert (metadata.source, metadata.pid, metadata.window_id) == ("stream", 91, 73)
    assert metadata.frame_id == stream_source["frameId"]
    assert metadata.content_version == metadata.frame_id
    assert (metadata.captured_at, metadata.confirmed_at) == (8.0, 11.0)
    assert (metadata.started_at, metadata.completed_at) == (10.25, 11.75)


@pytest.mark.parametrize("change", [
    {"confirmedMonotonicNs": "999999999"}, {"capturedNs": 10.5}, {"frameId": "raw-ring:1"}, {"pid": True},
])
def test_invalid_frame_provenance_is_rejected(stream_source, change):
    with pytest.raises(ValueError):
        _observation({**stream_source, **change})


def test_delivery_retains_registered_version_without_promoting_an_equal_copy():
    observation = _observation({"kind": "native", "pid": 91, "windowId": 73})
    png = observation.source_screenshot
    register_image(png, {}, lambda _: "")
    raw = bytes(png)
    version = observation.screenshot_metadata.content_version
    assert version and version == render_image(raw, ImageSpec()).content_version
    assert render_image(raw, ImageSpec()).metadata.window_id == 73
    assert render_image(memoryview(raw).tobytes(), ImageSpec()).metadata.window_id is None


def test_edited_png_cannot_recover_the_original_stream_identity(stream_source):
    original = _observation(stream_source)
    png = original.source_screenshot
    register_image(png, {}, lambda _: "")
    retained = render_image(png, ImageSpec())
    buffer = BytesIO()
    with Image.new("RGB", (40, 20), "red") as replacement:
        replacement.save(buffer, format="PNG")
    png[:] = buffer.getvalue()
    assert original.screenshot_metadata.frame_id is None
    assert render_image(png, ImageSpec()).metadata.confirmed_at is None
    assert retained.metadata.frame_id == stream_source["frameId"]


def test_rendering_a_registered_presentation_returns_to_the_actual_original(stream_source):
    original = _observation(stream_source)
    png = original.source_screenshot
    register_image(png, {}, lambda _: "")
    mapping = ImageCoordinates((40, 20), (22, 11), margins=(2, 1))
    public = screenshot_presentation(png, _png((22, 11)), mapping)
    output = render_image(public, ImageSpec(max_size=(20, 10)))
    assert output.metadata.frame_id == stream_source["frameId"]
    assert output.source_size == (40, 20)
    assert output.source_point((10, 5)) == (20, 10)
    bind_observation_presentation(original, _Document(), public, coordinates=mapping)
    assert original.screenshot_metadata.frame_id == stream_source["frameId"]
    public[-1] ^= 1
    assert original.screenshot_metadata.frame_id is None
    assert original.screenshot_metadata.confirmed_at is None
    assert render_image(png, ImageSpec()).metadata.frame_id == stream_source["frameId"]


def test_window_fallback_preserves_interval_and_never_infers_confirmation_from_request_time(monkeypatch):
    observation = _observation({"kind": "native", "pid": 91, "windowId": 73})
    app = SimpleNamespace(read=lambda **_: observation)
    window = SimpleNamespace(title="Test", app_id=1, window_ref=2)
    computer = SimpleNamespace(
        list_windows=lambda **_: SimpleNamespace(windows=(window,), stop_reasons=()), app=lambda _: app,
    )
    monkeypatch.setattr("computer_use.frames.observation.monotonic_ns", lambda: 23_000_000_001)
    output, reference, binding = WindowObservation(computer, "Editor", "Test").read(ImageSpec())
    assert binding == (1, 2) and reference == 23.000000001
    detail = render_image(output, ImageSpec(max_size=(10, 5)), crop=(0, 0, 500, 500))
    facts = detail.metadata
    assert facts.read_started_monotonic_ns == 23_000_000_001
    assert facts.source == "native" and facts.window_id == 73
    assert facts.confirmed_monotonic_ns is facts.confirmed_at is facts.captured_at is None
    assert facts.source_rect == (0, 0, 20, 10) and facts.output_size == (10, 5)
    assert facts.source_point((5, 2)) == (10, 4)


def test_composite_screenshot_has_an_interval_without_a_single_window_or_frame():
    first = _observation({"kind": "native", "pid": 91, "windowId": 73})
    second = _observation({"kind": "native", "pid": 91, "windowId": 74})
    metadata = _observation(components=(
        (first.screenshot, (0, 0, 20, 10)), (second.screenshot, (20, 0, 20, 10)),
    )).screenshot_metadata
    assert metadata.source == "composite"
    assert metadata.frame_id is metadata.window_id is metadata.pid is None
    assert [part.window_id for part in metadata.components] == [73, 74]
    assert metadata.components[1].source_point((10, 5)) == (20, 10)
    assert metadata.captured_at is metadata.confirmed_at is None
    assert (metadata.started_at, metadata.completed_at) == (10.25, 11.75)
