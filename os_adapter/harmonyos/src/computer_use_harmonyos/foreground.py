# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve the requested app once. Subsequent checks can observe, never reactivate."""

import asyncio
import json
import re
import shlex
import time
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import uuid4

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError

from .arkui import WMS, inspect_layout, query, verify_component
from .device import BUNDLE, PROCESSES, processes
from .elements import Layout
from .hdc import EmptyReadReply

_WINDOWS = f"{WMS} '-a'"
_DELIMITER = "---CUA-PIDS---"
_FOCUS = re.compile(r"(?mi)^\s*Focus window:\s*(\d+)\s*$")
_ROW = re.compile(r"^\s*.+?\s+(\d+)\s+(\d+)\s+(\d+)\s+.*?\[\s*(-?\d+)\s+(-?\d+)\s+(\d+)\s+(\d+)\s*\]")


# OpenHarmony WindowType values. The IME can be full-screen and leave
# the application's own rectangle, focus window and process unchanged.
_INPUT_METHOD = {2105, 2134}
_KEYGUARD = 2110


@dataclass(frozen=True)
class Screen:
    bundle: str
    pid: str
    window: str
    rect: tuple[int, int, int, int]
    orientation: int = 0
    keyboard: tuple = ()


def focused_window(data, known=None, *, at_dispatch=False):
    table, _, process_table = data.partition(_DELIMITER)
    running = processes(process_table)
    focus = _FOCUS.search(table)
    selected = None
    keyboard = []
    for line in table.splitlines():
        row = _ROW.match(line)
        if not row or row[1] != "0":
            continue
        # Optional metadata follows the window ID. Continue supporting
        # tables with no optional columns.
        start = row.end(3)
        columns = line[start:].partition("[")[0].split()
        kind, z, orientation = 0, -1, 0
        if len(columns) >= 5 and all(field.lstrip("-").isdigit() for field in (columns[0], *columns[3:5])):
            kind, z, orientation = map(int, (columns[0], *columns[3:5]))
        x, y, width, height = map(int, row.groups()[3:])
        rect = (x, y, x + width, y + height)
        if z >= 0 and width and height:
            if kind == _KEYGUARD:
                raise local_failure("Unlock the HarmonyOS display before continuing", "input_unavailable")
            if kind in _INPUT_METHOD:
                keyboard.append((kind, rect))
        if focus and row[3] == focus[1]:
            selected = (row[2], rect, orientation)
    if selected:
        pid, rect, orientation = selected
        if known and (known.pid, known.window) == (pid, focus[1]):
            running[pid] = known.bundle
        elif at_dispatch:
            raise local_failure("HarmonyOS foreground changed before dispatch", "stale_target", known.bundle)
        if pid in running:
            return Screen(running[pid], pid, focus[1], rect, orientation, tuple(sorted(keyboard))), running
    raise local_failure(
        "No focused HarmonyOS phone window. Check the display and HDC authorization.", "observation_incomplete"
    )


def launch_ability(info):
    # A bundle may contain several modules. Only its entry module supplies a default target.
    try:
        start = info.index("{")
        metadata = json.loads(info[start:])
        for module in metadata.get("hapModuleInfos", ()):
            if module.get("moduleType") in (1, "entry") or module.get("isEntry"):
                value = module.get("mainElementName") or module.get("mainAbility")
                if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.$]+", value):
                    # Some phone bundles qualify the entry with the bundle name but register
                    # only the short name. Others register the qualified name literally.
                    bundle = module.get("bundleName") or metadata.get("name")
                    entries = {a.get("name"): a for a in module.get("abilityInfos") or () if isinstance(a, dict)}
                    if isinstance(bundle, str) and value.startswith(bundle + "."):
                        short = value.removeprefix(bundle + ".")
                        if short and short in entries and value not in entries:
                            value = short
                    # aa start -W is only defined for an explicit UIAbility.
                    ui = module.get("isStageBasedModel") is True and entries.get(value, {}).get("type") == 1
                    return value, ui
    except (ValueError, TypeError, AttributeError):
        pass
    return None, False


