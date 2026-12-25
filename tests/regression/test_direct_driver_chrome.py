# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Direct backend integration: independent local browser, service and profile."""

import asyncio
import builtins
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from computer_use.browser import BrowserSession
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.chrome import chrome_binary

HTML = b"""<!doctype html><title>Draft</title>
<input aria-label="Message" value="old"><input type=password value="fake-secret">
<button disabled>Unavailable</button><button aria-disabled="true">Blocked</button>
<button onclick="result.textContent='stray'">Blue</button>
<section aria-label="Choice"><button onclick="result.textContent='chosen'">Blue</button></section>
<div style="position:relative"><button id="covered">Details</button>
<i style="position:absolute;inset:0;opacity:0"></i></div>
<canvas aria-label="Palette" width="200" height="40"></canvas>
<output id="result">None</output>
<script>
const canvas=document.querySelector("canvas"), ctx=canvas.getContext("2d");
ctx.fillStyle='navy'; ctx.fillRect(0,0,100,40); ctx.fillStyle='red'; ctx.fillRect(100,0,100,40);
let hits=0; canvas.onclick=e=>result.textContent=(e.offsetX<100?"Blue":"Red")+ ++hits;
document.elementFromPoint = () => document.querySelector('#covered');
</script>"""
DRAFT = {"by": "role", "role": "textbox", "name": "Message"}
RESULT = {"by": "selector", "query": "#result"}
CHOICE = {"by": "intent", "within": "Palette", "query": "Blue"}


class _Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(HTML)))
        self.end_headers()
        self.wfile.write(HTML)


@pytest.fixture
def local_url(monkeypatch):
    pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("requires local Chrome or Chromium")
    original = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name.split(".")[0] == "playwright":
            pytest.fail("The direct backend attempted to import Playwright")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    with ThreadingHTTPServer(("127.0.0.1", 0), _Fixture) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            worker.join()


def test_structured_canvas_structured_in_one_actor(local_url, browser_executable):
    with BrowserSession(headless=True, backend="cdp", executable=browser_executable) as sdk:

        def call(kind, **fields):
            return sdk.perform({"kind": kind, **fields}, timeout_ms=30000)

        nav = call("navigate", url=local_url)
        assert nav["status"] == "ok", nav
        first = call("snapshot")["value"]
        assert "fake-secret" not in first["text"]
        ref = re.search(r"\[(e\d+)\] textbox Message", first["text"])[1]
        target = {"by": "ref", "ref": ref, "snapshotId": first["snapshotId"]}
        assert call("type", target=target, text="For Lin")["status"] == "ok"
        assert call("waitFor", target=DRAFT)["value"]["value"] == "For Lin"
        assert call("click", target={"by": "text", "query": "Blue"})["reason"] == "target_not_unique"
        for name in ("Blocked", "Unavailable"):
            disabled = call("click", target={"by": "text", "query": name})
            assert disabled["reason"] == "target_disabled"
            assert disabled["attempts"][-1]["dispatch"] == "notDispatched"
        assert call("click", target={"by": "selector", "query": "#covered"})["reason"] == "target_obscured"
        assert call("click", target={**CHOICE, "within": "Choice"})["status"] == "ok"
        assert call("locate", target=RESULT)["value"]["text"] == "chosen"
        before = call("click", target=CHOICE)
        assert before["status"] == "needs_grounding" and before["coordinateSpace"] == "region_css", before
        assert before["attempts"][0]["dispatch"] == "notDispatched"
        after = call("continue", continuation=before["continuation"], x=50, y=10)
        assert after["status"] == "ok", after
        assert after["actionId"] == before["actionId"] and after["remainingMs"] <= before["remainingMs"]
        assert after["attempts"][-1]["cleanup"] == "complete"
        assert call("continue", continuation=before["continuation"], x=50, y=10)["reason"] == "stale_continuation"
        assert call("locate", target=RESULT)["value"]["text"] == "Blue1"
        assert call("locate", target=DRAFT)["value"]["value"] == "For Lin"
        assert call("snapshot")["value"]["documentId"] == first["documentId"]
        assert call("type", target=target, text="stale")["reason"] == "stale_ref"
        assert sdk._computer._controller.transport.session_identity is None


