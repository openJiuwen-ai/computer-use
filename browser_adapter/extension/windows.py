# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local Windows pipe host. The two entry points become native .exe launchers on pip install."""

import asyncio
import contextlib
import json
import os
import secrets
import struct
import sys
import threading
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener
from pathlib import Path

from .native import MAX_REPLY, MAX_REQUEST, ORIGIN, encode, read_message

_ROOT = r"Software\openJiuwen\ComputerUse\LocalBridge"
_PIPE = r"\\.\pipe\openjiuwen.cua."


def _pipe(channel, ticket):
    if channel not in ("chrome", "msedge") or not isinstance(ticket, bytes) or len(ticket) != 48:
        raise ValueError("Invalid bridge registration")
    # Neither an arbitrary named pipe nor a remote server can be selected via the registry.
    return _PIPE + channel + "." + ticket[:16].hex(), ticket[16:]


def _lookup(channel):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _ROOT) as key:
        return _pipe(channel, winreg.QueryValueEx(key, channel)[0])


def connected(channel):
    import _winapi

    try:
        name, _ = _lookup(channel)
        _winapi.WaitNamedPipe(name, 1)
        return True
    except OSError as exc:
        # A busy, authenticated host must not cause a fallback to another profile.
        return exc.winerror == 121
    except ValueError:
        return False


class PipeBridge:
    """Use bounded byte frames only. Never use Connection.recv() or unpickle local messages."""

    def __init__(self, connection):
        self.connection = connection

    @classmethod
    def open(cls, channel):
        name, key = _lookup(channel)
        try:
            return cls(Client(name, family="AF_PIPE", authkey=key))
        except (AuthenticationError, EOFError) as error:
            raise OSError("Browser bridge could not authenticate") from error

    async def send(self, data):
        packet = data.encode()
        if len(packet) > MAX_REQUEST:
            raise ValueError("Packet too large")
        await asyncio.to_thread(self.connection.send_bytes, packet)

    async def recv(self):
        try:
            packet = await asyncio.to_thread(self.connection.recv_bytes, MAX_REPLY)
        except EOFError as error:
            raise OSError("Extension disconnected") from error
        message = packet.decode()
        if '"Bridge.stopped"' in message and json.loads(message).get("method") == "Bridge.stopped":
            raise OSError("Browser control stopped")
        return message

    async def close(self):
        self.connection.close()


class _Relay:
    """One task owns the browser at a time. A late event must never cross a client boundary."""

    def __init__(self, output):
        self.output = output
        self.guard = threading.Lock()
        self.peer = None
        self.task = None

    def _write(self, payload):
        self.output.write(encode({"task": self.task, "payload": payload}, MAX_REQUEST + 256))
        self.output.flush()

    def commands(self, listener):
        while True:
            try:
                client = listener.accept()
            except (AuthenticationError, EOFError):
                continue
            except OSError:
                return
            with self.guard:
                if self.peer is not None:
                    client.close()
                    continue
                self.peer, self.task = client, secrets.token_hex(16)
            threading.Thread(target=self._task, args=(client,), daemon=True).start()

    def _task(self, client):
        try:
            while True:
                payload = json.loads(client.recv_bytes(MAX_REQUEST))
                if not isinstance(payload, dict):
                    raise ValueError("Invalid command")  # noqa: TRY004 - malformed wire payload
                self._write(payload)
        except (ValueError, EOFError, OSError):
            return
        finally:
            client.close()
            with self.guard:
                self._write({"method": "Bridge.close"})
                self.peer = None

    def replies(self, source):
        while True:
            message = read_message(source, MAX_REPLY)
            with self.guard:
                if self.peer is not None and message.get("task") == self.task:
                    try:
                        packet = json.dumps(message["payload"], ensure_ascii=False, separators=(",", ":")).encode()
                        if len(packet) > MAX_REPLY:
                            raise OSError("Oversized native reply")
                        self.peer.send_bytes(packet)
                    except OSError:
                        self.peer.close()


def _run(channel):
    if sys.platform != "win32" or len(sys.argv) < 2 or sys.argv[1] != ORIGIN:
        return 1

    import msvcrt
    import winreg

    for stream in (sys.stdin, sys.stdout):
        msvcrt.setmode(stream.fileno(), os.O_BINARY)
    # Single owner across browser profiles. The OS releases this lock if the browser exits.
    folder = Path.home() / ".computer-use" / "bridges"
    folder.mkdir(parents=True, exist_ok=True)
    ticket = secrets.token_bytes(48)
    name, key = _pipe(channel, ticket)
    with (folder / (channel + ".lock")).open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        with Listener(name, family="AF_PIPE", authkey=key) as listener, winreg.CreateKey(
            winreg.HKEY_CURRENT_USER, _ROOT
        ) as registry:
            # A fresh mutual-authentication key for this process, visible only to the Windows user.
            winreg.SetValueEx(registry, channel, 0, winreg.REG_BINARY, ticket)
            try:
                relay = _Relay(sys.stdout.buffer)
                threading.Thread(target=relay.commands, args=(listener,), daemon=True).start()
                relay.replies(sys.stdin.buffer)
            except (BrokenPipeError, struct.error):
                return 0
            finally:
                with contextlib.suppress(FileNotFoundError):
                    winreg.DeleteValue(registry, channel)
    return 0


def chrome():
    return _run("chrome")


def msedge():
    return _run("msedge")
