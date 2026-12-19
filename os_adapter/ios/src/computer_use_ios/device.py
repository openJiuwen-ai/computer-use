# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Own one Appium session, its device reservation and its in-flight requests."""

from __future__ import annotations

import asyncio
import fcntl
import hashlib
import plistlib
import re
import socket
import subprocess
import time
from itertools import count
from pathlib import Path
from uuid import uuid4

import httpx
from computer_use.diagnostics import diagnostic, local_failure
from computer_use.errors import ComputerUseError
from computer_use.native.contracts import HostPolicy
from computer_use.native.lifecycle import CallLifecycle
from computer_use.session.operations import current_operation_budget

from .wda import prepare_runner


class _SessionNotCreated(ComputerUseError):
    """Appium explicitly reported that the session was never created."""


def reserve(udid: str):
    """Keep the file in place so all concurrent openers lock the same inode."""
    folder = Path.home() / "Library" / "Caches" / "computer-use" / "ios"
    folder.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(udid.casefold().encode()).hexdigest()
    handle = (folder / key).open("a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        handle.close()
        raise local_failure(f"iOS device {udid} is already in use", "input_unavailable", "iOS") from error
    return handle


def _ports():
    with socket.socket() as wda, socket.socket() as mjpeg:
        wda.bind(("127.0.0.1", 0))
        mjpeg.bind(("127.0.0.1", 0))
        return wda.getsockname()[1], mjpeg.getsockname()[1]


def _simulator_apps(udid):
    def simctl(*args):
        return subprocess.check_output(["/usr/bin/xcrun", "simctl", *args], timeout=12, stderr=subprocess.PIPE)

    apps = simctl("listapps", udid)
    xml = subprocess.check_output(["/usr/bin/plutil", "-convert", "xml1", "-o", "-", "-"], input=apps, timeout=10)
    processes = simctl("spawn", udid, "launchctl", "list").decode()
    running = set(re.findall(r"(?m)^\d+\s+\S+\s+UIKitApplication:([^\[]+)\[", processes))
    return plistlib.loads(xml), running


class Device:
    platform = "ios"
    capabilities = frozenset({"touchGesture"})

    def __init__(self, udid: str, server_url: str, allow_global_input: bool):
        if not isinstance(udid, str) or not re.fullmatch(r"[a-zA-Z0-9-]+", udid) or udid.lower() in ("auto", "booted"):
            raise local_failure("Specify an iOS device UDID")
        self.udid = udid
        self.policy = HostPolicy(allow_global_input=allow_global_input)
        self.connection = self
        self.calls = CallLifecycle(self)
        self.lock = asyncio.Lock()
        self.session = None
        self._reservation = None
        self._closed = False
        self._commands = count(1)
        self._client = httpx.AsyncClient(base_url=server_url.rstrip("/") + "/", trust_env=False)

    @property
    def session_identity(self):
        return (1, self.session) if self.session else None

    async def start(self, options):
        if {"appium:options", "appium:app", "appium:bundleId", "appium:webDriverAgentUrl"} & options.keys():
            raise local_failure("Supply flat driver settings only. connect owns device selection and app activation.")
        self._reservation = reserve(self.udid)
        runner = await asyncio.to_thread(prepare_runner, options, self.udid, self._client.base_url)
        wda, mjpeg = _ports()
        caps = {
            "appium:wdaLocalPort": wda,
            "appium:mjpegServerPort": mjpeg,
            "appium:newCommandTimeout": 1200,
            # A cold form may still be animating at 500 ms. Expiring XCTest's
            # idle wait then can trigger a blocking diagnostic after the tap.
            "appium:waitForIdleTimeout": 2.0,
            "appium:wdaLaunchTimeout": 180000,
            **options,
            **runner.options,
            "platformName": "iOS",
            "appium:automationName": "XCUITest",
            "appium:udid": self.udid,
            "appium:noReset": True,
            "appium:fullReset": False,
            "appium:screenshotQuality": 0,
            "appium:autoLaunch": False,
            "appium:shouldTerminateApp": False,
            "appium:forceAppLaunch": False,
            "appium:autoAcceptAlerts": False,
            "appium:autoDismissAlerts": False,
            "appium:settings[shouldUseCompactResponses]": False,
            "appium:settings[elementResponseAttributes]": (
                "type,label,attribute/name,attribute/value,rect,enabled,attribute/placeholderValue,selected,displayed"
            ),
        }
        deadline = time.monotonic() + 210
        try:
            result = await self._send("POST", "session", {"capabilities": {"alwaysMatch": caps}}, timeout=210)
        except _SessionNotCreated as error:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not runner.rebuild_after_rejection(error.detail):
                raise
            caps.update(runner.options)
            result = await self._send("POST", "session", {"capabilities": {"alwaysMatch": caps}}, timeout=remaining)
        self.session = result["sessionId"]
        actual = result["capabilities"].get("udid") or result["capabilities"].get("appium:udid")
        if actual and actual.casefold() != self.udid.casefold():
            raise local_failure("Appium returned a different device", "stale_target", self.udid)
        if runner.shared:
            await asyncio.to_thread(runner.publish)

    async def _send(self, method, path, data=None, *, timeout=30, write=False):
        # Real command boundaries keep the MCP worker's progress timer in sync with Appium.
        # The request body can contain text or an image and is deliberately excluded.
        name = (data or {}).get("script", path.split("/", 2)[-1])
        event = {"id": next(self._commands), "traceId": uuid4().hex, "method": f"ios.{name}", "target": self.udid}
        started = time.monotonic()
        diagnostic({**event, "kind": "command_start", "timeoutMs": round(timeout * 1000), "params": {"verb": method}})
        status = "error"
        try:
            result = await self._exchange(method, path, data, timeout=timeout, write=write)
            status = "ok"
            return result
        finally:
            duration = round((time.monotonic() - started) * 1000)
            diagnostic({**event, "kind": "command_end", "status": status, "durationMs": duration})

    async def _exchange(self, method, path, data, *, timeout, write):
        try:
            response = await self._client.request(method, path, json=data, timeout=timeout)
            value = response.json()["value"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            uncertain = write and not isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout))
            raise ComputerUseError(
                {
                    "code": "execution_unknown" if uncertain else "execution_failed",
                    "effect": "possible" if uncertain else "none",
                    "target": self.udid,
                    "detail": f"Appium {method} {path}: {error}",
                }
            ) from error
        if response.is_success:
            return value
        reason = value.get("error", "") if isinstance(value, dict) else ""
        message = value.get("message", reason) if isinstance(value, dict) else str(value)
        if path == "session" and reason == "session not created":
            raise _SessionNotCreated(
                {"code": "execution_failed", "effect": "none", "target": self.udid, "detail": message}
            )
        if write and reason == "element not visible":
            prefix, _, detail = message.partition(" ")
            if prefix in ("CUA_INPUT_REJECTED", "CUA_INPUT_PARTIAL"):
                raise ComputerUseError(
                    {
                        "code": "input_unavailable",
                        "effect": "partial" if prefix == "CUA_INPUT_PARTIAL" else "none",
                        "target": self.udid,
                        "detail": detail,
                    }
                )
        code = {
            "no such element": "element_not_found",
            "stale element reference": "stale_target",
            "invalid session id": "stale_target",
            "element not interactable": "input_unavailable",
            "invalid argument": "invalid_request",
            "unknown command": "unsupported_operation",
            "unknown method": "unsupported_operation",
        }.get(reason)
        if reason == "invalid session id":
            self.calls.retired = True
        uncertain = write and code is None
        raise ComputerUseError(
            {
                "code": code or ("execution_unknown" if uncertain else "execution_failed"),
                "effect": "possible" if uncertain else "none",
                "target": self.udid,
                "detail": message,
            }
        )

    async def request(self, path, data=None, *, write=False):
        if not self.session or self._closed:
            raise local_failure("The iOS session has ended", "stale_target", self.udid)
        budget = current_operation_budget()
        remaining = budget.remaining() if budget else None
        timeout = min(30, remaining / 1000) if remaining is not None else 30
        try:
            return await self._send(
                "GET" if data is None else "POST",
                f"session/{self.session}/{path}",
                data,
                timeout=timeout,
                write=write,
            )
        except asyncio.CancelledError:
            if write:
                self.calls.retired = True
            raise
        except ComputerUseError as error:
            if error.effect == "possible":
                self.calls.retired = True
            raise

    async def mobile(self, command, *, write=False, **arguments):
        payload = {"script": "mobile: " + command, "args": [arguments] if arguments else []}
        return await self.request("execute/sync", payload, write=write)

    async def applications(self, *, include_ended=False, window_summary=False):
        try:
            apps, running = await asyncio.to_thread(_simulator_apps, self.udid)
        except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException):
            apps = await self.mobile("listApps", applicationType="Any")
            running = set()
            for bundle in apps:
                if await self.mobile("queryAppState", bundleId=bundle) >= 2:
                    running.add(bundle)
        rows = []
        for bundle, item in apps.items():
            name = item.get("CFBundleDisplayName") or item.get("CFBundleName") or bundle
            rows.append({"id": bundle, "identifier": bundle, "displayName": name, "isRunning": bundle in running})
        return {"session": self.session, "applications": rows, "stopReasons": []}

    def close(self):
        self._closed = True

    async def wait_closed(self):
        async with self.lock:
            await self.dispose()

    async def dispose(self):
        """Called under the device lock, also on a retired in-flight generation."""
        self.close()
        try:
            if self.session:
                await self._send("DELETE", f"session/{self.session}", timeout=15)
        finally:
            self.session = None
            await self._client.aclose()
            if self._reservation:
                self._reservation.close()
                self._reservation = None
