# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The reference agent consumes the same browser receipts as any MCP host."""

import asyncio
import json
import sys
from pathlib import Path

import pytest
from computer_use.browser.schema import INPUT_SCHEMA
from computer_use_mcp.browser import project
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
from pathlib import Path
import computer_use.browser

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

computer_use.browser.BrowserSession = Session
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


@pytest.mark.parametrize("options", [{"domWatch": "records"}, {}])
def test_browser_agent_local_query_round_trip(model_server, tmp_path, monkeypatch, options):
    query = {"table": 1, "where": [{"field": 3, "op": "ne", "value": "closed"}], "limit": 2}
    server = model_server([_action("snapshot", recordQuery=query, **options), answer("Two matches.")])
    calls = []

    async def perform(name, arguments, *, before_dispatch):
        assert before_dispatch()
        calls.append(arguments)
        value = {"stats": {"count": 2}, "records": [{"fields": ["unique evidence"]}], "truncated": False}
        return project({"status": "ok", "attempts": [], "value": value})

    async def run():
        config = AgentConfig(workspace=str(tmp_path), browser=True, browser_headless=True)
        async with create_agent(server.model(), config=config) as agent:
            monkeypatch.setattr(agent.toolkit.connection, "call", perform)
            await agent.invoke({"query": "Find the open entries."}, session=create_agent_session(card=agent.card))

    asyncio.run(run())
    assert calls == [{"kind": "snapshot", "domWatch": "records", "recordQuery": query}]
    assert "recordQuery" in json.dumps(server.requests[0]["messages"])
    assert "unique evidence" in json.dumps(server.requests[-1]["messages"])


def test_browser_agent_query_opt_out_does_not_change_other_sessions():
    disabled = ComputerUseToolkit(AgentConfig(browser=True, browser_local_query=False))
    enabled = ComputerUseToolkit(AgentConfig(browser=True))
    assert "recordQuery" not in disabled.tools[0].card.input_params["properties"]
    assert "recordQuery" not in disabled.system_prompt
    assert "recordQuery" in enabled.tools[0].card.input_params["properties"]
    assert "recordQuery" in enabled.system_prompt


def test_mixed_task_guidance_reaches_next_model_request(model_server, tmp_path, monkeypatch):
    server = model_server([
        _action("click", target={"by": "text", "query": "Continue"}),
        _action("snapshot"),
        answer("Observed."),
    ])

    async def perform(name, arguments, *, before_dispatch):
        assert before_dispatch()
        value = {"text": "table\n  row\n  row\n  row"} if arguments["kind"] == "snapshot" else {}
        return project({"status": "ok", "attempts": [], "value": value})

    async def run():
        config = AgentConfig(workspace=str(tmp_path), browser=True, browser_headless=True)
        async with create_agent(server.model(), config=config) as agent:
            monkeypatch.setattr(agent.toolkit.connection, "call", perform)
            await agent.invoke({"query": "Continue and check the results."}, session=create_agent_session(card=agent.card))

    asyncio.run(run())
    assert "get current controls first" in json.dumps(server.requests[1]["messages"])
    assert "snapshot contains repeated rows" in json.dumps(server.requests[-1]["messages"])


def test_query_guidance_does_not_replay_writes_or_redirect_simple_views():
    from computer_use_agent.browser_guidance import query_guidance

    click = {"kind": "click"}
    uncertain = {"status": "error", "attempts": [{"dispatch": "unknown"}]}
    assert "Do not repeat" in query_guidance(click, uncertain)
    assert "Do not repeat" in query_guidance(click, {**uncertain, "status": "unknown"})
    assert "never substitute zero" in query_guidance(click, {"reason": "unresolved_write"})
    assert not query_guidance(click, {"status": "error", "attempts": [{"dispatch": "notDispatched"}]})
    simple = {"status": "ok", "value": {"text": "heading Setup\n[e2] button Continue"}}
    assert not query_guidance({"kind": "snapshot"}, simple)
    assert not query_guidance({"kind": "snapshot", "domWatch": "records", "recordQuery": {"limit": 3}}, simple)
    assert "Drop stale" in query_guidance({"kind": "snapshot"}, {"reason": "document_changed"})


