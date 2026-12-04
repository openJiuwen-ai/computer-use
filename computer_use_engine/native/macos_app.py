# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Launch the macOS bundle as the app responsible for desktop permissions."""

import asyncio
import math
import os
import signal
import socket
import subprocess
from contextlib import ExitStack, suppress
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile

# Darwin <sys/un.h>. Python does not expose LOCAL_PEERPID on all versions.
_SOL_LOCAL, _LOCAL_PEERPID = 0, 2


def driver_environment():
    """open(1) inherits its caller's environment. Only B's broker can supply its binding."""
    env = os.environ.copy()
    for key in ("COMPUTER_USE_ISOLATED_DESKTOP", "COMPUTER_USE_ISOLATED_UID", "COMPUTER_USE_ISOLATED_SESSION"):
        env.pop(key, None)
    return env


def _launch(bundle):
    return ["/usr/bin/open", "-n", "-g", "-a", str(Path(bundle).resolve())]


def prepare_window_sharing(computer, windows, *, timeout=120):
    """Prepare exact host-chosen (WID, PID) pairs using the system picker on a fresh Computer."""
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Picker timeout must be a positive finite number of seconds.")
    targets = {}
    for window, pid in windows:
        valid_window = isinstance(window, int) and not isinstance(window, bool) and 0 < window <= 0xFFFFFFFF
        valid_pid = isinstance(pid, int) and 1 < pid <= 0x7FFFFFFF
        if not valid_window or not valid_pid:
            raise ValueError("Picker targets must be valid WindowServer window IDs and application process IDs.")
        if window in targets and targets[window] != pid:
            raise ValueError("One picker window ID cannot have two requested owners.")
        targets[window] = pid
    if not targets:
        raise ValueError("Select at least one exact window to prepare with the picker.")
    # The host prepares the same long-lived connection that will serve the SDK.
    # pylint: disable=protected-access
    connection = computer._controller.transport
    computer._executor.run(lambda: connection._prepare_picker(tuple(targets.items()), timeout))


def read_permissions(bundle, *, timeout, request_screen_capture=False):
    """Run the permission command under the same identity as the SDK driver."""
    from computer_use.json import loads

    args = ["--args", "--check-permissions"]
    if request_screen_capture:
        from .isolated_endpoint import isolated_desktop_environment

        args = [arg for key, value in isolated_desktop_environment().items() for arg in ("--env", f"{key}={value}")]
        args.extend(("--args", "--request-agent-screen-capture"))
    with TemporaryDirectory(prefix="jiuwen-cua-permissions-") as directory:
        output = Path(directory) / "status.json"
        result = subprocess.run(
            [*_launch(bundle), "-W", "--stdout", str(output), *args],
            env=driver_environment(),
            stdin=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            check=False,
        )
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError(result.stderr.strip() or f"Jiuwen CUA permission check failed ({result.returncode}).")
        status = loads(output.read_bytes())
        if not isinstance(status, dict):
            raise TypeError("Invalid Jiuwen CUA permission response")
        if "error" in status:
            raise RuntimeError(status["error"])
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or f"Jiuwen CUA permission check failed ({result.returncode}).")
        return status


def open_permission_guide(bundle, *, timeout):
    result = subprocess.run(
        [*_launch(bundle), "--args", "--permission-guide"],
        env=driver_environment(),
        stdin=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        detail = result.stderr.strip() or f"Jiuwen CUA permission guide failed to open ({result.returncode})."
        raise RuntimeError(detail)


def _pipe(read_owner, write_owner):
    read_fd, write_fd = os.pipe()
    return (
        read_owner.enter_context(os.fdopen(read_fd, "rb", buffering=0)),
        write_owner.enter_context(os.fdopen(write_fd, "wb", buffering=0)),
    )


async def _reader(loop, file, owner):
    reader = asyncio.StreamReader()
    transport, _ = await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), file)
    owner.callback(transport.close)
    return reader


