# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared-memory layout for one local frame ring. Offsets are little-endian."""

from __future__ import annotations

import struct

MAGIC = 0x31465543
VERSION = 1
FORMAT_BGRA = 1
HEADER_SIZE = 256
SLOT_META = 160
MAX_DIRTY = 8
DEFAULT_SLOTS = 3
MAX_FPS = 60

KIND_CODE = {"desktop": 1, "app": 2, "window": 3, "region": 4}
KIND_NAME = {code: name for name, code in KIND_CODE.items()}

FLAG_ENDED = 1
FLAG_GEOMETRY = 2

_SLOT = struct.Struct("<QQqII")


def slot_bytes(stride, height):
    return SLOT_META + stride * height


def ring_bytes(stride, height, slots):
    return HEADER_SIZE + slot_bytes(stride, height) * slots


def pack_header(
    *,
    width,
    height,
    stride,
    slots,
    kind,
    window_id=0,
    pid=0,
    origin=(0.0, 0.0),
    scale=(1.0, 1.0),
):
    header = bytearray(HEADER_SIZE)
    struct.pack_into("<I", header, 0, MAGIC)
    struct.pack_into("<I", header, 4, VERSION)
    struct.pack_into("<I", header, 8, width)
    struct.pack_into("<I", header, 12, height)
    struct.pack_into("<I", header, 16, stride)
    struct.pack_into("<I", header, 20, slots)
    struct.pack_into("<I", header, 24, FORMAT_BGRA)
    struct.pack_into("<I", header, 28, KIND_CODE[kind])
    struct.pack_into("<Q", header, 64, window_id)
    struct.pack_into("<I", header, 72, pid)
    struct.pack_into("<d", header, 80, origin[0])
    struct.pack_into("<d", header, 88, origin[1])
    struct.pack_into("<d", header, 96, scale[0])
    struct.pack_into("<d", header, 104, scale[1])
    struct.pack_into("<I", header, 112, slot_bytes(stride, height))
    struct.pack_into("<I", header, 116, SLOT_META)
    return header


def read_header(buf):
    magic, version = struct.unpack_from("<II", buf, 0)
    if magic != MAGIC or version != VERSION:
        raise ValueError("frame ring header is not recognized")
    width, height, stride, slots, pixel_format, kind = struct.unpack_from("<6I", buf, 8)
    # V2 uses reserved V1 header space. The producer publishes geometry with a seqlock.
    monotonic_ns, geometry, producer = struct.unpack_from("<QQI", buf, 120)
    captured_monotonic_ns, = struct.unpack_from("<Q", buf, 144)
    latest, confirmed = struct.unpack_from("<QQ", buf, 32)
    confirmed_ns, frames_seen, window_id = struct.unpack_from("<qQQ", buf, 48)
    pid, flags = struct.unpack_from("<II", buf, 72)
    origin_x, origin_y, scale_x, scale_y = struct.unpack_from("<4d", buf, 80)
    slot_size, pixel_offset = struct.unpack_from("<II", buf, 112)
    if pixel_format != FORMAT_BGRA or kind not in KIND_NAME:
        raise ValueError("frame ring header is incomplete")
    if slots < 2 or width < 1 or height < 1:
        raise ValueError("frame ring header is incomplete")
    if stride < width * 4 or pixel_offset != SLOT_META or slot_size != slot_bytes(stride, height):
        raise ValueError("frame ring slot layout does not match the header")
    return {
        "confirmed_monotonic_ns": monotonic_ns,
        "captured_monotonic_ns": captured_monotonic_ns,
        "geometry": geometry,
        "producer": producer,
        "width": width,
        "height": height,
        "stride": stride,
        "slots": slots,
        "kind": KIND_NAME[kind],
        "latest": latest,
        "confirmed": confirmed,
        "confirmed_ns": confirmed_ns,
        "frames_seen": frames_seen,
        "window_id": window_id,
        "pid": pid,
        "flags": flags,
        "origin": (origin_x, origin_y),
        "scale": (scale_x, scale_y),
        "slot_bytes": slot_size,
        "pixel_offset": pixel_offset,
    }


def slot_offset(header, seq):
    index = (seq - 1) % header["slots"]
    return HEADER_SIZE + index * header["slot_bytes"]


def read_slot(buf, header, seq, pixels=None):
    offset = slot_offset(header, seq)
    gen, slot_seq, captured_ns, dirty_count, changed = _SLOT.unpack_from(buf, offset)
    if gen & 1 or slot_seq != seq or dirty_count > MAX_DIRTY:
        return None
    dirty = []
    for index in range(dirty_count):
        dirty.append(struct.unpack_from("<4i", buf, offset + 32 + index * 16))
    start = offset + header["pixel_offset"]
    if pixels is None:
        pixels = bytes(buf[start:start + header["stride"] * header["height"]])
    gen_after, seq_after = struct.unpack_from("<QQ", buf, offset)
    if gen_after != gen or seq_after != seq or gen_after & 1:
        return None
    return {
        "seq": slot_seq,
        "captured_ns": captured_ns,
        "dirty": tuple(dirty),
        "changed": bool(changed),
        "pixels": pixels,
    }


def dirty_regions(previous, current, width, height, stride, tile=64):
    """Return up to MAX_DIRTY changed rectangles, or an empty tuple when pixels match."""
    if previous is None or len(previous) != len(current):
        return ((0, 0, width, height),)
    if previous == current:
        return ()
    boxes = []
    for top in range(0, height, tile):
        bottom = min(height, top + tile)
        for left in range(0, width, tile):
            right = min(width, left + tile)
            changed = False
            for row in range(top, bottom):
                start = row * stride + left * 4
                span = (right - left) * 4
                if previous[start:start + span] != current[start:start + span]:
                    changed = True
                    break
            if changed:
                boxes.append([left, top, right - left, bottom - top])
    if not boxes:
        return ((0, 0, width, height),)
    merged = []
    for box in boxes:
        if merged and merged[-1][1] == box[1] and merged[-1][0] + merged[-1][2] == box[0]:
            merged[-1][2] += box[2]
        else:
            merged.append(box)
    if len(merged) > MAX_DIRTY:
        left = min(box[0] for box in merged)
        top = min(box[1] for box in merged)
        right = max(box[0] + box[2] for box in merged)
        bottom = max(box[1] + box[3] for box in merged)
        return ((left, top, right - left, bottom - top),)
    return tuple(tuple(box) for box in merged)
