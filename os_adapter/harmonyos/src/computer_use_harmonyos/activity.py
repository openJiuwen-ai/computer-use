# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep an active foreground session lit without leaving a persistent screen lock behind."""

import asyncio
import re
from contextvars import Context

from computer_use.diagnostics import diagnostic
from computer_use.errors import ComputerUseError
from computer_use.session.operations import application_activity_scope

_POWER = "hidumper -s PowerManagerService -a"
_STATE = f"{_POWER} '-s'; {_POWER} '-r'"
# A short acquire refreshes the inactivity timer. Release it in the very same
# remote shell, even if the host exits between two calls or the USB link drops.
_REFRESH = f"trap '{_POWER} -f' EXIT; {_POWER} -t"


def refresh_interval(state):
    timeout = re.search(r"^ScreenOffTime:.*?(?:OverrideTimeout|Timeout)=(\d+)ms", state, re.MULTILINE)
    override = re.search(r"OverrideTimeout=(\d+)ms", state)
    return min(20, max(1, int((override or timeout)[1]) / 3000)) if timeout else 5


class ScreenActivity:
    def __init__(self, device, enabled):
        self.device = device
        self.enabled = enabled
        self.scopes = set()
        self.direct = False
        self.task = None

    async def begin(self):
        scope = application_activity_scope.get()
        if self.enabled is False or (self.enabled is None and not scope):
            return
        if scope:
            self.scopes.add(scope)
        else:
            self.direct = True
        if self.task is not None:
            return
        delay = await self.refresh()
        if delay:
            # An individual tool's deadline and cancellation do not own the whole turn.
            self.task = asyncio.create_task(self._maintain(delay), context=Context())

    async def refresh(self, *, standalone=False):
        try:
            state = await self.device.shell("powerState", _STATE, standalone=standalone)
            if "RUNNING LOCK DUMP:" not in state or not re.search(
                r"^Current State: (AWAKE|DIM)\b", state, re.MULTILINE
            ):
                return None
            if not re.search(r"\bname=PowerMgrKeepOnLock\b[^\n]*\bstate=1\b", state):
                await self.device.shell("refreshScreen", _REFRESH, standalone=standalone)
            return refresh_interval(state)
        except ComputerUseError as error:
            # A restricted power service must not block the regular UI operations.
            diagnostic({"kind": "harmonyos_keep_awake_unavailable", "code": error.code})
            return None

    async def _maintain(self, delay):
        while delay:
            await asyncio.sleep(delay)
            # Cancelling this turn's heartbeat must not truncate the UI stream
            # used again in the next turn.
            delay = await self.refresh(standalone=True)

    def stop(self):
        self.scopes.clear()
        self.direct = False
        if self.task:
            self.task.cancel()

    async def finish(self, scope=None):
        if scope is not None:
            self.scopes.discard(scope)
            if self.scopes or self.direct:
                return
        self.stop()
        task, self.task = self.task, None
        if task:
            await asyncio.gather(task, return_exceptions=True)