class MacAppProcess:
    """The driver's streams and PID, with Launch Services waiting for its exit."""

    def __init__(self, launcher, pid, stdin, stdout, stderr):
        self._launcher = launcher
        self.pid, self.stdin, self.stdout, self.stderr = pid, stdin, stdout, stderr

    @property
    def returncode(self):
        return self._launcher.returncode

    async def wait(self):
        return await self._launcher.wait()

    def kill(self):
        if self.returncode is None:
            os.kill(self.pid, signal.SIGKILL)


async def launch_with_stdio(bundle, files, *, picker_windows=None, environment=None):
    """Hand open protocol descriptors to a fresh Launch Services application."""
    loop = asyncio.get_running_loop()
    # Darwin Unix socket paths are limited to 103 bytes. Use a private directory
    # on a short path independent of the installation and TMPDIR.
    with (
        TemporaryDirectory(prefix="jiuwen-cua-", dir="/tmp") as directory,
        TemporaryFile() as launch_log,
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener,
    ):
        endpoint = str(Path(directory) / "stdio")
        listener.bind(endpoint)
        listener.listen(1)
        listener.setblocking(False)
        arguments = ["--connect-stdio", endpoint]
        if picker_windows is not None:
            arguments.append("--capture-picker-only")
            for window, pid in picker_windows:
                arguments.extend(("--capture-picker-window", f"{window}:{pid}"))
        environment_args = [arg for key, value in (environment or {}).items() for arg in ("--env", f"{key}={value}")]
        launcher = await asyncio.create_subprocess_exec(
            *_launch(bundle),
            "-W", *environment_args, "--args", *arguments,
            env=driver_environment(),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=launch_log,
        )
        accepted = asyncio.create_task(loop.sock_accept(listener))
        exited = asyncio.create_task(launcher.wait())
        try:
            await asyncio.wait((accepted, exited), return_when=asyncio.FIRST_COMPLETED)
            if not accepted.done():
                launch_log.seek(0)
                detail = launch_log.read().decode(errors="replace").strip()
                raise RuntimeError(detail or "Jiuwen CUA exited before connecting to the SDK.")
            peer, _ = accepted.result()
            pid = peer.getsockopt(_SOL_LOCAL, _LOCAL_PEERPID)
            if pid <= 1:
                raise RuntimeError("Jiuwen CUA connected without a process identity.")
            socket.send_fds(peer, [b"J"], files)
        except BaseException:
            # Closing the broker and the pipes also lets a late app exit.
            if launcher.returncode is None:
                with suppress(ProcessLookupError):
                    launcher.kill()
            await launcher.wait()
            raise
        finally:
            accepted.cancel()
            exited.cancel()
            connection, _ = await asyncio.gather(accepted, exited, return_exceptions=True)
            if isinstance(connection, tuple):
                connection[0].close()
        return launcher, pid


async def start_app(bundle, *, lifetime_fd, picker_windows=None):
    """Open SDK stdio pipes and start the local GUI driver."""
    loop = asyncio.get_running_loop()
    with ExitStack() as host, ExitStack() as app:
        input_read, input_write = _pipe(app, host)
        output_read, output_write = _pipe(host, app)
        error_read, error_write = _pipe(host, app)
        stdin, _ = await loop.connect_write_pipe(asyncio.Protocol, input_write)
        host.callback(stdin.close)
        stdout = await _reader(loop, output_read, host)
        stderr = await _reader(loop, error_read, host)
        files = [input_read.fileno(), output_write.fileno(), error_write.fileno()]
        if lifetime_fd >= 0:
            files.append(lifetime_fd)
        launcher, pid = await launch_with_stdio(bundle, files, picker_windows=picker_windows)
        host.pop_all()  # The asyncio transports now own their end of each pipe.
        return MacAppProcess(launcher, pid, stdin, stdout, stderr)
