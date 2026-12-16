# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Script waits and command stalls have different lifetimes."""

import asyncio

import pytest
from computer_use_mcp.session import ExecutionSession


def test_explicit_wait_preserves_the_session_without_disabling_stall_detection(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def verify():
        session = ExecutionSession(5000)
        try:
            await session.execute("import time\nfrom time import sleep\nmarker = 17")
            session.timeout_ms = 350
            for script in ("sleep(1.2)", "for _ in range(4): time.sleep(0.3)"):
                waited = await session.execute(script + "\nprint(marker)")
                assert not waited.get("isError"), waited
            resumed = await session.execute("print(marker)")
            assert resumed["content"][0]["text"].strip() == "17"
            stalled = await asyncio.wait_for(session.execute("while True: pass"), 4)
            assert "without native command progress" in stalled["content"][0]["text"]
        finally:
            await session.close()

    asyncio.run(verify())


@pytest.mark.parametrize("command_seconds", [0.1, 1.0])
def test_concurrent_command_and_script_wait_keep_independent_deadlines(tmp_path, monkeypatch, command_seconds):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    script = """
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from threading import Event
from computer_use.diagnostics import diagnostic

started = Event()
def command(seconds):
    diagnostic(dict(kind="command_start", traceId="test", id=1, method="inspect"))
    started.set()
    time.sleep(seconds)
    diagnostic(dict(kind="command_end", traceId="test", id=1, method="inspect"))

with ThreadPoolExecutor(1) as pool:
    background = pool.submit(copy_context().run, command, DURATION)
    assert started.wait(1)
    time.sleep(1.2)
    background.result()
print(marker)
"""

    async def verify():
        session = ExecutionSession(5000)
        try:
            await session.execute("import time\nmarker = 17")
            session.timeout_ms = 350
            result = await asyncio.wait_for(session.execute(script.replace("DURATION", str(command_seconds))), 5)
            if command_seconds < 0.35:
                assert not result.get("isError"), result
                resumed = await session.execute("print(marker)")
                assert resumed["content"][0]["text"].strip() == "17"
            else:
                assert "without native command progress" in result["content"][0]["text"]
        finally:
            await session.close()

    asyncio.run(verify())
