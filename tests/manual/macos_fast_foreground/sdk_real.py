# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Measure the public SDK in one warm session, with an independent browser event receiver."""

from __future__ import annotations

import argparse
import json
import math
import queue
import subprocess
import threading
import time
from contextlib import contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from secrets import token_hex

from computer_use import Computer
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.session.results import display_read_results
from PIL import Image

PAGE = """<!doctype html><meta charset=utf-8><title>__TITLE__</title>
<style>
body {font:15px system-ui}
section {height:300px; width:640px; overflow:auto; display:grid;
         grid-template-columns:repeat(6,100px); grid-auto-rows:30px}
button {margin:2px}
</style>
<h3>Header Alpha</h3><input placeholder="Search site"><input id=check type=checkbox>
<label for=check>Check label</label><section></section><div id=out>Result Zero</div>
<script>
const section=document.querySelector('section'), count=__COUNT__, mode='__MODE__';
for (let i=0; i<count; ++i) {
    const b=document.createElement('button');
    b.textContent='ClickTest'+i.toString().padStart(4,'0');
    b.onclick=e=>{
        document.querySelector('#out').textContent='Result '+i+' end';
        if (mode==='scroll') section.scrollTop=((Math.floor(i/60)+1)%(count/60))*300;
        if (mode==='move') section.children[1751].style.cssText=
            'position:fixed;top:210px;left:730px;width:96px;height:26px';
        fetch('/__TOKEN__/'+(e.isTrusted ? i : 'synthetic'));
    };
    section.append(b);
}
if (mode==='overlay') {
    const other=document.createElement('button'), rect=section.children[9].getBoundingClientRect();
    other.textContent='Overlay';
    other.style.cssText='position:absolute;width:25px;height:20px';
    other.style.top=rect.top+'px';
    other.style.left=rect.left+34+'px';
    other.onclick=()=>fetch('/__TOKEN__/overlay');
    document.body.appendChild(other);
}
</script>"""


