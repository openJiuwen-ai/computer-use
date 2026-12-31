# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Host handoff tests. No real browser, desktop service or account is opened."""

import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use import browser
from computer_use_mcp.browser import project
from openjiuwen.core.single_agent import create_agent_session

from computer_use_agent import AgentConfig, ComputerUseToolkit, create_agent

from .conftest import answer, tool_call


def _receipt(status="ok", **details):
    return {"actionId": "one", "status": status, "attempts": [], **details}


def _action():
    request = tool_call("")
    request["tool_calls"][0]["function"] = {"name": "browser_action", "arguments": json.dumps({"kind": "snapshot"})}
    return request


def test_user_input_exits_agent_loop_without_global_idle_or_further_tools(model_server, tmp_path, monkeypatch):
    server = model_server([_action(), _action(), answer("Should not run")])
    events = []
    probe = Mock(return_value=120.0)
    monkeypatch.setattr("computer_use_agent.toolkit.build_idle_probe", lambda: probe)
    access = browser.BrowserAccess(pages=("https://one.example/",))

    async def run():
        config = AgentConfig(
            browser=True, browser_backend="cdp", pause_on_user_input=True, workspace=str(tmp_path)
        )
        async with create_agent(
            server.model(), config=config, access=access, on_event=lambda k, v: events.append((k, v))
        ) as agent:
            worker = agent.toolkit.connection._browser_worker
            worker.call = AsyncMock(return_value=_receipt("blocked", reason="page_user_intervened"))
            result = await agent.invoke(
                {"query": "Check my order."}, session=create_agent_session(card=agent.card)
            )
            assert "page_user_intervened" in str(result)
            assert worker.call.await_count == 1
            assert agent.toolkit.connection.session is worker
            assert [tool.card.name for tool in agent.toolkit.tools] == ["browser_action"]

    asyncio.run(run())
    assert len(server.requests) == 1
    assert events.count(("browser_paused", {"reason": "page_user_intervened"})) == 1
    probe.assert_not_called()


def test_page_handoff_cannot_be_bypassed_by_desktop_route_reset_or_idle():
    async def run():
        config = AgentConfig(browser=True, browser_backend="cdp", browser_with_desktop=True)
        async with ComputerUseToolkit(config) as tools:
            worker = tools.connection._browser_worker
            attempts = [{"route": "dom", "dispatch": "dispatched"}]
            worker.call = AsyncMock(return_value={
                "actionId": "sent", "status": "unknown", "reason": "page_user_intervened", "attempts": attempts,
            })
            result = await tools.call("browser_action", {"kind": "click"})
            assert result.data["receipt"]["attempts"] == attempts
            assert result.data["receipt"]["status"] == "unknown"
            assert result.data["receipt"]["terminal"]
            worker.resume_after_input = AsyncMock(side_effect=[False, True])
            tools.connection.start = AsyncMock(side_effect=AssertionError("opened desktop"))
            for name in ("computer_use", "route_task", "computer_use_reset", "browser_action"):
                held = await tools.call(name, {})
                assert not held.success and held.data["script_dispatched"] is False
                assert held.data["receipt"]["reason"] == "page_user_intervened"
            assert not await tools.resume()
            assert not (await tools.call("browser_action", {"kind": "snapshot"})).success
            assert await tools.resume()
            assert not (await tools.call("browser_action", {"kind": "click"})).success
            assert not (await tools.call("browser_action", {"kind": "snapshot", "cursor": "old"})).success
            worker.call.assert_awaited_once()
            worker.call.return_value = _receipt()
            assert (await tools.call("browser_action", {"kind": "snapshot"})).success
            assert (await tools.call("browser_action", {"kind": "click"})).success
            tools.connection.start.assert_not_called()

    asyncio.run(run())


@pytest.mark.parametrize("resume_before_release", [True, False])
def test_queued_action_cannot_cross_pause_even_after_explicit_resume(resume_before_release):
    async def run():
        async with ComputerUseToolkit(AgentConfig(browser=True, browser_with_desktop=True)) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value=_receipt())
            sent = Mock(return_value=True)
            async with tools.connection._lock:
                pending = asyncio.create_task(tools.call("browser_action", {"kind": "click"}, before_dispatch=sent))
                await asyncio.sleep(0)
                assert not pending.done()
                tools.pause()
                if resume_before_release:
                    assert await tools.resume()
            result = await pending
            assert not result.success and result.data["script_dispatched"] is False
            worker.call.assert_not_awaited()
            sent.assert_not_called()

    asyncio.run(run())


