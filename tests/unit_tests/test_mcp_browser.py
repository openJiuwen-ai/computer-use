# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Browser-only MCP contracts, without a real browser or native desktop."""

import asyncio
import json
import threading

import pytest
from computer_use_mcp import server
from computer_use.browser.schema import INPUT_SCHEMA, input_schema
from computer_use.browser.worker import BrowserWorker
from computer_use_mcp.browser import description, project
from mcp import types


async def _request(host, name, **arguments):
    request = types.CallToolRequest(params=types.CallToolRequestParams(name=name, arguments=arguments))
    return (await host.server.request_handlers[types.CallToolRequest](request)).root


def _install(monkeypatch, session):
    monkeypatch.setattr("computer_use.browser.BrowserSession", session)


def test_browser_only_owns_session_and_preserves_grounding(monkeypatch):
    events = []
    image = "AQIDBA=="

    class Session:
        def __init__(self, **kwargs):
            events.append((threading.get_ident(), kwargs))

        def perform(self, action, *, timeout_ms, cancel):
            assert not cancel.is_set()
            events.append((threading.get_ident(), action, timeout_ms))
            if action["kind"] == "click":
                return {
                    "status": "needs_grounding",
                    "actionId": "a",
                    "continuation": "token",
                    "attempts": [{"mechanism": "dom"}],
                    "screenshotRef": "frame",
                    "imageBase64": image,
                }
            return {"status": "ok", "actionId": "a", "attempts": [{"mechanism": "native"}]}

        def close(self):
            events.append((threading.get_ident(), "close"))

    _install(monkeypatch, Session)
    click = {"kind": "click", "documentId": "doc", "target": {"by": "text", "query": "tile"}}
    resume = {"kind": "continue", "continuation": "token", "x": 11, "y": 33}

    async def run():
        host = server.ComputerUseServer(browser=BrowserWorker(executable="chrome", timeout_ms=4733))
        try:
            listed = await host.server.request_handlers[types.ListToolsRequest](types.ListToolsRequest())
            assert [tool.name for tool in listed.root.tools] == ["browser_action"]
            assert listed.root.tools[0].inputSchema == INPUT_SCHEMA
            assert (await _request(host, "computer_use", code="pass")).isError
            assert (await _request(host, "computer_use_reset")).isError
            assert (await _request(host, "browser_action", kind="tabs", endpoint="localhost")).isError
            assert (await _request(host, "browser_action", kind="tabs", timeout_ms=99999)).isError
            invalid = await _request(host, "browser_action", kind="type", text=["private value"])
            assert invalid.isError and invalid.structuredContent["reason"] == "invalid_action"
            assert "private value" not in str(invalid)
            assert not events
            first = await _request(host, "browser_action", **click)
            assert not first.isError and first.structuredContent["status"] == "needs_grounding"
            assert "imageBase64" not in first.structuredContent
            assert json.loads(first.content[0].text) == first.structuredContent
            assert first.content[1].data == image and first.content[1].mimeType == "image/png"
            assert first.content[1].meta["computer-use"]["imageId"] == "frame"
            second = await _request(host, "browser_action", **resume)
            assert second.structuredContent["actionId"] == "a" and not second.isError
        finally:
            await host.close()
            await host.close()
        assert (await host.browser.call(click))["reason"] == "session_closed"

    asyncio.run(run())
    assert [event[1:] for event in events] == [
        ({"headless": False, "native": True, "executable": "chrome", "backend": "playwright"},),
        (click, 4733),
        (resume, 4733),
        ("close",),
    ]
    assert len({event[0] for event in events}) == 1
    assert events[0][0] != threading.get_ident()


def test_cancel_stops_input_before_accepting_another_action(monkeypatch):
    started, cancelled, release = threading.Event(), threading.Event(), threading.Event()

    class Session:
        def __init__(self, **kwargs):
            assert kwargs["headless"] and not kwargs["native"]

        def perform(self, action, *, timeout_ms, cancel):
            started.set()
            if cancel.wait(5):
                cancelled.set()
            release.wait(5)
            return {"status": "cancelled", "attempts": []}

        def close(self):
            assert release.is_set()

    _install(monkeypatch, Session)

    async def run():
        worker = BrowserWorker(headless=True)
        task = asyncio.create_task(worker.call({"kind": "snapshot"}))
        try:
            assert await asyncio.to_thread(started.wait, 3)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert await asyncio.to_thread(cancelled.wait, 3)
            assert (await worker.call({"kind": "tabs"}))["reason"] == "session_busy"
        finally:
            release.set()
            await worker.close()

    asyncio.run(run())


