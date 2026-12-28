# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Capture identities are object-local; never recovered from equal PNG bytes."""

from collections.abc import Mapping
from dataclasses import dataclass

from computer_use.identity import WeakIdentityMap

from .png import PNG, decode_png, png_size, rgba_png
from .primitives import frozen
from .schema import array, enum, identity, number, obj, string, union

__all__ = [
    "PNG", "bind_capture_metadata", "capture_metadata", "capture_source", "decode_capture", "decode_stamp",
    "discard_capture_source", "discard_visual_text",
]

MAX_VISUAL_LINES = 64
MAX_VISUAL_UTF16 = 8192

_interval = dict(startedAt=number(min=0), completedAt=number(min=0))
_stamp = obj(dict(id=identity, **_interval))
_window = {"pid": number(integer=True, min=1), "windowId": number(integer=True, min=1)}
# Keep 64-bit clocks lossless across transports that represent JSON numbers as doubles.
_ns = string(pattern=r"^[1-9][0-9]{0,19}\Z", patternLabel="positive nanoseconds")
_pixel_source = union(
    obj(dict(kind=enum("native"), **_window)),
    obj(dict(
        kind=enum("stream"), **_window,
        frameId=string(pattern=r"^[a-f0-9]{64}:[1-9][0-9]{0,19}\Z", patternLabel="frame version"),
        capturedNs=_ns, confirmedNs=_ns, capturedMonotonicNs=_ns, confirmedMonotonicNs=_ns,
    )),
)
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
        png=string().optional(),
        windowFrame=string().optional(),
        stopReasons=array(string(nonblank=True, max=4096), max=16).optional(),
        windowState=_window_state.optional(),
        pixelSource=_pixel_source.optional(),
        visualText=_visual_text.optional(),
    )
)


@dataclass
class _Capture:
    metadata: Mapping
    source: Mapping | None


_captures = WeakIdentityMap()


def decode_stamp(value):
    stamp = _stamp.parse(value)
    if stamp["completedAt"] < stamp["startedAt"]:
        raise ValueError("protocol: reversed observation interval")
    return frozen(stamp)


def _source_facts(metadata, components):
    """Retain only pixel provenance, without holding component PNGs, OCR or surface tokens."""
    pixels = metadata.pop("pixelSource", {})
    if pixels:
        if metadata["kind"] != "window" or components:
            raise ValueError("protocol: pixel source requires a single window")
        # A reused frame can predate the request. Only the host clock is ordered.
        if pixels["kind"] == "stream" and int(pixels["confirmedMonotonicNs"]) < int(pixels["capturedMonotonicNs"]):
            raise ValueError("protocol: confirmation precedes frame capture")
    elif components or metadata["kind"] == "overview":
        pixels = {"kind": "composite"}
    return frozen({
        "kind": metadata["kind"], "size": (metadata["width"], metadata["height"]),
        "startedAt": metadata["startedAt"], "completedAt": metadata["completedAt"],
        "pixelSource": frozen(pixels),
        "components": tuple((capture_source(image), box) for image, box in components),
    })


def decode_capture(value, kind, scope=None, observed=None, *, components=(), window_frame=None):
    metadata = _capture.parse(value)
    base64 = metadata.pop("png", None)
    frame = metadata.pop("windowFrame", None)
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
    source = _source_facts(metadata, components)
    if "windowState" in metadata:
        state = metadata["windowState"]
        if kind != "window" or not metadata["startedAt"] <= state["sampledAt"] <= metadata["completedAt"]:
            raise ValueError("protocol: window state is outside its window capture interval")
        metadata["windowState"] = frozen(state)
    if frame is not None:
        width, height = metadata["width"], metadata["height"]
        requested = window_frame is not None and frame == window_frame[0] and kind == "window"
        exclusive = base64 is None and "visualText" not in metadata
        if not requested or not exclusive or max(width, height) > 2048:
            raise ValueError("protocol: unsolicited local window frame")
        # Only open the locally generated name. The response is never a path.
        raw = window_frame[1](window_frame[0], width, height)
        png = rgba_png(width, height, raw)
    else:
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
    _captures.set(png, _Capture(frozen(metadata), source))
    return png


def bind_capture_metadata(presentation, source):
    """Keep the native capture facts attached to this exact presentation object."""
    capture = _captures.get(source)
    if capture is not None:
        _captures.set(presentation, capture)


def capture_metadata(png):
    capture = _captures.get(png)
    return capture.metadata if capture is not None else None


def capture_source(png):
    """Keep SDK pixel facts separate from the observation's text and OCR payload."""
    capture = _captures.get(png)
    return capture.source if capture is not None else None


def discard_capture_source(png):
    """Retire only this modified object's provenance, preserving other presentations."""
    capture = _captures.get(png)
    if capture is not None:
        _captures.set(png, _Capture(capture.metadata, None))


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