def test_target_ownership_document_and_cancellation(local_url):
    async def exercise():
        owner, borrowed = DirectDriver(), DirectDriver()

        async def call(kind, **fields):
            return await owner.perform({"kind": kind, **fields}, 8000)

        await owner.start(headless=True)
        managed = owner._managed
        try:
            first = (await call("navigate", url=local_url))["value"]
            assert first["pid"] == managed.process.pid
            assert (await call("type", target=DRAFT, text="original"))["status"] == "ok"
            second = (await call("newPage", url=local_url))["value"]
            assert first["targetId"] != second["targetId"] and first["contextId"] == second["contextId"]
            assert len((await call("tabs"))["value"]) == 2
            wrong = await call("type", target=DRAFT, text="foreign", targetId=first["targetId"])
            assert wrong["reason"] == "target_changed" and wrong["dispatch"] == "notDispatched"
            port = Path(managed._profile.name, "DevToolsActivePort").read_text().splitlines()[0]
            await borrowed.start(headless=True, endpoint=f"http://127.0.0.1:{port}", target_id=second["targetId"])
            assert (await borrowed.identity())["targetId"] == second["targetId"]
            assert (await borrowed.perform({"kind": "closePage"}, 4000))["reason"] == "no_owned_return_page"
            await borrowed.close()
            assert (await call("locate", target=DRAFT))["value"]["value"] == "old"
            assert (await call("switch", targetId=first["targetId"]))["status"] == "ok"

            def cancel():
                raise asyncio.CancelledError

            stopped = await owner.perform({"kind": "type", "target": DRAFT, "text": "wrong"}, 6000, checkpoint=cancel)
            assert stopped["reason"] == "cancelled" and stopped["dispatch"] == "notDispatched"
            assert (await call("locate", target=DRAFT))["value"]["value"] == "original"
            assert (await call("switch", targetId=second["targetId"]))["status"] == "ok"
            assert (await call("closePage"))["value"]["targetId"] == first["targetId"]
            assert (await call("navigate", url=local_url))["value"]["documentId"] != first["documentId"]
            stale = await call("type", target=DRAFT, text="wrong", documentId=first["documentId"])
            assert stale["reason"] == "document_changed" and stale["dispatch"] == "notDispatched"
            missing = {"kind": "waitFor", "target": {"by": "text", "query": "Never"}}
            timed = await owner.perform(missing, 120)
            assert timed["reason"] == "actionability_timeout" and timed["dispatch"] == "notDispatched"
            assert (await call("locate", target=DRAFT))["value"]["value"] == "old"
            await owner._browser.close()
            assert (await call("snapshot"))["reason"] == "session_lost"
        finally:
            await borrowed.close()
            await owner.close()
        assert managed.process.returncode is not None and not Path(managed._profile.name).exists()

    asyncio.run(exercise())


def test_ax_owned_outside_button_cannot_escape_named_region(local_url):
    async def exercise():
        driver = DirectDriver()
        await driver.start(headless=True)
        try:
            session = driver._tab.session
            # An aria-owns edge changes AX ancestry but not the actual subtree.
            await session.send(
                "Runtime.evaluate",
                {
                    "expression": """
                document.body.innerHTML = `
                <section aria-label="Palette" aria-owns="outside"></section>
                <button id="outside" onclick="out.textContent='wrong'">Blue</button>
                <output id="out">untouched</output>`;
            """
                },
            )
            result = await driver.perform({"kind": "click", "target": CHOICE}, 5000)
            assert result["dispatch"] == "notDispatched", result
            assert result["reason"] == "target_outside_region"
            output = await driver.perform({"kind": "locate", "target": {"by": "selector", "query": "#out"}}, 4000)
            assert output["value"]["text"] == "untouched"
        finally:
            await driver.close()

    asyncio.run(exercise())


def test_disclosure_guard_uses_node_and_panel_state_across_snapshots(local_url, monkeypatch):
    html = b"""<!doctype html><title>Disclosures</title>
    <div><a id="still" href="javascript:;" data-role="collapsible"
            onclick="counter.textContent+='x'">Unchanged</a></div><section hidden>Closed</section>
    <div><a id="toggle" href="javascript:void(0)" aria-expanded="false" aria-controls="panel"
            onclick="panel.hidden=!panel.hidden;this.ariaExpanded=String(!panel.hidden)">Toggle</a></div>
    <section id="panel" hidden>Gift boxed</section>
    <output id="counter">Count</output>"""
    monkeypatch.setitem(globals(), "HTML", html)
    with BrowserSession(headless=True, backend="cdp") as sdk:

        def call(kind, **fields):
            return sdk.perform({"kind": kind, **fields}, timeout_ms=30000)

        assert call("navigate", url=local_url)["status"] == "ok"
        assert call("click", target={"by": "selector", "query": "#still"})["status"] == "ok"
        view = call("snapshot")["value"]
        ref = re.search(r"\[(e\d+)\] link Unchanged", view["text"])[1]
        refused = call("click", target={"by": "ref", "ref": ref, "snapshotId": view["snapshotId"]})
        assert refused["reason"] == "no_progress"
        assert [item["dispatch"] for item in refused["attempts"]] == ["notDispatched"]
        assert call("locate", target={"by": "selector", "query": "#counter"})["value"]["text"] == "Countx"
        for visible in (True, False):
            assert call("click", target={"by": "role", "role": "link", "name": "Toggle"})["status"] == "ok"
            assert ("Gift boxed" in call("snapshot")["value"]["text"]) == visible
