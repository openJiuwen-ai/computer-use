# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A scoped page can change during desktop polling, connection startup or recovery."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use import browser
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, ComputerUseToolkit

_CODE = "computer.app('Editor').element(41).click()"


def _tools(events):
    return ComputerUseToolkit(
        access=browser.BrowserAccess(pages=("https://one.example/",), interactive=True, site_domain="one.example"),
        config=AgentConfig(
            browser=True, browser_backend="cdp", browser_with_desktop=True, allow_global_input=False,
            pause_on_user_input=True, resume_on_page_idle=True,
        ),
        on_event=lambda kind, data: events.append(kind),
    )


async def _bind(toolkit):
    connection = toolkit.connection
    worker = connection._browser_worker
    worker.call = AsyncMock(return_value={"status": "ok", "attempts": []})
    assert (await toolkit.call("browser_action", {"kind": "snapshot"})).success
    worker.begin_desktop_input = AsyncMock(return_value=None)
    worker.resume_quiet = AsyncMock(return_value=True)

    async def sample():
        # Recovery must have left the MCP send critical section.
        assert not connection._lock.locked()
        return 2, 5.01

    worker.input_sample = AsyncMock(side_effect=sample)
    connection.start = AsyncMock()
    connection.session = SimpleNamespace(
        call_tool=AsyncMock(return_value=CallToolResult(content=[TextContent(type="text", text="ok")]))
    )
    return worker


async def _require_refresh(toolkit, result, events):
    assert result.data["script_dispatched"] is False
    assert result.data["receipt"]["reason"] == "page_idle_recheck"
    assert "desktop_resumed" not in events
    assert events.count("browser_resumed") == 1
    assert not (await toolkit.call("computer_use", {"code": _CODE})).success
    assert (await toolkit.call("browser_action", {"kind": "snapshot"})).success


def test_page_activity_interrupts_desktop_idle_wait_without_an_extra_model_step(monkeypatch):
    monkeypatch.setattr("computer_use_agent.activity._POLL_INTERVAL", .005)

    async def run():
        events = []
        async with _tools(events) as toolkit:
            worker = await _bind(toolkit)
            toolkit._pause._probe = Mock(return_value=0.0)
            worker.input_pending = AsyncMock(side_effect=lambda: "desktop_paused" in events)
            connection = toolkit.connection
            result = await asyncio.wait_for(toolkit.call("computer_use", {"code": _CODE}), 2)
            assert "desktop_paused" in events
            connection.session.call_tool.assert_not_awaited()
            await _require_refresh(toolkit, result, events)
            connection.session.call_tool.assert_not_awaited()
            worker.resume_quiet.assert_awaited_once_with(2)

    asyncio.run(run())


@pytest.mark.parametrize("change", [True, None, OSError(), False])
def test_final_check_inside_lock_after_startup_cannot_spend_budget_on_a_stale_script(change):
    async def run():
        events = []
        async with _tools(events) as toolkit:
            worker = await _bind(toolkit)
            connection = toolkit.connection
            toolkit._pause._probe = Mock(return_value=60.0)

            async def sample():
                if not connection.start.await_count:
                    return False
                assert connection._lock.locked()
                if isinstance(change, BaseException):
                    raise change
                return change

            worker.input_pending = AsyncMock(side_effect=sample)
            budget = Mock(return_value=True)
            result = await asyncio.wait_for(
                toolkit.call("computer_use", {"code": _CODE}, before_dispatch=budget), timeout=2
            )
            # Toolkit shutdown issues its own reset with a fresh, pre-lock page check.
            worker.input_pending = AsyncMock(return_value=False)
            if change is False:
                assert result.success
                budget.assert_called_once_with()
                connection.session.call_tool.assert_awaited_once()
                assert "browser_paused" not in events
                return
            budget.assert_not_called()
            connection.session.call_tool.assert_not_awaited()
            assert result.data["script_dispatched"] is False
            assert "browser_paused" in events
            if change is True:
                await _require_refresh(toolkit, result, events)
            else:
                assert "browser_resumed" not in events
                worker.resume_quiet.assert_not_awaited()
                assert not (await toolkit.call("browser_action", {"kind": "snapshot"})).success

    asyncio.run(run())


def test_page_changed_while_recovering_connection_no_automatic_desktop_retry():
    async def run():
        events = []
        async with _tools(events) as toolkit:
            worker = await _bind(toolkit)
            connection = toolkit.connection
            toolkit._pause._probe = Mock(return_value=60.0)
            connection._needs_reset = True
            worker.input_pending = AsyncMock(side_effect=lambda: bool(connection.session.call_tool.await_count))
            result = await asyncio.wait_for(toolkit.call("computer_use", {"code": _CODE}), 2)
            await _require_refresh(toolkit, result, events)
            connection.session.call_tool.assert_awaited_once()
            assert connection.session.call_tool.await_args.args[0] == "computer_use_reset"

    asyncio.run(run())
