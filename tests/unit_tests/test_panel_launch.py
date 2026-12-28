# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Private stdio transport is identical for both layouts and all operating systems."""

import asyncio
import shutil
import subprocess
from argparse import Namespace
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from computer_use_agent import AgentConfig
from computer_use_agent.cli import live


@pytest.mark.skipif(not Path("/bin/zsh").exists(), reason="Finder launcher uses zsh")
def test_double_click_invokes_panel_without_a_task(tmp_path):
    launcher = Path(__file__).resolve().parents[2] / "openJiuwen CUA Live.command"
    script = tmp_path / launcher.name
    shutil.copy(launcher, script)
    python = tmp_path / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    python.symlink_to("/bin/echo")
    result = subprocess.run([script], check=True, capture_output=True, text=True)
    assert result.stdout.strip() == "-m computer_use_agent.cli.live"


@pytest.mark.usefixtures("isolated_realtime")
@pytest.mark.parametrize("launch_failed", [False, True])
@pytest.mark.parametrize("realtime", [True, False])
@pytest.mark.parametrize("dev", [True, False])
def test_launch_desktop_with_private_pipes(tmp_path, monkeypatch, launch_failed, realtime, dev):
    import sys

    monkeypatch.setenv("API_KEY", "private")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "private")
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "private")
    script = tmp_path / "panel.py"
    script.write_text("""import json, os, sys
assert not any(k in os.environ for k in ('API_KEY','DASHSCOPE_API_KEY','OPENAI_REALTIME_API_KEY'))
initial = json.loads(input())
if initial['type'] == 'status':
    print(json.dumps({'type':'text','text':'hello'}), flush=True)
    if sys.argv[2]:
        trace = json.loads(input())
        assert trace['type'] == 'trace_log' and trace['conversation'] and trace['tracePath']
    assert json.loads(input())['busy']
    assert json.loads(input())['text'] == sys.argv[2]
else:
    assert initial['type'] == 'config'
sys.exit(int(sys.argv[1]))
""")

    def command(**kw):
        assert kw == {"dev": dev, "realtime": realtime}
        return [sys.executable, str(script), str(int(launch_failed)), "received" if dev else ""]

    monkeypatch.setattr(live, "desktop_command", command)
    original = Mock()
    agent = SimpleNamespace(toolkit=SimpleNamespace(on_event=original))

    async def stream(inputs):
        assert inputs["query"] == "hello"
        yield SimpleNamespace(type="answer", payload={"output": "received" if dev else "DONE"})

    agent.stream = stream

    @asynccontextmanager
    async def create(*args, **kwargs):
        yield agent

    # Keep the private pipe test independent of the optional model stack.
    monkeypatch.setitem(sys.modules, "computer_use_agent.ordinary", SimpleNamespace(create_cli_agent=create))
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(live, "build", lambda *args, **kwargs: (None, AgentConfig()))
    monkeypatch.setattr(live, "_preload_ordinary_agent", lambda: create)
    args = Namespace(text=None, realtime_config=None, dev=dev)
    run = asyncio.wait_for(live._serve_media(dev=dev) if realtime else live.launch(args, {}), timeout=4)
    if launch_failed:
        with pytest.raises(RuntimeError, match="悬浮窗"):
            asyncio.run(run)
    else:
        asyncio.run(run)
    assert agent.toolkit.on_event is original


def test_preload_uses_the_ordinary_cli_factory(monkeypatch):
    import sys

    factory = Mock()
    monkeypatch.setitem(sys.modules, "computer_use_agent.ordinary", SimpleNamespace(create_cli_agent=factory))
    assert live._preload_ordinary_agent() is factory


@pytest.mark.usefixtures("isolated_realtime")
def test_ordinary_launch_keeps_the_panel_when_agent_preload_fails(monkeypatch):
    """CI and hosts without the live extra still start the mocked panel; preload is optional overlap."""
    served = []

    def preload():
        raise ModuleNotFoundError("openjiuwen")

    @asynccontextmanager
    async def channel(**kwargs):
        async def incoming():
            if False:
                yield

        yield incoming(), Mock()

    async def serve(*args, **kwargs):
        served.append(True)

    monkeypatch.setattr(live, "_preload_ordinary_agent", preload)
    monkeypatch.setattr(live, "_panel_channel", channel)
    monkeypatch.setattr(live, "serve", serve)
    asyncio.run(live.launch(Namespace(text=None), {}))
    assert served == [True]


@pytest.mark.usefixtures("isolated_realtime")
def test_ordinary_panel_is_ready_before_the_agent_finishes_starting():
    """The visible panel can accept input while the ordinary Agent is still loading."""
    import json
    from contextlib import asynccontextmanager

    order = []

    @asynccontextmanager
    async def normal(send):
        order.append("agent")
        yield SimpleNamespace(busy=False, submit=lambda text: None)

    def write(data):
        order.append(json.loads(data)["type"])

    async def commands():
        assert order[:2] == ["status", "agent"]
        if False:
            yield

    asyncio.run(live.serve(commands(), write, normal=normal, settings={"model": "demo", "allow_global_input": False}))
    assert order[:2] == ["status", "agent"]
