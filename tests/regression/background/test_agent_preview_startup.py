# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import os
import signal
import sys
from contextlib import suppress
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.skipif(
    find_spec("computer_use_agent.cli.macos_preview") is None, reason="requires the optional macOS reference CLI viewer",
)


def test_preview_startup_does_not_delay_conversation_and_is_cancelled_on_exit(tmp_path):
    from computer_use_agent.cli.macos_preview import open_preview

    binary = tmp_path / "agent-preview"
    binary.touch()

    async def run():
        started, cancelled = asyncio.Event(), asyncio.Event()

        async def start():
            started.set()
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

        async with asyncio.timeout(1):
            async with open_preview(SimpleNamespace(start=start), Mock(), cache_directory=tmp_path):
                await started.wait()
        assert cancelled.is_set()

    asyncio.run(run())


@pytest.mark.skipif(os.name != "posix", reason="the macOS preview uses a POSIX compiler process group")
@pytest.mark.parametrize("registration_pending", [False, True])
def test_closing_preview_during_cold_compile_reaps_compiler_and_frontend(tmp_path, monkeypatch, registration_pending):
    import fcntl

    from computer_use_agent.cli.macos_preview import open_preview

    cache = tmp_path / "cache"
    lock = tmp_path / "frontend.lock"
    ready = tmp_path / "ready"
    frontend = (
        "import fcntl, os, pathlib, sys, time\n"
        "lock, ready, output = map(pathlib.Path, sys.argv[1:])\n"
        "with lock.open('w') as file:\n"
        "    fcntl.flock(file, fcntl.LOCK_EX)\n"
        "    output.write_bytes(b'unfinished')\n"
        "    ready.write_text(str(os.getpid()))\n"
        "    time.sleep(20)\n"
    )
    driver = "import subprocess, sys; subprocess.run([sys.executable, '-c', *sys.argv[1:]], check=True)"
    spawn = asyncio.create_subprocess_exec

    async def run():
        compilers = []
        connection = Mock()
        registration = asyncio.Event()

        async def start_compiler(command, source, flag, binary, **options):
            assert (command, flag) == ("/usr/bin/swiftc", "-o")
            compiler = await spawn(sys.executable, "-c", driver, frontend, lock, ready, binary, **options)
            compilers.append(compiler)
            if registration_pending:
                await registration.wait()
            return compiler

        monkeypatch.setattr(asyncio, "create_subprocess_exec", start_compiler)
        try:
            async with asyncio.timeout(4):
                async with open_preview(connection, Mock(), cache_directory=cache):
                    while not ready.exists() or not ready.read_text():
                        await asyncio.sleep(0.01)
                    asyncio.get_running_loop().call_soon(registration.set)
            assert len(compilers) == 1 and compilers[0].returncode is not None
            assert list(cache.iterdir()) == []
            connection.start.assert_not_called()
            async with asyncio.timeout(1):
                with lock.open() as handle:
                    while True:
                        try:
                            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            break
                        except BlockingIOError:
                            await asyncio.sleep(0.01)
        except BaseException:
            if ready.is_file() and ready.read_text():
                with suppress(ProcessLookupError):
                    os.kill(int(ready.read_text()), signal.SIGKILL)
            for process in compilers:
                if process.returncode is None:
                    with suppress(ProcessLookupError):
                        process.kill()
                    await process.wait()
            raise

    asyncio.run(run())
