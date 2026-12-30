"""The ordinary toolkit and built-in host agree on mixed tools and receipt ownership."""

import asyncio
from unittest.mock import AsyncMock

from computer_use_mcp.server import ComputerUseServer
from mcp import types

from computer_use_agent import AgentConfig, ComputerUseToolkit, McpConfig


def test_mixed_host_reuses_worker_and_keeps_browser_data_off_events(monkeypatch):
    events, sessions = [], []

    class Session:
        def __init__(self, **options):
            sessions.append(options["backend"])

        def perform(self, action, **options):
            return {"status": "ok", "value": {"text": "private web page"}, "attempts": []}

        def close(self):
            sessions.append("closed")

    monkeypatch.setattr("computer_use.browser.BrowserSession", Session)

    async def run():
        host = ComputerUseServer(with_browser=True)
        async with ComputerUseToolkit(on_event=lambda *args: events.append(args)) as toolkit:
            try:
                assert "--with-browser" in toolkit.config.mcp_config().args
                listed = await host.server.request_handlers[types.ListToolsRequest](types.ListToolsRequest())
                assert {t.name for t in listed.root.tools} == {"computer_use", "computer_use_reset", "browser_action"}
                assert "browser_action" in {t.card.name for t in toolkit.tools}
                assert "browser_action first" in toolkit.system_prompt
                assert not sessions

                async def invoke(name, arguments, **options):
                    if options.get("before_dispatch"):
                        assert options["before_dispatch"]()
                    req = types.CallToolRequest(params=types.CallToolRequestParams(name=name, arguments=arguments))
                    return (await host.server.request_handlers[types.CallToolRequest](req)).root

                monkeypatch.setattr(toolkit.connection, "call", invoke)
                for action in ({"kind": "type", "text": "private input"}, {"kind": "snapshot"}):
                    output = await toolkit.call("browser_action", action)
                    assert output.success and output.data["receipt"]["value"]["text"] == "private web page"
                assert "private" not in str(events)
                assert sessions == ["cdp"]
                await toolkit.reset()
                assert sessions == ["cdp", "closed"]
            finally:
                await host.close()

    asyncio.run(run())


def test_custom_mcp_and_opt_out_keep_the_original_tool_set():
    async def run():
        for options in (dict(browser_auto=False), dict(mcp=McpConfig(command="custom"))):
            async with ComputerUseToolkit(AgentConfig(**options)) as toolkit:
                assert "browser_action" not in {t.card.name for t in toolkit.tools}
                toolkit.connection.call = AsyncMock()
                assert not (await toolkit.call("browser_action", {"kind": "snapshot"})).success
                toolkit.connection.call.assert_not_called()

    asyncio.run(run())


def test_background_host_and_toolkit_exclude_native_browser_input():
    async def run():
        host = ComputerUseServer(with_browser=True, allow_global_input=False)
        try:
            assert host.web.headless
            async with ComputerUseToolkit(AgentConfig(allow_global_input=False)) as toolkit:
                tool = next(t for t in toolkit.tools if t.card.name == "browser_action")
                assert "headless session" in tool.card.description
        finally:
            await host.close()

    asyncio.run(run())
