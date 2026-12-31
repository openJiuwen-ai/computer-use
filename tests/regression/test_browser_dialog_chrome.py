# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the isolated-world dialog predicate on a disposable browser, without external sites."""

import asyncio
from types import SimpleNamespace

import pytest
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.chrome import chrome_binary

_PAGE = """
    <section role="dialog">
      <button id="control">Action</button>
    </section>
"""
_SETUP = """
    window.clicks = 0;
    document.querySelector("button").onclick = e => {
        window.clicks++;
        const dialog = e.currentTarget.parentNode;
        const animation = dialog.animate([{opacity:1}, {opacity:END}], 400);
        animation.onfinish = () => {
            if (END !== 0) return;
            dialog.style.opacity = 0;
            // Frameworks can leave an invisible overlay until a subsequent frame.
            setTimeout(() => requestAnimationFrame(() => dialog.remove()), 140);
        };
    };
"""


def test_only_a_hidden_dialog_exit_gets_a_paint_and_never_another_click(monkeypatch):
    asyncio.run(_exercise(monkeypatch))


async def _exercise(monkeypatch):
    pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("Chrome not available")
    driver = DirectDriver()
    await driver.start(headless=True)
    try:
        # Use a local blank page and stub the grant. Grant expiry and loader changes
        # are tested separately. All page events and animations are real.
        tab = driver._tab
        tab.access = SimpleNamespace(interactive=True, site_domain="example.org", check=lambda: None)
        send = tab.session.send
        overrides = []

        async def trace(method, params=None):
            if method == "Emulation.setFocusEmulationEnabled":
                overrides.append(params["enabled"])
            return await send(method, params)

        async def evaluate(script):
            result = await send("Runtime.evaluate", {"expression": script, "returnByValue": True})
            return result["result"].get("value")

        async def press(end):
            overrides.clear()
            script = _SETUP.replace("END", end)
            await evaluate(f"document.body.innerHTML = {_PAGE!r}; {script}; void 0")
            receipt = await driver.perform({"kind": "click", "target": {"by": "selector", "query": "#control"}}, 6000)
            assert receipt["status"] == "ok" and receipt["dispatch"] == "dispatched"
            assert receipt["cleanup"] == "complete"
            assert await evaluate("window.clicks") == 1

        monkeypatch.setattr(tab.session, "send", trace)
        await press("0")
        assert overrides == []
        await driver._browser.send("Target.createTarget", {"url": "about:blank", "background": False})
        assert await evaluate("document.visibilityState") == "hidden"
        await press("0.8")
        assert overrides == []
        await press("0")
        assert overrides == [True, False]
        assert await evaluate("document.visibilityState") == "hidden"
        assert await evaluate("!document.querySelector('[role=dialog]')")
    finally:
        await driver.close()
