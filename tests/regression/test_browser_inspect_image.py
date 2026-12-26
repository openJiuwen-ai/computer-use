# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read a photo by its AX reference without granting input or exposing the whole page."""

import base64
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from threading import Event, Thread, Timer

import pytest
from computer_use.browser import BrowserSession
from computer_use_browser.chrome import chrome_binary
from PIL import Image


def _eval(session, expression):
    async def run():
        result = await session._adapter._tab.session.send(
            "Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True}
        )
        return result["result"].get("value")

    return session._computer._executor.run(run)


@pytest.fixture(params=["cdp", "playwright"])
def page(request):
    if request.param == "playwright":
        pytest.importorskip("playwright.async_api")
    else:
        pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("requires Chrome")
    with BrowserSession(headless=True, backend=request.param) as sdk:
        assert sdk.perform({"kind": "snapshot"}, timeout_ms=30000)["status"] == "ok"
        _eval(
            sdk,
            """(async () => {
            document.body.innerHTML = '<button>More</button><div style="height:1500px"></div>' +
                '<img id="photo" alt="gift" width="120" height="90"><button>Next</button>';
            window.hits = 0;
            document.addEventListener("click", () => window.hits++);
            const c = document.createElement("canvas");
            const ctx = c.getContext("2d");
            ctx.fillStyle = "red";
            ctx.fillRect(0,0,c.width,c.height);
            photo.src = c.toDataURL();
            await photo.decode();
        })()""",
        )
        view = sdk.perform({"kind": "snapshot"})["value"]
        ref = re.search(r"\[(i\d+)\] image gift", view["text"])
        assert ref and "[e2] button Next" in view["text"]
        yield (
            sdk,
            {
                "kind": "inspectImage",
                "targetId": view["targetId"],
                "documentId": view["documentId"],
                "target": {"by": "ref", "ref": ref[1], "snapshotId": view["snapshotId"]},
            },
        )


def test_image_is_read_only_not_a_pixel_authority(page):
    sdk, request = page
    result = sdk.perform(request)
    assert result["status"] == "ok" and result["attempts"][-1]["dispatch"] == "notDispatched", result.get("reason")
    assert result["imageSize"] == {"width": 120, "height": 90}
    assert "continuation" not in result and "screenshotRef" not in result
    with Image.open(BytesIO(base64.b64decode(result["imageBase64"]))) as image:
        assert image.size == (120, 90)
        assert image.getpixel((60, 45))[:3] == (255, 0, 0)
    assert sdk.perform({**request, "kind": "click"})["reason"] == "invalid_target"
    assert sdk.perform({**request, "target": {**request["target"], "ref": "e1"}})["reason"] == "invalid_target"
    assert sdk.perform({**request, "documentId": "different"})["reason"] == "document_changed"
    assert sdk.perform({"kind": "snapshot"})["status"] == "ok"
    assert sdk.perform(request)["reason"] == "stale_ref"
    assert _eval(sdk, "window.hits") == 0


def test_image_rejects_obscured_or_changed_target(page):
    sdk, request = page
    _eval(
        sdk,
        """document.body.insertAdjacentHTML('beforeend',
        '<div id="mask" style="position:fixed;inset:0;background:blue"></div>')""",
    )
    denied = sdk.perform(request)
    assert denied.get("reason") == "image_obscured" and "imageBase64" not in denied
    _eval(sdk, "mask.remove();photo.alt='different'")
    assert sdk.perform(request)["reason"] == "stale_ref"
    assert _eval(sdk, "window.hits") == 0


def test_sticky_header_is_removed_from_observation(page):
    sdk, request = page
    _eval(
        sdk,
        """photo.style.cssText = 'position:fixed;left:0;top:0';
        document.body.insertAdjacentHTML('beforeend',
        '<div style="position:fixed;left:0;top:0;right:0;height:25px;background:blue"></div>')""",
    )
    result = sdk.perform(request)
    assert result["status"] == "ok" and result["clipped"]
    with Image.open(BytesIO(base64.b64decode(result["imageBase64"]))) as image:
        assert image.width == 120 and 60 <= image.height <= 65
        assert image.getpixel((60, 0))[:3] == (255, 0, 0)


def test_same_node_and_alt_do_not_authorize_a_replaced_carousel_photo(page):
    sdk, request = page
    _eval(
        sdk,
        """(async () => {
        photo.src = document.createElement("canvas").toDataURL();
        await photo.decode();
    })()""",
    )
    result = sdk.perform(request)
    assert result.get("reason") == "stale_ref" and "imageBase64" not in result