def test_accepted_edit_does_not_trigger_observation_switch():
    from computer_use_agent.browser_guidance import query_guidance

    assert not query_guidance({"kind": "type"}, {"status": "ok"})
    action = {"kind": "snapshot", "focusRefs": ["e1"]}
    assert "afterSnapshotId" in query_guidance(action, {"status": "error", "reason": "invalid_action"})


def test_static_table_preview_preserves_controls_and_raw_receipt():
    from computer_use_agent.browser_guidance import table_preview

    action = {"kind": "snapshot"}
    header = "  table\n    row\n      columnheader Name\n"
    rows = "".join(f"    row\n      cell value{i}\n" for i in range(100))
    text = header + rows + "  [e3] link Next"
    receipt = {"status": "ok", "value": {"text": text}}
    preview = table_preview(action, receipt)["value"]
    assert preview["previewOnly"] and "value0" in preview["text"] and "value99" not in preview["text"]
    assert "[e3] link Next" in preview["text"] and receipt["value"]["text"] == text
    for options in ({"afterSnapshotId": "id"}, {"domWatch": "start"}, {"cursor": "abc"}):
        assert table_preview({**action, **options}, receipt) is None
    receipt["value"]["text"] = text.replace("cell value99", "[e2] button Buy")
    assert table_preview(action, receipt) is None


def test_table_layout_requires_current_header_and_target():
    from computer_use_agent.browser_guidance import TableLayout, table_preview

    layout = TableLayout()
    text = "  table\n    row\n      columnheader Name\n" + "    row\n      cell value\n" * 100
    value = {"targetId": "one", "url": "https://example.org/a", "text": text, "singleTableWidth": 1}

    def preview(**fields):
        receipt = {"status": "ok", "value": {**value, **fields}}
        return table_preview({"kind": "snapshot"}, receipt, layout)["value"]

    assert preview()["recordSchema"] == {"table": 0, "fields": {"0": "Name"}, "dataRows": 100}
    assert preview(url="https://example.org/b")["recordSchema"]["layoutReused"]
    assert "layoutReused" not in preview(targetId="two")["recordSchema"]
    assert "layoutReused" not in preview(targetId="two", text=text.replace("Name", "Age"))["recordSchema"]
    assert "recordSchema" not in preview(singleTableWidth=2)


def test_complete_grouped_table_in_partial_snapshot_keeps_sort_and_cursor():
    from computer_use_agent.browser_guidance import TableLayout, table_preview

    head = ("table\n  rowgroup\n    row\n      columnheader Size Sort by size\n"
            "        StaticText Size\n        [e1] button Sort by size\n")
    body = "".join(f"  row\n    cell value{i}\n" for i in range(100))
    foot = "  rowgroup\n    row\n      columnheader Size\n        StaticText Size\n"
    tail = "[e2] link More\n  StaticText More"
    value = {"singleTableWidth": 1, "truncated": True, "nextCursor": "more"}

    def render(text):
        receipt = {"status": "ok", "value": {**value, "text": text}}
        return table_preview({"kind": "snapshot"}, receipt, TableLayout())

    preview = render(head + body + foot + tail)["value"]
    assert preview["nextCursor"] == "more" and preview["truncated"]
    assert preview["recordSchema"] == {"table": 0, "fields": {"0": "Size"}, "dataRows": 100}
    assert "[e1] button Sort by size" in preview["text"] and "[e2] link More" in preview["text"]
    assert "value99" not in preview["text"] and "StaticText More" not in preview["text"]
    assert render(head + body) is None
    assert render(head + body + foot.replace("Size", "Other") + tail) is None


def test_catalogue_recheck_is_scoped_to_current_evidence():
    from computer_use.browser.progress import ObservationProgress

    gate = ObservationProgress()
    action = {"kind": "snapshot", "domWatch": "records", "recordQuery": {"limit": 0}}
    receipt = {"status": "ok", "value": {"documentId": "a", "stats": {"tables": []}}}
    assert gate.record(action, receipt) == receipt
    assert gate.record(action, receipt)["catalogueUnchanged"]
    assert gate.record(action, receipt)["reason"] == "no_progress"
    receipt["value"]["documentId"] = "b"
    assert gate.record(action, receipt) == receipt
    gate.record({"kind": "click"}, {"status": "ok"})
    assert gate.record(action, receipt) == receipt


