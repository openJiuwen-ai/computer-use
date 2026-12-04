# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio

from computer_use_agent import AgentConfig, ComputerUseToolkit


def test_reference_agent_passes_macos_driver_selection_to_the_worker(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_MACOS_DRIVER", "parent")

    async def run():
        async with ComputerUseToolkit(config=AgentConfig(allow_global_input=False)) as toolkit:
            result = await toolkit.tools[0].invoke({
                "code": "import os; print('driver mode:', os.environ.get('COMPUTER_USE_MACOS_DRIVER'))",
            })
            assert "driver mode: parent" in result.data["content"]

    asyncio.run(run())