def test_browser_error_keeps_effect_unknown_without_exposing_details(monkeypatch):
    class Session:
        def __init__(self, **kwargs):
            pass

        def perform(self, *args, **kwargs):
            raise RuntimeError("private draft")

        def close(self):
            pass

    _install(monkeypatch, Session)

    async def run():
        worker = BrowserWorker()
        try:
            result = await worker.call({"kind": "snapshot"})
            assert result["status"] == "unknown"
            assert "private draft" not in str(result)
        finally:
            await worker.close()

    asyncio.run(run())


def test_browser_cli_selects_only_the_requested_surface(monkeypatch):
    async def start(*, allow_global_input, browser):
        assert not allow_global_input and browser.headless and browser.executable == "chrome"
        assert browser.timeout_ms == 2500
        await browser.close()

    monkeypatch.setattr(server, "main", start)
    server.cli(["--browser-headless", "--browser-executable", "chrome", "--browser-timeout-ms", "2500"])
    for args in (["--browser", "--browser-timeout-ms", "0"], ["--browser-executable", "chrome"]):
        with pytest.raises(SystemExit):
            server.cli(args)


def test_headless_tool_only_advertises_web_grounding():
    props = input_schema(headless=True)["properties"]
    assert props["mode"]["enum"] == ["dom"]
    for name in ("target", "to"):
        fields = props[name]["properties"]
        assert "intent" in fields["by"]["enum"]
        assert "vision" not in fields["by"]["enum"] and "screenshotRef" not in fields
    assert 'mode="vision"' not in description(headless=True)
    assert "Never type shortcut letters" in description(headless=True)
    assert "native dialogs are unavailable" in description(headless=True)
    window = input_schema(headless=False)["properties"]
    assert "vision" in window["mode"]["enum"]
    assert "vision" in window["target"]["properties"]["by"]["enum"]
    assert 'mode="vision"' in description(headless=False)


def test_web_image_observation_has_no_click_authority(monkeypatch):
    request = {"kind": "inspectImage", "target": {"by": "ref", "ref": "i1", "snapshotId": "s"}}

    class Session:
        def __init__(self, **kwargs):
            assert kwargs["headless"]

        def perform(self, action, *, timeout_ms, cancel):
            assert request == action
            return {
                "status": "ok", "actionId": "a", "coordinateSpace": "image_only",
                "imageBase64": "AQIDBA==", "imageSize": {"width": 120, "height": 90}, "clipped": False,
            }

        def close(self):
            pass

    _install(monkeypatch, Session)

    async def run():
        host = server.ComputerUseServer(browser=BrowserWorker(headless=True))
        try:
            result = await _request(host, "browser_action", **request)
            assert not result.isError
            assert result.structuredContent["clipped"] is False
            assert not ({"imageBase64", "screenshotRef", "continuation"} & result.structuredContent.keys())
            assert isinstance(result.content[1], types.ImageContent)
            assert result.content[1].data == "AQIDBA=="
            assert "observation only" in result.content[1].meta["computer-use"]["caption"]
        finally:
            await host.browser.close()

    asyncio.run(run())


def test_changed_input_returns_guidance_without_losing_dispatch_evidence():
    receipt = {
        "status": "blocked",
        "reason": "input_changed",
        "actionId": "a1",
        "attempts": [{"route": "dom", "dispatch": "notDispatched"}],
    }
    result = project(receipt)
    message = json.loads(result.content[0].text)
    assert result.structuredContent == message
    assert "Do not repeat this input" in message.pop("guidance")
    assert message == receipt
    assert "guidance" not in receipt