def test_zero_limit_named_query_explains_missing_rows():
    from computer_use_agent.browser_guidance import query_guidance

    action = {"kind": "snapshot", "domWatch": "records", "recordQuery": {"limit": 0, "return": ["title"]}}
    assert "Omit limit" in query_guidance(action, {"status": "ok", "value": {"records": []}})


def test_authorized_browser_is_local_exclusive_and_cannot_reset_into_unrestricted_tools(monkeypatch):
    from computer_use import browser

    from computer_use_agent import McpConfig

    access = browser.BrowserAccess(
        pages=("https://one.example/cart",), endpoint="ws://127.0.0.1:1234/devtools/browser/sensitive-endpoint"
    )
    config = AgentConfig(browser=True, browser_backend="cdp", browser_timeout_ms=60000)
    calls, events = [], []

    class Session:
        def __init__(self, **options):
            calls.append(options)

        def perform(self, action, **options):
            assert options["timeout_ms"] == 60000
            calls.append(action)
            return {"status": "ok", "value": "private observation", "attempts": []}

        def close(self):
            calls.append("close")

    monkeypatch.setattr(browser, "BrowserSession", Session)

    async def run():
        async with ComputerUseToolkit(config, access=access, on_event=lambda k, v: events.append(v)) as tools:
            original = tools.connection
            (card,) = (tool.card for tool in tools.tools)
            assert card.name == "browser_action" and access.pages[0] in card.description
            assert "sensitive-endpoint" not in str(card) + tools.system_prompt + repr(original.config)
            assert "inspectImage" not in tools.system_prompt
            with pytest.raises(ValueError, match="browser_action"):
                await tools.call("computer_use", {"code": "pass"})
            with pytest.raises(ValueError, match="browser_action"):
                await original.call("computer_use_reset", {})
            async with original.activity_turn() as turn:
                request = {"kind": "navigate", "url": access.pages[0]}
                result = await turn.run(tools.call(card.name, request, before_dispatch=lambda: False))
                assert not result.success and not calls
                result = await turn.run(tools.call(card.name, request, before_dispatch=lambda: True))
                assert result.success and "private observation" in result.data["content"]
            assert not (await tools.call(card.name, {"kind": "secret"})).success
            assert calls[0]["access"] is access and calls[1] == request
            assert (await tools.reset()).success
            assert tools.connection is original
            with pytest.raises(RuntimeError, match="closed"):
                await original.start()
        assert calls[-1] == "close" and len(calls) == 3
        assert not any(s in str(events) for s in ("secret", "private observation", access.pages[0], access.endpoint))

    asyncio.run(run())
    for bad in (AgentConfig(), AgentConfig(browser=True),
                AgentConfig(browser=True, browser_backend="cdp", browser_with_desktop=True),
                AgentConfig(browser=True, browser_backend="cdp", mcp=McpConfig(command="custom")),
                AgentConfig(browser=True, browser_backend="cdp", continuous_observation=True)):
        with pytest.raises(ValueError):
            ComputerUseToolkit(bad, access=access)


def test_combined_browser_and_desktop_are_lazy_and_keep_separate_receipts(monkeypatch):
    from types import SimpleNamespace

    calls, events = [], []

    class Session:
        def __init__(self, **options):
            calls.append(options)

        def perform(self, action, **kwargs):
            return {"status": "ok", "attempts": [], "value": "private webpage"}

        def close(self):
            calls.append("closed")

    monkeypatch.setitem(sys.modules, "computer_use.browser", SimpleNamespace(BrowserSession=Session))

    async def run():
        config = AgentConfig(browser=True, browser_backend="cdp", browser_with_desktop=True)
        async with ComputerUseToolkit(config, on_event=lambda k, v: events.append(v)) as tools:
            assert {t.card.name for t in tools.tools} >= {"computer_use", "computer_use_reset", "browser_action"}
            assert "browser_action" in tools.system_prompt and "computer_use" in tools.system_prompt
            assert not calls and tools.connection.session is None
            read = await tools.call("browser_action", {"kind": "snapshot"})
            assert read.success and read.data["receipt"]["value"] == "private webpage"
            assert "private webpage" not in str(events)
            assert tools.connection.session is None and len(calls) == 1
            previous = tools.connection
            assert (await tools.reset()).success
            assert tools.connection is not previous and calls[-1] == "closed"
            assert (await tools.call("browser_action", {"kind": "snapshot"})).success
        assert len(calls) == 4 and calls[-1] == "closed"

    asyncio.run(run())