class Foreground:
    def __init__(self, device):
        self.device = device
        self.preparation = []

    @contextmanager
    def operation(self):
        self.preparation.clear()
        try:
            yield
        except ComputerUseError as error:
            if self.preparation:
                error.detail = ". ".join([*self.preparation, error.detail])
                if error.effect == "none":
                    error.effect = "partial"
            raise
        finally:
            self.preparation.clear()

    async def bundle(self, selector):
        if BUNDLE.fullmatch(selector):
            return selector

        def candidates():
            return [
                name for name, label in self.device.directory.items() if selector in (label, name.rsplit(".", 1)[-1])
            ]

        matches = candidates()
        if not matches:
            await self.device.applications()
            matches = candidates()
        if len(matches) != 1:
            raise local_failure("Specify a unique HarmonyOS bundle name", "application_not_found", selector)
        return matches[0]

    def gate(self, screen, targets, keyboard, image_point):
        """A live terminal can wait for the verified target before dispatching input."""
        if not self.device.hdc.terminal or not screen or not screen.window:
            return None
        marker = uuid4().hex
        script = _WINDOWS
        nodes = targets if isinstance(targets, tuple) else ((targets,) if targets else ())
        if keyboard:
            nodes = tuple(n.editor if n.editor and n.editor.flag("focused") else n for n in nodes)
        ids = []
        for node in nodes:
            aid = str(node.attrs.get("accessibilityId", ""))
            if not aid.isascii() or not aid.isdecimal():
                return None
            ids.append(aid)
        if len(ids) == 1:
            script = query(screen, f"-accessibility {ids[0]}") + f"; echo {marker}; " + script
        elif ids:
            # Only decimal ids cross the shell. Keep one framed report per
            # endpoint without repeating the full WMS query on the tty.
            script = (
                f'for i in {" ".join(ids)}; do {WMS} "-w {screen.window} -accessibility $i"; '
                f"echo {marker}; done; " + script
            )

        def verify(reply):
            component, _, table = reply.rpartition(marker)
            current, _ = focused_window(table, screen, at_dispatch=True)
            if image_point and current != screen:
                raise local_failure("The screenshot geometry changed before input. Read it again.", "stale_target")
            if nodes:
                reports = component.split(marker)
                if len(reports) != len(nodes):
                    raise local_failure("Incomplete gesture receiver report", "observation_incomplete")
                for report, item in zip(reports, nodes):
                    verify_component(report, screen, item, keyboard)

        return script, verify

    async def current(self, known=None, *, require_window=False):
        # WindowManagerService only writes a header when hidumper stdout is piped on a phone.
        # During a transition WMS can still name a window whose PID has just gone
        # away. Refresh both tables together. An empty HDC read can also lose the entire table.
        if known and self.device.hdc.terminal:
            try:
                return focused_window(await self.device.shell("focusWindow", _WINDOWS), known)
            except ComputerUseError as error:
                if error.code != "observation_incomplete":
                    raise
        for attempt in range(3):
            try:
                data = await self.device.shell("foreground", f"{_WINDOWS}; echo {_DELIMITER}; {PROCESSES}")
            except EmptyReadReply:
                if attempt:
                    raise
                continue
            try:
                return focused_window(data)
            except ComputerUseError as error:
                if attempt == 2 or error.code != "observation_incomplete":
                    raise
                if not require_window and not _FOCUS.search(data):
                    raise
                await asyncio.sleep(0.06 * (attempt + 1))

    async def ensure(self, selector=None, binding=None, *, require_window=False):
        if binding and binding.session != self.device.session:
            raise local_failure("Target belongs to another HarmonyOS session", "stale_target")
        await self.device.activity.begin()
        requested = await self.bundle(selector) if selector else None
        if binding and requested and binding.surface != requested:
            raise local_failure("Target belongs to another HarmonyOS app", "stale_target")
        window_bound = binding is not None and not binding.is_desktop
        try:
            last = self.device.latest
            known = last[0] if last and requested in (None, last[0].bundle) else None
            screen, running = await self.current(known, require_window=bool(requested or require_window))
        except ComputerUseError as error:
            # A lock screen or system transition can have no application focus. Device-wide
            # capture, physical points, and navigation remain usable in that case.
            if requested or window_bound or error.code != "observation_incomplete":
                raise
            return Screen("display", "", "", (0, 0, 0, 0))
        if requested and requested != screen.bundle:
            if binding and running.get(binding.instance) != requested:
                raise local_failure("The original HarmonyOS process has ended", "stale_target", requested)
            waited = await self._activate(requested)
            deadline = time.monotonic() + 4
            while True:
                if not waited:
                    await asyncio.sleep(0.1)
                waited = False
                try:
                    screen, _ = await self.current()
                except ComputerUseError as error:
                    if error.code == "observation_incomplete" and time.monotonic() < deadline:
                        continue
                    raise
                if screen.bundle == requested:
                    break
                if time.monotonic() >= deadline:
                    raise local_failure(
                        f"{screen.bundle} has focus. Inspect phone.read().", "input_unavailable", requested
                    )
        if window_bound:
            expected = binding.surface, binding.instance, binding.root_window
            if expected != (screen.bundle, screen.pid, screen.window):
                raise local_failure("The original HarmonyOS window is no longer focused", "stale_target")
        return screen

    async def _activate(self, bundle):
        info = await self.device.shell("bundle", f"bm dump -n {bundle}")
        if "{" not in info:
            raise local_failure("HarmonyOS bundle is not installed", "application_not_found", bundle)
        ability, ui = launch_ability(info)
        command = f"aa start -b {bundle}" + (f" -a {shlex.quote(ability)}" if ability else "")
        # WMS can already report foreground while the initial inspector
        # would still return an empty root or wait two seconds for the UI.
        wait = ui and self.device.wait_for_start
        if wait:
            command += " -W"
        response = await self.device.shell("activate", command, write=True)
        # -W echoes the bundle and ability names, which can contain "Error".
        status = response.lower()
        if "start ability successfully" not in status and any(
            marker in status for marker in ("error", "fail", "wait option does not support")
        ):
            raise local_failure("HarmonyOS could not start the entry ability", "input_unavailable", bundle)
        self.preparation.append(f"Requested foreground for {bundle}")
        return wait

    async def check(self, screen, *, readback=False):
        if not screen.window:
            return screen
        now, _ = await self.current(screen)
        if (now.pid, now.bundle) != (screen.pid, screen.bundle) or (not readback and now.window != screen.window):
            raise local_failure(f"Focus changed to {now.bundle}. Inspect phone.read().", "stale_target", screen.bundle)
        return now

    def previous(self, screen):
        last = self.device.latest
        return last[1] if last and last[0] == screen and last[1].inspected else None

    async def layout(self, screen, *, path=None, target=None):
        if not screen.window:
            raise local_failure("No focused HarmonyOS window", "observation_incomplete")
        try:
            previous = self.previous(screen) if path or target else None
            layout = (
                await inspect_layout(self.device, screen, previous=previous, path=path, target=target)
                if self.device.inspector
                else None
            )
            if layout is None:
                layout = Layout.parse(await self.device.dump(screen), screen)
            self.device.latest = (screen, layout)
            return layout
        except ComputerUseError as error:
            # When focus opens another app (e.g. first-run keyboard setup), -w can
            # return an empty tree for the old window. Report the transfer without
            # reopening the app or asking the user to retry the same input.
            if error.code == "observation_incomplete":
                await self.check(screen)
            raise
