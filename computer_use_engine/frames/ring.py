# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Create, publish and read one local frame ring."""

from __future__ import annotations

import mmap
import os
import struct
import sys
import time
from multiprocessing import shared_memory

from .layout import (
    DEFAULT_SLOTS,
    FLAG_ENDED,
    HEADER_SIZE,
    dirty_regions,
    pack_header,
    read_header,
    read_slot,
    ring_bytes,
    slot_offset,
)


class FrameRing:
    def __init__(self, name, mapping, owner=None, shm=None):
        self.name = name
        self._mapping = mapping
        self._owner = owner
        self._shm = shm

    @classmethod
    def create(
        cls,
        name,
        *,
        width,
        height,
        kind,
        slots=DEFAULT_SLOTS,
        window_id=0,
        pid=0,
        origin=(0.0, 0.0),
        scale=(1.0, 1.0),
    ):
        stride = width * 4
        size = ring_bytes(stride, height, slots)
        header = pack_header(
            width=width,
            height=height,
            stride=stride,
            slots=slots,
            kind=kind,
            window_id=window_id,
            pid=pid,
            origin=origin,
            scale=scale,
        )
        if sys.platform == "win32":
            mapping = mmap.mmap(-1, size, tagname=name)
            mapping[:HEADER_SIZE] = header
            return cls(name, mapping)
        shm = shared_memory.SharedMemory(name=name, create=True, size=size)
        shm.buf[:HEADER_SIZE] = header
        return cls(name, shm.buf, shm=shm)

    @classmethod
    def open(cls, name, *, track=True):
        """Attach by logical name. Only the producer unlinks a native-owned POSIX ring."""
        if sys.platform == "win32":
            mapping = mmap.mmap(-1, HEADER_SIZE, tagname=name)
            header = read_header(mapping)
            size = ring_bytes(header["stride"], header["height"], header["slots"])
            mapping.close()
            mapping = mmap.mmap(-1, size, tagname=name)
            return cls(name, mapping)
        if not track and sys.version_info >= (3, 13):
            shm = shared_memory.SharedMemory(name=name, create=False, track=False)
        else:
            shm = shared_memory.SharedMemory(name=name, create=False)
            if not track:
                # On Python 3.11/3.12 an attachment always registers the POSIX
                # name. A separate native process already owns its cleanup.
                from multiprocessing import resource_tracker

                resource_tracker.unregister("/" + name, "shared_memory")
        return cls(name, shm.buf, shm=shm)

    def close(self):
        if self._shm is not None:
            self._shm.close()
            self._shm = None
        elif self._mapping is not None:
            self._mapping.close()
        self._mapping = None

    def unlink(self):
        name = self.name
        self.close()
        if sys.platform != "win32":
            try:
                shared_memory.SharedMemory(name=name, create=False).unlink()
            except FileNotFoundError:
                pass

    def header(self):
        return read_header(self._mapping)

    def publish(self, pixels, *, captured_ns=None, previous=None):
        header = self.header()
        expected = header["stride"] * header["height"]
        if len(pixels) != expected:
            raise ValueError("frame pixels do not match the ring size")
        dirty = dirty_regions(previous, pixels, header["width"], header["height"], header["stride"])
        now = time.time_ns() if captured_ns is None else captured_ns
        if not dirty and header["latest"]:
            struct.pack_into("<Q", self._mapping, 40, header["latest"])
            struct.pack_into("<q", self._mapping, 48, now)
            return header["latest"], False
        seq = header["latest"] + 1
        offset = slot_offset(header, seq)
        struct.pack_into("<Q", self._mapping, offset, 1)
        struct.pack_into("<Q", self._mapping, offset + 8, seq)
        struct.pack_into("<q", self._mapping, offset + 16, now)
        struct.pack_into("<I", self._mapping, offset + 24, len(dirty))
        struct.pack_into("<I", self._mapping, offset + 28, 1)
        for index, rect in enumerate(dirty):
            struct.pack_into("<4i", self._mapping, offset + 32 + index * 16, *rect)
        start = offset + header["pixel_offset"]
        end = start + expected
        self._mapping[start:end] = pixels
        struct.pack_into("<Q", self._mapping, offset, 2)
        struct.pack_into("<Q", self._mapping, 56, header["frames_seen"] + 1)
        struct.pack_into("<Q", self._mapping, 40, seq)
        struct.pack_into("<q", self._mapping, 48, now)
        struct.pack_into("<Q", self._mapping, 32, seq)
        return seq, True

    def latest(self):
        header = self.header()
        if header["flags"] & FLAG_ENDED:
            raise RuntimeError("frame stream ended")
        if not header["latest"]:
            return None
        slot = read_slot(self._mapping, header, header["latest"])
        if slot is None:
            return None
        slot["header"] = header
        slot["confirmed_ns"] = header["confirmed_ns"]
        slot["confirmed"] = header["confirmed"] == header["latest"]
        return slot

    def mark_ended(self, *, geometry=False):
        flags = FLAG_ENDED | (2 if geometry else 0)
        struct.pack_into("<I", self._mapping, 76, flags)


def new_ring_name():
    token = os.urandom(8).hex()
    if sys.platform == "win32":
        return "Local\\cua" + token
    return "cua" + token
