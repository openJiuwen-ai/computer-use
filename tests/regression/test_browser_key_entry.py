# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit character typing is one bounded request even on keyup-driven pages."""

import asyncio

import pytest
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.chrome import chrome_binary

PAGE = """
<input id="source" onkeyup="out.textContent=this.value">
<input id="occupied" value="keep" onfocus="this.value=''">
<input id="redirect" onkeyup="other.focus()">
<input id="other">
<input id="truncate" maxlength="1">
<textarea id="book"></textarea>
<output id="out"></output>
"""


def test_key_entry_only_on_the_same_empty_control_and_no_replay(monkeypatch):
    asyncio.run(_exercise(monkeypatch))


async def _exercise(monkeypatch):
    pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("Chrome not available")
    driver = DirectDriver()
    await driver.start(headless=True)

    async def call(selector, text=None):
        action = {"target": {"by": "selector", "query": "#" + selector}, "kind": "locate"}
        if text is not None:
            action.update(kind="type", text=text, entry="keys")
        return await driver.perform(action, 15000)

    try:
        await driver._tab.session.send("Runtime.evaluate", {"expression": f"document.body.innerHTML = {PAGE!r}"})
        assert (await call("occupied", "123"))["dispatch"] == "notDispatched"
        assert (await call("occupied"))["value"]["value"] == "keep"
        assert (await call("source", "2\n3"))["dispatch"] == "notDispatched"
        assert (await call("source", "12850"))["dispatch"] == "dispatched"
        assert (await call("out"))["value"]["text"] == "12850"
        duplicate = await driver.perform(
            {"target": {"by": "selector", "query": "#source"}, "kind": "type", "text": "12850"}, 15000
        )
        assert duplicate["dispatch"] == "notDispatched" and duplicate["reason"] == "value_already_set"
        assert (await call("redirect", "abcd"))["dispatch"] == "partial"
        assert (await call("redirect"))["value"]["value"] == "a"
        assert (await call("other"))["value"]["value"] == ""
        assert (await call("truncate", "12"))["dispatch"] == "partial"
        assert (await call("truncate"))["value"]["value"] == "1"
        text = '{"book":"红楼梦"}'
        assert (await call("book", text))["dispatch"] == "dispatched"
        assert (await call("book"))["value"]["value"] == text
        session = driver._tab.session
        raw = session.send

        async def lose_release(method, params=None):
            if method == "Input.dispatchKeyEvent" and params.get("type") == "keyUp":
                raise TimeoutError()
            return await raw(method, params)

        monkeypatch.setattr(session, "send", lose_release)
        result = await call("other", "test")
        assert result["dispatch"] == "partial" and result["cleanup"] == "unknown"
    finally:
        await driver.close()
