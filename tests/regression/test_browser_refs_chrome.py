# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify numbered actions against the actual receiver in a private Chromium page."""

import asyncio
import re

import pytest
from computer_use_browser import BrowserAdapter
from computer_use_browser.chrome import chrome_binary

HTML = """
    <section role=group aria-label="First"><button onclick="hits.push(1)">Choose</button></section>
    <section role=group aria-label="Second"><button id="pick" onclick="hits.push(2)"><b>Choose</b></button></section>
    <input aria-label="Gift" id="gift" value="old-draft">
    <input type="password" aria-label="Password" value="fake-private">
    <input type="tel" aria-label="Phone" value="fake-private">
    <textarea aria-label="Memo">private-message</textarea>
    <button aria-disabled="true" onclick="hits.push('disabled')">Later</button>
    <input type="checkbox" checked aria-label="Wrap">
    <canvas aria-label="Palette"></canvas>
    <button style="display:block;margin-top:1500px" onclick="hits.push(3)">Below</button>
    <script>window.hits = []</script>
"""


def _target(snapshot, label, index=0):
    matched = re.findall(r"\[(e\d+)\] " + re.escape(label), snapshot["text"])
    return {"by": "ref", "snapshotId": snapshot["snapshotId"], "ref": matched[index]}


async def _exercise():
    driver = BrowserAdapter()
    await driver.start(headless=True)
    try:
        page = driver._tab.page

        async def perform(kind, target=None, **kwargs):
            if target:
                kwargs["target"] = target
            return await driver.perform({"kind": kind, **kwargs}, 10000)

        async def observe():
            return (await perform("snapshot"))["value"]

        async def denied(target, reason, kind="click", **kwargs):
            result = await perform(kind, target, **kwargs)
            assert result.get("reason") == reason and result["dispatch"] == "notDispatched", result

        await page.set_content(HTML)
        view = await observe()
        assert "old-draft" not in str(view) and "private" not in str(view)
        assert re.search(r"group Second\n\s+\[e\d+\] button Choose", view["text"])
        assert "checkbox Wrap [checked]" in view["text"] and "button Later [disabled]" in view["text"]
        assert "Canvas Palette" in view["text"] and not re.search(r"\[e\d+\] Canvas", view["text"])

        second = _target(view, "button Choose", 1)
        assert (await perform("click", second))["dispatch"] == "dispatched"
        assert await page.evaluate("window.hits") == [2]
        gift = _target(view, "textbox Gift")
        assert (await perform("type", gift, text="给小林"))["dispatch"] == "dispatched"
        assert (await perform("locate", gift))["value"]["value"] == "给小林"
        assert (await perform("waitFor", gift))["status"] == "ok"
        for name in ("Password", "Phone"):
            field = _target(view, "textbox " + name)
            assert (await perform("locate", field))["value"]["value"] is None
            await denied(field, "requires_user_input", "type", text="bad")
        await denied(_target(view, "button Later"), "target_disabled")
        choice = _target(view, "checkbox Wrap")
        await page.evaluate("document.querySelector('[type=checkbox]').checked = false")
        await denied(choice, "stale_ref")
        assert await page.locator("[type=checkbox]").is_checked() is False
        assert (await perform("locate", choice))["status"] == "ok"
        assert (await perform("click", _target(view, "button Below")))["dispatch"] == "dispatched"
        assert await page.evaluate("window.hits") == [2, 3]

        old = second
        view = await observe()
        await denied(old, "stale_ref")
        second = _target(view, "button Choose", 1)
        await denied({**second, "ref": "e9999"}, "stale_ref")
        await page.evaluate("""() => {
            const overlay = document.body.appendChild(document.createElement("div"));
            overlay.id = "cover"; overlay.style = "position: fixed; inset:0; opacity:0";
            overlay.onclick = () => hits.push(4);
            document.elementFromPoint = () => pick;
        }""")
        await denied(second, "target_obscured")
        assert await page.evaluate("window.hits") == [2, 3]
        await page.evaluate("cover.remove(); pick.closest('section').ariaLabel='Other'")
        await denied(second, "stale_ref")
        await page.evaluate("pick.closest('section').ariaLabel='Second'; pick.innerText='Changed'")
        await denied(second, "stale_ref")
        await page.evaluate("pick.innerText='Choose'; pick.replaceWith(pick.cloneNode(true))")
        await denied(second, "stale_ref")
        assert await page.evaluate("window.hits") == [2, 3]
        view = await observe()
        second = _target(view, "button Choose", 1)
        assert (await perform("click", second))["dispatch"] == "dispatched"
        assert await page.evaluate("window.hits") == [2, 3, 2]

        await page.set_content("""
            <input id="other" value="safe">
            <input aria-label="Stolen focus" value="old" onfocus="other.focus()">
            <input aria-label="Renamed" value="old" onfocus="this.ariaLabel='Another'">
            <button aria-label="Container"><a href="#wrong">Nested</a></button>
            <div id="host"></div>
            <script>
                window.shadowHits = 0;
                host.attachShadow({mode:"open"}).innerHTML =
                    '<button onclick="window.shadowHits++"><i>Nested icon</i></button><input aria-label="Field">';
            </script>
        """)
        view = await observe()
        await denied(_target(view, "textbox Stolen focus"), "focus_changed", "type", text="bad")
        await denied(_target(view, "textbox Renamed"), "stale_ref", "type", text="bad")
        assert await page.evaluate("Array.from(document.querySelectorAll('input'), el=>el.value)") == [
            "safe",
            "old",
            "old",
        ]
        await denied(_target(view, "button Container"), "target_obscured")
        assert await page.evaluate("location.hash") == ""
        shadow_field = _target(view, "textbox Field")
        assert (await perform("type", shadow_field, text="New"))["dispatch"] == "dispatched"
        assert (await perform("locate", shadow_field))["value"]["value"] == "New"
        assert (await perform("type", shadow_field, text=""))["dispatch"] == "dispatched"
        assert (await perform("locate", shadow_field))["value"]["value"] == ""
        assert (await perform("click", _target(view, "button Nested icon")))["dispatch"] == "dispatched"
        assert await page.evaluate("window.shadowHits") == 1

        await page.set_content(HTML)
        view = await observe()
        second = _target(view, "button Choose", 1)
        await perform("newPage")
        await denied(second, "stale_ref")
        await perform("switch", targetId=view["targetId"])
        await denied(second, "stale_ref")
        fresh = _target(await observe(), "button Choose")
        await page.reload()
        await denied(fresh, "document_changed")
    finally:
        await driver.close()


def test_accessible_references_and_protected_fields_in_chromium():
    pytest.importorskip("playwright.async_api")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("requires Chrome or Chromium")
    asyncio.run(_exercise())
