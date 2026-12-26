# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""PNG framing, checksum and bounded scanline validation (native wire)."""

from __future__ import annotations

import base64
import math
import re
import struct
import zlib
from itertools import chain

from computer_use.protocol.primitives import is_exact_type


class PNG(bytearray):
    """Image bytes with identity; a registered observer can track bytes()."""

    def __init__(self, *args, window_frame=False, **kwargs):
        super().__init__(*args, **kwargs)
        self._window_frame = window_frame

    def __bytes__(self):
        value = memoryview(self).tobytes()
        copied = getattr(self, "_bytes_copied", None)
        return copied(self, value) if copied is not None else value

    def __repr__(self):
        return getattr(self, "_displaySummary", None) or super().__repr__()

    def __str__(self):
        return repr(self)


_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def _invalid_png():
    raise ValueError("protocol: invalid PNG Base64 or corrupt PNG data")


def decode_png(value) -> PNG:
    if not isinstance(value, str) or not value or len(value) > 64 * 1024 * 1024:
        _invalid_png()
    try:
        data = base64.b64decode(value, validate=True)
    except ValueError:
        _invalid_png()
    # Strict decoding has consumed the alphabet. Only the last (padded)
    # group can encode the same bytes in multiple ways. Keep the exact
    # comparison for str subclasses which may override encode().
    if is_exact_type(value, str):
        tail = len(data) % 3
        if len(value) != 4 * ((len(data) + 2) // 3) or (
            tail and base64.b64encode(data[-tail:]).decode("ascii") != value[-4:]
        ):
            _invalid_png()
    elif base64.b64encode(data).decode("ascii") != value:
        _invalid_png()
    validate_png(data)
    return PNG(data)


def validate_png(encoded: bytes) -> tuple[int, int]:
    """Validate a PNG snapshot directly, under the same wire byte and pixel bounds."""
    data = memoryview(encoded)
    if len(data) > 48 * 1024 * 1024 or data[:8] != _SIGNATURE:
        _invalid_png()
    offset = 8
    width = height = depth = color = interlace = 0
    ended_value = palette_value = data_ended = False
    chunks = []
    while offset < len(data):
        if offset + 12 > len(data):
            _invalid_png()
        length = struct.unpack_from(">I", data, offset)[0]
        end = offset + length + 12
        if end > len(data) or ended_value:
            _invalid_png()
        # Buffer.toString('ascii') masks the high bit in the existing decoder.
        kind = bytes(v & 127 for v in data[slice(offset + 4, offset + 8)]).decode("ascii")
        payload = data[slice(offset + 8, end - 4)]
        if (
            re.fullmatch(r"[A-Za-z]{4}", kind) is None
            or zlib.crc32(data[slice(offset + 4, end - 4)]) != struct.unpack_from(">I", data, end - 4)[0]
        ):
            _invalid_png()
        if offset == 8 and kind != "IHDR":
            _invalid_png()
        if kind == "IHDR":
            if offset != 8 or length != 13:
                _invalid_png()
            width, height = struct.unpack_from(">II", payload)
            depth, color, interlace = payload[8], payload[9], payload[12]
            matches_width = (
                True
                if (
                    not width
                    or not height
                    or width > 32768
                    or height > 32768
                    or depth not in _DEPTHS.get(color, ())
                    or payload[10]
                    or payload[11]
                    or interlace > 1
                )
                else False
            )
            if matches_width:
                _invalid_png()
        elif kind == "PLTE":
            matches_palette_value = (
                True
                if palette_value or chunks or not length or length % 3 or length > 768 or color in (0, 4)
                else False
            )
            if matches_palette_value:
                _invalid_png()
            palette_value = True
        elif kind == "IDAT":
            if data_ended or (color == 3 and not palette_value):
                _invalid_png()
            chunks.append(payload)
        elif kind == "IEND":
            if length or not chunks:
                _invalid_png()
            ended_value = True
        elif kind[0] == kind[0].upper():
            _invalid_png()
        if chunks and kind != "IDAT":
            data_ended = True
        offset = end
    if not ended_value:
        _invalid_png()
    passes = (
        [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]
        if interlace
        else [(0, 0, 1, 1)]
    )
    rows, expected = [], 0
    for x, y, dx, dy in passes:
        w, h = max(0, math.ceil((width - x) / dx)), max(0, math.ceil((height - y) / dy))
        if not w or not h:
            continue
        size = 1 + math.ceil(w * _CHANNELS[color] * depth / 8)
        rows.append(range(expected, expected + size * h, size))
        expected += size * h
    if expected > 256 * 1024 * 1024:
        _invalid_png()
    try:
        if not _valid_scanlines(chunks, rows, expected):
            _invalid_png()
    except zlib.error:
        _invalid_png()
    return width, height


def _valid_scanlines(chunks, rows, expected):
    # Keep absolute offsets across IDAT and Adam7 boundaries. Limit input too,
    # since zlib copies unconsumed_tail whenever a block fills the output buffer.
    packed_limit, raw_limit = 64 * 1024, 256 * 1024
    blocks = (part[i:i + packed_limit] for part in chunks for i in range(0, len(part), packed_limit))
    inflater = zlib.decompressobj()
    starts = chain.from_iterable(rows)
    row = next(starts)
    offset = 0
    filters_valid = True
    for packed in blocks:
        while packed:
            raw = inflater.decompress(packed, min(raw_limit, expected - offset))
            end = offset + len(raw)
            while row < end:
                if raw[row - offset] > 4:
                    # Finish inflating to preserve a later zlib error in the exception context.
                    filters_valid = False
                row = next(starts, expected)
            if inflater.eof:
                return filters_valid and end == expected
            offset = end
            packed = inflater.unconsumed_tail
            if offset == expected:
                # A split trailer can still contain a checksum failure. Keep the
                # original one-byte overflow check on the remaining compressed tail.
                tail = bytearray(packed)
                for part in blocks:
                    tail.extend(part)
                extra = inflater.decompress(tail, 1)
                return filters_valid and not extra and inflater.eof
    return False


def rgba_png(width: int, height: int, pixels: bytes) -> PNG:
    """Wrap local, tightly packed straight RGBA without a second image codec."""
    stride = width * 4
    if len(pixels) != stride * height or min(width, height) <= 0 or max(width, height) > 4096:
        raise ValueError("protocol: invalid local frame dimensions")
    rows = bytearray((stride + 1) * height)
    data = memoryview(pixels)
    for y in range(height):
        start = y * (stride + 1) + 1  # Zero filter byte, followed by unmodified RGBA.
        rows[start:start + stride] = data[y * stride:(y + 1) * stride]
    png = PNG(_SIGNATURE, window_frame=True)

    def chunk(tag, payload):
        png.extend(struct.pack(">I", len(payload)))
        png.extend(tag)
        png.extend(payload)
        png.extend(struct.pack(">I", zlib.crc32(payload, zlib.crc32(tag))))

    chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    chunk(b"IDAT", zlib.compress(rows, 0))
    chunk(b"IEND", b"")
    return png


def png_size(png) -> dict[str, int]:
    if len(png) < 24 or bytes(png[:8]) != _SIGNATURE:
        raise ValueError("protocol: invalid PNG header")
    width, height = struct.unpack_from(">II", png, 16)
    if not width or not height:
        raise ValueError("protocol: invalid PNG dimensions")
    return dict(width=width, height=height)
