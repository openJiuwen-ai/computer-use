# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep public presentation PNGs tied to their own prepared native capture."""

import hashlib
import weakref
from typing import NamedTuple

from computer_use.identity import WeakIdentityMap
from computer_use.protocol.captures import bind_capture_metadata
from computer_use.protocol.png import PNG


class _RetainedImage(NamedTuple):
    fingerprint: bytes
    delivery: object
    data: None
    metadata: object
    scope: object
    members: tuple


def _retained(prepared):
    # The transport string belongs to one execution. Keep only the PNG, its
    # authority and the exact member structure when a script stores this view.
    fingerprint, delivery, _, metadata, scope, members = prepared
    children = tuple(_retained(member) for member in members)
    return _RetainedImage(fingerprint, delivery, None, metadata, scope, children)


def prepare_reprint(view, deliveries, encode):
    """Restore wire text once per execution without refitting the retained pixels."""
    fingerprint, delivery, _, metadata, scope, members = view
    key = id(delivery)
    if key not in deliveries:
        children = tuple(prepare_reprint(member, deliveries, encode) for member in members)
        data = encode(delivery.png).decode("ascii")
        deliveries[key] = fingerprint, delivery, data, metadata, scope, children
    return deliveries[key]


class PresentationImages:
    """Weak, identity-only aliases; matching pixels never transfer authority."""

    def __init__(self):
        self._images = WeakIdentityMap()
        self._bytes = {}

    def create(self, prepared):
        """Return the actual output pixels while retaining the original delivery."""
        delivery = prepared[1]
        png = PNG(delivery.png)
        bind_capture_metadata(png, delivery.source)
        self._images.set(png, {"prepared": _retained(prepared), "fingerprint": hashlib.sha256(png).digest()})
        png._bytes_copied = self._bytes_copied  # pylint: disable=protected-access
        width, height = delivery.coordinates.delivered_size
        png._displaySummary = f"PNG presentation {width}x{height}"  # pylint: disable=protected-access
        return png

    def _record(self, png):
        known = self._images.get(png)
        if known is None:
            reference = self._bytes.get(id(png))
            known = self._images.get(reference()) if reference is not None else None
            if known is None or known.get("bytes") is not png:
                return None
        return known if known["fingerprint"] == hashlib.sha256(png).digest() else None

    def prepared(self, png):
        known = self._record(png)
        return known["prepared"] if known is not None else None

    def _bytes_copied(self, original, value):
        known = self._record(original)
        if known is None or known["fingerprint"] != hashlib.sha256(value).digest():
            return value
        if "bytes" not in known:
            key = id(value)

            def remove(reference):
                if self._bytes.get(key) is reference:
                    self._bytes.pop(key, None)

            self._bytes[key] = weakref.ref(original, remove)
            known["bytes"] = value
        return known["bytes"]

    def clear(self):
        self._images.clear()
        self._bytes.clear()
