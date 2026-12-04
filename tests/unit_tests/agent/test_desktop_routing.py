# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from unittest.mock import AsyncMock, Mock

from mcp.types import CallToolResult

from computer_use_agent import AgentConfig, ComputerUseToolkit, RoutingConfig
from computer_use_agent.routing import GUI_FALLBACK_ID, PathKind, Router, TaskPath
from computer_use_agent.routing.executors import CodeOutcome
from computer_use_agent.routing.paths import SdkSpec, VerifySpec


def test_dual_session_routes_only_after_desktop_selection():
    async def run():
        toolkit = ComputerUseToolkit(AgentConfig(agent_account="isolated"))
        route = next(tool for tool in toolkit.tools if tool.card.name == "route_task")
        assert "desktop" in route.card.input_params["required"]
        try:
            output = await toolkit.route_task({"task": "edit"})
            assert not output.success
            assert "desktop" in output.data["content"]
            output = await toolkit.route_task({"task": "edit", "desktop": "agent_computer"})
            assert output.data["route"]["desktop"] == "agent_computer"
            assert "agent_computer" in output.data["route"]["summary"]
        finally:
            await toolkit.close()

    asyncio.run(run())


def test_unbound_gui_template_is_a_only_including_explicit_choice_and_subtasks():
    async def run():
        runner = AsyncMock(return_value=CodeOutcome(True, "ok"))
        router = Router(run_code=runner)
        legacy = TaskPath(
            id="notes",
            kind=PathKind.GUI,
            app="Notes",
            intent="edit",
            sdk=SdkSpec(code_template="computer.press_key('enter')"),
        )
        router.registry.register(legacy)
        plan = await router.plan("edit", app="Notes", desktop="agent_computer")
        assert plan.chosen.path.id == GUI_FALLBACK_ID
        assert not next(c for c in plan.candidates if c.path.id == "notes").eligible
        override = await router.route("other", app="Other", choose="notes", desktop="agent_computer")
        assert not override.executions
        result = await router.route("two", subtasks=["edit", "edit"], desktop="agent_computer")
        assert all(step.plan.desktop == "agent_computer" for step in result.plan.subtasks)
        runner.assert_not_awaited()
        await router.route("edit", choose="notes")
        runner.assert_awaited_once_with("computer.press_key('enter')")

    asyncio.run(run())


def test_reusable_template_keeps_execution_and_observation_on_selected_computer():
    async def run():
        shared, isolated = Mock(), Mock()
        namespace = {"computer": shared, "agent_computer": isolated, "print": print, "print_image": lambda value: None}

        async def run_code(code):
            exec(code, namespace)  # noqa: S102 - execute test templates on two inert receivers
            return CodeOutcome(True, "observed")

        router = Router(run_code=run_code)
        router.registry.register(
            TaskPath(
                id="edit",
                kind=PathKind.GUI,
                app="Notes",
                intent="edit",
                bind_desktop=True,
                sdk=SdkSpec(code_template="app = desktop.app('Notes')\napp.type_text('unique')"),
                verify=VerifySpec(kind="gui_observe", field="app.read()", expect="observed"),
            )
        )
        for target, selected in (("agent_computer", isolated), ("computer", shared)):
            result = await router.route("edit", choose="edit", desktop=target)
            assert result.success
            selected.app.assert_called_once_with("Notes")
            selected.app.return_value.type_text.assert_called_once_with("unique")
            selected.app.return_value.read.assert_called_once()
            if target == "agent_computer":
                shared.app.assert_not_called()
        assert namespace["computer"] is shared
        assert "app" not in namespace

    asyncio.run(run())


def test_free_dual_script_reaches_worker_without_a_desktop_preflight(monkeypatch):
    async def run():
        probe = Mock(return_value=0.0)
        monkeypatch.setattr("computer_use_agent.toolkit.build_idle_probe", lambda: probe)
        toolkit = ComputerUseToolkit(AgentConfig(agent_account="isolated", pause_on_user_input=True))
        try:
            toolkit.connection.call = AsyncMock(return_value=CallToolResult(content=[]))
            output = await toolkit.call("computer_use", {"code": "alias = agent_computer; alias.read()"})
            assert output.success
            probe.assert_not_called()
            assert toolkit.connection.config.env["COMPUTER_USE_PAUSE_SHARED_DESKTOP"] == "1"
        finally:
            await toolkit.close()

    asyncio.run(run())


def test_fallback_scores_use_only_free_calls_attributed_to_one_desktop(tmp_path):
    async def run():
        config = AgentConfig(
            workspace=str(tmp_path),
            agent_account="isolated",
            routing=RoutingConfig(min_confidence=0.99, refuse_floor=0.4, refuse_after_attempts=2),
        )
        toolkit = ComputerUseToolkit(config)
        try:
            async def record(desktops):
                metadata = {"desktops": desktops} if desktops else {}
                toolkit.connection.call = AsyncMock(
                    return_value=CallToolResult(content=[], isError=True, _meta={"computer-use": metadata})
                )
                await toolkit.call("computer_use", {"code": "operation()"})

            for desktops in (["computer"], ["computer"], ["computer", "agent_computer"], []):
                await record(desktops)
            assert toolkit.routing.store.snapshot(GUI_FALLBACK_ID, PathKind.GUI).attempts == 2
            assert (await toolkit.routing.plan("edit", desktop="computer")).decision == "refuse"
            isolated = await toolkit.routing.plan("edit", desktop="agent_computer")
            assert isolated.decision == "execute" and isolated.chosen.path.id == GUI_FALLBACK_ID
            for _ in range(2):
                await record(["agent_computer"])
            assert (await toolkit.routing.plan("edit", desktop="agent_computer")).decision == "refuse"
            assert toolkit.routing.store.snapshot(GUI_FALLBACK_ID, PathKind.GUI).attempts == 2
        finally:
            await toolkit.close()

    asyncio.run(run())
