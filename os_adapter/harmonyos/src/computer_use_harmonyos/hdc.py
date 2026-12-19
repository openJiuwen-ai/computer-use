# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Address every HDC transport explicitly. No shell on the host."""

import asyncio
import ipaddress
import os
import re
import subprocess
import sys
import tempfile
import time
from contextlib import asynccontextmanager, suppress
from itertools import count
from pathlib import Path
from uuid import uuid4

from computer_use.diagnostics import diagnostic, local_failure
from computer_use.errors import ComputerUseError
from computer_use.session.operations import current_operation_budget

from .terminal import Terminal


class EmptyReadReply(ComputerUseError):
    """HDC exited successfully but returned no bytes, including the remote completion marker."""


def temporary_path(suffix):
    return f"/data/local/tmp/cua_{uuid4().hex}.{suffix}"


def is_tcp_key(serial: str) -> bool:
    address, _, port = serial.rpartition(":")
    if not re.fullmatch(r"[1-9][0-9]{0,4}", port) or int(port) > 65535:
        return False
    try:
        ipaddress.IPv4Address(address)
    except ValueError:
        return False
    return True


def _environment():
    # The minimal MCP environment omits TMPDIR. With a running server we measured a
    # 1.3 s delay per HDC call without the macOS user temp directory.
    if sys.platform == "darwin" and not os.environ.get("TMPDIR"):
        with suppress(OSError, subprocess.SubprocessError):
            directory = subprocess.check_output(
                ["/usr/bin/getconf", "DARWIN_USER_TEMP_DIR"], stderr=subprocess.DEVNULL, timeout=1
            ).strip()
            if directory:
                return dict(os.environ, TMPDIR=os.fsdecode(directory))
    return None


