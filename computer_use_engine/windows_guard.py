# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A Windows supervisor can own input cleanup for a disposable SDK client."""

import asyncio
import os
import re
import subprocess
import sys
import threading
from collections.abc import Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from contextvars import ContextVar

from .paths import native_driver

GUARD_ENDPOINT = "COMPUTER_USE_WINDOWS_INPUT_GUARD"
_provider = ContextVar("windows_input_guard_provider", default=None)


@contextmanager
def _supervised_drivers(reserve):
    """Let a long-lived launcher supervise each new default driver separately."""
    token = _provider.set(reserve)
    try:
        yield
    finally:
        _provider.reset(token)


class _GuardReservation:
    """One driver, at most one published owner. A pending reservation has no sender."""

    def __init__(self, reserve):
        self.reserve = reserve
        self.endpoint = self.release = self.publish = None
        self.bound = self.closed = False
        self.task = asyncio.create_task(self._acquire())

    async def _acquire(self):
        try:
            endpoint, release = await self.reserve()
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            return
        if self.closed or not endpoint:
            if release:
                release()
            return
        self.endpoint, self.release = endpoint, release
        if self.publish is not None:
            self._publish()

    def _publish(self):
        # From this point even a failed write may have reached the driver.
        self.bound = True
        publish, self.publish = self.publish, None
        try:
            publish(self.endpoint)
        except (OSError, RuntimeError):
            pass  # Retire this owner with its original driver.

    def bind(self, publish, *, retry):
        if self.closed or self.bound:
            return
        self.publish = publish
        if self.endpoint:
            self._publish()
        elif retry and self.task.done():
            self.task = asyncio.create_task(self._acquire())

    def __call__(self):
        if not self.closed:
            self.closed, self.publish = True, None
            self.task.cancel()
            if self.release:
                self.release()


async def _prepare_driver(environment, wait=0.05):
    reserve = _provider.get()
    if reserve is None or GUARD_ENDPOINT in environment:
        return None
    reservation = _GuardReservation(reserve)
    try:
        # Keep the original environment handshake for prompt replies. A slow
        # supervisor cannot use the caller's entire budget before even hello.
        await asyncio.wait((reservation.task,), timeout=wait)
        environment[GUARD_ENDPOINT] = reservation.endpoint or "pending"
        reservation.bound = bool(reservation.endpoint)
        return reservation
    except BaseException:
        reservation()
        raise


def _start():
    return subprocess.Popen(
        [native_driver()["command"], "--directed-input-guard"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
        env={k: v for k, v in os.environ.items() if k != GUARD_ENDPOINT},
    )


def _ready(owner):
    ready = Future()

    def receive():
        try:
            ready.set_result(owner.stdout.readline(40).rstrip(b"\r\n"))
        except OSError as error:
            ready.set_exception(error)

    threading.Thread(target=receive, daemon=True, name="Windows input guard startup").start()
    try:
        name = ready.result(timeout=5)
    except OSError as error:
        raise RuntimeError("Windows input guard handshake failed") from error
    if not re.fullmatch(rb"[0-9a-f]{32}", name) or owner.pid <= 0:
        raise RuntimeError("Invalid Windows input guard handshake")
    return f"{owner.pid}:{name.decode('ascii')}"


def _stop(owner):
    owner.stdin.close()
    try:
        status = owner.wait(timeout=7)
    except subprocess.TimeoutExpired as error:
        # Only our own unresponsive guard can be retired here. Never kill
        # the SDK client or any application to recover a pending input.
        owner.kill()
        owner.wait(timeout=2)
        raise RuntimeError("Windows input guard cleanup timed out") from error
    finally:
        owner.stdout.close()
    if status:
        raise RuntimeError(f"Windows input guard could not confirm cleanup (exit {status})")


@contextmanager
def windows_input_guard() -> Iterator[dict[str, str]]:
    """Yield a private environment for one supervised Windows SDK connection.

    The supervising application enters this scope before launching a disposable
    client. Pass the returned environment only to that child. Wait for the child
    to finish before leaving the scope. Use a separate scope for each client.

    If the supervisor is in the same job as the client, killing the entire job
    will still remove both. No process is moved out of its job by this API.
    """
    if sys.platform != "win32":
        raise RuntimeError("Input supervision requires Windows")
    owner = _start()
    try:
        yield {**os.environ, GUARD_ENDPOINT: _ready(owner)}
    except BaseException as error:
        try:
            _stop(owner)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as cleanup:
            error.add_note(str(cleanup))
        raise
    else:
        _stop(owner)
