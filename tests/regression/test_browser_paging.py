# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Both browser drivers must page a long local list and click only the chosen row."""

import asyncio
import re

import pytest
from computer_use_browser import BrowserAdapter
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.chrome import chrome_binary

_LIST = """
    window.hits = [];
    document.body.innerHTML = '<textarea aria-label="Draft">private-draft</textarea>';
    for (let i = 1; i <= 450; i++) {
        const row = document.body.appendChild(document.createElement('section'));
        row.setAttribute('role', 'group');
        row.ariaLabel = 'Product ' + i + ' ' + 'detail '.repeat(12);
        const button = row.appendChild(document.createElement('button'));
        button.innerText = 'Choose';
        button.onclick = () => window.hits.push(i);
    }
"""


async def _exercise(driver):
    await driver.start(headless=True)
    try:

        async def evaluate(expression):
            result = await driver._tab.session.send(
                "Runtime.evaluate", {"expression": expression, "returnByValue": True}
            )
            assert "exceptionDetails" not in result
            return result["result"].get("value")

        async def run(kind, **kwargs):
            return await driver.perform({"kind": kind, **kwargs}, 10000)

        await evaluate(_LIST)
        initial = (await run("snapshot"))["value"]
        await evaluate("document.body.appendChild(document.querySelector('section')); void 0")
        stale = await run("snapshot", cursor=initial["nextCursor"])
        assert stale["reason"] == "stale_cursor" and stale["dispatch"] == "notDispatched"

        await evaluate(_LIST)
        first = (await run("snapshot"))["value"]
        view = first
        refs = []
        for _ in range(10):
            assert "private-draft" not in str(view)
            assert 0 < len(view["text"]) <= 24000
            refs.extend(re.findall(r"\[(e\d+)\] button Choose", view["text"]))
            if not view["truncated"]:
                break
            page = await run(
                "snapshot", cursor=view["nextCursor"], targetId=first["targetId"], documentId=first["documentId"]
            )
            assert page["status"] == "ok", page
            view = page["value"]
        assert "nextCursor" not in view and view["snapshotId"] != first["snapshotId"]
        assert len(refs) == 450 and "Product 450 " in view["text"]
        old = await run("click", target={"by": "ref", "ref": refs[0], "snapshotId": first["snapshotId"]})
        assert old["reason"] == "stale_ref" and old["dispatch"] == "notDispatched"
        current = await run("click", target={"by": "ref", "ref": refs[-1], "snapshotId": view["snapshotId"]})
        assert current["dispatch"] == "dispatched", current
        assert await evaluate("window.hits") == [450]
    finally:
        await driver.close()


@pytest.mark.parametrize("driver", [DirectDriver, BrowserAdapter])
def test_long_list_preserves_control_order_in_chrome(driver):
    if driver is BrowserAdapter:
        pytest.importorskip("playwright.async_api")
    else:
        pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("requires Chrome or Chromium")
    asyncio.run(_exercise(driver()))
