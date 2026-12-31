# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""User-installed browser connection. No discovery of unrelated DevTools targets."""
import asyncio
import json
import os
import struct
from time import monotonic

from ..protocols import Rejected


def connected(channel="chrome"):
    if os.name == "nt":
        from . import windows
        return windows.connected(channel)
    if os.name != "posix":
        return False
    from .native import path
    endpoint = path(channel)
    if not endpoint.is_socket():
        return False
    import fcntl
    try:
        with endpoint.with_suffix(".lock").open() as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        return False
    return False


class Bridge:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer

    async def send(self, data):
        from .native import MAX_REQUEST, encode
        self.writer.write(encode(json.loads(data), MAX_REQUEST))
        await self.writer.drain()

    async def recv(self):
        from .native import MAX_REPLY
        try:
            length, = struct.unpack("=I", await self.reader.readexactly(4))
            if not 0 < length <= MAX_REPLY:
                raise OSError("Invalid extension reply")
            message = (await self.reader.readexactly(length)).decode()
            if '"Bridge.stopped"' in message and json.loads(message).get("method") == "Bridge.stopped":
                raise OSError("Browser control stopped")
            return message
        except asyncio.IncompleteReadError as error:
            raise OSError("Extension disconnected") from error

    async def close(self):
        self.writer.close()
        await self.writer.wait_closed()


async def open_extension(access):
    from ..backends.cdp.transport import Connection
    from .native import path
    access.check()
    if not connected(access.extension):
        raise Rejected("extension_unavailable")
    bridge = None
    connection = None
    try:
        async with asyncio.timeout(access.deadline - monotonic()):
            if os.name == "nt":
                from .windows import PipeBridge
                bridge = await asyncio.to_thread(PipeBridge.open, access.extension)
            else:
                bridge = Bridge(*await asyncio.open_unix_connection(str(path(access.extension))))
            access.check()
            remaining = access.deadline - monotonic()
            await bridge.send(json.dumps({"method": "Bridge.open", "domain": access.site_domain,
                                          "home": access.pages[0], "ttl": remaining}))
            reply = json.loads(await bridge.recv())
        if reply.get("approved") is not True:
            raise Rejected("extension_denied")
        access.check()
        connection = Connection(bridge)
        return connection
    except TimeoutError:
        access.check()
        raise
    finally:
        if connection is None and bridge is not None:
            await bridge.close()
