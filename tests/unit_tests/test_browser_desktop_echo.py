# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the native trace, private receipt and renderer matching boundaries."""

import asyncio
import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from computer_use_browser.backends.cdp.desktop_input import (
    ClickTicket,
    proof,
    single_click,
)
from computer_use_browser.backends.cdp.reading import ReadingDriver
from computer_use_browser.backends.cdp.reading_evidence import watch_input
from computer_use_browser.backends.cdp.transport import Connection
from computer_use_mcp.page_click import PageClick
from computer_use_mcp.progress import ExecutionProgress

_CLICK = "computer.app('Google Chrome').click(at=(333, 222))"
_TIME = 1798548545000


def _native(number):
    stamp = datetime.fromtimestamp((_TIME + 10 * number) / 1000, UTC)
    return {
        "kind": "input_activity",
        "version": 1,
        "phase": "didReturn",
        "eventType": number,
        "device": "mouse",
        "stage": "input" if number == 1 else "cleanup",
        "nativeInvoked": True,
        "intent": "click",
        "transport": "process",
        "mechanism": "CGEvent.postToPid",
        "activityId": "pair",
        "targetPID": 113,
        "recipientPID": 113,
        "point": {"x": 444, "y": 555},
        "window": 999,
        "nativeTimestamp": stamp.isoformat(),
        "durationMs": 0,
        "after": {"cursor": {"x": 300, "y": 400}},
    }


def _raw(monkeypatch):
    monkeypatch.setattr("computer_use_mcp.page_click._browser", lambda pid: "chrome" if pid == 113 else None)
    progress = ExecutionProgress("connection", 12, 9)
    progress.page_click = PageClick()
    progress.record_event({"kind": "write_start", "operationId": "op", "step": 1})
    progress.record_event({"kind": "command_start", "operationId": "op", "method": "execute", "traceId": "trace"})
    for number in (1, 2):
        for trace in ("stale", "trace"):
            progress.record_event({"kind": "backend_diagnostic", "traceId": trace, "value": _native(number)})
    progress.record_event({"kind": "command_end", "traceId": "trace"})
    attempt = {
        "dispatch": "dispatched",
        "route": "macos.windowDirected.v1",
        "declared_global_input": "no",
        "cleanup": "complete",
        "preparation_only": False,
        "actual": {
            "effects": [{"stage": "input", "device": "mouse", "transport": "process", "state": "invoked"}],
        },
    }
    receipt = {"intent": "click", "status": "dispatched", "impact": {"attempts": [attempt]}}
    progress.record_receipt(dict(receipt, step=1))
    progress.record_event({"kind": "sdk_operation_end", "operationId": "op", "outcome": "dispatched"})
    public = progress.snapshot("finished")
    assert "pageClick" not in public and "444" not in json.dumps(public)
    click = progress.page_click.evidence()
    assert click == {"browser": "chrome", "x": 444, "y": 555, "down": _TIME + 10, "up": _TIME + 20}
    return {
        "_meta": {"computer-use": {"progress": public, "executionId": 12, "receipts": [receipt], "pageClick": click}}
    }


@pytest.mark.parametrize(
    "change",
    [
        {"window": 111},
        {"recipientPID": 222},
        {"nativeInvoked": False},
        {"eventType": 1},
        {"point": {"x": 444, "y": 500}},
        {"after": {"cursor": {"x": 444, "y": 555}}},
        {"transport": "globalHID"},
        {"durationMs": 75},
        {"activityId": "other"},
        {"nativeTimestamp": "?"},
    ],
)
def test_ambiguous_native_pair_never_qualifies(monkeypatch, change):
    monkeypatch.setattr("computer_use_mcp.page_click._browser", lambda _: "chrome")
    recorder = PageClick()
    recorder.record("trace", _native(1))
    recorder.record("trace", {**_native(2), **change})
    assert recorder.evidence() is None


@pytest.mark.parametrize(
    "code",
    [
        "print('pageClick')",
        "alias.click(at=(15,20))",
        "computer.click(at=(2,4))",
        _CLICK + "\n" + _CLICK,
        _CLICK.replace("(333, 222)", "position()"),
        _CLICK.replace("Google Chrome", "Editor"),
    ],
)
def test_unbound_or_arbitrary_scripts_cannot_request_an_exception(code):
    assert not single_click(code, "chrome")
    assert single_click("app=computer.app('Microsoft Edge')\napp.click(at=(2,4), window=1)", "msedge")


