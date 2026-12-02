# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from computer_use.paths import native_driver


@pytest.mark.skipif(sys.platform != "win32", reason="Uses the .NET Framework Windows capture worker contract.")
def test_capture_worker_checks_the_bound_window_before_sharing_pixels(tmp_path):
    root = Path(__file__).resolve().parents[2]
    sources = root / "os_adapter/windows/Sources"
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    probe = tmp_path / "preview-handoff.exe"
    subprocess.run([
        compiler, "/nologo", "/r:System.Web.Extensions.dll", f"/out:{probe}", root / "tests/native/windows/PreviewHandoff.cs",
        sources / "Capture/WindowPreview.cs", sources / "Contracts/Wire.cs",
    ], check=True, timeout=30)
    subprocess.run([probe], check=True, timeout=15)


@pytest.mark.skipif(sys.platform != "win32", reason="Starts the Windows driver protocol process.")
def test_incomplete_optional_preview_frame_keeps_request_channel_alive():
    async def check():
        command = native_driver()
        process = await asyncio.create_subprocess_exec(
            command["command"],
            *command.get("args", []),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )

        async def send(value):
            process.stdin.write(json.dumps(value).encode() + b"\n")
            await process.stdin.drain()

        try:
            async with asyncio.timeout(15):
                await send({"version": 6, "id": 0, "method": "hello", "params": {"globalInputAllowed": False}})
                hello = json.loads(await process.stdout.readline())
                session = hello["session"]
                assert "nativeWindowPreviewV1" in hello["result"]["capabilities"]
                for incomplete in ({"preview": None}, {"session": session, "version": {}, "preview": None}):
                    await send(incomplete)
                # A regular SDK request must still receive its own, correlated reply.
                await send(
                    {"version": 6, "session": session, "id": 1, "method": "unknown", "params": {}, "timeoutMs": 1000}
                )
                line = await process.stdout.readline()
                assert line, "An unrelated preview control frame terminated the driver session"
                reply = json.loads(line)
                assert (reply["session"], reply["id"], reply["error"]["code"]) == (session, 1, "invalid_request")
        finally:
            process.stdin.close()
            try:
                await asyncio.wait_for(process.wait(), 4)
            except TimeoutError:
                process.kill()
                await process.wait()

    asyncio.run(check())
