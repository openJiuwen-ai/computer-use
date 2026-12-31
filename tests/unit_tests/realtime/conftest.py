# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Keep simulated realtime clients independent of the local deployment."""

import sys
from contextlib import nullcontext
from importlib.util import find_spec
from types import SimpleNamespace

import pytest


@pytest.fixture(autouse=True)
def _offline_profiles(isolated_realtime, tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
    # Loopback audio tests have no real foreground. Window tests provide their own target.
    monkeypatch.setattr("computer_use_agent.cli.desktop_focus.foreground", lambda: None)


@pytest.fixture(params=["sdk", "agent"] if find_spec("openjiuwen") is not None else ["sdk"])
def panel_protocol(monkeypatch, request):
    """Always cover the SDK-only CI path, even when the optional Agent is installed."""
    if request.param == "agent":
        return

    from computer_use_agent.realtime.executor import DesktopExecutor
    from computer_use_agent.realtime.task import DesktopTask

    class ProtocolTurn:
        def __init__(self, args, metrics, vision, check_target, tool_started, checking):
            self.agent = nullcontext()
            self.executor = DesktopExecutor(SimpleNamespace(tools=()), metrics=metrics)
            self.task = DesktopTask(self.executor, checking)

        @property
        def final_results(self):
            return self.task.final_results

        async def run(self, runtime, query):
            self.runtime = runtime
            calls = await self.task.next_calls(runtime, remaining=None)
            assert not calls, "Desktop dispatch requires the Agent integration fixture"

        async def resume(self):
            self.task = DesktopTask(self.executor, self.task.on_check)
            self.executor.start_follow_up()
            await self.run(self.runtime, None)

    monkeypatch.setitem(sys.modules, "computer_use_agent.realtime.harness", SimpleNamespace(RealtimeTurn=ProtocolTurn))
