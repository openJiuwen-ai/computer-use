# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Direct text clicks must stay on the same rendered text, never on a neighboring input."""
import asyncio
import json
import os

import pytest
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.chrome import chrome_binary

_LABEL = "Visible product in the selected group"
_STYLE = """
<style>
body {margin:0}
#text {position:relative; font:20px monospace; width:max-content; padding:4px; margin:0 auto}
.cover {position:fixed; inset:0; background:#aaa; z-index:10}
</style>
"""
_TARGET = f'<div id="text">{_LABEL}</div>'


def test_direct_text_hit_region():
    pytest.importorskip("websockets", minversion="15")
    try:
        executable = chrome_binary(os.environ.get("CUA_TEST_CHROMIUM"))
    except FileNotFoundError:
        pytest.skip("Chrome not available")
    asyncio.run(_exercise(executable))


async def _exercise(executable):
    driver = DirectDriver()
    await driver.start(headless=True, executable=executable)
    try:
        tab = driver._tab
        send = tab.session.send
        target = {"by": "text", "query": _LABEL}

        async def evaluate(script):
            result = await send("Runtime.evaluate", {"expression": script, "returnByValue": True})
            assert not result.get("exceptionDetails")
            return result["result"].get("value")

        async def load(content):
            html = _STYLE + '<div style="height:1600px"></div>' + content + '<div style="height:1600px"></div>'
            await evaluate(f"document.body.innerHTML = {json.dumps(html)}; window.hits = []; "
                           "document.onclick = e => {e.preventDefault(); hits.push([e.target.id,e.isTrusted])}; "
                           "scrollTo(0,1600); void 0")

        async def click():
            return await driver.perform({"kind": "click", "target": target}, 6000)

        async def blocked(content):
            await load(content)
            receipt = await click()
            assert receipt["reason"] == "target_obscured" and receipt["dispatch"] == "notDispatched", receipt
            assert await evaluate("hits") == []

        # The original position is under a header. After centering, the center point is also hidden.
        await load(_TARGET + '<div class="cover" style="height:100px"></div>'
                   '<button class="cover" style="left:45%;width:10%;height:100%"></button>')
        assert await evaluate("document.getElementById('text').getBoundingClientRect().top") < 100
        receipt = await click()
        assert receipt["status"] == "ok" and receipt["dispatch"] == "dispatched", receipt
        assert await evaluate("hits") == [["text", True]]
        assert await evaluate("document.getElementById('text').getBoundingClientRect().top") > 100

        await blocked(_TARGET + '<button class="cover"></button>')
        await blocked(f'<button id="outer"><span id="text">{_LABEL}</span></button>')
        await blocked(f'<div id="text">{_LABEL}<button '
                      'style="position:absolute;inset:0;width:100%;height:100%"></button></div>')
        await blocked(f'<div id="parent"><div id="text" style="pointer-events:none">{_LABEL}</div></div>')

        # Change the layout between the first hit test and the second, preserving node and document.
        await load(_TARGET)
        changed = False

        async def shift(method, params=None):
            nonlocal changed
            result = await send(method, params)
            if method == "Runtime.callFunctionOn" and not changed:
                value = result["result"].get("value")
                if isinstance(value, dict) and value.get("textBox"):
                    changed = True
                    await evaluate("document.getElementById('text').style.transform='translateX(30px)'")
            return result

        tab.session.send = shift
        receipt = await click()
        assert changed and receipt["reason"] == "target_changed" and receipt["dispatch"] == "notDispatched", receipt
        assert await evaluate("hits") == []
    finally:
        await driver.close()
