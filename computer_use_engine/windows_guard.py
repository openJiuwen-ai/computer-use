# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A Windows supervisor can own input cleanup for a disposable SDK client."""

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

_ENDPOINT = "COMPUTER_USE_WINDOWS_INPUT_GUARD"
_provider = ContextVar("windows_input_guard_provider", default=None)


@contextmanager
def _supervised_drivers(reserve):
    """Let a long-lived launcher supervise each new default driver separately."""
    token = _provider.set(reserve)
    try:
        yield
    finally:
        _provider.reset(token)


async def _prepare_driver(environment):
    reserve = _provider.get()
    if reserve is None or _ENDPOINT in environment:
        return None
    endpoint, release = await reserve()
    # An unavailable supervisor must not cause a silent switch to a
    # disposable owner. Only the directed channel interprets this value.
    environment[_ENDPOINT] = endpoint or "unavailable"
    return release


def _start():
    return subprocess.Popen(
        [native_driver()["command"], "--directed-input-guard"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
        env={k: v for k, v in os.environ.items() if k != _ENDPOINT},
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
    except (OSError, TimeoutError) as error:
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
        yield {**os.environ, _ENDPOINT: _ready(owner)}
    except BaseException as error:
        try:
            _stop(owner)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as cleanup:
            error.add_note(str(cleanup))
        raise
    else:
        _stop(owner)
