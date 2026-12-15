# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Script waits and command stalls have different lifetimes."""

import asyncio

from computer_use_mcp.session import ExecutionSession


def test_explicit_wait_preserves_the_session_without_disabling_stall_detection(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def verify():
        session = ExecutionSession(5000)
        try:
            await session.execute("import time\nfrom time import sleep\nmarker = 17")
            session.timeout_ms = 350
            waited = await session.execute("sleep(1.1)\nprint(marker)")
            assert not waited.get("isError"), waited
            resumed = await session.execute("print(marker)")
            assert resumed["content"][0]["text"].strip() == "17"
            stalled = await asyncio.wait_for(session.execute("while True: pass"), 4)
            assert "without native command progress" in stalled["content"][0]["text"]
        finally:
            await session.close()

    asyncio.run(verify())
