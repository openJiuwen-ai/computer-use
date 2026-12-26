# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Opt-in Chromium tests. Test instrumentation never chooses an SDK route or triggers a click."""

import base64
from io import BytesIO

import pytest
from computer_use.browser import BrowserSession
from computer_use_browser.chrome import chrome_binary
from PIL import Image

CHOICE = {"kind": "click", "target": {"by": "intent", "within": "Palette", "query": "Ocean"}}
FIXTURE = """
document.body.innerHTML = `
    <button onclick="window.stray++">Ocean</button>
    <input aria-label="Draft">
    <canvas aria-label="Palette" width="200" height="80" style="position:absolute;left:20px;top:900px"></canvas>
    <div style="height:2000px"></div>`;
window.stray=0; window.hits=[];
const canvas=document.querySelector('canvas');
canvas.getContext('2d').fillStyle='navy';
canvas.getContext('2d').fillRect(0,0,200,80);
canvas.onclick=e=>window.hits.push([e.clientX,e.clientY,e.isTrusted]);
window.scrollTo(0,800)
"""


@pytest.fixture
def sdk():
    pytest.importorskip("playwright.async_api")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("requires Chrome or Chromium")
    with BrowserSession(headless=True) as session:
        assert session.perform({"kind": "snapshot"}, timeout_ms=30000)["status"] == "ok"
        script(session, FIXTURE)
        yield session


def script(sdk, body):
    return sdk._computer._executor.run(lambda: sdk._adapter._tab.page.evaluate("() => {" + body + "}"))


def request(sdk):
    result = sdk.perform(CHOICE)
    assert result["status"] == "needs_grounding" and result["coordinateSpace"] == "region_css"
    assert result["attempts"][0]["reason"] == "no_dom"
    assert result["attempts"][1]["route"] == "web"
    with Image.open(BytesIO(base64.b64decode(result["imageBase64"]))) as image:
        assert image.size == (200, 80) and image.convert("RGB").getpixel((50, 30)) == (0, 0, 128)
    return result, {"kind": "continue", "continuation": result["continuation"], "x": 50, "y": 30}


def test_scroll_and_same_action_recovery(sdk):
    before, resume = request(sdk)
    after = sdk.perform(resume, timeout_ms=90000)
    assert after["status"] == "ok", after
    assert after["attempts"][-1]["dispatch"] == "dispatched"
    assert before["actionId"] == after["actionId"] and before["remainingMs"] >= after["remainingMs"]
    assert sdk.perform(resume)["reason"] == "stale_continuation"
    assert sdk.perform({**CHOICE, "actionId": after["actionId"]})["reason"] == "duplicate_action"
    assert script(sdk, "return [window.stray,window.hits]") == [0, [[70, 130, True]]]
    assert sdk.perform({"kind": "snapshot"})["attempts"][0]["route"] == "dom"
    assert sdk._computer._controller.transport.session_identity is None


def test_respects_region_replacement_pixels_obstruction_and_scroll(sdk):
    cases = [
        ("document.querySelector('canvas').getContext('2d').clearRect(1,1,10,10)", "region_pixels_changed"),
        ("const c=document.querySelector('canvas'); c.replaceWith(c.cloneNode())", "region_changed"),
        ("window.scrollBy(0,1)", "page_changed"),
        (
            """const d=document.createElement('div'); document.body.appendChild(d);
         d.style='position:fixed;inset:0;opacity:0'; d.onclick=()=>window.stray++;
         document.elementFromPoint=()=>document.querySelector('canvas')""",
            "point_obscured",
        ),
    ]
    for change, expected in cases:
        script(sdk, FIXTURE)
        _, resume = request(sdk)
        script(sdk, change)
        after = sdk.perform(resume)
        assert after.get("reason") == expected, after
        assert after["attempts"][-1]["dispatch"] == "notDispatched"
        assert script(sdk, "return [window.stray,window.hits]") == [0, []]
    script(sdk, FIXTURE)
    _, resume = request(sdk)
    assert sdk.perform({**resume, "x": 200})["reason"] == "invalid_point"
    assert sdk.perform(resume)["reason"] == "stale_continuation"


def test_structured_variant_and_bounds(sdk):
    assert sdk.perform({**CHOICE, "mode": "dom"})["reason"] == "no_dom"
    script(
        sdk,
        """document.body.innerHTML=`<button onclick="window.stray++">Ocean</button>
        <section aria-label="Palette"><button onclick="window.hits.push(1)">Ocean</button></section>`""",
    )
    result = sdk.perform(CHOICE)
    assert result["status"] == "ok" and len(result["attempts"]) == 1
    assert "imageBase64" not in result and result["attempts"][0]["route"] == "dom"
    assert script(sdk, "return [window.stray,window.hits]") == [0, [1]]
    script(sdk, "document.querySelector('section button').disabled=true")
    assert sdk.perform(CHOICE)["reason"] == "target_disabled"
    script(sdk, "const s=document.querySelector('section'); s.appendChild(s.firstChild.cloneNode(true))")
    assert sdk.perform(CHOICE)["reason"] == "target_not_unique"
    script(sdk, "document.querySelector('section').remove()")
    assert sdk.perform(CHOICE)["reason"] == "region_not_found"


