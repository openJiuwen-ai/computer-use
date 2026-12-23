# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One non-notifying display frame, shared by SDK observations and subscribed previews."""

import asyncio
import base64
import re
from functools import cache
from pathlib import Path
from uuid import uuid4

from computer_use.diagnostics import diagnostic, local_failure
from computer_use.errors import ComputerUseError

from .hdc import EmptyReadReply


@cache
def _extension():
    try:
        return base64.b64encode(Path(__file__).with_name("frame.arm64.so").read_bytes()).decode("ascii")
    except OSError:
        raise local_failure(
            "Install the HarmonyOS frame extension or run native/build.py", "observation_incomplete"
        ) from None


def _command(token, binary):
    # Use a single, independently addressed HDC command so the lifetime of the
    # extension and both output files is the lifetime of this request. The parent
    # owns all files and checks completion before returning a single pixel.
    name = f"cua_{token}.frame"
    reader = "cat" if binary else "base64"
    return (
        f"umask 077; p=/data/local/tmp/{name}; "
        """trap 'rm -f "$p" "$p.done" "$p.so"' EXIT HUP INT TERM; """
        f'(set -C; : > "$p" && : > "$p.done" && echo {_extension()} | base64 -d > "$p.so") || exit 1; '
        'chmod 700 "$p.so" || exit 1; '
        f"uitest start-daemon singleness --extension-name {name}.so {token} >/dev/null || exit 2; "
        'i=0; while [ ! -s "$p.done" ] && [ "$i" -lt 120 ]; do sleep .01; i=$((i+1)); done; '
        f'if [ -s "$p.done" ]; then {reader} "$p"; else echo unavailable; fi'
    )


class DisplayFrames:
    def __init__(self, device):
        self.device = device
        self.lock = asyncio.Lock()
        self.watching = False
        self.mirror = None

    async def pause(self):
        async with self.lock:
            if self.mirror and not self.watching:
                await self.mirror.close()

    async def close(self):
        self.watching = False
        if self.mirror:
            await self.mirror.close()

    async def read(self):
        # Preview and SDK never race two UITest extensions. A later explicit
        # observation gets a fresh frame, never the pre-click preview.
        async with self.lock:
            if self.mirror:
                # Only visible previews keep a stream between observations.
                # An explicit read without a viewer owns exactly one request.
                try:
                    image = await self.mirror.read()
                except asyncio.CancelledError:
                    await self.mirror.close()
                    raise
                except (ComputerUseError, OSError, ValueError, EOFError) as error:
                    await self.mirror.close()
                    if self.device.hdc.retired or self.device.closed:
                        raise
                    diagnostic({"kind": "harmonyos_mirror_unavailable", "reason": type(error).__name__})
                else:
                    if not self.watching:
                        await self.mirror.close()
                    return image
            try:
                return await self.capture_still()
            except EmptyReadReply:
                return await self.capture_still()

    async def capture_still(self):
        binary = self.device.hdc.terminal is not None
        token = uuid4().hex
        command = _command(token, binary)
        try:
            data = await self.device.shell("screen", command, standalone=True, binary=binary)
        except (asyncio.CancelledError, ComputerUseError):
            # The device shell can be terminated without running its EXIT trap
            # when the host cancels HDC. Only clean this attempt's unique files.
            path = f"/data/local/tmp/cua_{token}.frame"
            await self.device.hdc.remove_temporary("removeFrame", path, path + ".done", path + ".so")
            raise
        if data in (b"unavailable\n", "unavailable\n"):
            raise local_failure(
                "No display frame from the ARM64 UITest extension. Check device support or use view='tree'.",
                "observation_incomplete",
            )
        if not binary:
            try:
                data = base64.b64decode("".join(data.split()), validate=True)
            except ValueError:
                raise local_failure("Invalid HarmonyOS frame transfer", "observation_incomplete") from None
        error = re.fullmatch(rb"display:(-?\d+)", data)
        if error:
            raise local_failure(f"HarmonyOS DisplayManager error {int(error[1])}", "observation_incomplete")
        if not data.startswith(b"\x89PNG\r\n\x1a\n") or not data.endswith(b"IEND\xaeB\x60\x82"):
            raise local_failure("Incomplete HarmonyOS display frame", "observation_incomplete")
        return data
