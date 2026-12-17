# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Image identity and delivery authority; formatting is supplied by the client."""

import hashlib
import weakref

from computer_use.identity import WeakIdentityMap
from computer_use.protocol.captures import capture_metadata
from computer_use.protocol.png import png_size
from computer_use.session.image_coordinates import ImageCoordinates

_sources = WeakIdentityMap()
_byte_sources = {}
# Private variables hold mutable session state.
# pylint: disable-next=invalid-name
_delivery_required = False
# pylint: disable-next=invalid-name
_delivery_epoch = 0


def _hash(png):
    return hashlib.sha256(png).hexdigest()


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


def register_image(png, source, summarize):
    previous = _sources.get(png)
    if previous is not None and "bytes" in previous:
        _byte_sources.pop(id(previous["bytes"]), None)
    _sources.set(png, dict(source=source, hash=_hash(png), capture=weakref.ref(png)))
    # The pipeline shares retained bindings with their owning service.
    # pylint: disable-next=protected-access
    png._bytes_copied = _bytes_copied
    # pylint: disable-next=protected-access
    png._displaySummary = summarize(png)


def _bytes_copied(original, value):
    known = _sources.get(original)
    if known is None or known["hash"] != _hash(value):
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


def _source(png):
    known = _sources.get(png)
    if known is None:
        original = _byte_sources.get(id(png))
        known = _sources.get(original()) if original is not None else None
        if known is None or known.get("bytes") is not png:
            return None
    if known["hash"] != _hash(png):
        _sources.delete(png)
        return None
    return known


def _source_metadata(known):
    # Registration precedes automatic coverage filtering. Resolve the original
    # capture at delivery time so that bytes aliases see the same final facts.
    return capture_metadata(known["capture"]()) if known is not None else None


def image_metadata(png):
    return _source_metadata(_source(png))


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


def retained_point_pixels(png):
    """Share the encoded presentation with its points, even after a newer image arrives."""
    known = _sources.get(png)
    if known is not None:
        pixels = known.get("display_pixels") or known.get("bytes")
        if pixels is not None:
            return pixels
    return bytes(png)


def image_delivered(png, coordinates: ImageCoordinates | None = None, *, pixels: bytes | None = None):
    known = _source(png)
    if known is not None and known["source"].get("current", lambda: True)() is not False:
        delivered = known["source"].get("delivered")
        if delivered is not None:
            if coordinates is not None:
                size = png_size(png)
                if coordinates.source_size != (size["width"], size["height"]):
                    raise ValueError("The delivered coordinate map does not belong to this source PNG.")
            known["display_pixels"] = pixels
            if coordinates is None or coordinates.source_size == coordinates.delivered_size:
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
    if known is not None:
        for callback in known.pop("delivery_callbacks", ()):
            callback()
