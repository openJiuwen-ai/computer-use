# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Image identity and delivery authority; formatting is supplied by the client."""

import hashlib
import weakref
from dataclasses import dataclass

from computer_use.identity import WeakIdentityMap
from computer_use.protocol.captures import (
    bind_capture_metadata,
    capture_metadata,
    capture_source,
    discard_capture_source,
)
from computer_use.protocol.png import PNG, png_size
from computer_use.protocol.primitives import is_exact_type
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.visual.rulers import render_screenshot


@dataclass(frozen=True)
class _Presentation:
    capture: PNG
    registration: dict
    coordinates: ImageCoordinates
    pixels: bytes


@dataclass
class _FrameBytes:
    """Pure encoding work only. No capture IDs, mutable buffers or delivery callbacks."""

    pixels: bytes
    digest: bytes
    rendering: tuple[ImageCoordinates, bytes] | None = None


_sources = WeakIdentityMap()
_frame_bytes = WeakIdentityMap()
_byte_sources = {}
# Private variables hold mutable session state.
# pylint: disable-next=invalid-name
_delivery_required = False
# pylint: disable-next=invalid-name
_delivery_epoch = 0


def image_digest(png, *, previous=None):
    """Retain one immutable comparison per live local frame, never its input authority."""
    if is_exact_type(png, PNG):
        prior = _frame_bytes.get(png)
        if prior is not None:
            if bytearray.__eq__(png, prior.pixels):
                return prior.digest
        elif getattr(png, "_window_frame", False):
            # Even an idle stream must deliver a fresh capture. Reuse only
            # immutable bytes after comparing the entire newly acquired frame.
            frame = _frame_bytes.get(previous)
            if frame is None or not bytearray.__eq__(png, frame.pixels):
                pixels = memoryview(png).tobytes()
                frame = _FrameBytes(pixels, hashlib.sha256(pixels).digest())
            _frame_bytes.set(png, frame)
            return frame.digest
    return hashlib.sha256(png).digest()


def _hash(png):
    return image_digest(png).hex()


def require_image_delivery():
    global _delivery_required
    _delivery_required = True


def image_delivery_required():
    return _delivery_required


def image_delivery_epoch():
    return _delivery_epoch


def reset_image_delivery():
    global _delivery_epoch
    _delivery_epoch += 1


def register_image(png, source, summarize, *, presentation=None):
    previous = _sources.get(png)
    if previous is not None and "bytes" in previous:
        _byte_sources.pop(id(previous["bytes"]), None)
    # A public view already holds the immutable, exact bytes used to draw
    # that view. Compare them directly without digesting a second large PNG.
    exact = presentation is not None and is_exact_type(presentation.pixels, bytes)
    _sources.set(png, dict(
        source=source, hash=None if exact else _hash(png), capture=weakref.ref(png),
        summarize=summarize, presentation=presentation,
    ))
    # The pipeline shares retained bindings with their owning service.
    # pylint: disable-next=protected-access
    png._bytes_copied = _bytes_copied
    # pylint: disable-next=protected-access
    png._displaySummary = summarize(png)


def _matches(known, png):
    if known["hash"] is None:
        pixels = known["presentation"].pixels
        if is_exact_type(png, PNG):
            return bytearray.__eq__(png, pixels) is True
        return is_exact_type(png, bytes) and png == pixels
    if is_exact_type(png, bytes):
        frame = _frame_bytes.get(known["capture"]())
        if frame is not None and frame.digest.hex() == known["hash"]:
            return png == frame.pixels
    return known["hash"] == _hash(png)


def _bytes_copied(original, value):
    known = _sources.get(original)
    if known is None or not _matches(known, value):
        return value
    # Retain one immutable conversion per live source, not a content-addressed
    # cache. Equal pixels from different captures never share delivery authority.
    if "bytes" not in known:
        key = id(value)

        def remove(reference):
            if _byte_sources.get(key) is reference:
                _byte_sources.pop(key, None)

        _byte_sources[key] = weakref.ref(original, remove)
        known["bytes"] = value
    return known["bytes"]


def _entry(png):
    known = _sources.get(png)
    if known is None:
        original = _byte_sources.get(id(png))
        known = _sources.get(original()) if original is not None else None
        if known is None or known.get("bytes") is not png:
            return None
    return known


def _source(png):
    known = _entry(png)
    if known is None:
        return None
    if not _matches(known, png):
        discard_capture_source(png)
        _sources.delete(png)
        return None
    view = known.get("presentation")
    if view is not None and (
        _sources.get(view.capture) is not view.registration or not _matches(view.registration, view.capture)
    ):
        return None
    return known


