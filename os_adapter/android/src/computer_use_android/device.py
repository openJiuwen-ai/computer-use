# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Own the device lock, a single ordered request stream and its dispatch receipts."""

import asyncio
import hashlib
import json
import os
import re
import struct
import time
from itertools import count
from pathlib import Path
from uuid import uuid4

from computer_use.diagnostics import diagnostic, local_failure
from computer_use.errors import ComputerUseError
from computer_use.native.contracts import HostPolicy
from computer_use.native.lifecycle import CallLifecycle
from computer_use.session.operations import application_activity_scope, current_operation_budget

from .bridge import Bridge


def cache_dir():
    return Path.home() / ".cache" / "computer-use" / "android"


def _reserve(serial):
    folder = cache_dir()
    folder.mkdir(parents=True, exist_ok=True)
    handle = (folder / hashlib.sha256(serial.encode()).hexdigest()).open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise local_failure("Android device is already in use", "input_unavailable", serial) from exc
    return handle


class Device:
    platform = "android"
    capabilities = frozenset({"touchGesture"})

    def __init__(self, serial, adb, apk, allow_global_input, keep_awake=None):
        if not isinstance(serial, str) or not re.fullmatch(r"[A-Za-z0-9_\[][A-Za-z0-9_.:\[\]%-]*", serial):
            raise local_failure("Specify the serial shown by adb devices")
        self.serial = serial
        self.policy = HostPolicy(allow_global_input=allow_global_input)
        self.connection = self
        self.calls = CallLifecycle(self)
        self.lock = asyncio.Lock()
        self.session = None
        self.directory = ()
        self._bridge = Bridge(serial, adb, apk)
        self._reader = self._writer = None
        self._commands = count(1)
        self._reservation = None
        self._closed = False
        self.keep_awake = keep_awake
        self.activity_scopes = set()

    @property
    def session_identity(self):
        return (1, self.session) if self.session else None

    async def start(self):
        self._reservation = _reserve(self.serial)
        await self._start()
        self.session = uuid4().hex

    async def _start(self):
        self._reader, self._writer = await self._bridge.open(cache_dir())

    async def _exchange(self, command, params):
        data = json.dumps({"command": command, **params}, ensure_ascii=False).encode()
        self._writer.write(struct.pack(">I", len(data)) + data)
        await self._writer.drain()
        length = struct.unpack(">I", await self._reader.readexactly(4))[0]
        if not 0 < length <= 128 * 1024**2:
            raise ValueError("Invalid Android reply size")
        reply = json.loads(await self._reader.readexactly(length))
        if "error" in reply:
            failure = ComputerUseError({**reply["error"], "target": self.serial})
            failure.preparation = reply["error"].get("preparation", "")
            if failure.preparation:
                failure.detail = f"{failure.preparation}. {failure.detail}"
                if failure.effect == "none":
                    failure.effect = "partial"
            raise failure
        return reply["result"]

    async def request(self, command, **params):
        if self._closed or self.calls.retired or not self.session:
            raise local_failure("Android session has ended", "stale_target", self.serial)
        if command not in ("apps", "release") and self.keep_awake is not False:
            scope = application_activity_scope.get()
            if scope:
                self.activity_scopes.add(scope)
            if self.keep_awake or scope:
                params["keepAwake"] = True
        write = command == "input" or params.get("activate")
        budget = current_operation_budget()
        remaining = budget.remaining() if budget else None
        # Lossless full-screen frames can take longer over a remote ADB server.
        # Keep writes and tree-only queries on their original, shorter deadline.
        limit = 40 if command == "observe" and params.get("view") in ("image", "both") else 25
        timeout = min(limit, remaining / 1000) if remaining is not None else limit
        event = {
            "id": next(self._commands),
            "traceId": uuid4().hex,
            "method": f"android.{command}",
            "target": self.serial,
        }
        started = time.monotonic()
        diagnostic({**event, "kind": "command_start", "timeoutMs": round(timeout * 1000), "params": {}})
        status = "error"
        try:
            async with asyncio.timeout(timeout):
                value = await self._exchange(command, params)
            status = "ok"
            return value
        except asyncio.CancelledError:
            # Without a matching reply the stream cannot be used for the next request.
            self.calls.retired = True
            raise
        except ComputerUseError as error:
            if error.effect == "possible" or error.code == "execution_unknown":
                self.calls.retired = True
            raise
        except (OSError, EOFError, ValueError, KeyError, TypeError) as error:
            self.calls.retired = True
            raise ComputerUseError(
                {
                    "code": "execution_unknown" if write else "execution_failed",
                    "effect": "possible" if write else "none",
                    "target": self.serial,
                    "detail": f"Android {command} lost its reply ({type(error).__name__})",
                }
            ) from error
        finally:
            duration = round((time.monotonic() - started) * 1000)
            diagnostic({**event, "kind": "command_end", "status": status, "durationMs": duration})

    async def applications(self, *, include_ended=False, window_summary=False):
        directory = await self.request("apps")
        self.directory = tuple((a["id"], a["displayName"]) for a in directory)
        return {"session": self.session, "applications": directory, "stopReasons": []}

    async def end_activity_scope(self, scope):
        async with self.lock:
            if scope in self.activity_scopes:
                self.activity_scopes.remove(scope)
                if not self.activity_scopes and not self.keep_awake and not self._closed:
                    await self.request("release")
        return []

    def close(self):
        self._closed = True
        self.activity_scopes.clear()

    async def wait_closed(self):
        async with self.lock:
            await self.dispose()

    async def _stop(self):
        await self._bridge.close()

    async def dispose(self):
        self.close()
        if not self._reservation:
            return
        try:
            await self._stop()
        finally:
            self.session = None
            self._reservation.close()
            self._reservation = None
