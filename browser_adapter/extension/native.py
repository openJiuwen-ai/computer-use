# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The browser starts this stdio host. One local SDK connection owns one non-replayable task."""
import json
import os
import secrets
import select
import socket
import stat
import struct
import sys
from pathlib import Path

NAME = "com.openjiuwen.cua"
ORIGIN = "chrome-extension://mmekplchlibdmmjdbhkfljnbellemlcf/"
MAX_REQUEST = 900_000
MAX_REPLY = 32 << 20


def path(channel="chrome"):
    if channel not in ("chrome", "msedge", "testing"):
        raise ValueError("Unknown bridge profile")
    return Path.home() / ".computer-use" / "bridges" / (channel + ".sock")


def _exact(stream, size):
    data = bytearray()
    while len(data) < size:
        part = stream.read(size - len(data))
        if not part:
            raise struct.error("End of native stream")
        data.extend(part)
    return data


def read_message(stream, maximum):
    size, = struct.unpack("=I", _exact(stream, 4))
    if size < 2 or size > maximum:
        raise ValueError("Invalid packet length")
    message = json.loads(_exact(stream, size))
    if not isinstance(message, dict):
        raise ValueError("Expected an object")  # noqa: TRY004 - malformed packet on the wire
    return message


def encode(message, maximum):
    packet = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode()
    if len(packet) > maximum:
        raise ValueError("Packet too large")
    return struct.pack("=I", len(packet)) + packet


def serve(channel):
    import fcntl

    target = path(channel)
    os.umask(0o077)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    meta = target.parent.lstat()
    if meta.st_uid != os.getuid() or meta.st_mode & 0o077 or not stat.S_ISDIR(meta.st_mode):
        raise PermissionError("Private bridge directory required")
    lock = target.with_suffix(".lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if target.is_socket():
        target.unlink()
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(os.fspath(target))
        server.listen(1)
        # Avoid user-space read-ahead: select must see every queued Chrome message.
        source = os.fdopen(0, "rb", buffering=0)
        output = sys.stdout.buffer
        peer = None
        task = None

        def send(payload):
            output.write(encode({"task": task, "payload": payload}, MAX_REQUEST + 256))
            output.flush()

        try:
            while True:
                ready, _, _ = select.select([source, server] + ([peer] if peer else []), [], [])
                if source in ready:
                    incoming = read_message(source, MAX_REPLY)
                    if peer and incoming.get("task") == task:
                        try:
                            peer.sendall(encode(incoming["payload"], MAX_REPLY))
                        except OSError:
                            peer.close()
                            peer = None
                            send({"method": "Bridge.close"})
                if server in ready:
                    client, _ = server.accept()
                    client.settimeout(4)
                    if peer:
                        client.close()
                    else:
                        peer = client
                        task = secrets.token_hex(16)
                if peer and peer in ready:
                    try:
                        with peer.makefile("rb") as reader:
                            # Each client command waits for its own reply.
                            send(read_message(reader, MAX_REQUEST))
                    except (OSError, ValueError, struct.error):
                        peer.close()
                        peer = None
                        send({"method": "Bridge.close"})
        finally:
            if peer:
                peer.close()
            target.unlink(missing_ok=True)
            lock.close()


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[2] != ORIGIN:
        sys.exit(1)
    try:
        serve(sys.argv[1])
    except (BrokenPipeError, struct.error, BlockingIOError):
        sys.exit(0)
