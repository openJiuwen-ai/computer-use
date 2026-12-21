# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A dedicated HDC target and its session. Only foreground.py can activate an application."""

import asyncio
import base64
import hashlib
import json
import os
import re
from contextlib import suppress
from pathlib import Path
from uuid import uuid4

from computer_use.diagnostics import local_failure
from computer_use.native.contracts import HostPolicy
from computer_use.native.lifecycle import CallLifecycle

from .activity import ScreenActivity
from .frames import DisplayFrames
from .hdc import EmptyReadReply, Hdc, temporary_path
from .mirror import VideoMirror

BUNDLE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+")
PROCESSES = "ps -A -o PID,NAME"
_BOOT_ID = "cat /proc/sys/kernel/random/boot_id 2>/dev/null"
_BOOT_UUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
# Official phone images restrict boot_id. The two boot events are measured in microseconds.
_BOOT_TIMES = "echo $(param get ohos.boot.time.kernel 2>/dev/null) $(param get ohos.boot.time.init 2>/dev/null)"


def processes(data):
    result = {}
    for line in data.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].isdigit():
            result[parts[0]] = parts[1].partition(":")[0]
    return result


def application_labels(data):
    # bm -l returns localized labels on current devices. Plain -a only supplies bundle names.
    try:
        entries = json.loads(data)
    except ValueError:
        return {line.strip(): line.strip() for line in data.splitlines() if BUNDLE.fullmatch(line.strip())}
    result = {}
    for entry in entries if isinstance(entries, list) else ():
        if not isinstance(entry, dict):
            continue
        name, label = entry.get("bundleName"), entry.get("label")
        if isinstance(name, str) and BUNDLE.fullmatch(name):
            result[name] = label if isinstance(label, str) and label.strip() else name
    return result


def cache_dir():
    return Path.home() / ".cache" / "computer-use" / "harmonyos"


def _reserve(serial, *, boot_id=None):
    folder = cache_dir()
    folder.mkdir(parents=True, exist_ok=True)
    key = f"boot:{boot_id}" if boot_id else serial
    handle = (folder / hashlib.sha256(key.encode()).hexdigest()).open("a+b")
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
        raise local_failure("HarmonyOS device is already in use", "input_unavailable", serial) from exc
    return handle


