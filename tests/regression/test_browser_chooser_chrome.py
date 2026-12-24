# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Direct CDP checks. No personal profile, real input or dialog required."""

import asyncio

import pytest
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.chrome import chrome_binary


def test_chooser_only_dispatches_a_related_control():
    pytest.importorskip("websockets")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("Requires Chrome")

    async def exercise():
        driver = DirectDriver()
        await driver.start(headless=True)
        try:
            tab = driver._bound()
            await tab.session.send("Runtime.evaluate", {"expression": """
                document.body.innerHTML = '<input type=file id=image><label for=image>Photo</label>' +
                    '<button id=order>Place order</button>';
                window.clicks = 0;
                document.addEventListener('click', e => { window.clicks++; e.preventDefault() });
            """})
            for query, mode, reason in (
                ("#order", "check", "picker_target_unverified"),
                ("label", "deny", "picker_grant_required"),
                ("#image", "deny", "picker_grant_required"),
            ):
                result = await driver.perform(
                    {"kind": "click", "target": {"by": "selector", "query": query}, "_picker": mode}, 15000
                )
                assert result["dispatch"] == "notDispatched"
                assert result["reason"] == reason
            value = await tab.session.send("Runtime.evaluate", {"expression": "window.clicks"})
            assert value["result"]["value"] == 0
        finally:
            await driver.close()

    asyncio.run(exercise())
