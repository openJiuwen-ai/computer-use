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

import computer_use_agent
from computer_use_agent.cli import live, panel_trace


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

    # Replacing the module attribute via getattr would load the optional Agent before the fake is installed.
    monkeypatch.setitem(vars(computer_use_agent), "create_agent", create)
    monkeypatch.setattr(panel_trace, "ordinary_trace", lambda send: (panel_trace.Trace(send), Mock()))
    monkeypatch.setattr(live, "build", lambda *args, **kwargs: (None, None))
    monkeypatch.setattr(live, "_preload_ordinary_agent", lambda: create)
    args = Namespace(text=None, realtime_config=None, dev=dev)
    run = asyncio.wait_for(live._serve_media(dev=dev) if realtime else live.launch(args, {}), timeout=4)
    if launch_failed:
        with pytest.raises(RuntimeError, match="悬浮窗"):
            asyncio.run(run)
    else:
        asyncio.run(run)
    assert agent.toolkit.on_event is original
