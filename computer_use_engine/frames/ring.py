# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Create, publish and read one local frame ring."""

from __future__ import annotations

import hashlib
import mmap
import os
import struct
import sys
import time
from contextlib import closing, suppress
from multiprocessing import shared_memory
from threading import Lock
from weakref import WeakValueDictionary

from .layout import (
    DEFAULT_SLOTS,
    FLAG_ENDED,
    FLAG_GEOMETRY,
    HEADER_SIZE,
    dirty_regions,
    pack_header,
    read_header,
    read_slot,
    ring_bytes,
    slot_offset,
)


def frame_clock_ns():
    # WGC uses QPC. On Windows before Python 3.13 monotonic_ns used
    # GetTickCount64, with a different origin and ~16 ms granularity.
    return time.perf_counter_ns() if sys.platform == "win32" else time.monotonic_ns()


class _Content:
    """Keep one immutable copy while a reader or delivered frame owns this version."""

    def __init__(self):
        self.lock = Lock()
        self.pixels = None


_versions = WeakValueDictionary()
_registration = Lock()


def _content(name, seq):
    with _registration:
        key = name, seq
        value = _versions.get(key)
        if value is None:
            value = _Content()
            _versions[key] = value
        return value


def _reader_page(name):
    if sys.platform == "win32":
        return mmap.mmap(-1, 8, tagname=name, access=mmap.ACCESS_READ)
    # SharedMemory opens read-write and registers a cleanup owner. Only the
    # driver may update or unlink this small per-subscription grant.
    from _posixshmem import shm_open

    descriptor = shm_open("/" + name, os.O_RDONLY)
    try:
        return mmap.mmap(descriptor, 8, access=mmap.ACCESS_READ)
    finally:
        os.close(descriptor)


class FrameValidity:
    """A private reader lease, independent of a ring that other readers still use."""

    def __init__(self, name, pid):
        if not name or "/" in name or "\0" in name:
            raise ValueError("invalid frame authorization")
        if not pid or pid <= 1:
            raise ValueError("missing frame authorization owner")
        self._lock = Lock()
        self._name = name
        self._pid = pid
        self._page = _reader_page(name)

    def valid(self):
        with self._lock:
            if self._page.closed:
                return False
            if self._page[0] == 1 and self._owner_alive():
                return True
            self._page.close()
            return False

    def _owner_alive(self):
        if struct.unpack_from("<I", self._page, 4)[0] != self._pid:
            return False
        if os.name != "posix":
            return True
        try:
            os.kill(self._pid, 0)
        except ProcessLookupError:
            # Only the driver identified by this exact grant can leave an
            # orphaned name. A clean shutdown unlinks it in the driver.
            from _posixshmem import shm_unlink

            with suppress(OSError):
                shm_unlink("/" + self._name)
            return False
        except OSError:
            return False
        return True

    def close(self):
        with self._lock:
            if not self._page.closed:
                self._owner_alive()
                self._page.close()


