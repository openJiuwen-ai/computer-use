# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One foreground command stream, explicitly bound to one HDC target."""

import asyncio
import base64
import os
from contextlib import suppress
from uuid import uuid4

from computer_use.session.operations import current_operation_budget


class Terminal:
    def __init__(self):
        self.process = self.writer = None
        self.lock = asyncio.Lock()
        self.sent = False

    async def open(self, executable, serial, env):
        # hdc reads interactive stdin only from a tty. Keep stdout on a pipe:
        # a host tty would transform the device's binary ArkUI replies a second time.
        import tty

        self.writer, slave = os.openpty()
        try:
            tty.setraw(slave)
            os.set_blocking(self.writer, False)
            self.process = await asyncio.create_subprocess_exec(
                executable,
                "-t",
                serial,
                "shell",
                env=env,
                stdin=slave,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                limit=32 << 20,
            )
        finally:
            os.close(slave)
        # Sending before the device prompt can silently lose the first command.
        await self.process.stdout.readuntil(b" ")
        self.write_line('HISTFILE=/dev/null; PS1=""')
        if await self.exchange("echo -n ready") != b"ready":
            raise OSError("Interactive HDC unavailable")

    def write_line(self, script):
        data = script.encode() + b"\n"
        if os.write(self.writer, data) != len(data):
            raise OSError("Short HDC terminal write")

    async def exchange(self, command, gate=None, payload=None, status_marker=None):
        """Frame arbitrary output independently of prompt, echo, and newlines in app data."""
        key = uuid4().hex
        marker = b"CUA" + key.encode()

        def mark(phase):
            return f"echo -n CUA''{key}{phase}"

        async def until(phase):
            end = marker + phase
            return (await self.process.stdout.readuntil(end))[: -len(end)]

        self.sent = False
        prefix = ""
        ack = key
        if gate:
            probe, verify = gate
            # The very same shell is parked before input until the host verifies the
            # receiver. On EOF, cancellation or a different response it cannot proceed.
            prefix = f"{mark('B')}; {probe}; {mark('V')}; read -r ack payload || ack=; "
            if payload is not None:
                # HDC's line editor can drop four-byte characters. Use the
                # authorization read for data too, never shell syntax or argv.
                encoded = base64.b64encode(payload.encode()).decode()
                ack += " " + encoded
                command = (
                    f'[ "${{#payload}}" -eq {len(encoded)} ] && '
                    't=$(echo "$payload" | base64 -d && echo -n .) || exit 93; ' + command
                )
            command = f'[ "$ack" = "{key}" ] || exit 94; ' + command
        # Frame validation failures as well as the action. A truncated response
        # must not leave the host waiting for a start marker that will never come.
        if status_marker:
            command = f"( {command} ); ret=$?; echo; echo {status_marker}$ret"
        self.write_line(f"( {prefix}{mark('S')}; {command} ); {mark('E')}")
        if gate:
            await until(b"B")
            facts = (await until(b"V")).replace(b"\r\n", b"\n")
            try:
                verify(facts.decode(errors="replace"))
                budget = current_operation_budget()
                if budget:
                    budget.checkpoint()
            except Exception:
                # Always drain a rejected frame. Otherwise the next shell
                # command would be eaten as this frame's authorization.
                self.write_line("stop")
                await until(b"E")
                raise
            self.write_line(ack)
        self.sent = True
        await until(b"S")
        return await until(b"E")

    async def close(self):
        if self.writer is not None:
            with suppress(OSError):
                self.write_line("exit")
            os.close(self.writer)
            self.writer = None
        if self.process is not None:
            if self.process.returncode is None:
                with suppress(ProcessLookupError):
                    self.process.kill()
            await self.process.communicate()
            self.process = None
