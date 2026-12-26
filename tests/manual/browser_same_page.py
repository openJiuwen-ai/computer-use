# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Headed desktop integration probe. Run on a dedicated, unlocked test desktop.

The SDK alone types the draft and requests the click. A separate Playwright
connection observes the fixture, moves focus to decoys and reloads the page.
Color segmentation replaces model grounding for this technical test only.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import platform
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from pathlib import Path

from computer_use.browser import BrowserSession
from computer_use_browser.chrome import chrome_binary
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


@contextmanager
def site():
    content = Path(__file__).with_name("browser_gift.html").read_bytes()

    class GiftPage(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/gift":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), GiftPage) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/gift"
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def chrome(executable):
    with tempfile.TemporaryDirectory(prefix="cua-browser-test-") as profile:
        args = [
            chrome_binary(executable), f"--user-data-dir={profile}",
            "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
            "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
            "--window-size=1100,820", "about:blank",
        ]
        process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = Path(profile) / "DevToolsActivePort"
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline and process.poll() is None:
                if port_file.is_file():
                    lines = port_file.read_text(encoding="ascii").splitlines()
                    if len(lines) == 2 and lines[0].isdigit() and lines[1].startswith("/devtools/browser/"):
                        yield f"ws://127.0.0.1:{lines[0]}{lines[1]}", process.pid
                        return
                time.sleep(.05)
            raise RuntimeError("The private test Chrome did not start")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(5)


def digest(value):
    return hashlib.sha256(str(value).encode()).hexdigest()[:16]


def observe(page):
    devtools = page.context.new_cdp_session(page)
    try:
        info = devtools.send("Target.getTargetInfo")["targetInfo"]
        window = devtools.send("Browser.getWindowForTarget")["windowId"]
        loader = devtools.send("Page.getFrameTree")["frameTree"]["frame"]["loaderId"]
    finally:
        devtools.detach()
    data = page.evaluate("""() => ({
        marker: window.__probe.marker, hits: window.__probe.hits, color: window.__probe.color,
        draft: document.querySelector('#draft').value, result: document.querySelector('#result').textContent,
        shared: document.querySelector('#shared').textContent,
        focused: document.hasFocus(), visible: document.visibilityState === 'visible',
        events: window.__events, scroll: [scrollX, scrollY], historyLength: history.length
    })""")
    return {
        **data, "window": window, "target": digest(info["targetId"]), "context": digest(info["browserContextId"]),
        "document": digest(loader), "title": digest(info["title"]), "url": digest(info["url"]),
    }


def track(page):
    page.wait_for_function("!!window.__probe")
    page.evaluate("""() => {
        window.__events = [];
        for (const key of ['pointerdown', 'click']) {
            document.addEventListener(key, e => window.__events.push(
                {event:key, trusted:e.isTrusted, element:e.target.id}), true);
        }
    }""")


def focus(page):
    page.bring_to_front()
    page.wait_for_function("document.hasFocus() && document.visibilityState === 'visible'", timeout=5000)


def center(png, color=(24, 77, 154)):
    image = Image.open(io.BytesIO(png)).convert("RGB")
    masks = [
        band.point(lambda pixel, ref=ref: 255 if abs(pixel - ref) <= 20 else 0)
        for band, ref in zip(image.split(), color, strict=True)
    ]
    mask = ImageChops.multiply(ImageChops.multiply(masks[0], masks[1]), masks[2])
    rect = mask.getbbox()
    require(rect is not None, "No matching swatch in SDK image")
    left, top, right, bottom = rect
    area = (right - left) * (bottom - top)
    require(area >= 500 and mask.histogram()[255] >= .70 * area, "Ambiguous swatch; refusing to click")
    x, y = (left + right) // 2, (top + bottom) // 2
    require(mask.getpixel((x, y)) == 255, "No matching center pixel")
    return x, y


def summary(receipt):
    # Never persist CDP addresses, bearer continuations, model input or unrelated window details.
    fields = (
        "status", "reason", "dispatch", "route", "kind", "elapsedMs", "remainingMs", "cleanup",
        "trigger", "mechanism", "phase", "observation", "confirmation",
    )
    result = {key: receipt[key] for key in fields if key in receipt and isinstance(receipt[key], (str, int, float))}
    if "actionId" in receipt:
        result["action"] = digest(receipt["actionId"])
    if "attempts" in receipt:
        result["attempts"] = [summary(item) for item in receipt["attempts"]]
    return result


def identity(state):
    keys = ("target", "window", "context", "document", "marker", "draft", "scroll", "historyLength")
    return tuple(state[k] for k in keys)


def create_decoy(main, target_manager, new_window):
    with main.context.expect_page(timeout=8000) as opened:
        created = target_manager.send("Target.createTarget", {"url": main.url, "newWindow": new_window})
    other = opened.value
    track(other)
    focus(other)
    original = observe(main)
    decoy = observe(other)
    require(decoy["target"] == digest(created["targetId"]) != original["target"], "Unexpected new tab")
    require((decoy["window"] != original["window"]) == new_window, "The required window topology was not created")
    for key in ("context", "title", "url", "shared"):
        require(original[key] == decoy[key], f"Different {key} in decoy")
    require(not original["focused"] and decoy["focused"], "Decoy never acquired focus")
    require(not decoy["draft"] and decoy["marker"] != original["marker"], "Invalid decoy document")
    return other


def exercise(session, page, manager, output, report):
    def perform(label, **action):
        receipt = session.perform(action, timeout_ms=30000)
        report["receipts"][label] = summary(receipt)
        return receipt

    def prepare(label):
        request = perform(label + "_request", kind="click", target={"by": "role", "role": "button", "name": "深蓝色"})
        require(request["status"] == "needs_grounding", f"{label}: no native grounding request")
        png = base64.b64decode(request["imageBase64"], validate=True)
        (output / f"{label}-sdk-window.png").write_bytes(png)
        x, y = center(png)
        return {"kind": "continue", "continuation": request["continuation"], "x": x, "y": y}

    draft = {"by": "selector", "query": "#draft"}
    typed = perform("fill", kind="type", target=draft, text="For Lin")
    require(typed["status"] == "ok", "Structured fill failed")
    before = report["before"] = observe(page)
    require(before["draft"] == "For Lin" and not before["hits"], "Initial draft or Canvas state incorrect")
    require(not page.get_by_role("button", name="深蓝色", exact=True).count(), "Expected a Canvas-only target")

    for name, new_window in (("tab", False), ("window", True)):
        focus(page)
        point = prepare(name)
        decoy = create_decoy(page, manager, new_window)
        case = report[name] = {"before": observe(page), "decoyBefore": observe(decoy)}
        refused = perform(name + "_continue", **point)
        page.wait_for_timeout(250)
        case.update(after=observe(page), decoyAfter=observe(decoy))
        require(refused["status"] == "blocked", f"{name}: expected refusal")
        require(not case["after"]["hits"] and not case["after"]["events"], "Unexpected original input")
        require(not case["decoyAfter"]["hits"] and not case["decoyAfter"]["events"], "Unexpected decoy input")
        require(identity(before) == identity(case["after"]), "Original page changed")
        require(identity(case["decoyBefore"]) == identity(case["decoyAfter"]), "Decoy page changed")
        require(case["decoyAfter"]["focused"], "Guard stole focus")
        decoy.close()

    focus(page)
    point = prepare("original")
    result = perform("original_continue", **point)
    require(result["status"] == "ok", "Original native click failed")
    page.wait_for_function("window.__probe.hits > 0", timeout=3000)
    field = perform("read_draft", kind="locate", target=draft)
    color = perform("read_result", kind="locate", target={"by": "selector", "query": "#result"})
    after = report["after"] = observe(page)
    page.screenshot(path=output / "original-after.png")
    require(identity(before) == identity(after), "The original page or draft was replaced")
    require(after["hits"] == 1 and after["color"] == "navy", "Missing or repeated Canvas click")
    require([e for e in after["events"] if e["event"] == "click"] == [
        {"event": "click", "trusted": True, "element": "palette"}
    ], "Expected one trusted click on the Canvas")
    require(field["status"] == color["status"] == "ok", "Structured readback failed")
    report["readback"] = {"draft": field["value"]["value"], "color": color["value"]["text"]}
    require(report["readback"] == {"draft": "For Lin", "color": "深蓝色"}, "Incorrect DOM result")

    point = prepare("reload")
    page.reload()
    track(page)
    focus(page)
    refused = perform("reload_continue", **point)
    page.wait_for_timeout(250)
    fresh = report["reload"] = observe(page)
    require(refused["status"] == "blocked", "Old point survived reload")
    require(fresh["target"] == before["target"] and fresh["marker"] != before["marker"], "Invalid reload")
    require(fresh["document"] != before["document"] and not fresh["draft"], "Document was not replaced")
    require(not fresh["hits"] and not fresh["events"], "Reloaded page received stale input")


def compare(session, page, manager, output, report):
    """A scoped background web click, then a foreground native click in the very same tab."""
    def perform(label, **action):
        result = session.perform(action, timeout_ms=30000)
        report["receipts"][label] = summary(result)
        return result

    fill = perform("fill", kind="type", target={"by": "selector", "query": "#draft"}, text="For Lin")
    require(fill["status"] == "ok", "Structured fill failed")
    initial = report["before"] = observe(page)
    require(initial["draft"] == "For Lin" and not initial["hits"], "Unexpected initial state")
    for route, name, rgb, count in (("web", "珊瑚红", (212, 111, 89), 1), ("native", "深蓝色", (24, 77, 154), 2)):
        focus(page)
        target = ({"by": "intent", "within": "礼盒颜色画布", "query": name}
                  if route == "web" else {"by": "role", "role": "button", "name": name})
        request = perform(route + "_request", kind="click", target=target)
        require(request["status"] == "needs_grounding", "Grounding not requested")
        require(request["attempts"][-1]["route"] == route, "Wrong image domain")
        png = base64.b64decode(request["imageBase64"], validate=True)
        (output / f"{route}.png").write_bytes(png)
        x, y = center(png, rgb)
        resume = {"kind": "continue", "continuation": request["continuation"], "x": x, "y": y}
        if route == "web":
            decoy = create_decoy(page, manager, False)
            for tab in (page, decoy):
                tab.evaluate("""() => {
                    window.__changes = [];
                    document.addEventListener("visibilitychange", () => {
                        window.__changes.push(document.visibilityState);
                    });
                }""")
            report["background"] = observe(page)
        clicked = perform(route + "_continue", **resume)
        require(clicked["status"] == "ok", "Click failed")
        require(clicked["actionId"] == request["actionId"], "Unexpected new action")
        require(clicked["remainingMs"] <= request["remainingMs"], "New budget")
        require(clicked["attempts"][-1]["dispatch"] == "dispatched", "Missing dispatch")
        require(perform(route + "_replay", **resume).get("reason") == "stale_continuation", "Replay was possible")
        page.wait_for_timeout(350)
        state = report[route] = observe(page)
        require(identity(state) == identity(initial), "Unexpected document or draft change")
        require(state["hits"] == count and state["result"] == name, "Wrong option or event count")
        require(sum(e["event"] == "click" and e["trusted"] for e in state["events"]) == count, "Bad click events")
        if route == "web":
            other = report["decoy"] = observe(decoy)
            require(other["focused"] and not other["events"] and not other["hits"], "Decoy affected")
            # Chrome can report hasFocus() on both documents after protocol input.
            # Check visibility continuously, separately from logical document focus.
            report["visibilityChanges"] = [tab.evaluate("window.__changes") for tab in (page, decoy)]
            require(not state["visible"] and other["visible"], "Active tab changed")
            require(report["visibilityChanges"] == [[], []], "Transient tab activation")
            require(session._computer._controller.transport.session_identity is None, "Native driver started early")
            decoy.close()
        read = perform(route + "_read", kind="snapshot")
        require(read["attempts"][0]["route"] == "dom", "Did not return to a structured read")
        require(name in read["value"]["text"] and "For Lin" in read["value"]["text"], "Incorrect preview")
        require(digest(read["value"]["documentId"]) == initial["document"], "Different document")
        page.screenshot(path=output / f"{route}-after.png")


def run(output, executable, report, *, compare_routes=False, backend="playwright"):
    with site() as url, chrome(executable) as (endpoint, pid), sync_playwright() as playwright:
        browser = playwright.chromium.connect_over_cdp(endpoint, no_defaults=True)
        manager = browser.new_browser_cdp_session()
        try:
            report["chrome"] = browser.version
            processes = manager.send("SystemInfo.getProcessInfo")["processInfo"]
            require([p["id"] for p in processes if p["type"] == "browser"] == [pid], "Unexpected browser process")
            tabs = []
            for context in browser.contexts:
                tabs.extend(page for page in context.pages if page.url == "about:blank")
            require(len(tabs) == 1, "Unclear original tab")
            page = tabs[0]
            page.goto(url)
            track(page)
            focus(page)
            cdp = page.context.new_cdp_session(page)
            target = cdp.send("Target.getTargetInfo")["targetInfo"]["targetId"]
            cdp.detach()
            with BrowserSession(endpoint=endpoint, target_id=target, backend=backend) as session:
                scenario = compare if compare_routes else exercise
                scenario(session, page, manager, output, report)
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("browser-test-" + time.strftime("%Y%m%d-%H%M%S")))
    parser.add_argument("--executable", help="Chrome executable path")
    parser.add_argument("--backend", choices=("playwright", "cdp"), default="playwright")
    parser.add_argument("--compare", action="store_true", help="Exercise all three routes in one tab")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    require(not any(args.output.iterdir()), "Choose an empty output directory")
    report = {"platform": platform.system(), "playwright": version("playwright"), "receipts": {}, "passed": False}
    try:
        report["backend"] = args.backend
        run(args.output, args.executable, report, compare_routes=args.compare, backend=args.backend)
        report["passed"] = True
    finally:
        path = args.output / "report.json"
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        sys.stdout.write(f"{path}\n")


if __name__ == "__main__":
    main()
