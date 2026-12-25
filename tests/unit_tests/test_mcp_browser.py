# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Browser-only MCP contracts, without a real browser or native desktop."""

import asyncio
import json
import sys
import threading
from types import SimpleNamespace

import pytest
from computer_use_mcp import server
from computer_use_mcp.browser import INPUT_SCHEMA, BrowserWorker, description, input_schema, project
from mcp import types


async def _request(host, name, **arguments):
    request = types.CallToolRequest(params=types.CallToolRequestParams(name=name, arguments=arguments))
    return (await host.server.request_handlers[types.CallToolRequest](request)).root


def _install(monkeypatch, session):
    monkeypatch.setitem(sys.modules, "computer_use.browser", SimpleNamespace(BrowserSession=session))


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
        assert (await host.browser.call(click)).structuredContent["reason"] == "session_closed"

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
            assert (await worker.call({"kind": "tabs"})).structuredContent["reason"] == "session_busy"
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
            assert result.isError and result.structuredContent["status"] == "unknown"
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
