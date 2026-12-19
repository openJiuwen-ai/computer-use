# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The only Android preparation stage allowed to switch applications."""

import re
from dataclasses import dataclass

from computer_use.diagnostics import local_failure


@dataclass(frozen=True)
class Screen:
    package: str
    window: str
    size: tuple[int, int]
    preparation: str = ""
    geometry: str | None = None


@dataclass(frozen=True)
class Scope:
    package: str | None
    window: str | None = None
    activate: bool = False


class Foreground:
    def __init__(self, device):
        self.device = device

    async def package(self, selector):
        if re.fullmatch(r"[A-Za-z]\w*(?:\.[A-Za-z]\w*)+", selector, re.ASCII):
            return selector
        # Launchable names are stable across foreground changes. Never cache
        # activity, process, focus or window state with the directory.
        matches = {pkg for pkg, name in self.device.directory if selector in (pkg, name)}
        if not matches:
            await self.device.applications()
            matches = {pkg for pkg, name in self.device.directory if selector in (pkg, name)}
        if len(matches) != 1:
            raise local_failure("Specify a unique Android application package", "application_not_found", selector)
        return matches.pop()

    async def scope(self, selector=None, binding=None):
        if binding and binding.session != self.device.session:
            raise local_failure("Target belongs to another Android session", "stale_target")
        package = await self.package(selector) if selector else None
        if binding and binding.surface != package:
            raise local_failure("Target belongs to another Android app", "stale_target")
        return Scope(package, binding.root_window if binding else None, activate=bool(package))

    async def run(self, command, scope, **arguments):
        """Native preparation and final checks run adjacent to the action, even over remote ADB."""
        result = await self.device.request(
            command, package=scope.package, window=scope.window, activate=scope.activate, **arguments
        )
        state = result["screen"]
        screen = Screen(
            state["package"], state["window"], tuple(state["size"]), state.get("preparation", ""), state.get("geometry")
        )
        return screen, result