@pytest.mark.parametrize(
    "case",
    [
        "match",
        "wrong-session",
        "late-second-event",
        "document-change",
        "different-browser",
        "partial",
        "duplicate-receipt",
        "interrupted",
        "no-evidence",
        "wrong-location",
        "stale",
    ],
)
def test_only_same_document_and_one_explained_click_release_the_gate(monkeypatch, case):
    monkeypatch.setattr("computer_use_browser.backends.cdp.reading.time", lambda: _TIME / 1000)
    monkeypatch.setattr("computer_use_browser.backends.cdp.desktop_input.time", lambda: _TIME / 1000 + 1)
    raw = _raw(monkeypatch)
    meta = raw["_meta"]["computer-use"]
    if case == "partial":
        meta["receipts"][0]["impact"]["attempts"][0]["dispatch"] = "partial"
    if case == "different-browser":
        meta["pageClick"]["browser"] = "msedge"
    if case == "duplicate-receipt":
        meta["receipts"] *= 2
    if case == "interrupted":
        meta["progress"]["replyInterrupted"] = True
    if case == "no-evidence":
        meta.pop("pageClick")
    if case == "stale":
        meta["pageClick"]["down"] = _TIME - 1
    browser = Connection(None)
    browser.input_watchers["task"] = "nonce"
    page = {"targetId": "original", "documentId": "first"}

    async def describe():
        return page.copy()

    async def send(method, params):
        assert method == "Runtime.evaluate" and params["contextId"] == 101
        assert "nonceMatch" in params["expression"]
        if case == "late-second-event":
            browser.input_epoch += 1
        return {"result": {"value": case != "wrong-location"}}

    async def run():
        access = SimpleNamespace(interactive=True, browser="chrome", check=lambda: None)
        driver = ReadingDriver(access)
        driver._browser = browser
        session = SimpleNamespace(connection=browser, session_id="task", send=send)
        driver._tab = SimpleNamespace(describe=describe, session=session)
        ticket = await driver.begin_desktop_input(_CLICK)
        browser.external_press = ("other" if case == "wrong-session" else "task", 101, f"pointerdown:{_TIME + 10}")
        browser.intervened.add("task")
        browser.input_epoch = 1
        browser.last_external_input = 12.0
        if case == "document-change":
            page["documentId"] = "next"
        assert await driver.finish_desktop_input(ticket, raw) == (case == "match")
        assert not await driver.finish_desktop_input(ticket, raw)
        assert bool(browser.intervened) == (case != "match")
        assert browser.last_external_input == (None if case == "match" else 12.0)

    asyncio.run(run())


def test_browser_checks_positions_locally_without_disclosing_coordinates():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js required to check the isolated-world code")
    script = {}

    async def send(method, params=None):
        if method == "Page.addScriptToEvaluateOnNewDocument":
            script.update(params)

    connection = Connection(None)
    session = SimpleNamespace(connection=connection, session_id="task", send=send)
    asyncio.run(watch_input(SimpleNamespace(session=session)))
    name = connection.input_watchers["task"]
    checks = """
    const assert = require('assert');
    const events = {}, messages = [];
    const window = globalThis;
    window.top = window;
    globalThis.addEventListener = (type, cb) => events[type] = e => cb({...e, type});
    globalThis.setTimeout = () => {};
    globalThis[NAME] = v => messages.push(v);
    Date.now = () => 100;
    globalThis.performance = {now: () => 100};
    SCRIPT
    const match = globalThis[NAME + 'Match'];
    function click() {
        const event = {isTrusted:true, pointerType:'mouse', isPrimary:true, button:0, screenX:888, screenY:999};
        events.pointerdown({...event, timeStamp:70});
        events.pointerup({...event, timeStamp:95});
    }
    click();
    assert.deepEqual(messages, ['pointerdown:70']);
    assert.equal(match([70,70,95,888,999]),true);
    assert.equal(match([70,70,95,888,999]),false);
    click();
    assert.equal(match([70,70,95,888,900]),false);
    click();
    assert.equal(match([70,50,95,888,999]),false);
    click();
    events.wheel({isTrusted:true,timeStamp:97});
    assert.equal(match([70,70,95,888,999]),false);
    """
    subprocess.run(
        [str(Path(node).resolve()), "-e", checks.replace("NAME", json.dumps(name)).replace("SCRIPT", script["source"])],
        check=True,
        timeout=5,
    )


def test_saved_element_click_requires_same_window_and_ref_in_native_receipt(monkeypatch):
    monkeypatch.setattr("computer_use_browser.backends.cdp.desktop_input.time", lambda: _TIME / 1000 + 1)
    raw = _raw(monkeypatch)
    receipt = raw["_meta"]["computer-use"]["receipts"][0]
    intent = single_click("print(app.element(567, window=0).click())", "chrome")
    ticket = ClickTicket("task", 0, {}, _TIME, intent.target)
    receipt["target"] = "Window 1 / Element 567"
    assert proof(raw, ticket, "chrome") is None
    receipt["target"] = "Window 0 / Element 568"
    assert proof(raw, ticket, "chrome") is None
    receipt["target"] = "Window 0 / Element 567"
    assert proof(raw, ticket, "chrome")
    receipt["impact"]["attempts"][0]["declared_global_input"] = "yes"
    assert proof(raw, ticket, "chrome") is None
    assert not single_click("print(app.element(567, window=other()).click())", "chrome")
