# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A synchronous Computer attached to a separate macOS graphical login."""

from __future__ import annotations

import asyncio
import time
import weakref

from computer_use.diagnostics import local_failure

from .computer import Computer
from .execution import session_executor
from .host import global_input_allowed

_NEVER_STARTED = object()


class AgentComputer(Computer):
    """Operate a configured macOS account's isolated desktop using the normal SDK."""

    def __init__(self, account: str, *, allow_global_input: bool = True):
        if not isinstance(account, str) or not account.strip():
            raise ValueError("An isolated desktop requires a macOS account name.")
        if allow_global_input is not True and allow_global_input is not False:
            raise TypeError("allow_global_input must be a boolean")
        self._account = account
        self._allow_global_input = allow_global_input
        self._executor = session_executor()
        self._lifecycle = asyncio.Lock()
        self._bound = None
        self._last_grant = _NEVER_STARTED
        self._closed = False
        self._apps = weakref.WeakValueDictionary()

    @property
    def _controller(self):
        if self._closed:
            raise RuntimeError("Computer session is closed")
        if self._bound is None or getattr(self._bound, "_sdk_closed", False):
            error = local_failure(
                "The agent desktop is disconnected; call agent_computer.start().",
                "desktop_unavailable", "agent_computer",
            )
            error.desktop = "agent_computer"
            raise error
        return self._bound

    def start(self) -> None:
        """Start or attach to B and finish the isolated native handshake."""
        self._run_lifecycle(self._start)

    def _run_lifecycle(self, action):
        try:
            return self._executor.run(action)
        except Exception as error:
            # Startup and stop also produce account, permission and operating system errors.
            error.desktop = "agent_computer"
            raise

    @staticmethod
    async def _is_attached(controller):
        from computer_use.native.isolated_endpoint import current_login
        from computer_use.native.isolated_screen_sharing import is_current

        transport = controller.transport
        if getattr(controller, "_sdk_closed", False) or transport.session is None or transport.isolated_revoked:
            return False
        grant = transport.driver.get("isolatedGrant")
        if grant is not None and not is_current(*grant):
            return False
        login = await asyncio.to_thread(current_login, transport.driver["isolatedUID"])
        return login == transport.driver["isolatedSession"]

    async def _start(self):
        from computer_use.native.isolated_screen_sharing import ensure

        async with self._lifecycle:
            if self._closed:
                raise RuntimeError("Computer session is closed")
            if self._bound is not None:
                if await self._is_attached(self._bound):
                    return
                await self._retire(cancel_pending=not self._bound.transport.isolated_revoked)
            grant = await ensure(self._account)
            self._last_grant = grant
            try:
                self._bound = await self._attach(grant)
            except BaseException:
                if grant is not None:
                    grant.close()
                raise

    async def _attach(self, grant):
        from computer_use.native.isolated_endpoint import current_login, driver_for
        from computer_use.native.isolated_screen_sharing import verify

        from .factory import session_controller

        # Account discovery, the LaunchAgent's socket and the native hello share one budget.
        deadline = time.monotonic() + 30
        driver = await driver_for(self._account, deadline)
        if grant is not None:
            driver["isolatedGrant"] = (self._account, grant)
        controller = session_controller(
            allow_global_input=self._allow_global_input and global_input_allowed(), isolated_driver=driver
        )
        self._executor.register(controller)
        try:
            await controller.transport.connect(timeout_ms=max(1, int((deadline - time.monotonic()) * 1000)))
            login = await asyncio.to_thread(current_login, driver["isolatedUID"])
            if login != driver["isolatedSession"] or controller.transport.session is None:
                raise local_failure("B's graphical login changed during startup.", "desktop_unavailable", "hello")
            if grant is not None:
                verify(self._account, grant)
            return controller
        except BaseException:
            await self._executor.retire_client(controller)
            raise

    async def _retire(self, *, cancel_pending=True):
        """Stop just this generation, waiting for its in-flight SDK cleanup."""
        controller = self._bound
        if controller is None:
            return
        pending = controller.begin_isolated_retirement()
        if cancel_pending:
            for task in pending:
                if not task.cancelling():
                    task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await self._executor.retire_client(controller)
        self._bound = None
        self._apps.clear()

    def stop(self) -> None:
        """Release this client and explicitly disconnect the menu-bar connection."""
        self._run_lifecycle(self._stop)

    async def _stop(self):
        from computer_use.native.isolated_screen_sharing import stop

        async with self._lifecycle:
            if self._closed:
                raise RuntimeError("Computer session is closed")
            await self._retire()
            if self._last_grant is not None:
                await stop(self._account, None if self._last_grant is _NEVER_STARTED else self._last_grant)
                self._last_grant = None

    def close(self) -> None:
        """Release this client while the persistent B desktop remains available."""
        if self._closed:
            return

        async def release():
            async with self._lifecycle:
                await self._retire()
                self._closed = True

        try:
            self._executor.run(release)
        finally:
            self._executor.close_if_owned()
