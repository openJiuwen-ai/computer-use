# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Capture identities are object-local; never recovered from equal PNG bytes."""

from collections.abc import Mapping
from dataclasses import dataclass

from computer_use.identity import WeakIdentityMap

from .png import PNG, decode_png, png_size
from .primitives import frozen
from .schema import array, enum, identity, number, obj, string

__all__ = ["PNG", "bind_capture_metadata", "capture_metadata", "decode_capture", "decode_stamp", "discard_visual_text"]

MAX_VISUAL_LINES = 64
MAX_VISUAL_UTF16 = 8192

_interval = dict(startedAt=number(min=0), completedAt=number(min=0))
_stamp = obj(dict(id=identity, **_interval))
_window_state = obj(
    dict(sampledAt=number(min=0), onScreen=enum(True, False).nullable(), ownerForeground=enum(True, False).nullable())
)
_visual_text = obj(
    dict(
        source=enum("windowsOCR", "macOSVision"),
        status=enum("complete", "partial", "unavailable"),
        language=string(nonblank=True, max=64).nullable(),
        truncated=enum(True, False),
        lines=array(
            obj(
                dict(
                    text=string(nonblank=True, max=256),
                    confidence=number(min=0, max=1).optional(),
                    rect=obj(
                        dict(
                            x=number(min=0),
                            y=number(min=0),
                            width=number(min=0, exclusiveMin=True),
                            height=number(min=0, exclusiveMin=True),
                        )
                    ),
                )
            ),
            max=MAX_VISUAL_LINES,
        ),
        reason=string(nonblank=True, max=512).optional(),
    )
)
_capture = obj(
    dict(
        id=identity,
        kind=enum("window", "overview", "desktop"),
        scope=identity,
        **_interval,
        width=number(integer=True, min=0, exclusiveMin=True),
        height=number(integer=True, min=0, exclusiveMin=True),
        png=string(),
        stopReasons=array(string(nonblank=True, max=4096), max=16).optional(),
        windowState=_window_state.optional(),
        visualText=_visual_text.optional(),
    )
)


@dataclass
class _Capture:
    metadata: Mapping


_captures = WeakIdentityMap()


def decode_stamp(value):
    stamp = _stamp.parse(value)
    if stamp["completedAt"] < stamp["startedAt"]:
        raise ValueError("protocol: reversed observation interval")
    return frozen(stamp)


def decode_capture(value, kind, scope=None, observed=None):
    metadata = _capture.parse(value)
    base64 = metadata.pop("png")
    if "stopReasons" in metadata:
        metadata["stopReasons"] = tuple(metadata["stopReasons"])
    if metadata["kind"] != kind or (scope is not None and metadata["scope"] != scope):
        raise ValueError("protocol: image belongs to a different scope or kind")
    invalid_metadata = (
        True
        if metadata["completedAt"] < metadata["startedAt"]
        or (
            observed is not None
            and (metadata["startedAt"] < observed["startedAt"] or metadata["completedAt"] > observed["completedAt"])
        )
        else False
    )
    if invalid_metadata:
        raise ValueError("protocol: image capture is outside its observation interval")
    if "windowState" in metadata:
        state = metadata["windowState"]
        if kind != "window" or not metadata["startedAt"] <= state["sampledAt"] <= metadata["completedAt"]:
            raise ValueError("protocol: window state is outside its window capture interval")
        metadata["windowState"] = frozen(state)
    png = decode_png(base64)
    size = png_size(png)
    if metadata["width"] != size["width"] or metadata["height"] != size["height"]:
        raise ValueError("protocol: image dimensions do not match PNG")
    if "visualText" in metadata:
        visual = metadata["visualText"]
        if visual["status"] == "unavailable" and (visual["lines"] or visual["truncated"]):
            raise ValueError("protocol: unavailable OCR cannot declare recognized lines")
        if sum(len(line["text"].encode("utf-16-le")) // 2 for line in visual["lines"]) > MAX_VISUAL_UTF16:
            raise ValueError("protocol: OCR text exceeds the image annotation budget")
        for line in visual["lines"]:
            box = line["rect"]
            if box["x"] + box["width"] > size["width"] + 1e-6 or box["y"] + box["height"] > size["height"] + 1e-6:
                raise ValueError("protocol: OCR rectangle is outside the encoded image")
        metadata["visualText"] = frozen(
            {**visual, "lines": tuple(frozen({**line, "rect": frozen(line["rect"])}) for line in visual["lines"])}
        )
    _captures.set(png, _Capture(frozen(metadata)))
    return png


def bind_capture_metadata(presentation, source):
    """Keep the native capture facts attached to this exact presentation object."""
    capture = _captures.get(source)
    if capture is not None:
        _captures.set(presentation, capture)


def capture_metadata(png):
    capture = _captures.get(png)
    return capture.metadata if capture is not None else None


def discard_visual_text(png):
    """Drop OCR evidence from a capture that decided not to expose references.

    Auto OCR is a capture-time enrichment. When the accessibility text already
    names the surface, the recognized lines must not be delivered as observation
    text or upgraded later by a host presentation, so the capture keeps only the
    facts it actually used.

    Returns:
        True when OCR evidence was removed, False when the capture had none.
    """
    capture = _captures.get(png)
    if capture is None or "visualText" not in capture.metadata:
        return False
    capture.metadata = frozen({key: value for key, value in capture.metadata.items() if key != "visualText"})
    return True
