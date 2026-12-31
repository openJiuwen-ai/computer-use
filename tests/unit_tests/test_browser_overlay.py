# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run with Chrome installed to exercise actual hit testing and isolated worlds."""

import re
import shutil
from pathlib import Path

import pytest

from computer_use.browser import BrowserSession
from computer_use_browser import dom_view


@pytest.mark.skipif(not (shutil.which("google-chrome") or Path("/Applications/Google Chrome.app").exists()),
                    reason="Requires Chrome")
def test_overlay_ref_is_local_and_bound_to_the_original_icon(monkeypatch):
    with BrowserSession(backend="cdp", headless=True) as browser:
        browser.perform({"kind": "tabs"})

        def evaluate(expression):
            async def run():
                tab = browser._adapter._bound()
                result = await tab.session.send("Runtime.evaluate", {"expression": expression, "returnByValue": True})
                return result["result"].get("value")
            return browser._computer.run_on_session(run)

        evaluate("""document.body.innerHTML = `
            <button onclick="this.textContent='sent'">Open</button>
            <div style="position:fixed;inset:0;background:#ccc">
              <iframe></iframe>
              <img id="icon" src="about:blank/ic_close.png"
                   style="position:absolute;right:5px;top:5px;width:32px;height:32px;cursor:pointer"
                   onclick="this.parentElement.remove()">
            </div>`""")
        snap = browser.perform({"kind": "snapshot"})["value"]

        def click(ref):
            return browser.perform({"kind": "click", "target": {
                "by": "ref", "snapshotId": snap["snapshotId"], "ref": ref}})

        button = re.search(r"\[(e\d+)\] button Open", snap["text"])[1]
        blocked = click(button)
        assert blocked["reason"] == "target_obscured"
        assert blocked["attempts"][0]["dispatch"] == "notDispatched"
        close = blocked["obstruction"]
        assert close["snapshotId"] == snap["snapshotId"] and close["name"] == "关闭"
        evaluate("icon.replaceWith(icon.cloneNode())")
        assert click(close["ref"])["reason"] == "stale_ref"
        evaluate("const copy=icon.cloneNode(); copy.id='copy'; copy.style.right='50px'; icon.after(copy)")
        assert "obstruction" not in click(button)
        evaluate("document.querySelectorAll('img')[1].remove()")
        evaluate("icon.src='about:blank/photo.png'")
        assert "obstruction" not in click(button)
        evaluate("icon.src='about:blank/ic_close.png'")
        assert click(click(button)["obstruction"]["ref"])["status"] == "ok"
        assert evaluate("!document.getElementById('icon') && document.querySelector('button').textContent==='Open'")

        # Use the same isolated Chrome document to exercise the DOM-first path without a web server.
        monkeypatch.setattr(dom_view, "eligible", lambda tab, frame: True)
        evaluate("""document.body.innerHTML = `
            <div style="position:fixed;inset:0">
              <div id="widget" class="icon-close" style="position:absolute;right:5px;top:5px;
                   width:32px;height:32px;cursor:pointer" onclick="this.remove()"></div>
              <div style="cursor:pointer" onclick="this.remove()">Expand</div>
              <img alt="Photo" style="cursor:pointer" src="about:blank/photo.png">
            </div>`""")
        snap = browser.perform({"kind": "snapshot"})["value"]
        assert "[e1] button 关闭" in snap["text"] and "[e2] button Expand" in snap["text"]
        assert "[i1] image Photo" in snap["text"]
        evaluate("widget.className='icon-download'")
        assert click("e1")["reason"] == "stale_ref"

        evaluate("""document.body.innerHTML = `
            <iframe title="Banner"></iframe><canvas aria-label="Graph"></canvas>
            <a href="about:blank" target="_blank">Details</a>
            <table><tr><th>Company</th><td>Example<ul><li>Tag</li></ul></td></tr></table>`""")
        snap = browser.perform({"kind": "snapshot"})["value"]
        assert browser._adapter._bound().refs._dom
        assert "Iframe Banner" in snap["text"] and "Canvas Graph [within=" in snap["text"]
        assert click("e1")["value"]["opensNewTab"]
        async def read_rows():
            return await browser._adapter._bound().snapshot(watch="records", query={"kind": "row"})

        rows = browser._computer.run_on_session(read_rows)
        assert rows["records"][0]["fields"] == ["Company", "Example Tag"]

        evaluate("""document.body.innerHTML = `
            <ul role="tree"><li role="treeitem"><a href="#details">Details</a></li></ul>`""")
        tree = browser.perform({"kind": "snapshot"})["value"]
        assert browser._adapter._bound().refs._dom and "link Details" in tree["text"]

        evaluate("""document.body.innerHTML = '<div id="panel"></div>';
            panel.attachShadow({mode:'open'}).innerHTML='<button>Before</button>'""")
        shadow = browser.perform({"kind": "snapshot"})["value"]
        assert browser._adapter._bound().refs._dom and "button Before" in shadow["text"]
        evaluate("panel.shadowRoot.firstChild.textContent='After'")
        refreshed = browser.perform({"kind": "snapshot"})["value"]
        assert "After" in refreshed["text"]