class Device:
    platform = "harmonyos"
    capabilities = frozenset({"touchGesture"})

    def __init__(self, serial, hdc, allow_global_input, keep_awake):
        self.hdc = Hdc(serial, hdc)
        self.activity = ScreenActivity(self, keep_awake)
        self.frames = DisplayFrames(self)
        self.serial = serial
        self.policy = HostPolicy(allow_global_input=allow_global_input)
        self.connection = self
        self.calls = CallLifecycle(self)
        self.lock = asyncio.Lock()
        self.session = None
        self.directory = {}
        self.latest = None
        self._reservations = []
        self.closed = False
        self.boot_guard = ""
        self.boot_id = None
        self.observer = None
        self.supports_unique_id = self.inspector = self.paste = self.inline = self.timed_touch = False
        self.gzip = False
        self.wait_for_start = False
        self.uinput = frozenset()

    def notify(self, kind, data=None):
        # This is a per-connection observer. The host's diagnostic and receipt
        # handlers must remain intact, including when a viewer disconnects.
        if self.observer is not None:
            with suppress(Exception):
                self.observer(kind, data)

    @property
    def session_identity(self):
        return (1, self.session) if self.session else None

    async def start(self):
        self._reservations.append(_reserve(self.serial))
        await self.hdc.prepare_network()
        await self.hdc.open_terminal()
        # Probe the boot and the tools on the actual stream. A reboot ends
        # that shell. Only independent commands need to compare boot IDs again.
        probe = "uitest help; true"
        if self.hdc.terminal:
            # Tool help queries are independent. Join them before returning
            # so no job can write into the next frame.
            probe = (
                "command -v hidumper; command -v testhelper; command -v base64; command -v gzip; "
                "uitest help & aa start -h 2>&1 & uinput --help 2>&1; wait; true"
            )
        probe += "; if [ -r /system/lib64/libgrpc.z.so ]; then echo CUA_VIDEO_GRPC; fi"
        info = await self.hdc.shell("connect", f"{_BOOT_ID} || {_BOOT_TIMES}; " + probe)
        if "uiInput" not in info or "dumpLayout" not in info:
            raise local_failure(
                "Enable HarmonyOS USB or wireless debugging and check uitest help", "input_unavailable", self.serial
            )
        if "CUA_VIDEO_GRPC" in info:
            self.frames.mirror = VideoMirror.available(self)
        self.timed_touch = "start-daemon" in info
        self.gzip = "/gzip" in info
        self.supports_unique_id = "uniqueId" in info or "-e <attributeName>" in info
        self.wait_for_start = "[-W]" in info
        boot = info.split("\n", 1)[0]
        # USB and Wi-Fi can expose the same running phone under different keys.
        # Boot timings alone are not a unique identity across devices.
        if _BOOT_UUID.fullmatch(boot):
            self.boot_id = boot.lower()
            self._reservations.append(_reserve(self.serial, boot_id=self.boot_id))
        if re.fullmatch(r"[a-fA-F0-9-]{36}|\d+ \d+", boot):
            source = _BOOT_TIMES if " " in boot else _BOOT_ID
            self.boot_guard = f'[ "$({source})" = "{boot}" ] || exit 92; '
        self.inspector = self.hdc.terminal is not None and "/hidumper" in info
        if self.inspector:
            hints = {
                "tap": "touch screen click",
                "move": "[-k keep time] [smooth time]",
                "text": "input text content",
                "key": "release a key",
            }
            self.uinput = frozenset(name for name, hint in hints.items() if hint in info)
            self.paste = "/testhelper" in info
            self.inline = "/base64" in info
        self.session = uuid4().hex

    async def shell(self, name, script, *, write=False, **options):
        if self.closed or not self.session:
            raise local_failure("HarmonyOS session has ended", "stale_target", self.serial)
        return await self.hdc.shell(name, script, boot=self.boot_guard, write=write, **options)

    async def applications(self, *, include_ended=False, window_summary=False):
        # Some SDK builds request optional window counts. A single foreground
        # phone has no desktop catalogue. Omit unavailable summaries.
        result = await self.shell("apps", "bm dump -a -l; echo '---CUA-PIDS---'; " + PROCESSES)
        names, _, table = result.partition("---CUA-PIDS---")
        running = set(processes(table).values())
        bundles = application_labels(names) or application_labels(await self.shell("apps", "bm dump -a"))
        if not bundles:
            raise local_failure("bm dump -a returned no bundle identifiers", "observation_incomplete")
        self.directory = bundles
        apps = [
            {"id": name, "identifier": name, "displayName": bundles[name], "isRunning": name in running}
            for name in sorted(bundles)
        ]
        return {"session": self.session, "applications": apps, "stopReasons": []}

    def dump_command(self, screen):
        extra = " -e uniqueId" if self.supports_unique_id else ""
        return f"uitest dumpLayout -w {screen.window}{extra}"

    async def dump(self, screen):
        return await self._read_file("layout", "json", self.dump_command(screen), "cat")

    async def screenshot(self):
        # screenCap emits a user screenshot event. Keep it available only for
        # explicit SDK image requests on hosts that opted in to that behavior.
        if os.environ.get("CUA_HARMONYOS_CAPTURE") == "screenCap":
            encoded = await self._read_file("screen", "png", "uitest screenCap", "base64")
            return "".join(encoded.split())
        return base64.b64encode(await self.frames.read()).decode("ascii")

    async def _read_file(self, name, suffix, command, reader):
        async def capture():
            path = temporary_path(suffix)
            return await self.shell(
                name,
                f"umask 077; trap 'rm -f {path}' EXIT; {command} -p {path} >/dev/null && {reader} {path}",
            )

        try:
            return await capture()
        except EmptyReadReply:
            # One fresh file in the same call budget. The first shell can still own its file.
            return await capture()

    def close(self):
        if not self.closed:
            self.notify("closed")
            self.observer = None
        self.closed = True
        self.latest = None
        self.activity.stop()

    @property
    def activity_scopes(self):
        return self.activity.scopes

    async def end_activity_scope(self, scope):
        await self.activity.finish(scope)
        return []

    async def wait_closed(self):
        async with self.lock:
            await self.shutdown()

    async def shutdown(self):
        # The preview runs outside the input lock. Do not release this device
        # or its executor while a cancelled frame is still reaping HDC.
        self.close()
        async with self.frames.lock:
            await self.frames.close()
            await self.activity.finish()
            await self.hdc.close()
            self.dispose()

    def dispose(self):
        self.close()
        self.session = None
        while self._reservations:
            self._reservations.pop().close()
