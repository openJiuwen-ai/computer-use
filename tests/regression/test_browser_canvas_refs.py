# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Unlabelled canvases must stay distinct without relying on an invented accessible name."""

import re

import pytest
from computer_use.browser import BrowserSession
from computer_use_browser.chrome import chrome_binary

_SETUP = """
document.body.innerHTML = `
<button onclick="window.hits.push('stray')">Green</button>
<div>Swatch A</div><canvas width="160" height="80"></canvas>
<div>Swatch B</div><canvas width="160" height="80"></canvas>
<span id="name">Swatch C</span><canvas width="160" height="80" aria-labelledby="name"></canvas>
<canvas hidden></canvas><canvas aria-hidden="true"></canvas>
`;
window.hits = [];
Array.from(document.querySelectorAll('canvas')).forEach((canvas,i)=>{
    canvas.getContext("2d").fillRect(0,0,40,40);
    canvas.onclick=e=>window.hits.push([i,e.offsetX,e.offsetY,e.isTrusted]);
});
"""


def _script(sdk, expression):
    async def run():
        result = await sdk._adapter._tab.session.send(
            "Runtime.evaluate", {"expression": expression, "returnByValue": True}
        )
        assert "exceptionDetails" not in result
        return result["result"].get("value")

    return sdk._computer._executor.run(run)


@pytest.fixture(params=["cdp", "playwright"])
def sdk(request):
    if request.param == "playwright":
        pytest.importorskip("playwright.async_api")
    else:
        pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("requires Chrome or Chromium")
    with BrowserSession(headless=True, backend=request.param) as session:
        assert session.perform({"kind": "snapshot"}, timeout_ms=30000)["status"] == "ok"
        _script(session, _SETUP)
        yield session


def _canvases(sdk):
    text = sdk.perform({"kind": "snapshot"})["value"]["text"]
    refs = re.findall(r"\[within=(canvas-[a-f0-9]+)\]", text)
    assert "Canvas Swatch C" in text and len(refs) == len(set(refs)) == 3, text
    return refs


def _request(sdk, ref):
    return sdk.perform({"kind": "click", "target": {"by": "intent", "within": ref, "query": "Green"}})


def test_canvas_ref_is_scoped_and_snapshot_bound(sdk):
    old = _canvases(sdk)
    refs = _canvases(sdk)
    assert _request(sdk, old[1])["reason"] == "stale_ref"
    for idx in (1, 2):
        first = _request(sdk, refs[idx])
        assert first["status"] == "needs_grounding" and first["attempts"][0]["reason"] == "no_dom", first
        assert first["attempts"][0]["dispatch"] == "notDispatched"
        last = sdk.perform({"kind": "continue", "continuation": first["continuation"], "x": 20, "y": 20})
        assert last["actionId"] == first["actionId"] and last["status"] == "ok", last
    assert _script(sdk, "window.hits") == [[1, 20, 20, True], [2, 20, 20, True]]
    text = sdk.perform({"kind": "snapshot"})["value"]["text"]
    marked = [line for line in text.splitlines() if "[last-canvas-input]" in line]
    assert len(marked) == 1 and "Canvas Swatch C" in marked[0]
    assert _request(sdk, refs[2])["reason"] == "stale_ref"
    _script(sdk, "const c=document.querySelectorAll('canvas')[2]; c.replaceWith(c.cloneNode())")
    assert "[last-canvas-input]" not in sdk.perform({"kind": "snapshot"})["value"]["text"]


def test_canvas_ref_refuses_renaming_replacement_and_overlay(sdk):
    refs = _canvases(sdk)
    _script(sdk, "document.querySelector('#name').textContent='Swatch D'")
    assert _request(sdk, refs[2])["reason"] == "stale_ref"
    _script(sdk, "const a=document.querySelector('canvas');a.replaceWith(a.cloneNode())")
    assert _request(sdk, refs[0])["reason"] == "stale_ref"
    first = _request(sdk, refs[1])
    _script(
        sdk,
        """const d=document.createElement('div'); d.style='position:fixed;inset:0;opacity:0';
                    d.onclick=()=>hits.push('overlay'); document.body.appendChild(d);""",
    )
    last = sdk.perform({"kind": "continue", "continuation": first["continuation"], "x": 20, "y": 20})
    assert last["reason"] == "point_obscured" and last["attempts"][-1]["dispatch"] == "notDispatched", last
    assert _script(sdk, "window.hits") == []
    assert "[last-canvas-input]" not in sdk.perform({"kind": "snapshot"})["value"]["text"]


def test_canvas_semantic_roles_and_anonymous_parent_replacement(sdk):
    _script(
        sdk,
        """
        document.body.innerHTML = `
            <section><canvas width="100" height="70"></canvas></section>
            <section></section>
            <canvas role="application" aria-label="Map" width="100" height="70"></canvas>
            <canvas role="img" aria-label="Photo" width="100" height="70"></canvas>
            <div role="application" aria-label="App">Other</div>`;
        document.querySelector("canvas").onclick=()=>hits.push("chart");
        document.body.onclick=e=>hits.push(e.target.getAttribute("aria-label"));
    """,
    )
    text = sdk.perform({"kind": "snapshot"})["value"]["text"]
    refs = re.findall(r"\[within=(canvas-[a-f0-9]+)\]", text)
    assert len(refs) == 3 and "Canvas Map" in text and "Canvas Photo" in text, text
    assert "application App" in text
    _script(sdk, "document.querySelectorAll('section')[1].append(document.querySelector('canvas'))")
    assert _request(sdk, refs[0])["reason"] == "stale_ref"
    for name in ("Map", "Photo"):
        result = _request(sdk, name)
        assert result["status"] == "needs_grounding", result
        last = sdk.perform({"kind": "continue", "continuation": result["continuation"], "x": 20, "y": 20})
        assert last["status"] == "ok"
    assert _request(sdk, "App")["status"] == "error"
    assert _script(sdk, "window.hits") == ["Map", "Photo"]