def test_region_does_not_widen_to_an_unrelated_canvas_or_private_field(sdk):
    script(
        sdk,
        """document.body.innerHTML=`<section aria-label="Palette"><button>Other</button></section>
        <canvas title="Palette"></canvas><input type="tel" autocomplete="tel">`""",
    )
    assert sdk.perform(CHOICE).get("reason") == "no_canvas"
    phone = {"kind": "type", "text": "demo", "target": {"by": "selector", "query": "input"}}
    assert sdk.perform(phone).get("reason") == "requires_user_input"
    assert script(sdk, "return document.querySelector('input').value") == ""


def test_opacity_and_unsupported_scope(sdk):
    script(sdk, "document.querySelector('canvas').style.opacity=0")
    assert sdk.perform(CHOICE).get("reason") == "target_not_visible"
    for target in (CHOICE["target"], {"by": "text", "within": "Palette", "query": "Ocean"}):
        drag = {"kind": "drag", "target": {"by": "text", "query": "nothing"}, "to": target}
        assert sdk.perform(drag).get("reason") == "invalid_target"


def test_prepare_offscreen_then_keep_the_prepared_view(sdk):
    script(sdk, "scrollTo(0,0);document.querySelector('canvas').style.top='1400px'")
    before, resume = request(sdk)
    assert before["attempts"][-1]["preparation"] == "scroll"
    assert script(sdk, "return scrollY") > 0
    assert sdk.perform(resume)["status"] == "ok"
    assert script(sdk, "return window.hits.length") == 1


def test_scoped_web_continuation_cannot_become_an_unrelated_window_action(sdk):
    _, resume = request(sdk)
    for extra in ({"mode": "vision"}, {"target": {"by": "vision", "x": 40, "y": 40, "screenshotRef": "other"}}):
        assert sdk.perform({**resume, **extra})["reason"] == "conflicting_mode"
    assert script(sdk, "return window.hits.length") == 0
    script(sdk, "location.reload()")
    assert sdk.perform(resume)["status"] != "ok"


def test_user_handoff_revokes_grounding_and_rechecks_live_document(sdk):
    import threading

    script(sdk, "document.querySelector('input').value='original'")
    before, old = request(sdk)
    handoff = sdk.pause(target_id=before["targetId"], document_id=before["documentId"])
    assert handoff["status"] == "paused"
    for action in [old, CHOICE, {"kind": "snapshot"}, {"kind": "snapshot", "mode": "vision"}]:
        denied = sdk.perform(action)
        assert denied["reason"] == "session_paused" and not denied["attempts"]
        assert handoff["ticket"] not in str(denied)

    class TicketSubclass(str):
        pass

    assert sdk.resume(TicketSubclass(handoff["ticket"]))["reason"] == "invalid_handoff"
    assert sdk.resume("different")["reason"] == "invalid_handoff"
    assert sdk.pause(target_id="other", document_id="other")["reason"] == "session_paused"
    event = threading.Event()
    event.set()
    assert sdk.resume(handoff["ticket"], cancel=event)["status"] == "cancelled"
    assert sdk.perform(CHOICE)["reason"] == "session_paused"
    script(sdk, "document.querySelector('input').value+='-edited'")
    after = sdk.resume(handoff["ticket"])
    assert after["status"] == "ok" and after["targetId"] == before["targetId"]
    assert after["value"]["documentId"] == before["documentId"]
    assert sdk.resume(handoff["ticket"])["reason"] == "invalid_handoff"
    assert sdk.perform(old)["reason"] == "stale_continuation"
    assert script(sdk, "return [document.querySelector('input').value, window.hits]") == ["original-edited", []]
    request(sdk)


def test_user_handoff_never_reopens_a_page_or_releases_on_reload(sdk):
    observed = sdk.perform({"kind": "snapshot"})
    ticket = sdk.pause(target_id=observed["targetId"], document_id=observed["value"]["documentId"])["ticket"]
    sdk._computer._executor.run(lambda: sdk._adapter._tab.page.reload())
    result = sdk.resume(ticket)
    assert result["reason"] == "document_changed" and "value" not in result
    assert sdk.perform(CHOICE)["reason"] == "session_paused"
    sdk.close()
    assert sdk.resume(ticket)["reason"] == "session_closed"


def test_user_handoff_expiry_keeps_writes_blocked(sdk, monkeypatch):
    from computer_use.browser import session

    observed = sdk.perform({"kind": "snapshot"})
    now = session.monotonic()
    monkeypatch.setattr(session, "monotonic", lambda: now)
    ticket = sdk.pause(target_id=observed["targetId"], document_id=observed["value"]["documentId"], ttl_ms=5)["ticket"]
    now += 1
    assert sdk.resume(ticket)["reason"] == "handoff_expired"
    assert sdk.perform(CHOICE)["reason"] == "session_paused"


def test_user_handoff_rejects_wrong_initial_binding_without_consuming_the_action(sdk):
    before, old = request(sdk)
    for target, document in [("other", before["documentId"]), (before["targetId"], "stale")]:
        rejected = sdk.pause(target_id=target, document_id=document)
        assert rejected == {"status": "blocked", "reason": "page_changed"}
    assert sdk.perform(old)["status"] == "ok"
    assert script(sdk, "return window.hits") == [[70, 130, True]]
