# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Real Chrome isolated-world echo matching. A second CDP client simulates native packets."""

import asyncio
from time import time
from types import SimpleNamespace

import pytest
from computer_use_browser.backends.cdp.desktop_input import ClickTicket, matches
from computer_use_browser.backends.cdp.driver import DirectDriver, _Tab
from computer_use_browser.backends.cdp.reading_evidence import watch_input
from computer_use_browser.chrome import chrome_binary


def test_isolated_page_confirms_exactly_one_pair_of_directed_mouse_packets():
    pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("Local Chrome is unavailable")
    asyncio.run(_run())


async def _run():
    driver = DirectDriver()
    await driver.start(headless=True)
    try:
        tab, connection = driver._tab, driver._browser
        await watch_input(tab)
        # The second client has no SDK press marker. The input watcher must
        # initially treat this pair as externally generated, as with postToPid.
        other = await _Tab.attach(connection, tab.target_id)

        async def describe():
            return {"targetId": tab.target_id, "documentId": (await tab.frame())["loaderId"]}

        async def packet(phase):
            stamp = time()
            await other.session.send("Input.dispatchMouseEvent", {
                "type": phase, "button": "left", "buttons": int(phase == "mousePressed"),
                "x": 100, "y": 80, "clickCount": 1, "timestamp": stamp,
            })
            return round(stamp * 1000)

        # Only the synthetic test page reads its own pointer coordinates.
        await tab.session.send("Runtime.evaluate", {
            "expression": "addEventListener('pointerdown', e=>window.point=[e.screenX,e.screenY])"
        })
        scope = SimpleNamespace(session=tab.session, describe=describe)
        for delta in (30, 0):
            ticket = ClickTicket(tab.session.session_id, connection.input_epoch, await describe(), round(time() * 1000))
            down, up = await packet("mousePressed"), await packet("mouseReleased")
            result = await tab.session.send("Runtime.evaluate", {"expression": "window.point", "returnByValue": True})
            x, y = result["result"]["value"]
            assert connection.intervened == {ticket.session}
            assert connection.last_external_input is not None
            assert await matches(scope, ticket, (down, up, x + delta, y)) is (delta == 0)
            connection.intervened.clear()
    finally:
        await driver.close()