def test_grant_limits_tool_and_validates_requests_before_open(monkeypatch):
    from computer_use import browser

    seen = []
    pages = ("https://one.example/cart", "https://two.example/")
    access = browser.BrowserAccess(pages=pages, endpoint="ws://127.0.0.1:1234/devtools/browser/private-token")

    class Session:
        def __init__(self, **options):
            self.events = seen
            self.events.append(options)

        def perform(self, action, **kwargs):
            self.events.append(action)
            return {"status": "ok", "attempts": []}

        def close(self):
            self.events.append("closed")

    monkeypatch.setattr(browser, "BrowserSession", Session)

    async def run():
        worker = BrowserWorker(backend="cdp", access=access)
        host = server.ComputerUseServer(browser=worker)
        try:
            listed = await host.server.request_handlers[types.ListToolsRequest](types.ListToolsRequest())
            (card,) = listed.root.tools
            assert not host.allow_global_input and host.web is None and host.session is None
            with pytest.raises(ValueError, match="mixed"):
                server.ComputerUseServer(browser=worker, with_browser=True)
            denied = await _request(host, "computer_use", code="computer.list_apps()")
            assert denied.isError and denied.structuredContent["reason"] == "unsupported_tool"
            assert "private-token" not in str(card)
            assert all(url in card.description for url in pages)
            fields = card.inputSchema["properties"]
            assert set(fields) == {"kind", "targetId", "url", "cursor"}
            assert set(fields["kind"]["enum"]) == {"navigate", "newPage", "tabs", "switch", "snapshot"}
            for invalid in (
                {"kind": "click"}, {"kind": "navigate"}, {"kind": "navigate", "url": "https://bad.example/"},
                {"kind": "newPage", "url": pages[0], "targetId": "another"},
                {"kind": "tabs", "url": pages[0]}, {"kind": "switch"}, {"kind": "switch", "targetId": ""},
                {"kind": "snapshot", "mode": "vision"}, {"kind": "snapshot", "cursor": "private-token"},
                {"kind": "snapshot", "domWatch": "records"}, {"kind": "snapshot", "recordQuery": {"limit": 0}},
            ):
                denied = await _request(host, "browser_action", **invalid)
                assert denied.isError and "private-token" not in str(denied)
            assert not seen
            for action in (
                {"kind": "navigate", "url": pages[1]}, {"kind": "newPage", "url": pages[0]},
                {"kind": "tabs"}, {"kind": "switch", "targetId": "a"}, {"kind": "snapshot"},
                {"kind": "snapshot", "cursor": "e" * 32}, {"kind": "snapshot", "targetId": "a"},
            ):
                assert not (await _request(host, "browser_action", **action)).isError
                assert seen[-1] == action
            assert seen[0]["access"] is access and seen[0]["native"] is False
            # The general DOM observation channel cannot extend a host's approved view.
            assert not await worker.wait_scene("snapshot")
            for _ in range(3):
                await _request(host, "browser_action", kind="tabs", url=pages[0])
            assert seen[-1] == "closed"
        finally:
            await host.close()
        assert seen.count("closed") == 1

    asyncio.run(run())
    for unsupported in ({"headless": True}, {"chooser_cancel": True}, {"executable": "chrome"},
                        {"endpoint": "x", "target_id": "a", "expected_document": "b", "expected_origin": "c"}):
        with pytest.raises(ValueError):
            BrowserWorker(backend="cdp", access=access, **unsupported)


def test_revocation_before_start_or_reply_never_returns_page_data(monkeypatch):
    from computer_use import browser

    def new_grant():
        return browser.BrowserAccess(pages=("https://one.example/",))

    class Session:
        def __init__(self, *, access, **kwargs):
            self.access = access

        def perform(self, action, **kwargs):
            self.access.revoke()
            return {
                "status": "ok",
                "actionId": "pending",
                "value": "sensitive text",
                "attempts": [{"route": "web", "dispatch": "dispatched"}],
            }

        def close(self):
            pass

    async def blocked(access, reason, status="blocked"):
        worker = BrowserWorker(backend="cdp", access=access)
        try:
            result = project(await worker.call({"kind": "navigate", "url": access.pages[0]}))
            assert result.isError and result.structuredContent["status"] == status
            assert result.structuredContent["reason"] == reason
            assert "sensitive text" not in str(result)
            return result.structuredContent["attempts"]
        finally:
            await worker.close()

    async def run():
        revoked = new_grant()
        revoked.revoke()
        assert not await blocked(revoked, "access_revoked")
        used = new_grant()
        used.claim()
        assert not await blocked(used, "access_consumed")
        monkeypatch.setattr(browser, "BrowserSession", Session)
        attempts = await blocked(new_grant(), "access_revoked", "unknown")
        assert attempts == [{"route": "web", "dispatch": "dispatched"}]

    asyncio.run(run())


@pytest.mark.parametrize("reason", [
    "page_left_scope", "invalid_access_page", "page_not_approved", "debugging_unavailable", "session_lost",
])
def test_scope_exit_closes_worker_before_another_request(monkeypatch, reason):
    from computer_use import browser

    calls = []

    class Session:
        def __init__(self, **options):
            self.events = calls

        def perform(self, action, **kwargs):
            self.events.append(action["kind"])
            return {"status": "error", "attempts": [], "reason": reason}

        def close(self):
            self.events.append("close")

    async def run():
        access = browser.BrowserAccess(pages=("https://one.example/",))
        worker = BrowserWorker(backend="cdp", access=access)
        try:
            response = project(await worker.call({"kind": "snapshot"}))
            assert response.isError and response.structuredContent["terminal"] is True
            assert response.structuredContent["reason"] == reason
            assert "Do not call tools again" in response.content[0].text
            assert calls == ["snapshot", "close"]
            for action in ({"kind": "navigate", "url": access.pages[0]}, {"kind": "tabs"}):
                blocked = project(await worker.call(action))
                assert blocked.structuredContent["terminal"] is True
                assert blocked.structuredContent["reason"] == "session_closed"
        finally:
            await worker.close()
        assert calls == ["snapshot", "close"]

    monkeypatch.setattr(browser, "BrowserSession", Session)
    asyncio.run(run())