def _source_metadata(known):
    # Registration precedes automatic coverage filtering. Resolve the original
    # capture at delivery time so that bytes aliases see the same final facts.
    return capture_metadata(known["capture"]()) if known is not None else None


def image_metadata(png):
    return _source_metadata(_source(png))


def image_provenance(png):
    """Resolve the same registered image or immutable alias, never equal bytes."""
    if _entry(png) is None:
        return capture_source(png), None
    known = _source(png)
    if known is None:
        return None, None
    view = known.get("presentation")
    original = view.registration if view is not None else known
    return capture_source(original["capture"]()), original["hash"]


def single_window_size(png):
    """Native extent of a registered single-window image, independent of its pixel density."""
    from computer_use.session.interface_images import frame

    known = _source(png)
    reference = known["source"].get("coordinateImage") if known else None
    canvas = reference() if reference else None
    if canvas is None or len(canvas.pieces) != 1:
        return None
    _, _, width, height = frame(canvas.pieces[0].image)
    return round(width, 5), round(height, 5)


def register_image_delivery(png, callback):
    """Attach accounting to the existing exact-image delivery acknowledgement."""
    known = _source(png)
    if known is not None:
        known.setdefault("delivery_callbacks", []).append(callback)


def retain_visual_point(image, epoch):
    """A script-retained visual center can outlive its scope only after delivery."""
    known = _sources.get(image.png)
    if known is not None:
        if "visual_points" not in known:
            known["visual_points"] = weakref.WeakValueDictionary()
        known["visual_points"][id(image), epoch] = image


def is_coordinate_screenshot(png):
    known = _source(png)
    return known is not None and known["source"].get("kind") in ("desktop", "window")


def presented_capture(png):
    """Return the native source of a registered SDK presentation for re-encoding."""
    known = _entry(png)
    if known is not None and known.get("presentation") is not None and _source(png) is not None:
        return known["presentation"].capture
    return png


def render_capture(png, coordinates):
    """Draw the requested view once for identical local frame bytes and geometry."""
    frame = _frame_bytes.get(png)
    if frame is None or not bytearray.__eq__(png, frame.pixels):
        return render_screenshot(png, coordinates)
    rendered = frame.rendering
    if rendered is not None and rendered[0] == coordinates:
        return rendered[1]
    pixels = render_screenshot(png, coordinates)
    frame.rendering = (coordinates, pixels)
    return pixels


def screenshot_presentation(source, pixels, coordinates):
    """Bind these exact public bytes to the capture without granting input until delivery."""
    known = _sources.get(source)
    png = PNG(pixels)
    bind_capture_metadata(png, source)
    register_image(
        png, known["source"], known["summarize"], presentation=_Presentation(source, known, coordinates, pixels),
    )
    if not image_delivery_required():
        known["display_pixels"] = pixels
    return png


def retained_point_pixels(png):
    """Share the encoded presentation with its points, even after a newer image arrives."""
    known = _sources.get(png)
    if known is not None and known.get("display_pixels") is not None:
        return known["display_pixels"], True
    return bytes(png), False


def image_delivered(png, coordinates: ImageCoordinates | None = None, *, pixels: bytes | None = None):
    known = _source(png)
    if known is None:
        return
    view = known.get("presentation")
    if view is not None:
        if coordinates is None or coordinates == view.coordinates:
            coordinates = view.coordinates
            pixels = view.pixels if pixels is None else pixels
        elif coordinates.source_size == view.coordinates.delivered_size:
            if pixels is None:
                pixels = render_screenshot(view.pixels, coordinates)
            coordinates = view.coordinates.followed_by(coordinates)
        image_delivered(view.capture, coordinates, pixels=pixels)
    elif known["source"].get("current", lambda: True)() is not False:
        delivered = known["source"].get("delivered")
        if delivered is not None:
            if coordinates is not None:
                size = png_size(png)
                if coordinates.source_size != (size["width"], size["height"]):
                    raise ValueError("The delivered coordinate map does not belong to this source PNG.")
            known["display_pixels"] = pixels
            if coordinates is None or (
                coordinates.source_size == coordinates.delivered_size == coordinates.content_extent
            ):
                delivered()
            else:
                delivered(coordinates)
            # Commit only this exact source's private point copies. A
            # reset, historical or undelivered image grants no authority.
            for (_, epoch), image in known.pop("visual_points", {}).items():
                if epoch == image_delivery_epoch():
                    image.delivered = epoch
    # Display accounting is independent of current input authority: an exact
    # historical image can be shown without renewing its native coordinate map.
    for callback in known.pop("delivery_callbacks", ()):
        callback()