class Hdc:
    def __init__(self, serial, executable):
        if not isinstance(serial, str) or not re.fullmatch(r"[A-Za-z0-9_\[][A-Za-z0-9_.:\[\]%-]*", serial):
            raise local_failure("Specify one connect key from hdc list targets")
        self.serial = serial
        self.remote_tcp = is_tcp_key(serial) and not serial.startswith("127.")
        self.executable = executable
        self._env = _environment()
        self._ids = count(1)
        self.retired = False
        self.cleanup_failed = False
        self.terminal = None

    def time_limit(self, seconds, *, network=None, cleanup=False):
        """Bound a transport wait by the caller's remaining time, except for mandatory cleanup."""
        limit = network if network is not None and self.remote_tcp else seconds
        budget = current_operation_budget()
        remaining = budget.remaining() if budget and not cleanup else None
        return min(remaining / 1000, limit) if remaining is not None else limit

    async def prepare_network(self):
        """Open only the requested HDC endpoint, before the first device command."""
        if not is_tcp_key(self.serial):
            return
        try:
            targets = await self.run_hdc("targets", "list", "targets", "-v")
        except ComputerUseError as error:
            # A failed listing says nothing about an already attached target.
            # Keep the explicitly addressed probe available.
            if error.code == "execution_failed":
                return
            raise
        if any(line.split()[:3] == [self.serial.encode(), b"TCP", b"Connected"] for line in targets.splitlines()):
            return
        # A successful client exit does not establish authorization. Device.start
        # still requires the normal probe via the explicitly addressed shell.
        await self.run_hdc("wifiConnect", "tconn", self.serial)

    async def open_terminal(self):
        if os.name != "posix":
            return
        terminal = Terminal()
        try:
            async with asyncio.timeout(self.time_limit(2)):
                await terminal.open(self.executable, self.serial, self._env)
            self.terminal = terminal
        except (OSError, ValueError, EOFError, asyncio.LimitOverrunError):
            # The ordinary, explicitly addressed HDC command transport is still usable.
            diagnostic({"kind": "harmonyos_terminal_unavailable"})
        finally:
            if self.terminal is None:
                await terminal.close()

    async def close(self):
        if self.terminal:
            terminal, self.terminal = self.terminal, None
            await terminal.close()

    def failure(self, name, detail, write=False, *, empty=False):
        if write:
            self.retired = True
        error = EmptyReadReply if empty and not write else ComputerUseError
        return error(
            {
                "code": "execution_unknown" if write else "execution_failed",
                "effect": "possible" if write else "none",
                "target": self.serial,
                "detail": f"HarmonyOS {name} {detail}",
            }
        )

    async def run_hdc(
        self,
        name,
        *argv,
        write=False,
        cleanup=False,
        gate=None,
        terminal=None,
        payload=None,
        marker=None,
        network_limit=None,
    ):
        if self.retired and not cleanup:
            raise local_failure("Reconnect the HarmonyOS device", "stale_target", self.serial)
        timeout = self.time_limit(2, network=8, cleanup=True) if cleanup else self.time_limit(20, network=network_limit)
        event = {
            "id": next(self._ids),
            "traceId": uuid4().hex,
            "method": f"harmonyos.{name}",
            "target": self.serial,
        }
        started, status = time.monotonic(), "error"
        diagnostic({**event, "kind": "command_start", "timeoutMs": round(timeout * 1000), "params": {}})
        proc = None
        active = False
        try:
            async with asyncio.timeout(timeout):
                if terminal:
                    async with terminal.lock:
                        if terminal is not self.terminal or self.retired:
                            raise local_failure("Reconnect the HarmonyOS device", "stale_target", self.serial)
                        active = True
                        reply = await terminal.exchange(argv[1], gate, payload, marker)
                        status = "ok"
                        return reply
                # Only HDC server commands omit -t. No unqualified phone command
                # may fall back to another phone when the network goes away.
                server_command = argv in (("list", "targets", "-v"), ("tconn", self.serial))
                target = () if server_command else ("-t", self.serial)
                proc = await asyncio.create_subprocess_exec(
                    self.executable,
                    *target,
                    *argv,
                    env=self._env,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, _ = await proc.communicate()
            if proc.returncode:
                raise self.failure(name, f"lost the HDC reply (exit {proc.returncode})", write)
            status = "ok"
            return stdout
        except asyncio.CancelledError:
            if active or (write and proc is not None):
                self.retired = True
            raise
        except (OSError, ValueError, EOFError, asyncio.LimitOverrunError) as error:
            if active:
                self.retired = True
            if proc is None and isinstance(error, FileNotFoundError):
                raise local_failure("Install HDC or supply connect(..., hdc=path)", "input_unavailable") from None
            raise self.failure(
                name,
                f"could not complete ({type(error).__name__})",
                write and (proc is not None or (active and terminal.sent)),
            ) from None
        finally:
            if proc and proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
                await proc.communicate()
            duration = round(1000 * (time.monotonic() - started))
            diagnostic({**event, "kind": "command_end", "status": status, "durationMs": duration})

    async def shell(
        self,
        name,
        script,
        *,
        write=False,
        cleanup=False,
        binary=False,
        gate=None,
        boot="",
        standalone=False,
        payload=None,
    ):
        # The host client's exit code does not attest to the remote command's completion.
        marker = "CUA_" + uuid4().hex + "_"
        terminal = self.terminal
        # Leave room for the envelope within a 1024-byte nonblocking tty write.
        fits_terminal = len(script) <= 800 and script.isascii() and script.isprintable()
        if cleanup or standalone or not fits_terminal:
            terminal = None
        if payload is not None and not gate:
            raise ValueError("Inline text requires a verified HDC stream")
        if gate and not terminal:
            raise local_failure("HarmonyOS foreground stream closed", "stale_target", self.serial)
        options = {}
        if terminal:
            options = {"terminal": terminal, "gate": gate, "payload": payload, "marker": marker}
        else:
            script = "( " + boot + script + r" ); printf '\n" + marker + r"%s\n' $?"
        data = await self.run_hdc(name, "shell", script, write=write, cleanup=cleanup, **options)
        # The completion line tells us whether this terminal expanded LF.
        # Do not rewrite CRLF sequences inside a byte-transparent PNG/zlib reply.
        if data.endswith(b"\r\n"):
            data = data.replace(b"\r\n", b"\n")
        body, found, code = data.rstrip(b"\n").rpartition(b"\n" + marker.encode())
        if not found or not code.isdigit():
            # HDC itself can reject an unknown connect key before forwarding anything and exit zero.
            unmatched = data.strip().startswith(b"[Fail]Not match target founded, check connect-key")
            if unmatched or (
                not write
                and any(word in data.lower() for word in (b"not found", b"unauthoriz", b"no target", b"offline"))
            ):
                self.retired = True
                raise local_failure(
                    "Check hdc list targets and authorize USB or wireless debugging", "input_unavailable", self.serial
                )
            raise self.failure(name, "did not receive a complete device reply", write, empty=not data)
        if code == b"91":
            raise local_failure("HarmonyOS input receiver changed before dispatch", "stale_target", self.serial)
        if code == b"92":
            self.retired = True
            raise local_failure("HarmonyOS restarted. Reconnect the device.", "stale_target", self.serial)
        if code == b"93":
            raise self.failure(name, "could not prepare text for input")
        if code == b"94":
            raise self.failure(name, "received an incomplete dispatch authorization")
        # UITest rejects invalid coordinates in the argument parser before a
        # gesture is started. Only that exact diagnostic establishes no input.
        rejected_gesture = code == b"1" and write and name in ("swipe", "drag")
        if (
            rejected_gesture
            and body.strip().startswith(b"Please confirm that the coordinate values are correct.")
            and b"USAGE :" in body
        ):
            raise local_failure("UITest rejected the gesture coordinates", "invalid_request", self.serial)
        if code != b"0":
            raise self.failure(name, f"returned device status {int(code)}", write)
        return body if binary else body.decode("utf-8", errors="replace")

    async def remove_temporary(self, name, path, *extra):
        # Cleanup can outlive the foreground call and the interactive terminal.
        try:
            await self.shell(name, "rm -f " + " ".join((path, *extra)), cleanup=True)
        except ComputerUseError:
            self.cleanup_failed = True
            diagnostic({"kind": "harmonyos_cleanup_failed", "target": self.serial, "path": path})

    @asynccontextmanager
    async def staged_file(self, name, suffix, data):
        # Keep large payloads and arbitrary input text out of argv/diagnostics.
        remote = temporary_path(suffix)
        try:
            with tempfile.TemporaryDirectory() as folder:
                local = Path(folder) / f"input.{suffix}"
                local.write_bytes(data)
                await self.run_hdc("stage" + name, "file", "send", str(local), remote)
            yield remote
        finally:
            await self.remove_temporary("remove" + name, remote)

    @asynccontextmanager
    async def text_file(self, text):
        data = text.encode("utf-8")
        async with self.staged_file("Text", "txt", data) as remote:
            check = f'[ "$(wc -c < {remote})" -eq {len(data)} ] || exit 93; '
            # Preserve trailing newlines through shell command substitution.
            yield check, check + f"t=$(cat {remote} && printf .) || exit 93; "
