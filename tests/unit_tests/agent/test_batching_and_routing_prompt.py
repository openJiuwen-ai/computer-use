# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Action batching guidance and zero-overhead empty routing prompt behavior."""

import asyncio

from computer_use_agent import AgentConfig, ComputerUseToolkit, RoutingConfig

from .test_routing import echo_path


def test_default_toolkit_enables_multi_step_script_batching_guidance():
    toolkit = ComputerUseToolkit(AgentConfig())
    try:
        assert not toolkit.config.continuous_observation
        prompt = toolkit.system_prompt
        assert "Group already determined operations into one computer_use script." in prompt
        assert ".click(observe=False)" in prompt
        assert "computer.wait_for_window(" in prompt
        assert "visual='auto'" in prompt
        assert "After that tree has named the controls" in prompt
        assert "Read the full window tree again after navigation." in prompt
        assert "with app.observe() as updates:" in prompt
        assert "updates.wait_until(" in prompt
    finally:
        asyncio.run(toolkit.close())


def test_empty_router_instructs_skipping_route_task_until_paths_are_registered():
    toolkit = ComputerUseToolkit(AgentConfig())
    try:
        assert any(tool.card.name == "route_task" for tool in toolkit.tools)
        empty_prompt = toolkit.system_prompt
        assert "route_task" in empty_prompt
        assert "no registered API or CLI routes" in empty_prompt

        toolkit.routing.registry.register(echo_path())
        populated_prompt = toolkit.system_prompt
        assert "no registered API or CLI routes" not in populated_prompt
        assert "Call it before manipulating" in populated_prompt
    finally:
        asyncio.run(toolkit.close())


def test_disabled_routing_still_omits_route_task_completely():
    toolkit = ComputerUseToolkit(AgentConfig(routing=RoutingConfig(enabled=False)))
    assert all(tool.card.name != "route_task" for tool in toolkit.tools)
    assert "route_task" not in toolkit.system_prompt
