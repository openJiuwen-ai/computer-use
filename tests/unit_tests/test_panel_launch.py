# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The macOS speech permission must belong to the app, even under a CLI host."""

import asyncio
import json
import os
import shutil
import stat
import subprocess
from argparse import Namespace
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import computer_use_agent
from computer_use_agent.cli import live

pytestmark = pytest.mark.skipif(os.name != "posix", reason="macOS panel uses POSIX pipes")


@pytest.mark.skipif(not Path("/bin/zsh").exists(), reason="Finder launcher uses zsh")
def test_double_click_invokes_panel_without_a_task(tmp_path):
    launcher = Path(__file__).resolve().parents[2] / "Jiuwen CUA Live.command"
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
def test_launch_bundle_with_private_duplex_pipes(tmp_path, monkeypatch, launch_failed, realtime):
    bundle = tmp_path / "Jiuwen CUA.app"
    executable = bundle / "Contents/MacOS/JiuwenCUA"
    monkeypatch.setattr(live, "panel_executable", lambda: executable)
    monkeypatch.setenv("API_KEY", "private")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "private")
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "other-private")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "workspace")
    original = Mock()
    agent = SimpleNamespace(toolkit=SimpleNamespace(on_event=original))
    commands = []
    folders = []

    async def launch(*argv, **options):
        assert argv[0] == "/usr/bin/open" and str(bundle) in argv
        assert "-n" in argv and "-W" in argv and str(executable) not in argv
        assert not {"API_KEY", "DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID", "OPENAI_REALTIME_API_KEY"}.intersection(
            options["env"]
        )
        assert ("--realtime" in argv) == realtime
        if realtime:
            assert argv[-2:] == ("--args", "--realtime")
        incoming, outgoing = (Path(argv[argv.index(flag) + 1]) for flag in ("--stdin", "--stdout"))
        assert incoming.parent == outgoing.parent
        folders.append(incoming.parent)
        assert stat.S_IMODE(incoming.parent.stat().st_mode) == 0o700
        for pipe in (incoming, outgoing):
            assert stat.S_ISFIFO(pipe.stat().st_mode)
            assert stat.S_IMODE(pipe.stat().st_mode) == 0o600

        def app():
            if launch_failed:
                return 1
            with incoming.open("rb", buffering=0) as status, outgoing.open("wb", buffering=0) as events:
                if realtime:
                    commands.append(json.loads(status.readline()))
                    return 0
                commands.append(json.loads(status.readline())["busy"])
                events.write(b'{"type":"text","text":"hello"}\n')
                commands.append(json.loads(status.readline())["busy"])
                commands.append(json.loads(status.readline())["text"])
            return 0

        class Launcher:
            def __init__(self):
                self.returncode = None
                self.task = asyncio.create_task(asyncio.to_thread(app))

            async def wait(self):
                self.returncode = await self.task
                return self.returncode

        return Launcher()

    async def stream(inputs):
        assert inputs["query"] == "hello"
        yield SimpleNamespace(type="answer", payload={"output": "received"})

    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    agent.stream = stream

    @asynccontextmanager
    async def create(*args, **kwargs):
        yield agent

    # Replacing the module attribute via getattr would load the optional Agent before the fake is installed.
    monkeypatch.setitem(vars(computer_use_agent), "create_agent", create)
    monkeypatch.setattr(live, "build", lambda *args, **kwargs: (None, None))
    args = Namespace(text=None, realtime_config=None)
    run = asyncio.wait_for(live._serve_media() if realtime else live.launch(args, {}), timeout=4)
    if launch_failed:
        with pytest.raises(RuntimeError, match="悬浮窗"):
            asyncio.run(run)
    else:
        asyncio.run(run)
        if realtime:
            assert commands == [
                {
                    "type": "config",
                    "configured": True,
                    "restricted": False,
                    "profile": "百炼 · qwen3.8-omni-flash-realtime",
                    "configError": "",
                    "canActEarly": True,
                }
            ]
        else:
            assert commands == [False, True, "received"]
    assert agent.toolkit.on_event is original
    assert not folders[0].exists()
