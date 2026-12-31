# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the SDK's idle policy independently of the WorkSwarm host."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from computer_use import browser
from openjiuwen.core.single_agent import create_agent_session

from computer_use_agent import AgentConfig, ComputerUseToolkit, create_agent

from .conftest import answer
from .test_browser_intervention import _action, _receipt


def _kwargs():
    return {
        "access": browser.BrowserAccess(pages=("https://one.example/",), interactive=True, site_domain="one.example"),
        "config": AgentConfig(browser=True, browser_backend="cdp", browser_with_desktop=True, resume_on_page_idle=True),
    }


def test_second_input_and_dispatch_receipt():
    async def run():
        seen = []
        async with ComputerUseToolkit(**_kwargs(), on_event=lambda k, d: seen.append(k)) as tools:
            worker = tools.connection._browser_worker
            attempts = [{"route": "dom", "dispatch": "dispatched"}]
            blocked = {"status": "unknown", "reason": "page_user_intervened", "attempts": attempts}
            worker.call = AsyncMock(side_effect=[blocked, _receipt()])
            worker.input_sample = AsyncMock(side_effect=[(1, 4.95), (2, 4.95), (2, 5.1), (3, 5.0)])
            worker.resume_quiet = AsyncMock(side_effect=[False, True])
            out = await tools.call("browser_action", {"kind": "click"})
            receipt = out.data["receipt"]
            assert receipt["reason"] == "page_idle_recheck" and not receipt["terminal"]
            assert receipt["attempts"] == attempts and receipt["status"] == "unknown"
            for name in ("browser_action", "computer_use_reset", "computer_use"):
                assert not (await tools.call(name, {"kind": "click"})).success
            assert (await tools.call("browser_action", {"kind": "snapshot"})).success
            assert seen.count("page_input") == 3 and seen.count("browser_resumed") == 1
            assert worker.call.await_count == 2
    asyncio.run(run())


@pytest.mark.parametrize("explicit_stop", [True, False])
def test_wait_respects_stop_or_inconclusive_identity(explicit_stop):
    async def run():
        async with ComputerUseToolkit(**_kwargs()) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value=_receipt("blocked", reason="page_user_intervened"))

            async def sample():
                if explicit_stop:
                    tools.pause()
                    return 1, 6
                return None
            worker.input_sample = sample
            worker.resume_quiet = AsyncMock(return_value=True)
            out = await tools.call("browser_action", {"kind": "click"})
            assert out.data["receipt"]["terminal"]
            assert not (await tools.call("browser_action", {"kind": "snapshot"})).success
            worker.resume_quiet.assert_not_called()
    asyncio.run(run())


def test_desktop_switch_also_waits_and_does_not_launch_old_action():
    async def run():
        async with ComputerUseToolkit(**_kwargs()) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value=_receipt())
            worker.input_pending = AsyncMock(return_value=True)
            worker.input_sample = AsyncMock(return_value=(1, 5.1))
            worker.resume_quiet = AsyncMock(return_value=True)
            assert (await tools.call("browser_action", {"kind": "snapshot"})).success
            tools.connection.start = AsyncMock(side_effect=AssertionError("desktop started"))
            result = await tools.call("computer_use", {"code": "computer.read()"})
            assert not result.data["script_dispatched"] and not result.data["receipt"]["terminal"]
            assert (await tools.call("browser_action", {"kind": "snapshot"})).success
    asyncio.run(run())


def test_real_rail_allows_model_to_continue_after_idle(model_server):
    server = model_server([_action(), _action(), answer("rechecked")])

    async def run():
        async with create_agent(server.model(), **_kwargs()) as agent:
            worker = agent.toolkit.connection._browser_worker
            worker.call = AsyncMock(side_effect=[_receipt("blocked", reason="page_user_intervened"), _receipt()])
            worker.input_sample = AsyncMock(return_value=(1, 5.1))
            worker.resume_quiet = AsyncMock(return_value=True)
            result = await agent.invoke({"query": "Read my order."}, session=create_agent_session(card=agent.card))
            assert "rechecked" in str(result)
            assert worker.call.await_count == 2
    asyncio.run(run())


def test_site_first_rejects_desktop_until_navigation_not_just_empty_tabs():
    async def run():
        options = _kwargs()
        options["config"] = AgentConfig(
            browser=True, browser_backend="cdp", browser_with_desktop=True,
            require_site_start=True, resume_on_page_idle=True,
        )
        async with ComputerUseToolkit(**options) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value=_receipt())
            assert (await tools.call("browser_action", {"kind": "tabs"})).success
            out = await tools.call("computer_use", {"code": "computer.list_apps()"})
            assert not out.success and "one.example" in out.data["content"]
            assert (await tools.call("browser_action", {"kind": "navigate", "url": "https://one.example/"})).success
            assert tools.browser_handoff.observed
    asyncio.run(run())


def test_preexisting_artifact_is_not_a_write_receipt():
    from computer_use_agent.state import TaskState
    state = TaskState()
    state.set_task("Save a link.")
    state.browser.facts["input"] = "Example"
    state.observe_tool("Old window has the same link.")
    assert "No desktop write" in state.render()
    state.observe_tool("read", [{"status": "verified", "intent": "read"}])
    assert "No desktop write" in state.render()
    state.observe_tool("paste", [{"status": "verified", "intent": "paste"}])
    assert "No desktop write" not in state.render()
    state.set_task("Another link")
    state.browser.facts["input"] = "Example"
    assert "No desktop write" in state.render()


@pytest.mark.parametrize("refresh", [True, False])
def test_repeated_invisible_target_requires_new_observation(refresh):
    async def run():
        async with ComputerUseToolkit(**_kwargs()) as tools:
            worker = tools.connection._browser_worker
            hidden = _receipt("error", reason="target_not_visible", attempts=[{"dispatch": "notDispatched"}])
            worker.call = AsyncMock(side_effect=[hidden, _receipt(), _receipt()])
            request = {"kind": "click", "target": {"by": "text", "query": "example"}}
            assert not (await tools.call("browser_action", request)).success
            assert not (await tools.call("browser_action", request)).success
            assert worker.call.await_count == 1
            if refresh:
                assert (await tools.call("browser_action", {"kind": "snapshot"})).success
                assert (await tools.call("browser_action", request)).success
            else:
                result = await tools.call("browser_action", request)
                assert result.data["receipt"]["reason"] == "repeated_hidden_target"
                assert worker.call.await_count == 1
    asyncio.run(run())


@pytest.mark.parametrize("navigated", [True, False])
def test_hidden_target_budget_across_fresh_snapshots(navigated):
    async def run():
        async with ComputerUseToolkit(**_kwargs()) as tools:
            worker = tools.connection._browser_worker
            actions = []
            for index in range(4):
                doc = "b" if navigated and index == 3 else "a"
                actions.extend([
                    _receipt(value={"documentId": doc}),
                    _receipt("error", reason="target_not_visible", attempts=[{"dispatch": "notDispatched"}]),
                ])
            worker.call = AsyncMock(side_effect=actions)
            for i, ref in enumerate(("e1", "e2", "e1", "e1")):
                assert (await tools.call("browser_action", {"kind": "snapshot"})).success
                target = {"by": "ref", "ref": ref, "snapshotId": str(i)}
                out = await tools.call("browser_action", {"kind": "click", "target": target})
                assert not out.success
            assert bool(out.data["receipt"].get("terminal")) == (not navigated)
            assert out.data["receipt"]["attempts"] == [{"dispatch": "notDispatched"}]
    asyncio.run(run())
