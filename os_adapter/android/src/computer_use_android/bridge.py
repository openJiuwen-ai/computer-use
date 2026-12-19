# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Start a test-only instrumentation runner and a private ADB stream on the selected device."""

import asyncio
import hashlib
import os
import secrets
import time
from contextlib import contextmanager
from itertools import count
from pathlib import Path
from uuid import uuid4

from computer_use.diagnostics import diagnostic, local_failure

from .build import build_apk

PACKAGE = "org.openjiuwen.computeruse.android"


class Bridge:
    def __init__(self, serial, adb, apk):
        self.serial = serial
        self.adb = os.fspath(adb)
        self.apk = apk or os.environ.get("COMPUTER_USE_ANDROID_APK")
        self._commands = count(-1, -1)
        self._runner = self._writer = None

    async def _spawn(self, *args):
        try:
            return await asyncio.create_subprocess_exec(
                self.adb,
                "-s",
                self.serial,
                *args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except OSError as error:
            raise local_failure(f"Could not start ADB: {error}", "execution_failed", self.serial) from error

    @contextmanager
    def _command(self, method, timeout):
        event = {
            "id": next(self._commands),
            "traceId": uuid4().hex,
            "method": f"android.adb.{method}",
            "target": self.serial,
        }
        start = time.monotonic()
        diagnostic({**event, "kind": "command_start", "timeoutMs": round(timeout * 1000), "params": {}})
        status = "error"
        try:
            yield
            status = "ok"
        finally:
            elapsed = round((time.monotonic() - start) * 1000)
            diagnostic({**event, "kind": "command_end", "status": status, "durationMs": elapsed})

    async def run_adb(self, *args, timeout=15, required=True):
        with self._command(args[0], timeout):
            return await self._run(args, timeout, required)

    async def _run(self, args, timeout, required):
        child = await self._spawn(*args)
        try:
            async with asyncio.timeout(timeout):
                out, _ = await child.communicate()
        except TimeoutError as error:
            raise local_failure(f"ADB {args[0]} timed out", "execution_failed", self.serial) from error
        finally:
            if child.returncode is None:
                child.kill()
                await child.wait()
        text = out.decode(errors="replace").strip()
        if child.returncode and required:
            raise local_failure(f"ADB {args[0]} failed: {text[:512]}", "execution_failed", self.serial)
        return text

    async def _install(self, cache):
        apk = Path(self.apk) if self.apk else await asyncio.to_thread(build_apk, cache)
        if not apk.is_file():
            raise local_failure("Android instrumentation APK not found", "execution_failed", self.serial)
        fingerprint = hashlib.sha256(apk.read_bytes()).hexdigest()
        existing = await self.run_adb("shell", "pm", "path", PACKAGE, required=False)
        if existing.startswith("package:"):
            path = existing.splitlines()[0].removeprefix("package:")
            digest = await self.run_adb("shell", "sha256sum", path, required=False)
            if digest.startswith(fingerprint + " "):
                return
        result = await self.run_adb("install", "-r", "-t", str(apk), timeout=90)
        if "Success" not in result:
            raise local_failure(f"Driver installation failed: {result[:512]}", "execution_failed", self.serial)

    async def open(self, cache):
        if await self.run_adb("get-serialno") != self.serial:
            raise local_failure("ADB selected a different device", "stale_target", self.serial)
        await self._install(cache)
        name = "cua_" + secrets.token_hex(24)
        # The runner announces readiness only after binding the abstract socket.
        with self._command("instrument", 25):
            return await self._attach(name)

    async def _attach(self, name):
        self._runner = await self._spawn(
            "shell", "am", "instrument", "-w", "-r", "-e", "socket", name, f"{PACKAGE}/.Driver"
        )
        try:
            async with asyncio.timeout(25):
                async for line in self._runner.stdout:
                    if b"cua_ready=1" in line:
                        break
                else:
                    raise local_failure(
                        "Android instrumentation exited before startup", "execution_failed", self.serial
                    )
                return await self.open_stream(name)
        except (OSError, EOFError, ValueError) as error:
            raise local_failure(f"Android connection failed: {error}", "execution_failed", self.serial) from error

    async def open_stream(self, name):
        # Use ADB's device transport directly. No host listener or persistent
        # 'adb forward' mapping is left behind when a worker is terminated.
        endpoint = os.environ.get("ADB_SERVER_SOCKET", "")
        if endpoint.startswith("localfilesystem:"):
            reader, self._writer = await asyncio.open_unix_connection(endpoint.split(":", 1)[1])
        else:
            if endpoint and not endpoint.startswith("tcp:"):
                raise ValueError("Expected a TCP or localfilesystem ADB server socket")
            host, _, port = endpoint.removeprefix("tcp:").rpartition(":")
            if not endpoint:
                host = os.environ.get("ANDROID_ADB_SERVER_ADDRESS", "")
                port = os.environ.get("ANDROID_ADB_SERVER_PORT", "5037")
            reader, self._writer = await asyncio.open_connection(host.strip("[]") or "127.0.0.1", int(port))
        for request in (f"host:transport:{self.serial}", f"localabstract:{name}"):
            payload = request.encode("ascii")
            self._writer.write(f"{len(payload):04x}".encode() + payload)
            await self._writer.drain()
            status = await reader.readexactly(4)
            if status == b"FAIL":
                size = int(await reader.readexactly(4), 16)
                message = (await reader.readexactly(size)).decode(errors="replace").replace(name, "[socket]")
                raise local_failure(f"ADB transport failed: {message[:512]}", "execution_failed", self.serial)
            if status != b"OKAY":
                raise ValueError("Invalid ADB service reply")
        if await reader.readline() != b"CUA/1\n":
            raise local_failure("Unexpected Android driver version", "execution_failed", self.serial)
        return reader, self._writer

    async def close(self):
        if self._writer:
            self._writer.close()
        if self._runner:
            try:
                async with asyncio.timeout(3):
                    await self._runner.communicate()
            except TimeoutError:
                try:
                    await self.run_adb("shell", "am", "force-stop", PACKAGE, timeout=4)
                finally:
                    if self._runner.returncode is None:
                        self._runner.kill()
                        await self._runner.wait()