def test_agent_keeps_approved_pages_in_memory_and_sends_only_read_tools(model_server, tmp_path, monkeypatch):
    from uuid import uuid4

    from computer_use import browser

    pages = ("https://one.example/", "https://two.example/cart")
    endpoint = "ws://127.0.0.1:1234/devtools/browser/secret"
    access = browser.BrowserAccess(pages=pages, endpoint=endpoint)
    server = model_server([_action("navigate", url=pages[1]), _action("snapshot"), answer("Found one product.")])
    calls = []

    class Session:
        def __init__(self, **options):
            assert options["access"] is access and not options["native"]

        def perform(self, action, **kwargs):
            calls.append(action)
            return {"status": "ok", "value": "One product" if action["kind"] == "snapshot" else {}, "attempts": []}

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(browser, "BrowserSession", Session)

    async def run():
        config = AgentConfig(browser=True, browser_backend="cdp", workspace=str(tmp_path), allow_global_input=False)
        for extras in ({"enable_sys_operation": True}, {"tools": [object()]}, {"mcps": ["remote"]}):
            with pytest.raises(ValueError):
                create_agent(server.model(), config=config, access=access, **extras)
        async with create_agent(
            server.model(), config=config, access=access, tool_owner_id=uuid4().hex,
            auto_create_workspace=False, enable_sys_operation=False,
        ) as agent:
            assert agent.request_images is None
            await agent.invoke({"query": "What is in my shopping cart?"}, session=create_agent_session(card=agent.card))

    asyncio.run(run())
    assert calls == [{"kind": "navigate", "url": pages[1]}, {"kind": "snapshot"}, "closed"]
    assert not server.replies
    assert "One product" in json.dumps(server.requests[-1]["messages"])
    for request in server.requests:
        assert endpoint not in json.dumps(request)
        assert [t["function"]["name"] for t in request["tools"]] == ["browser_action"]
        assert all(page in request["tools"][0]["function"]["description"] for page in pages)


def test_authorized_browser_cancellation_stops_worker_and_closes_once(monkeypatch):
    import threading

    from computer_use import browser

    started = threading.Event()
    stopped = threading.Event()
    closes = []

    class Session:
        def __init__(self, **options):
            pass

        def perform(self, action, *, cancel, timeout_ms):
            started.set()
            if cancel.wait(5):
                stopped.set()
            return {"status": "cancelled", "attempts": []}

        def close(self):
            closes.append(stopped.is_set())

    monkeypatch.setattr(browser, "BrowserSession", Session)

    async def run():
        access = browser.BrowserAccess(pages=("https://one.example/",))
        config = AgentConfig(browser=True, browser_backend="cdp")
        async with ComputerUseToolkit(config, access=access) as tools:
            active = asyncio.create_task(tools.call("browser_action", {"kind": "snapshot"}))
            assert await asyncio.to_thread(started.wait, 3)
            await tools.connection.cancel_current()
            with pytest.raises(asyncio.CancelledError):
                await active
            await tools.close()
        assert closes == [True]

    asyncio.run(run())


def test_window_sharing_requires_desktop_tools_even_when_web_tools_are_enabled(model_server, tmp_path):
    server = model_server([])

    async def run():
        for desktop in (False, True):
            config = AgentConfig(
                browser=True, browser_with_desktop=desktop, continuous_observation=True, workspace=str(tmp_path)
            )
            async with create_agent(server.model(), config=config) as agent:
                assert (agent.request_images is not None) == desktop
                assert agent.toolkit.connection.session is None

    asyncio.run(run())
