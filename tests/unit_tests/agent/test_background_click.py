# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use_mcp.background_click import request
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, ComputerUseToolkit

_CODE = "computer.app('Editor').element(42).click()"


def test_background_click_has_no_global_wait_for_qualified_delivery(monkeypatch):
    async def run():
        config = AgentConfig(background_clicks=True, pause_on_user_input=True, allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            monkeypatch.setattr(toolkit._pause, "_probe", lambda: 0.0)
            toolkit._pause.wait = AsyncMock(side_effect=AssertionError("unexpected global wait"))
            toolkit.connection.info = SimpleNamespace(
                capabilities=SimpleNamespace(experimental={"computer-use-background-click": {"version": 1}})
            )
            sent = toolkit.connection.call = AsyncMock(return_value=CallToolResult(
                content=[TextContent(type="text", text="AX completed")],
                _meta={"computer-use": {"backgroundClick": "attempted"}},
            ))
            result = await toolkit.call("computer_use", {"code": _CODE})
            assert result.success
            assert sent.await_args.kwargs["background_click"] is True

    asyncio.run(run())


@pytest.mark.parametrize("code", [
    "app.click(at=(1,2))", "computer.click(at=(1,2))", "app.element(guess()).click()",
    "a.element(True).click()", "a.element(False).click()", "a.element(0.0).click()",
    "a.element(-1).click()", "e.click()", "app.element(1).paste()",
    _CODE + "; computer.press_key('Esc')", "app.element(3).click(observe=False)",
    "computer.app('Editor', app_class=Other).element(1).click()",
])
def test_background_click_does_not_evaluate_general_scripts(code):
    assert request(code) is None


def test_explicit_config_preserves_defaults():
    assert not AgentConfig().background_clicks
    with pytest.raises(ValueError, match="no global input"):
        AgentConfig(background_clicks=True, pause_on_user_input=True)
    assert request("notes.element(0).click()") == ("notes", None, 0)
    assert request("notes.element(5).click()") == ("notes", None, 5)
    assert request(_CODE) == (None, "Editor", 42)


def test_deferred_click_waits_with_no_second_dispatch(monkeypatch):
    async def run():
        config = AgentConfig(background_clicks=True, pause_on_user_input=True, allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            monkeypatch.setattr(toolkit._pause, "_probe", lambda: 0.0)
            wait = toolkit._pause.wait_after_activity = AsyncMock(return_value="Observe the target again.")
            toolkit.connection.info = SimpleNamespace(
                capabilities=SimpleNamespace(experimental={"computer-use-background-click": {"version": 1}})
            )
            sent = toolkit.connection.call = AsyncMock(return_value=CallToolResult(
                isError=True,
                content=[TextContent(type="text", text="No input was sent.")],
                _meta={"computer-use": {"backgroundClick": "deferred"}},
            ))
            result = await toolkit.call("computer_use", {"code": _CODE})
            assert not result.success and "Observe the target again" in str(result.data)
            wait.assert_awaited_once()
            sent.assert_awaited_once()

    asyncio.run(run())


def test_unsupported_mcp_still_observes_idle_guard(monkeypatch):
    async def run():
        config = AgentConfig(background_clicks=True, pause_on_user_input=True, allow_global_input=False)
        async with ComputerUseToolkit(config) as toolkit:
            monkeypatch.setattr(toolkit._pause, "_probe", lambda: 0.0)
            wait = toolkit._pause.wait = AsyncMock(return_value="User is working.")
            sent = toolkit.connection.call = AsyncMock()
            result = await toolkit.call("computer_use", {"code": _CODE})
            assert not result.success
            wait.assert_awaited_once()
            sent.assert_not_awaited()

    asyncio.run(run())


def test_builtin_worker_refuses_general_code_when_constrained(tmp_path):
    """Use stdio and an actual worker. No GUI application or desktop interaction."""
    import os
    import sys
    from dataclasses import replace

    from computer_use_agent.connection import McpConnection

    if sys.platform != "darwin":
        pytest.skip("only the Mac service declares the capability")

    async def run():
        env = {"COMPUTER_USE_LOG_DIR": str(tmp_path / "logs"), "PYTHONPATH": os.pathsep.join(sys.path)}
        conn = McpConnection(replace(AgentConfig(allow_global_input=False).mcp_config(), env=env))
        try:
            async with conn.activity_turn():
                first = await conn.call("computer_use", {"code": "old_value = 7"})
                assert not first.isError and conn.supports_background_click()
                result = await conn.call("computer_use", {"code": "old_value = 9"}, background_click=True)
                assert result.isError and result.meta["computer-use"]["backgroundClick"] == "deferred"
                check = await conn.call("computer_use", {"code": "assert old_value == 7"})
                assert not check.isError
        finally:
            await conn.close()

    asyncio.run(run())