def test_pause_during_dispatched_action_preserves_receipt_and_requires_new_observation():
    async def run():
        async with ComputerUseToolkit(AgentConfig(browser=True, browser_with_desktop=True)) as tools:
            started, release = asyncio.Event(), asyncio.Event()

            async def running(action):
                started.set()
                await release.wait()
                return _receipt(value={"changed": True})

            worker = tools.connection._browser_worker
            worker.call = running
            pending = asyncio.create_task(tools.call("browser_action", {"kind": "click"}))
            await asyncio.wait_for(started.wait(), 3)
            try:
                tools.pause()
                assert not await tools.resume()
            finally:
                release.set()
                reply = await pending
            assert reply.data["receipt"]["value"]["changed"] is True
            assert await tools.resume()
            held = await tools.call("browser_action", {"kind": "click"})
            assert not held.success and not held.data["script_dispatched"]
            assert (await tools.call("browser_action", {"kind": "snapshot"})).success
            assert (await tools.call("browser_action", {"kind": "click"})).success

    asyncio.run(run())


def test_explicit_pause_cannot_resume_revoked_browser_access():
    async def run():
        access = browser.BrowserAccess(pages=("https://one.example/",))
        config = AgentConfig(browser=True, browser_backend="cdp")
        async with ComputerUseToolkit(config, access=access) as tools:
            tools.pause()
            access.revoke()
            assert not await tools.resume()
            assert not (await tools.call("browser_action", {"kind": "snapshot"})).success
            assert tools.connection.session is None

    asyncio.run(run())


def test_unrestricted_browser_keeps_desktop_idle_protection(monkeypatch):
    async def run():
        config = AgentConfig(browser=True, browser_with_desktop=True, pause_on_user_input=True)
        async with ComputerUseToolkit(config) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value=_receipt())
            result = await tools.call("browser_action", {"kind": "click"})
            assert not result.success and result.data["script_dispatched"] is False
            worker.call.assert_not_awaited()

    monkeypatch.setattr("computer_use_agent.toolkit.build_idle_probe", lambda: lambda: 0)
    monkeypatch.setattr("computer_use_agent.toolkit.DesktopPause.wait", AsyncMock(return_value="User is active."))
    asyncio.run(run())


@pytest.mark.parametrize("headless", [False, True])
def test_ordinary_browser_idle_guard_only_when_headed(monkeypatch, headless):
    probe = Mock(return_value=lambda: 0.0)
    monkeypatch.setattr("computer_use_agent.toolkit.build_idle_probe", probe)
    monkeypatch.setattr("computer_use_agent.toolkit.DesktopPause.wait", AsyncMock(return_value="User is active."))

    async def run():
        config = AgentConfig(browser=True, browser_headless=headless, pause_on_user_input=True)
        async with ComputerUseToolkit(config) as tools:
            tools.connection.call = AsyncMock(return_value=project(_receipt()))
            result = await tools.call("browser_action", {"kind": "click"})
            if headless:
                probe.assert_not_called()
                tools.connection.call.assert_awaited_once()
                assert result.success
            else:
                probe.assert_called_once()
                tools.connection.call.assert_not_awaited()
                assert not result.success and result.data["script_dispatched"] is False

    asyncio.run(run())


def test_scoped_interactive_page_input_pauses_even_while_desktop_is_idle(monkeypatch):
    probe = Mock(return_value=lambda: 120.0)
    monkeypatch.setattr("computer_use_agent.toolkit.build_idle_probe", probe)

    async def run():
        access = browser.BrowserAccess(pages=("https://one.example/",), interactive=True, site_domain="one.example")
        config = AgentConfig(browser=True, browser_backend="cdp", pause_on_user_input=True)
        async with ComputerUseToolkit(config, access=access) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value=_receipt("blocked", reason="page_user_intervened"))
            result = await tools.call("browser_action", {"kind": "click"})
            assert not result.success and result.data["receipt"]["terminal"]
            assert not (await tools.call("browser_action", {"kind": "snapshot"})).success
            worker.call.assert_awaited_once()
            probe.assert_not_called()

    asyncio.run(run())
