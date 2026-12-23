# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, ComputerUseToolkit, create_agent

from .conftest import answer, tool_call


def response(*, failure=None, receipts=(), text="observed"):
    progress = {"executionId": 1, "completion": "finished", "isError": bool(failure), "receipts": list(receipts)}
    if failure:
        progress["failure"] = failure
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        isError=bool(failure),
        _meta={"computer-use": {"progress": progress, "receipts": list(receipts)}},
    )


CLICK = "app.click(at=app.point((350, 510), window=0))"
READ = "app.read(window=0, view='both')"
INVALID = "computer.click(target=computer.point((350, 460)))"


@pytest.mark.parametrize("allowed", [True, False])
def test_missing_desktop_uses_the_observed_window_without_changing_authority(allowed):
    async def run():
        async with ComputerUseToolkit(AgentConfig(allow_global_input=allowed)) as tools:
            tools.connection.call = AsyncMock(
                return_value=response(failure={"code": "stale_target", "target": "Desktop", "effect": "none"})
            )
            result = await tools.call("computer_use", {"code": INVALID})
            assert "app.point(" in result.data["content"]
            assert ("computer.click(target=p)" in result.data["content"]) is allowed
            assert result.data["execution_progress"]["failure"]["effect"] == "none"
            tools.connection.call.assert_awaited_once()

    asyncio.run(run())


@pytest.mark.parametrize("status", ["dispatched", "verified"])
def test_stale_desktop_cycle_requires_a_different_plan_only_for_unconfirmed_clicks(status):
    async def run():
        click = response(receipts=[{"status": status, "intent": "click", "target": "Window 0"}])
        stale = response(failure={"code": "stale_target", "target": "Desktop", "effect": "none"})
        events = []
        async with ComputerUseToolkit(on_event=lambda k, d: events.append((k, d))) as tools:
            tools.connection.call = AsyncMock(side_effect=[click, response(), stale] * 2 + [click, response()])
            for code in [CLICK, READ, INVALID] * 2:
                result = await tools.call("computer_use", {"code": code})
            next_call = await tools.call("computer_use", {"code": CLICK})
            if status == "dispatched":
                assert "Replan" in result.data["content"]
                assert not next_call.success and "not dispatched" in next_call.data["content"]
                assert tools.connection.call.await_count == 6
                assert ("desktop_recovery", {"reason": "repeated_cycle"}) in events
            else:
                assert next_call.success and tools.connection.call.await_count == 7
            assert (await tools.call("computer_use", {"code": "computer.list_windows(app_name='Editor')"})).success

    asyncio.run(run())


def test_agent_delivers_the_replan_and_allows_window_inspection(model_server, tmp_path):
    inspect = "computer.list_windows(app_name='Editor')"
    scripts = [CLICK, READ, INVALID] * 2 + [CLICK, inspect]
    server = model_server([*(tool_call(code) for code in scripts), answer("Found the new form.")])

    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=False)
        async with create_agent(server.model(), config=config) as agent:
            click = response(receipts=[{"status": "dispatched", "intent": "click", "target": "Window 0"}])
            stale = response(failure={"code": "stale_target", "target": "Desktop", "effect": "none"})
            calls = AsyncMock(side_effect=[click, response(), stale] * 2 + [response(text="New form visible")])
            agent.toolkit.connection.call = calls
            await agent.invoke({"query": "Open the form once."})
            assert [call.args[1]["code"] for call in calls.await_args_list] == scripts[:6] + [inspect]

    asyncio.run(run())
    assert "Replan" in str(server.requests[6]["messages"])
    assert "not dispatched" in str(server.requests[7]["messages"])
    assert "New form visible" in str(server.requests[-1]["messages"])


def test_changed_preview_only_guides_actual_stale_input():
    async def run():
        stale = response(failure={"code": "stale_target", "target": "Window 3", "effect": "none"})
        verified = response(receipts=[{"status": "verified", "intent": "click", "target": "Window 3"}])
        async with ComputerUseToolkit(AgentConfig(continuous_observation=True)) as toolkit:
            toolkit.connection.call = AsyncMock(side_effect=[verified, stale, stale, stale])
            for same_target, hint in [(True, False), (True, True), (None, False), (False, False)]:
                if same_target is not None:
                    toolkit.emit("preview_changed", {"same_target": same_target})
                result = await toolkit.call("computer_use", {"code": CLICK})
                assert ("preview changed" in result.data["content"]) is hint
            assert toolkit.connection.call.await_count == 4

    asyncio.run(run())


def test_general_prompt_batches_with_local_readback_and_stops_at_unknown_state():
    prompt = ComputerUseToolkit(AgentConfig(continuous_observation=True)).system_prompt
    assert "result.observation" in prompt and "observe=False" in prompt
    assert "already matches" in prompt and "dialog" in prompt
    assert "field.read_text()" in prompt and "page.next is None" in prompt
