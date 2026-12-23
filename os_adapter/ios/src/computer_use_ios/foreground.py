# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The only place that can launch or switch applications on the phone."""

import asyncio
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError


@dataclass(frozen=True)
class Screen:
    bundle: str
    pid: str
    preparation: str = ""
    focus: str | None = None
    snapshot_queries: bool = False
    orientation: int | None = None
    timed_touch: bool = False


class Foreground:
    def __init__(self, device):
        self.device = device
        self._names = {}
        self._prepared = None

    @contextmanager
    def operation(self):
        """Keep successful preparation visible even if the subsequent query or input fails."""
        try:
            yield
        except ComputerUseError as error:
            if self._prepared:
                error.detail = f"{self._prepared} dispatched. {error.detail}"
                if error.effect == "none":
                    error.effect = "possible"
            raise
        finally:
            self._prepared = None

    async def bundle(self, selector):
        if "." in selector and " " not in selector:
            return selector
        if selector not in self._names:
            directory = await self.device.applications()
            matches = [a["id"] for a in directory["applications"] if selector in (a["displayName"], a["id"])]
            if len(matches) != 1:
                raise local_failure("Specify a unique application bundle ID", "application_not_found", selector)
            self._names[selector] = matches[0]
        return self._names[selector]

    async def current(self):
        info = await self.device.mobile("activeAppInfo")
        if info.get("cuaLocked"):
            raise local_failure("Unlock the iPhone before interacting", "input_unavailable")
        return Screen(
            info["bundleId"],
            str(info["pid"]),
            focus=info.get("cuaFocus"),
            snapshot_queries=bool(info.get("cuaSnapshot")),
            orientation=info.get("cuaOrientation"),
            timed_touch=info.get("cuaTouch") == 1,
        )

    async def check_current(self, expected):
        active = await self.current()
        if active.bundle != expected.bundle or active.pid != expected.pid:
            raise local_failure(f"Foreground is now {active.bundle}. Use phone.read().", "observation_incomplete")
        return active

    async def ensure(self, selector=None, binding=None):
        """For explicit App operations only. Device input and read-back never switch apps."""
        if binding and binding.session != self.device.session:
            raise local_failure("Target belongs to another iOS session", "stale_target")
        bundle = await self.bundle(selector) if selector else None
        if binding and binding.surface != bundle:
            raise local_failure("Target belongs to another app", "stale_target")
        screen = await self.current()
        if bundle is None:
            return screen
        action = ""
        if screen.bundle != bundle:
            if bundle == "com.apple.springboard":
                raise local_failure("SpringBoard is not visible. Use show_home_screen to go Home.", "input_unavailable")
            state = await self.device.mobile("queryAppState", bundleId=bundle)
            if state == 0:
                raise local_failure("App is not installed", "application_not_found", bundle)
            if state == 1 and binding:
                raise local_failure("The original iOS app has exited", "stale_target", bundle)
            if state != 4:
                action = "launchApp" if state == 1 else "activateApp"
                await self.device.mobile(action, bundleId=bundle, write=True)
                self._prepared = f"{action} {bundle}"
            deadline = time.monotonic() + 2
            while True:
                screen = await self.current()
                if screen.bundle == bundle:
                    break
                if time.monotonic() >= deadline:
                    raise local_failure(
                        f"{action or 'Foreground check'}: {screen.bundle} is visible. Inspect phone.read().",
                        "input_unavailable",
                        bundle,
                    )
                await asyncio.sleep(0.1)
        if binding and screen.pid != binding.instance:
            raise local_failure("The original iOS app instance has exited", "stale_target", bundle)
        return replace(screen, preparation=action)
