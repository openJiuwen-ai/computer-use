# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""SDK client of the independent menu-bar connector's public CLI."""

import asyncio
import json
import os
import select
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .isolated_endpoint import _other_uid

_CLIENT_ENV = "COMPUTER_USE_DESKTOP_CONNECTOR"
_EXECUTABLE = Path("Desktop Connector.app/Contents/MacOS/DesktopConnector")


def _client():
    configured = os.environ.get(_CLIENT_ENV)
    if configured is not None:
        if not configured:
            return None  # An operator already holds the virtual desktop.
        path = Path(configured)
        if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
            raise ValueError(f"{_CLIENT_ENV} must name the installed DesktopConnector executable.")
        return path
    for root in (Path.home() / "Applications", Path("/Applications")):
        if (root / _EXECUTABLE).is_file():
            return root / _EXECUTABLE
    return None


async def _command(client, *args):
    proc = await asyncio.create_subprocess_exec(
        client, *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(50 if args[0] == "connect" else 12):
            stdout, stderr = await proc.communicate()
    finally:
        # This is the short-lived CLI request. The GUI owner has its own lifetime.
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
    if proc.returncode:
        detail = stderr.decode(errors="replace").strip()
        try:
            detail = json.loads(detail)["error"]
        except (ValueError, KeyError, TypeError):
            pass
        raise RuntimeError(f"DesktopConnector {args[0]}: {detail}")
    return json.loads(stdout)


@dataclass
class Grant:
    client: Path
    connection_id: str
    exits: object  # select.kqueue on macOS only

    def close(self):
        self.exits.close()


async def ensure(account):
    """Establish or reuse one visible connection, observing only its owner's exit."""
    _other_uid(account)
    client = _client()
    if client is None:
        return None
    info = await _command(client, "status")
    if info.get("state") != "connected" or info.get("account") != account:
        info = await _command(client, "connect", account)
    if info.get("state") != "connected" or info.get("account") != account:
        raise RuntimeError(f"The connector did not confirm the desktop for {account!r}.")
    connection_id = str(UUID(info["connectionID"]))
    pid = info["pid"]
    if not isinstance(pid, int) or pid < 2:
        raise ValueError("DesktopConnector returned an invalid owner PID.")
    exits = select.kqueue()
    try:
        event = select.kevent(pid, filter=select.KQ_FILTER_PROC, flags=select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                              fflags=select.KQ_NOTE_EXIT)
        exits.control([event], 0, 0)
        # Register before confirming the receipt so even PID reuse cannot transfer a grant.
        confirmed = await _command(client, "status")
        if any(confirmed.get(key) != info[key] for key in ("account", "state", "connectionID", "pid")):
            raise RuntimeError("The desktop connection changed during startup.")
        return Grant(client, connection_id, exits)
    except BaseException:
        exits.close()
        raise


def is_current(account, grant):
    if grant.exits.closed:
        return False
    poll = select.poll()
    poll.register(grant.exits, select.POLLIN)
    return not poll.poll(0)


def verify(account, grant):
    if not is_current(account, grant):
        raise RuntimeError(f"The Screen Sharing connection to {account!r} ended.")


async def wait_lost(account, grant):
    loop = asyncio.get_running_loop()
    ready = loop.create_future()
    # The transport can retire before this task gets to unregister its reader.
    fd = os.dup(grant.exits.fileno())

    def exited():
        if not ready.done():
            ready.set_result(None)

    try:
        loop.add_reader(fd, exited)
        await ready
    finally:
        loop.remove_reader(fd)
        os.close(fd)


async def stop(account, grant=None):
    """Explicitly disconnect the chosen account, using the owner's matching connection ID."""
    client = grant.client if grant is not None else _client()
    if client is None:
        return
    info = await _command(client, "status")
    if info.get("account") != account or not info.get("connectionID"):
        return
    current = str(UUID(info["connectionID"]))
    if grant is None or grant.connection_id == current:
        await _command(client, "disconnect", current)