@contextmanager
def browser_page(app, count, mode, *, page=PAGE):
    events = queue.Queue()
    token = token_hex(12)

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == f"/{token}/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(content)
            else:
                if self.path.startswith(f"/{token}/"):
                    events.put(self.path.split("/")[-1])
                self.send_response(204)
                self.end_headers()

    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        title = f"SDK{server.server_port}"
        content = (
            page.replace("__TOKEN__", token).replace("__TITLE__", title)
            .replace("__COUNT__", str(count)).replace("__MODE__", mode).encode()
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run(["open", "-a", app, f"http://127.0.0.1:{server.server_port}/{token}/"], check=True)
            time.sleep(1)
            yield title, events
        finally:
            server.shutdown()
            thread.join()


def measure(call, *args, **kwargs):
    start = time.perf_counter()
    result = call(*args, **kwargs)
    return result, round((time.perf_counter() - start) * 1000, 3)


def percentile(values):
    ordered = sorted(values)
    return {f"p{p}": ordered[math.ceil(len(ordered) * p / 100) - 1] for p in (50, 95, 100)}


def label(index):
    return f"ClickTest{index:04}"


def check_tree(text, args, title, expected, iteration):
    if args.delta and iteration > 0:
        if expected not in text:
            raise RuntimeError(f"Read {iteration} missing the latest change {expected}")
        return
    required = [*args.expect, *args.lookup_name, *([title] if title else [])]
    if args.browser:
        start = iteration * 60 % args.buttons if args.mode == "scroll" else 0
        required.extend(["Header Alpha", "Search site", "Check label", expected])
        required.extend(label(i) for i in range(start, start + min(60, args.buttons)))
        if args.mode == "move" and iteration:
            required.append(label(1751))
    missing = [item for item in required if item not in text]
    if missing or "Tree: unavailable" in text:
        raise RuntimeError(f"Read {iteration} missing {len(missing)} items, first entries {missing[:4]}")


def exercise(args, computer, title, events, report):
    windows = computer.list_windows(app_name=args.app).windows
    window, = [w for w in windows if not title or title in (w.title or "")]
    app = computer.app(window.app_id)
    scope = {} if args.app_scope else {"window": window.window_ref}

    def read():
        observation = app.read(**scope, view=args.view, full=not args.delta)
        if args.render:
            _ = observation.text
        if args.view != "tree":
            _ = observation.screenshot
        return observation

    def sample(iteration):
        if args.fresh_tree:
            tree_cache.clear()
        observation, elapsed = measure(read)
        if args.view != "image":
            check_tree(observation.text, args, title, expected, iteration)
        if args.view != "tree":
            if not observation.screenshot:
                raise RuntimeError(f"Read {iteration} returned no image")
            with Image.open(BytesIO(observation.screenshot)) as image:
                image.load()
                if not image.getbbox():
                    raise RuntimeError(f"Read {iteration} returned transparent pixels")
                report["image_size"] = image.size
                report["verified_images"] += 1
        return elapsed

    expected = "Result Zero"
    report["first_read_ms"] = sample(0)
    for iteration in range(args.samples):
        row = {}
        if not args.delta:
            row["read"] = sample(iteration)
        for name in args.lookup_name:
            _, row[f"lookup_{name}"] = measure(app.element, name, **scope)
        if args.browser:
            index = (iteration * 7 + 9) % min(60, args.buttons)
            if args.mode == "scroll":
                index += (iteration * 60) % args.buttons
            if args.mode == "overlay":
                index = 9
            if args.mode == "move" and iteration % 2:
                index = 1751
            element, row["lookup"] = measure(app.element, label(index), **scope)
            start = time.perf_counter()
            result, row["click"] = measure(element.click, **({} if args.observe else {"observe": False}))
            if args.render and args.observe:
                feedback = result.observation.text if result.observation is not None else ""
                row["click"] = round((time.perf_counter() - start) * 1000, 3)
                if f"Result {index} end" in feedback:
                    report["immediate_matches"] += 1
                key = result.observation_status
                report["observations"][key] = report["observations"].get(key, 0) + 1
            row["lookup_and_click"] = round(row["lookup"] + row["click"], 3)
            actual = events.get(timeout=2)
            row["receipt"] = round((time.perf_counter() - start) * 1000, 3)
            if actual != str(index) or not events.empty():
                raise RuntimeError(f"Unexpected browser receipt, requested {index}, received {actual}")
            if not result.impact or not any(
                effect.transport == "globalHID"
                for attempt in result.impact.attempts if attempt.actual for effect in attempt.actual.effects
            ):
                raise RuntimeError("Missing globalHID dispatch evidence")
            expected = f"Result {index} end"
        if args.delta:
            # The first read supplies the base tree. Charge the next read
            # to this action and reuse its numbered tree for the next click.
            row["read"] = sample(iteration + 1)
        report["samples"].append(row)
    if args.browser:
        if not args.delta:
            sample(args.samples)
        if not events.empty():
            raise RuntimeError("Extra browser receipt")
        if args.close_fixture:
            current = [w for w in computer.list_windows(app_name=args.app).windows if title in (w.title or "")]
            if len(current) == 1 and current[0].window_ref == window.window_ref:
                app.press_key("cmd+w", **scope)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--browser", choices=["Google Chrome", "Safari"])
    sources.add_argument("--app", help="Read an existing test window without sending input")
    parser.add_argument("--title")
    parser.add_argument("--expect", action="append", default=[])
    parser.add_argument("--lookup-name", action="append", default=[], help="Time exact name lookup after every app read")
    parser.add_argument("--buttons", type=int, default=24)
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--mode", choices=["static", "scroll", "move", "overlay"], default="static")
    parser.add_argument("--observe", action="store_true", help="Include default automatic follow-up in click time")
    parser.add_argument("--delta", action="store_true", help="Check the next incremental read for each browser click")
    parser.add_argument("--render", action="store_true", help="Include text rendering and check automatic feedback")
    parser.add_argument("--view", choices=["tree", "both", "image"], default="tree")
    parser.add_argument("--fresh-tree", action="store_true", help="Clear the tree cache before each timed read")
    parser.add_argument("--app-scope", action="store_true", help="Read the app without a window argument")
    parser.add_argument("--close-fixture", action="store_true", help="Close the generated tab after validation")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.delta and (not args.browser or args.observe or args.mode != "static"):
        parser.error("delta needs a static browser page with separate reads")
    if args.samples < 1 or args.buttons < 1:
        parser.error("Specify positive counts")
    if args.lookup_name and (args.browser or args.view == "image"):
        parser.error("Name lookup needs an existing app window and a tree")
    if len(args.lookup_name) != len(set(args.lookup_name)):
        parser.error("Duplicate names would measure a cached lookup")
    if args.view == "image" and (args.browser or args.expect or args.fresh_tree):
        parser.error("Image-only mode measures an existing window without AX checks")
    if args.app_scope and args.browser:
        parser.error("The browser input fixture requires a fixed window")
    if args.mode == "overlay" and args.buttons < 10:
        parser.error("overlay needs at least 10 buttons")
    if (args.mode == "scroll" and args.buttons % 60) or (args.mode == "move" and args.buttons < 1752):
        parser.error("scroll needs a multiple of 60 buttons, move needs at least 1752 buttons")
    if args.browser:
        args.app = args.browser
    fixture = browser_page(args.browser, args.buttons, args.mode) if args.browser else nullcontext((args.title, None))
    report = {
        "app": args.app, "mode": args.mode, "buttons": args.buttons if args.browser else None,
        "observe": args.observe, "requested": args.samples, "complete": False, "samples": [],
    }
    report["render"] = args.render
    report.update(delta=args.delta, view=args.view, fresh_tree=args.fresh_tree, app_scope=args.app_scope)
    if args.view != "tree":
        report["verified_images"] = 0
    if args.render and args.observe:
        report.update(immediate_matches=0, observations={})
    try:
        with fixture as (title, events), Computer(input_mode="foreground") as computer, display_read_results(lambda _: None):
            exercise(args, computer, title, events, report)
            report["complete"] = True
    finally:
        rows = report["samples"]
        report["ms"] = {key: percentile([r[key] for r in rows]) for key in rows[0]} if rows else {}
        print({k: v for k, v in report.items() if k != "samples"}, "passed", len(rows), flush=True)  # noqa: T201
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