class FrameRing:
    def __init__(self, name, mapping, owner=None, shm=None):
        self.name = name
        # The public content version can appear in diagnostics. Never include
        # the native mapping capability itself in a frame ID.
        self.generation = hashlib.sha256(name.encode()).hexdigest()
        self._mapping = mapping
        self._owner = owner
        self._producer_dead = False
        self._shm = shm
        self._cached = None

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

    @classmethod
    def read_window(cls, name: str, width: int, height: int) -> bytes:
        """Copy one immutable native-owned payload before the next wire request."""
        frame = cls.open(name, track=False)
        try:
            # Darwin can round ftruncate up to a VM page. The producer puts
            # dimensions in the first cache line, followed by exact RGBA rows.
            end = 64 + width * height * 4
            length = len(frame._mapping)
            if (
                not end <= length < end + mmap.PAGESIZE
                or struct.unpack_from("<II", frame._mapping) != (width, height)
            ):
                raise ValueError("native window frame size changed")
            return bytes(frame._mapping[64:end])
        finally:
            frame.close()

    def close(self):
        if self._owner and self._mapping is not None:
            with suppress(OSError, ValueError):
                self.check_producer(self.header())
        if self._shm is not None:
            self._shm.close()
            self._shm = None
        elif self._mapping is not None:
            self._mapping.close()
        self._mapping = self._cached = None

    def unlink(self):
        self.close()
        self._unlink_name()

    def _unlink_name(self):
        if sys.platform != "win32":
            with suppress(FileNotFoundError), closing(shared_memory.SharedMemory(name=self.name)) as shm:
                shm.unlink()

    def header(self):
        return read_header(self._mapping)

    def bind_producer(self, pid):
        """Trust only the process confirmed by the native start reply for this exact mapping."""
        if self.header()["producer"] != pid:
            raise ValueError("frame producer identity changed")
        self._owner = pid

    def check_producer(self, header):
        # Only POSIX supports a non-signalling liveness probe with signal 0.
        if os.name != "posix" or not self._owner:
            return
        if self._producer_dead:
            raise ProcessLookupError("frame producer exited")
        if header["producer"] != self._owner:
            raise ValueError("frame producer identity changed")
        try:
            os.kill(self._owner, 0)
        except ProcessLookupError:
            # A crashed owner cannot unlink its random POSIX name. A live
            # owner, even if unreachable, remains responsible for teardown.
            self._producer_dead = True
            self._unlink_name()
            raise

    def available(self):
        """Check an automatic lease without loading pixels or advancing a cursor."""
        try:
            header = self.header()
            self.check_producer(header)
            return not header["flags"]
        except (OSError, ValueError, TypeError):
            return False

    def publish(self, pixels, *, captured_ns=None, previous=None, confirmed_monotonic_ns=None):
        header = self.header()
        expected = header["stride"] * header["height"]
        if len(pixels) != expected:
            raise ValueError("frame pixels do not match the ring size")
        dirty = dirty_regions(previous, pixels, header["width"], header["height"], header["stride"])
        now = time.time_ns() if captured_ns is None else captured_ns
        if confirmed_monotonic_ns is None:
            confirmed_monotonic_ns = frame_clock_ns() if captured_ns is None else 0
        if not dirty and header["latest"]:
            struct.pack_into("<Q", self._mapping, 40, 0)
            struct.pack_into("<q", self._mapping, 48, now)
            struct.pack_into("<Q", self._mapping, 120, confirmed_monotonic_ns)
            struct.pack_into("<Q", self._mapping, 40, header["latest"])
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
        struct.pack_into("<Q", self._mapping, 40, 0)
        struct.pack_into("<q", self._mapping, 48, now)
        struct.pack_into("<Q", self._mapping, 120, confirmed_monotonic_ns)
        struct.pack_into("<Q", self._mapping, 144, confirmed_monotonic_ns)
        struct.pack_into("<Q", self._mapping, 40, seq)
        struct.pack_into("<Q", self._mapping, 32, seq)
        return seq, True

    def latest(self, *, after=None, confirmed_after=None, utc_floor=None):
        """Check metadata first; avoid copying unchanged or unconfirmed pixels."""
        header = self.header()
        if header["flags"] & FLAG_ENDED:
            raise RuntimeError("frame stream ended")
        seq = header["latest"]
        if not seq or header["geometry"] & 1:
            return None
        if header["captured_monotonic_ns"] and header["confirmed"] != seq:
            # The producer is publishing the clock pair. Do not consume a
            # change until its timestamps also belong to this sequence.
            return None
        if after is not None and seq <= after:
            return None
        if confirmed_after is not None and (
            header["confirmed"] != seq or header["confirmed_monotonic_ns"] < confirmed_after
        ):
            return None
        if utc_floor is not None:
            timed = header["confirmed"] == seq and header["confirmed_monotonic_ns"]
            if not timed or header["confirmed_ns"] / 1_000_000_000 < utc_floor:
                return None
        content = _content(self.name, seq)
        with content.lock:
            slot = read_slot(self._mapping, header, seq, content.pixels)
            if slot is None:
                return None
            content.pixels = slot["pixels"]
        # A concurrent publish or geometry change must not mix the time or
        # coordinates of another version with the pixels just copied.
        current = self.header()
        fields = ("geometry", "latest", "confirmed", "confirmed_ns", "confirmed_monotonic_ns", "captured_monotonic_ns")
        if current["flags"] or any(current[key] != header[key] for key in fields):
            return None
        self._cached = content
        slot["content_key"] = content
        slot["header"] = header
        slot["confirmed_ns"] = header["confirmed_ns"] if header["confirmed"] == seq else slot["captured_ns"]
        slot["confirmed"] = header["confirmed"] == header["latest"]
        return slot

    def mark_ended(self, *, geometry=False):
        # V1 publishers also end on capture errors and possible replacement.
        # Only a V2 native producer can promise an exact resize (flag 2 alone).
        flags = FLAG_ENDED | (FLAG_GEOMETRY if geometry else 0)
        struct.pack_into("<I", self._mapping, 76, flags)


def new_ring_name():
    token = os.urandom(8).hex()
    if sys.platform == "win32":
        return "Local\\cua" + token
    return "cua" + token
