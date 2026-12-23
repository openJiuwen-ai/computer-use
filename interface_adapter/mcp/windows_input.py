# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind disposable Windows drivers to the worker supervisor's cleanup lifetime.

Only a one-use guard address crosses the worker's existing private stream.
The worker cannot choose the executable, command line or environment.
"""

import asyncio
import re
import subprocess

from computer_use import windows_guard

GUARD_ENV = "COMPUTER_USE_WORKER_INPUT_GUARDS"


class GuardClient:
    """Worker side. A driver restart always requests a fresh owner."""

    def __init__(self, send):
        self.send = send
        self.pending = {}
        self._serial = 0

    async def reserve(self):
        self._serial += 1
        key = self._serial
        ready = self.pending[key] = asyncio.get_running_loop().create_future()

        def release():
            try:
                self.send({"releaseInputGuard": key})
            except (OSError, RuntimeError):
                # The supervisor also closes outstanding guards on worker exit.
                pass

        try:
            self.send({"reserveInputGuard": key})
            return await asyncio.wait_for(ready, 5.5), release
        except TimeoutError:
            release()
            return None, None
        except BaseException:
            release()
            raise
        finally:
            self.pending.pop(key, None)

    def receive(self, message):
        ready = self.pending.get(message["inputGuard"])
        if ready is None or ready.done():
            return
        endpoint = message.get("endpoint")
        if endpoint is not None and not (
            isinstance(endpoint, str) and re.fullmatch(r"[1-9][0-9]*:[0-9a-f]{32}", endpoint)
        ):
            raise ValueError("Invalid input guard reply")
        ready.set_result(endpoint)


class WorkerGuards:
    """Parent side. Open and close off the IPC loop, including during reset."""

    def __init__(self):
        self._active = {}
        self._closed = False
        self._failed = False
        self._last = 0

    def handle(self, message, reply):
        opening = "reserveInputGuard" in message
        key = message["reserveInputGuard" if opening else "releaseInputGuard"]
        valid_key = isinstance(key, int) and not isinstance(key, bool) and key >= 1
        if not valid_key or len(message) != 1:
            raise ValueError("Invalid input guard request")
        if self._closed:
            return
        if not opening:
            if key in self._active:
                self._active[key][0].set()
            return
        if key <= self._last:
            raise ValueError("Repeated input guard request")
        self._last = key
        stop = asyncio.Event()
        task = asyncio.create_task(self._serve(key, stop, reply))
        self._active[key] = stop, task

    async def _serve(self, key, stop, reply):
        scope = windows_guard.windows_input_guard()
        opened = False
        try:
            try:
                # Cancelling the IPC task cannot stop __enter__ in a thread.
                # Account for the result even during event-loop shutdown so a
                # late successful start is paired with exactly one __exit__.
                starting = asyncio.get_running_loop().run_in_executor(None, scope.__enter__)
                try:
                    environment = await asyncio.shield(starting)
                except asyncio.CancelledError:
                    try:
                        await starting
                        opened = True
                    except (OSError, RuntimeError, subprocess.TimeoutExpired):
                        pass
                    raise
                opened = True
                endpoint = environment[windows_guard.GUARD_ENDPOINT]
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                endpoint = None
            if not stop.is_set():
                reply({"inputGuard": key, "endpoint": endpoint})
                if opened:
                    await stop.wait()
        except (OSError, RuntimeError):
            # A lost reply cannot leave the guard running past retirement.
            pass
        finally:
            try:
                if opened:
                    await asyncio.to_thread(scope.__exit__, None, None, None)
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                self._failed = True
            finally:
                self._active.pop(key, None)

    async def close(self):
        self._closed = True
        tasks = []
        for stop, task in tuple(self._active.values()):
            stop.set()
            tasks.append(task)
        if tasks:
            await asyncio.shield(asyncio.gather(*tasks))
        if self._failed:
            raise RuntimeError("Windows input cleanup could not be confirmed.")
