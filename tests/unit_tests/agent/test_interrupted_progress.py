# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Lost MCP replies may contain a tree that the model has never received."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, ComputerUseToolkit
from computer_use_agent.connection import McpConnection

_CLEAR = "computer-use-clear-baselines"


@pytest.mark.parametrize("explicit", [False, True])
def test_lost_reply_restores_the_first_public_tree_without_reusing_action_receipts(tmp_path, explicit):
    async def run():
        toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
        connection = toolkit.connection
        connection.start = AsyncMock()
        requests = SimpleNamespace(task=None, request_id=None)
        connection._requests = requests
        capabilities = {"computer-use-observation-history": {"version": 1}, "computer-use-activity-scope": {"version": 1}}
        connection.info = SimpleNamespace(capabilities=SimpleNamespace(experimental=capabilities))
        first = {
            "executionId": 11, "completion": "finished", "dispatchCount": 1,
            "receipts": [{"number": 1, "status": "dispatched", "target": "Save"}],
        }
        scripts = []

        async def invoke(name, *, arguments, meta=None):
            facts = meta or {}
            if name == "computer_use_reset":
                assert _CLEAR not in facts
                assert facts.get("computer-use-recover-request") == (None if explicit else 37)
                return CallToolResult(
                    content=[TextContent(type="text", text="Reset.")],
                    _meta={"computer-use": {"progressRequestId": 37, "progress": first}},
                )
            if "code" not in arguments:
                assert facts["computer-use-activity-scope"]["end"]
                assert _CLEAR not in facts
                return CallToolResult(content=[])
            scripts.append(arguments["code"])
            if len(scripts) == 1:
                requests.request_id = 37
                raise TimeoutError("Reply lost after Save and read")
            full = facts.get(_CLEAR) is True
            content = "Current view" if full else "Unchanged"
            return CallToolResult(
                content=[TextContent(type="text", text=content)],
                _meta={"computer-use": {"progress": {"executionId": 11 + len(scripts), "completion": "finished"}}},
            )

        notification = AsyncMock()
        connection.session = SimpleNamespace(call_tool=invoke, send_notification=notification)
        async with connection.activity_turn() as old_turn:
            with pytest.raises(TimeoutError):
                await old_turn.run(connection.call("computer_use", {"code": "save(); read()"}))
        notification.assert_awaited_once()
        assert notification.await_args.args[0].root.params.requestId == 37
        async with connection.activity_turn() as fresh:
            reset = await fresh.run(toolkit.reset()) if explicit else None
            current = await fresh.run(toolkit.call("computer_use", {"code": "read()"}))
            recovered = reset if explicit else current
            assert recovered.data["interrupted_progress"] == first
            assert "Save" in recovered.data["content"] and "Do not replay" in recovered.data["content"]
            assert current.data["execution_progress"]["executionId"] != first["executionId"]
            assert "Current view" in current.data["content"]
            later = await fresh.run(toolkit.call("computer_use", {"code": "read()"}))
            assert "interrupted_progress" not in later.data
            assert later.data["content"] == "Unchanged"
        assert scripts == ["save(); read()", "read()", "read()"]

    asyncio.run(run())


@pytest.mark.parametrize("cancel_turn", [True, False])
def test_real_mcp_cancellation_stops_script_before_scope_end_waits_for_the_worker(tmp_path, cancel_turn):
    """No desktop input. The second file would mean the interrupted script ran to completion."""

    async def run():
        mark, late = tmp_path / "started", tmp_path / "late"
        env = {"COMPUTER_USE_LOG_DIR": str(tmp_path / "logs")}
        conn = McpConnection(replace(AgentConfig(allow_global_input=False).mcp_config(), env=env))
        script = (
            f"from pathlib import Path\nimport time\nPath({str(mark)!r}).touch()\n"
            f"time.sleep(2)\nPath({str(late)!r}).touch()"
        )
        try:
            async with conn.activity_turn() as turn:
                pending = asyncio.create_task(turn.run(conn.call("computer_use", {"code": script})))
                async with asyncio.timeout(15):
                    while not mark.is_file():
                        if pending.done():
                            raise AssertionError(await pending)
                        await asyncio.sleep(0.02)
                if cancel_turn:
                    pending.cancel()
                else:
                    await conn.cancel_current()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            assert not late.exists()
            probe = f"from pathlib import Path\nprint(Path({str(late)!r}).exists())"
            report = await conn.call("computer_use", {"code": probe})
            assert not report.isError and report.content[0].text.strip() == "False"
            facts = report.meta["computer-use"]
            interrupted = facts["interruptedProgress"]
            assert interrupted["completion"] == "unknown"
            assert interrupted["executionId"] != facts["progress"]["executionId"]
            assert not late.exists()
            fresh = await conn.call("computer_use", {"code": "print('fresh')"})
            assert not fresh.isError and fresh.content[0].text.strip() == "fresh"
            assert "interruptedProgress" not in fresh.meta["computer-use"]
        finally:
            await conn.close()

    asyncio.run(run())
