# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Keep simulated realtime clients independent of the local deployment."""

import json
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


@pytest.fixture
def panel_protocol(monkeypatch):
    """Exercise the real socket, speech and task controller without requiring the optional Agent in SDK CI."""
    if find_spec("openjiuwen") is not None:
        return

    from computer_use_agent.realtime.executor import DesktopExecutor
    from computer_use_agent.realtime.task import DesktopTask

    class ProtocolTurn:
        def __init__(self, args, metrics, vision, check_target, tool_started, checking):
            self.agent = nullcontext()
            self.executor = DesktopExecutor(SimpleNamespace(tools=()), metrics=metrics)
            self.task = DesktopTask(self.executor, checking)
            self.final_results = {}

        async def run(self, runtime, query):
            while True:
                decision = await runtime.next_decision()
                handled = await self.task.review(runtime, decision.calls, remaining=None, final_frame=False)
                assert handled, "Desktop dispatch requires the Agent integration fixture"
                if self.task.outcome is not None:
                    break
            receipt = json.dumps({"success": self.task.outcome == "answered", "status": self.task.outcome})
            self.final_results = {call.call_id: receipt for call in decision.calls}

    monkeypatch.setitem(sys.modules, "computer_use_agent.realtime.harness", SimpleNamespace(RealtimeTurn=ProtocolTurn))
