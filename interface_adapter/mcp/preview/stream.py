"""Receive JPEG frames directly from the native producer on a private loopback socket."""

import asyncio
import base64
import json
import secrets
import struct
from contextlib import suppress

from computer_use.frames.output import image_version


class PreviewStream:
    _lease_seconds = 3

    def __init__(self, configure):
        self.configure = configure
        self.target = self.key = self.server = self.timer = self.writer = None
        self.closed = False
        self.view_key = secrets.token_urlsafe(32)
        self.changed = asyncio.Event()
        self.lock = asyncio.Lock()
        self.generation = 0
        self.image_generation = 0
        self.application = False
        self.retried = False
        self.sequence = 0
        self.name = ""
        self.image = None
        self._encoded = self._version = None

    def _clear(self):
        self.sequence += 1
        self.changed.set()
        self.name = ""
        self.image = None
        self._encoded = self._version = None

    def _disarm(self, *, clear=True):
        self.generation += 1
        self.retried = False
        self.key = None
        if self.writer:
            self.writer.close()
            self.writer = None
        if clear:
            self._clear()

    def _arm(self):
        if self.server and self.target and self.timer:
            self.key = secrets.token_hex(24)
            self.configure({"target": self.target, "port": self.server.sockets[0].getsockname()[1], "key": self.key})

    def select(self, target, application=False):
        if self.target == target or self.closed:
            return
        # Full-app capture can hold its last labelled frame through an app handoff.
        # A picker grant ends at its own window boundary.
        hold = self.application and application and target is not None and self.image is not None
        self._disarm(clear=not hold)
        self.application = application
        self.target = target
        self._arm()

    def _idle(self):
        self.timer = None
        self._disarm()
        self.configure(None)

    async def _listen(self):
        if self.server is None and not self.closed:
            self.server = await asyncio.start_server(self._receive, "127.0.0.1", 0, limit=4096)

    async def local_url(self):
        """Read-only media URL for an explicitly co-located viewer or host proxy."""
        async with self.lock:
            await self._listen()
            if self.server is None:
                raise RuntimeError("Preview session closed")
            port = self.server.sockets[0].getsockname()[1]
            return f"http://127.0.0.1:{port}/view/{self.view_key}"

    async def frames(self):
        """One latest-frame feed suitable for an authenticated host HTTP response."""
        sequence = -1
        while True:
            self.changed.clear()
            frame = await self.snapshot(sequence)
            if frame["sequence"] != sequence:
                sequence = frame["sequence"]
                yield frame
            elif self.closed:
                return
            else:
                with suppress(TimeoutError):
                    await asyncio.wait_for(self.changed.wait(), 1)

    async def _view(self, request, reader, writer):
        expected = f"GET /view/{self.view_key} HTTP/1.".encode()
        if not secrets.compare_digest(request.rstrip()[:-1], expected):
            return
        # Only accept a loopback Host header. The separate bearer grants viewing
        # only and is never used for a producer connection or an input request.
        async with asyncio.timeout(2):
            headers = await reader.readuntil(b"\r\n\r\n")
        port = writer.get_extra_info("sockname")[1]
        if f"host: 127.0.0.1:{port}".encode() not in headers.lower().split(b"\r\n"):
            return
        writer.write(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/x-ndjson\r\n"
            b"Cache-Control: no-store\r\nAccess-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n"
        )
        await writer.drain()

        async def write_frames():
            async for frame in self.frames():
                writer.write(json.dumps(frame, separators=(",", ":")).encode() + b"\n")
                await asyncio.wait_for(writer.drain(), 2)

        sending = asyncio.create_task(write_frames())
        disconnected = asyncio.create_task(reader.read(1))
        try:
            await asyncio.wait((sending, disconnected), return_when=asyncio.FIRST_COMPLETED)
        finally:
            sending.cancel()
            disconnected.cancel()
            await asyncio.gather(sending, disconnected, return_exceptions=True)

    async def snapshot(self, after=None, *, current=False, metadata=False):
        async with self.lock:
            # Frame reads report availability. An explicit local_url() still
            # reports the underlying bind error to its caller.
            with suppress(OSError):
                await self._listen()
            if self.server is not None and not self.closed:
                was_idle = self.timer is None
                if self.timer:
                    self.timer.cancel()
                self.timer = asyncio.get_running_loop().call_later(self._lease_seconds, self._idle)
                if was_idle:
                    self._arm()
        available = self.image is not None and (not current or self.image_generation == self.generation)
        result = {
            "generation": self.image_generation if available else self.generation,
            "sequence": self.sequence,
            "available": available,
        }
        if metadata:
            return dict(result, contentVersion=self._version if available else None)
        if available and self.sequence != after and self._encoded is None:
            self._encoded = base64.b64encode(self.image).decode("ascii")
        return dict(result, name=self.name if available else "",
                    image=self._encoded if available and self.sequence != after else None)

    async def _receive(self, reader, writer):
        first_frame_at = None
        try:
            async with asyncio.timeout(2):
                first = await reader.readline()
            if first.startswith(b"GET "):
                await self._view(first, reader, writer)
                return
            async with asyncio.timeout(2):
                key = first.rstrip(b"\n")
                if not self.key or not secrets.compare_digest(self.key.encode(), key) or self.writer:
                    return
                name = base64.b64decode((await reader.readline()).strip(), validate=True).decode()
            if not self.key or self.key.encode() != key or self.writer:
                return
            self.writer = writer
            while self.writer is writer:
                (length,) = struct.unpack(">I", await reader.readexactly(4))
                if length == 0:
                    if self.writer is writer:
                        self._clear()
                    continue
                if not 4 <= length <= 2 * 1024 * 1024:
                    return
                frame = await reader.readexactly(length)
                if self.writer is not writer or not frame.startswith(b"\xff\xd8") or not frame.endswith(b"\xff\xd9"):
                    return
                if first_frame_at is None:
                    first_frame_at = asyncio.get_running_loop().time()
                # A legacy preview producer has JPEG packets but no native content sequence.
                version = image_version(frame)
                if self.image_generation == self.generation and self._version == version and self.name == name:
                    continue
                self.image, self._encoded, self._version = frame, None, version
                self.name = name
                self.image_generation = self.generation
                self.sequence += 1
                self.changed.set()
        except (OSError, ValueError, EOFError, asyncio.LimitOverrunError):
            pass
        finally:
            if self.writer is writer:
                self.writer = None
                if not self.application:
                    self._clear()
                # A live producer can terminate while viewers keep the same window selected.
                # A short-lived retry cannot repeatedly launch capture. A connection
                # that stayed healthy for a viewer lease can recover from a later interruption.
                if first_frame_at is not None and (
                    not self.retried or asyncio.get_running_loop().time() - first_frame_at >= self._lease_seconds
                ):
                    self.retried = True
                    self._arm()
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

    async def close(self):
        async with self.lock:
            self.closed = True
            if self.timer:
                self.timer.cancel()
            self._idle()
            if self.server:
                self.server.close()
                await self.server.wait_closed()
                self.server = None