def test_wait_for_lazy_placeholder_to_change_into_photo(page):
    sdk, request = page
    _eval(
        sdk,
        """(async () => {
        const red = photo.src;
        const blank = document.createElement("canvas");
        blank.width = blank.height = 1;
        photo.src = blank.toDataURL();
        await photo.decode();
        window.addEventListener("scroll", () => setTimeout(() => {photo.src = red;}, 500), {once:true});
    })()""",
    )
    view = sdk.perform({"kind": "snapshot"})["value"]
    request["target"]["snapshotId"] = view["snapshotId"]
    result = sdk.perform(request)
    assert result["status"] == "ok", result.get("reason")
    with Image.open(BytesIO(base64.b64decode(result["imageBase64"]))) as image:
        assert image.getpixel((60, 45))[:3] == (255, 0, 0)


def test_visible_mask_that_ignores_mouse_input_still_obscures_photo(page):
    sdk, request = page
    _eval(
        sdk,
        """document.body.insertAdjacentHTML('beforeend',
        '<div style="position:fixed;inset:0;background:blue;pointer-events:none"></div>')""",
    )
    result = sdk.perform(request)
    assert result.get("reason") == "image_obscured" and "imageBase64" not in result


def test_a_carousel_edge_is_not_a_usable_photo(page):
    sdk, request = page
    _eval(sdk, """photo.style.cssText = "position:fixed;left:-110px;top:0" """)
    result = sdk.perform(request)
    assert result.get("reason") == "image_outside_viewport" and "imageBase64" not in result


def test_thumbnail_read_excludes_clipped_side_of_parent(page):
    sdk, request = page
    _eval(sdk, """(() => {
      const box = document.createElement('div');
      box.style.cssText = "width:109px;height:90px;overflow:hidden";
      photo.before(box);
      box.append(photo);
    })()""")
    result = sdk.perform(request)
    assert result["status"] == "ok" and result["clipped"]
    assert result["imageSize"] == {"width": 109, "height": 90}
    assert result["attempts"][-1]["dispatch"] == "notDispatched"


@pytest.fixture
def pending_photo(page):
    sdk, _ = page
    release = Event()
    entered = Event()
    payload = BytesIO()
    Image.new("RGB", (120, 90), "red").save(payload, format="PNG")

    class Source(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                body = b'<div style="height:1800px"></div>'
                body += b'<img id="item" alt="Gift" src="/photo" width="120" height="90">'
                kind = "text/html"
            elif self.path == "/photo":
                entered.set()
                if not release.wait(15):
                    return
                body, kind = payload.getvalue(), "image/png"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Source) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/"
            assert sdk.perform({"kind": "navigate", "url": url})["status"] == "ok"
            assert entered.wait(5)
            snap = sdk.perform({"kind": "snapshot"})["value"]
            ref = re.search(r"\[(i\d+)\] image Gift", snap["text"])[1]
            target = {"by": "ref", "snapshotId": snap["snapshotId"], "ref": ref}
            yield sdk, {"kind": "inspectImage", "target": target}, release
        finally:
            release.set()
            server.shutdown()
            thread.join()


def test_normal_image_can_still_be_downloading_after_two_seconds(pending_photo):
    sdk, request, release = pending_photo
    timer = Timer(2.6, release.set)
    timer.start()
    try:
        result = sdk.perform(request)
    finally:
        timer.cancel()
        timer.join()
    assert result["status"] == "ok", result.get("reason")
    assert result["attempts"][-1]["dispatch"] == "notDispatched"
    with Image.open(BytesIO(base64.b64decode(result["imageBase64"]))) as image:
        assert image.getpixel((60, 45))[:3] == (255, 0, 0)


def test_pending_image_cannot_follow_changed_source_on_scroll(pending_photo):
    sdk, request, _ = pending_photo
    _eval(sdk, """window.addEventListener('scroll', () => {
        item.src = document.createElement("canvas").toDataURL();
    }, {once:true})""")
    result = sdk.perform(request)
    assert result.get("reason") == "image_changed" and "imageBase64" not in result


def test_pending_image_does_not_extend_the_callers_deadline(pending_photo):
    sdk, request, _ = pending_photo
    result = sdk.perform(request, timeout_ms=500)
    assert result["status"] != "ok" and "imageBase64" not in result
    assert result["reason"] in {"timeout", "actionability_timeout", "budget_exhausted"}
    assert all(item["dispatch"] == "notDispatched" for item in result["attempts"])


def test_pending_image_can_be_cancelled(pending_photo):
    sdk, request, _ = pending_photo
    cancelled = Event()
    timer = Timer(0.5, cancelled.set)
    timer.start()
    try:
        result = sdk.perform(request, cancel=cancelled)
    finally:
        timer.cancel()
        timer.join()
    assert result["status"] == "cancelled" and "imageBase64" not in result
    assert all(item["dispatch"] == "notDispatched" for item in result["attempts"])
