# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The reference agent consumes the same browser receipts as any MCP host."""

import asyncio
import json
import sys
from pathlib import Path

import pytest
from computer_use_mcp.browser import INPUT_SCHEMA, project
from openjiuwen.core.single_agent import create_agent_session

from computer_use_agent import AgentConfig, ComputerUseToolkit, create_agent

from .conftest import answer, tool_call


def _action(kind, **fields):
    response = tool_call("")
    response["tool_calls"][0]["function"] = {
        "name": "browser_action",
        "arguments": json.dumps({"kind": kind, **fields}),
    }
    return response


def test_browser_agent_preserves_image_and_continuation(model_server, tmp_path, monkeypatch):
    image = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
    server = model_server(
        [
            _action("click", target={"by": "text", "query": "blue square"}),
            _action("continue", continuation="single-use-token", x=0, y=0),
            _action("snapshot"),
            answer("Blue square selected."),
        ]
    )
    calls, events = [], []

    async def perform(name, arguments, *, before_dispatch):
        assert before_dispatch()
        calls.append((name, arguments))
        if arguments["kind"] == "click":
            return project(
                {
                    "status": "needs_grounding",
                    "actionId": "a",
                    "attempts": [],
                    "continuation": "single-use-token",
                    "screenshotRef": "frame",
                    "imageBase64": image,
                }
            )
        return project({"status": "ok", "actionId": "a", "attempts": [], "value": "private text"})

    async def run():
        config = AgentConfig(workspace=str(tmp_path), check_desktop=True, browser=True)
        async with create_agent(
            server.model(),
            config=config,
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            toolkit = agent.toolkit
            assert toolkit.routing is None and len(toolkit.tools) == 1
            assert toolkit.tools[0].card.input_params == INPUT_SCHEMA
            monkeypatch.setattr(toolkit.connection, "call", perform)
            await agent.invoke(
                {"query": "Select the blue square and check it stayed selected."},
                session=create_agent_session(card=agent.card),
            )

    asyncio.run(run())
    assert not server.replies
    assert [name for name, _ in calls] == ["browser_action"] * 3
    assert [action["kind"] for _, action in calls] == ["click", "continue", "snapshot"]
    assert calls[1][1] == {"kind": "continue", "continuation": "single-use-token", "x": 0, "y": 0}
    assert [item["function"]["name"] for item in server.requests[0]["tools"]] == ["browser_action"]
    follow_up = json.dumps(server.requests[1]["messages"])
    assert "single-use-token" in follow_up and "data:image/png;base64," + image in follow_up
    assert "private text" in json.dumps(server.requests[-1]["messages"])
    for sensitive in (image, "private text", "single-use-token"):
        assert sensitive not in str(events)


def test_browser_session_resets_only_on_explicit_new_conversation():
    config = AgentConfig(browser=True, browser_headless=True, browser_executable="chrome", browser_timeout_ms=8400)
    mcp = config.mcp_config()
    assert mcp.command == sys.executable
    assert mcp.args == (
        "-m",
        "computer_use_mcp",
        "--browser-headless",
        "--browser-timeout-ms",
        "8400",
        "--browser-executable",
        "chrome",
    )
    assert "--browser" not in AgentConfig().mcp_config().args
    with pytest.raises(ValueError):
        AgentConfig(browser_headless=True)
    with pytest.raises(ValueError):
        AgentConfig(browser=True, browser_timeout_ms=0)

    async def run():
        async with ComputerUseToolkit(config) as toolkit:
            original = toolkit.connection
            with pytest.raises(ValueError, match="browser_action"):
                await toolkit.call("computer_use", {"code": "pass"})
            assert toolkit.connection is original and original.session is None
            assert (await toolkit.reset()).success
            assert toolkit.connection is not original
            with pytest.raises(RuntimeError, match="closed"):
                await original.start()

    asyncio.run(run())


def test_stdio_cancel_reaches_original_sdk_session_without_replay(tmp_path):
    from computer_use_agent.config import McpConfig
    from computer_use_agent.connection import McpConnection

    script = """
import sys
from pathlib import Path
from types import SimpleNamespace

class Session:
    def __init__(self, **kwargs):
        self.calls = 0

    def perform(self, action, *, timeout_ms, cancel):
        self.calls += 1
        if action["kind"] == "waitFor":
            Path("started").touch()
            if cancel.wait(10):
                Path("cancelled").touch()
            return {"status":"cancelled", "attempts":[]}
        return {"status":"ok", "attempts":[], "value":self.calls}

    def close(self):
        Path("closed").touch()

sys.modules["computer_use.browser"] = SimpleNamespace(BrowserSession=Session)
from computer_use_mcp.server import cli
cli(["--browser-headless"])
"""
    import computer_use_mcp

    # With an editable install, interface_adapter/mcp would shadow the third-party
    # mcp SDK on PYTHONPATH. Let the same interpreter resolve its editable mapping.
    package = Path(computer_use_mcp.__file__).parent
    config = McpConfig(
        command=sys.executable,
        args=("-c", script),
        cwd=str(tmp_path),
        env={"PYTHONPATH": str(package.parent)} if package.name == "computer_use_mcp" else {},
    )

    async def wait_for(name):
        async with asyncio.timeout(8):
            while not (tmp_path / name).exists():
                await asyncio.sleep(0.02)

    async def run():
        connection = McpConnection(config, browser=True)
        try:
            await connection.start()
            call = asyncio.create_task(
                connection.call(
                    "browser_action",
                    {
                        "kind": "waitFor",
                        "target": {"by": "text", "query": "example"},
                    },
                )
            )
            await wait_for("started")
            await connection.cancel_current()
            with pytest.raises(asyncio.CancelledError):
                await call
            await wait_for("cancelled")
            async with asyncio.timeout(5):
                while True:
                    result = await connection.call("browser_action", {"kind": "tabs"})
                    if result.structuredContent.get("reason") != "session_busy":
                        break
                    await asyncio.sleep(0.02)
            assert result.structuredContent == {"status": "ok", "attempts": [], "value": 2}
        finally:
            await connection.close()
        assert (tmp_path / "closed").exists()

    asyncio.run(run())


def test_browser_cli_sends_receipt_but_omits_page_data_from_event_log(model_server, tmp_path, monkeypatch, capsys):
    from computer_use_agent.cli.main import main
    from computer_use_agent.connection import McpConnection

    server = model_server([_action("snapshot"), answer("Checked the preview.")])
    config = {
        "model": "test-model",
        "api_key": "test-only",
        "api_base": server.model().model_client_config.api_base,
    }
    path = tmp_path / "browser.json"
    path.write_text(json.dumps(config))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for key in ("API_BASE", "OPENAI_BASE_URL", "MODEL_NAME", "OPENAI_MODEL", "API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(key, raising=False)

    async def perform(self, name, arguments, *, before_dispatch):
        assert before_dispatch()
        assert name == "browser_action" and arguments == {"kind": "snapshot"}
        assert "--browser-headless" in self.config.args and "32000" in self.config.args
        return project({"status": "ok", "actionId": "a", "attempts": [], "value": "private preview"})

    monkeypatch.setattr(McpConnection, "call", perform)
    args = ["--config", str(path), "--browser-headless", "--browser-timeout-ms", "32000", "Check my private gift."]
    assert asyncio.run(main(args)) == 0
    output = capsys.readouterr().out
    assert "Checked the preview." in output and "snapshot" in output
    assert "private preview" in json.dumps(server.requests[-1]["messages"])
    events = next((tmp_path / ".computer-use/agent/runs").glob("*/events.jsonl")).read_text()
    assert "browser_action" in events and "snapshot" in events
    assert "private gift" not in events and "private preview" not in events


def test_host_can_select_one_browser_backend():
    config = AgentConfig(browser=True, browser_backend="cdp")
    args = config.mcp_config().args
    assert args[args.index("--browser-backend") + 1] == "cdp"
    with pytest.raises(ValueError):
        AgentConfig(browser_backend="cdp")
    with pytest.raises(ValueError):
        AgentConfig(browser=True, browser_backend="other")


def test_chooser_card_follows_host_grant():
    from computer_use_agent import McpConfig

    config = AgentConfig(browser=True, browser_backend="cdp", browser_chooser_cancel=True)
    assert "--browser-chooser-cancel" in config.mcp_config().args
    custom = McpConfig(command="python", args=config.mcp_config().args)
    for grant in (config, AgentConfig(browser=True, browser_backend="cdp", mcp=custom)):
        card = ComputerUseToolkit(grant).tools[0].card
        fields = card.input_params["properties"]
        assert "checkFileChooser" in fields["kind"]["enum"] and "checkFileChooser" in card.description
        assert fields["mode"]["enum"] == ["dom"]
        assert "vision" not in fields["target"]["properties"]["by"]["enum"]
    assert "checkFileChooser" not in INPUT_SCHEMA["properties"]["kind"]["enum"]
    with pytest.raises(ValueError):
        AgentConfig(browser=True, browser_headless=True, browser_backend="cdp", browser_chooser_cancel=True)
    with pytest.raises(ValueError):
        AgentConfig(browser=True, browser_chooser_cancel=True)
