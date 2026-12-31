# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""User activity belongs to the input route, not every action in the task."""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use import browser
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, ComputerUseToolkit


def _active(monkeypatch):
    wait = AsyncMock(return_value="Desktop active. Call not sent.")
    monkeypatch.setattr("computer_use_agent.toolkit.DesktopPause.wait", wait)
    return wait


def test_other_app_input_does_not_starve_interactive_page(monkeypatch):
    wait = _active(monkeypatch)

    async def run():
        access = browser.BrowserAccess(pages=("https://one.example/",), interactive=True, site_domain="one.example")
        config = AgentConfig(browser=True, browser_backend="cdp", pause_on_user_input=True)
        async with ComputerUseToolkit(config, access=access) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value={"actionId": "1", "status": "ok", "attempts": []})
            for kind in ("navigate", "snapshot", "click", "type"):
                assert (await tools.call("browser_action", {"kind": kind})).success
            tools.pause()
            assert not (await tools.call("browser_action", {"kind": "click"})).success
            assert worker.call.await_count == 4
            wait.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize(
    "code,mode,guarded",
    [
        ("computer.list_apps()", "default", False),
        ("computer.list_windows(app_name='Editor')", "default", False),
        ("computer.read(view='tree')", "default", False),
        ("computer.app('Editor').read()", "default", True),
        ("computer.app('Editor').read(window=5)", "default", False),
        ("fixture=computer.app(0); fixture.read(window=0, view='tree')", "default", False),
        ("computer.app('Editor').read(window=0)", "foreground", True),
        ("computer.app('Editor').read(window=True)", "default", True),
        ("computer.app('Editor').read(window=False)", "default", True),
        ("computer.app('Editor').read(window=0.0)", "default", True),
        ("computer.app('Editor').read(window=-1)", "default", True),
        ("computer.app(window_title='Invoice').read()", "default", False),
        ("computer.app(window_title='Invoice').read(window=True)", "default", True),
        ("computer.app('Editor').read(window=None)", "default", True),
        ("computer.wait_for_window(app_name='Editor')", "default", False),
        ("app=computer.app('Editor'); app.read(view='tree', window=17)", "default", False),
        ("app=computer.app(window_title='Invoice'); app=computer.app('Editor'); app.read()", "default", True),
        ("computer.app('Editor').read()", "foreground", True),
        ("computer.app('Editor').read(allow_foreground=True)", "default", True),
        ("computer.app('Editor').read(menu_path=['File'])", "default", True),
        ("computer.list_apps(); computer.type_text('x')", "default", True),
        ("computer.app('Editor').read(view=other())", "default", True),
        ("computer.app('Editor').click(at=(10,10))", "default", True),
        ("computer.click(at=(10,10))", "default", True),
        ("call_from_last_turn.read()", "default", True),
    ],
)
def test_desktop_pause_only_bypassed_for_known_background_observations(monkeypatch, code, mode, guarded):
    wait = _active(monkeypatch)
    monkeypatch.setattr("computer_use_agent.toolkit.build_idle_probe", Mock(return_value=lambda: 0.0))

    async def run():
        async with ComputerUseToolkit(AgentConfig(input_mode=mode, pause_on_user_input=True)) as tools:
            send = tools.connection.call = AsyncMock(return_value=CallToolResult(
                content=[TextContent(type="text", text="No input")],
            ))
            result = await tools.call("computer_use", {"code": code})
            assert result.success is not guarded
            assert wait.await_count == int(guarded)
            assert send.await_count == int(not guarded)

    asyncio.run(run())


@pytest.mark.parametrize("pending", [None, False, True])
def test_page_input_between_observation_and_desktop_cannot_be_bypassed(pending):
    from types import SimpleNamespace

    from computer_use_agent.browser_handoff import BrowserHandoff

    async def run():
        events = []
        gate = BrowserHandoff(lambda kind, data: events.append((kind, data)))
        gate._observed = True
        worker = SimpleNamespace(access=object(), input_pending=AsyncMock(return_value=pending))
        result = await gate.before_desktop(worker)
        if pending is False:
            assert result is None
        else:
            assert not result.success and not result.data["script_dispatched"]
        if pending:
            assert result.data["receipt"]["reason"] == "page_user_intervened"
            assert events == [("browser_paused", {"reason": "page_user_intervened"})]
        else:
            assert not events

    asyncio.run(run())


def test_controlled_reads_do_not_wait_for_idle_but_physical_input_still_waits(monkeypatch):
    wait = _active(monkeypatch)

    async def run():
        config = AgentConfig(browser=True, browser_with_desktop=True, browser_backend="cdp", pause_on_user_input=True)
        async with ComputerUseToolkit(config) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value={"actionId": "1", "status": "ok", "attempts": []})
            for kind in ("tabs", "locate", "waitFor", "snapshot"):
                assert (await tools.call("browser_action", {"kind": kind})).success
            wait.assert_not_awaited()
            assert not (await tools.call("browser_action", {"kind": "snapshot", "mode": "vision"})).success
            assert not (await tools.call("computer_use", {"code": "computer.click(at=(10,10))"})).success
            assert wait.await_count == 2
            assert worker.call.await_count == 4

    asyncio.run(run())


@pytest.mark.parametrize("desktop", ["computer.list_apps()", "computer.click(at=(15, 25))"])
def test_unified_agent_honors_web_takeover_while_model_is_planning_a_desktop_action(monkeypatch, desktop):
    wait = _active(monkeypatch)

    async def run():
        access = browser.BrowserAccess(pages=("https://one.example/",), interactive=True, site_domain="one.example")
        config = AgentConfig(
            browser=True, browser_backend="cdp", browser_with_desktop=True, pause_on_user_input=True,
            allow_global_input=False,
        )
        async with ComputerUseToolkit(config, access=access) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value={"actionId": "1", "status": "ok", "attempts": []})
            assert (await tools.call("browser_action", {"kind": "snapshot"})).success
            worker.input_pending = AsyncMock(return_value=True)
            tools.connection.start = AsyncMock(side_effect=AssertionError("desktop service started"))
            held = await tools.call("computer_use", {"code": desktop})
            assert held.data["receipt"]["reason"] == "page_user_intervened"
            assert not held.success and not held.data["script_dispatched"]
            assert not (await tools.call("browser_action", {"kind": "click"})).success
            worker.call.assert_awaited_once()
            wait.assert_not_awaited()

    asyncio.run(run())
