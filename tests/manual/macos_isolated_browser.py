# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Measure isolated Chrome menu and drag operations against independent DOM event receipts.

In B's GUI session, start a disposable Chrome application with a fresh A-readable path:

  python tests/manual/macos_isolated_browser.py receiver /Users/Shared/b-browser-probe

In A, with B's endpoint running, use that same path:

  python tests/manual/macos_isolated_browser.py verify /Users/Shared/b-browser-probe --account cuaagent

For a single immediate AX read after a plain click or drag, add --read-after click or
--read-after drag to verify on a fresh receiver.
To cover the requested destination with a different drop receiver during the drag,
add --cover-drop to receiver and run verify on that directory. For a busy page,
add --delay-drag-start to receiver to run one 650 ms renderer task at pointer down.
For a conventional pointer-capture drag without an HTML drag session, use --pointer-drag
on receiver and --read-after drag on verify.
The receiver records only events from its own loopback page and exits after five minutes.
"""

import argparse
import json
import os
import pwd
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
FIXTURE = Path(__file__).parent / "fixtures/IsolatedBrowserProbe.html"


def start_receiver(folder, *, cover_drop=False, delay_drag_start=False, pointer_drag=False):
    folder.mkdir()
    title = f"B Shipping {secrets.token_hex(6)}"
    (folder / "title").write_text(title)
    prefix = f"/{secrets.token_hex(16)}/"
    if cover_drop:
        (folder / "cover-drop").touch()
    if pointer_drag:
        (folder / "pointer-drag").touch()
    page = (
        FIXTURE.read_text()
        .replace("__PROBE_TITLE__", title)
        .replace("__COVER_DROP__", json.dumps(cover_drop))
        .replace("__DELAY_DRAG__", json.dumps(delay_drag_start))
        .replace("__POINTER_DRAG__", json.dumps(pointer_drag))
        .encode()
    )
    lock = threading.Lock()

    class Receiver(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != prefix + "sample.html":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page)

        def do_POST(self):
            if self.path != prefix + "evidence":
                self.send_error(404)
                return
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4096:
                self.send_error(413)
                return
            event = json.loads(self.rfile.read(size))
            with lock, (folder / "events.jsonl").open("a") as log:
                log.write(json.dumps({"receivedUnixNs": time.time_ns(), **event}) + "\n")
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Receiver) as server, tempfile.TemporaryDirectory() as profile:
        url = f"http://127.0.0.1:{server.server_port}{prefix}sample.html"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with subprocess.Popen(
            [
                CHROME,
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-extensions",
                "--disable-features=Translate,TranslateUI",
                "--force-renderer-accessibility",
                "--window-position=200,150",
                "--window-size=1000,700",
                f"--app={url}",
            ]
        ) as browser:
            try:
                browser.wait(timeout=300)
            except subprocess.TimeoutExpired:
                browser.terminate()
            finally:
                server.shutdown()


def record(payload):
    sys.stdout.write(json.dumps(payload, default=dict) + "\n")
    sys.stdout.flush()


def events(folder):
    items = (folder / "events.jsonl").read_text().split("\n")[:-1]
    return sorted((json.loads(line) for line in items), key=lambda e: e["sequence"])


def verify_covered_drop(folder, drag):
    from computer_use import ComputerUseError
    from computer_use.session.results import result_receipt

    pointer = (folder / "pointer-drag").exists()
    end_event = "pointerCommit" if pointer else "dragend"
    failure = None
    try:
        receipt = result_receipt(drag())
    except ComputerUseError as error:
        failure = error
        receipt = {"code": error.code, "effect": error.effect, "detail": error.detail, "impact": error.impact}
    deadline = time.monotonic() + 2
    while True:
        observed = events(folder)
        if any(row["event"] == end_event for row in observed) or time.monotonic() >= deadline:
            break
        time.sleep(0.05)
    record({"action": "covered drag", "receipt": receipt, "DOM": observed})
    ends = [row for row in observed if row["event"] == end_event]
    assert len(ends) == 1 and ends[0]["trusted"] and ends[0]["state"]["start"] == 1
    assert ends[0]["dockConnected"] and ends[0]["atDockCenter"] == "overlay"
    assert ends[0]["state"]["drop"] == ends[0]["state"]["wrongDrop"] == 0, "The drag committed a drop"
    if pointer:
        assert ends[0]["sourceConnected"] and ends[0]["sourceAtPress"] == "parcel"
        assert ends[0]["state"]["pointerDestination"] == "parcel"
    else:
        assert ends[0]["dropEffect"] == "none", "The page did not observe a cancelled drag"
    assert failure is not None and failure.effect == "partial"
    attempts = failure.impact["attempts"]
    assert len(attempts) == 1 and attempts[0]["dispatch"] == "partial" and attempts[0]["cleanup"] == "complete"
    effects = {
        (entry["stage"], entry["device"]) for entry in attempts[0]["actual"]["effects"] if entry["state"] == "invoked"
    }
    assert {("input", "mouse"), ("cleanup", "mouse")} <= effects


def verify(folder, account, read_after=None):
    from computer_use import AgentComputer
    from computer_use.session.results import result_receipt

    uid = pwd.getpwnam(account).pw_uid
    assert folder.stat().st_uid == uid != os.getuid(), "Expected B's fixture and A's controller"
    title = (folder / "title").read_text()
    with AgentComputer(account) as desktop:
        desktop.start()
        deadline = time.monotonic() + 8
        while True:
            matching = [w for w in desktop.list_windows(app_name="Google Chrome").windows if w.title == title]
            if matching and (folder / "events.jsonl").is_file():
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("Expected the original Chrome page and its independent ready event")
            time.sleep(0.1)
        assert len(matching) == 1, "Ambiguous Chrome fixture window"
        window = matching[0].window_ref
        app = desktop.app(matching[0].app_id)

        def element(name):
            return app.element(name, window=window)

        def run(label, fn):
            started = time.monotonic()
            try:
                action = fn()
                result = result_receipt(action)
            except Exception as error:
                record({"action": label, "error": str(error), "DOM": events(folder)})
                raise
            details = {"action": label, "elapsedMs": round((time.monotonic() - started) * 1000, 1), "receipt": result}
            if read_after and label.startswith("plain "):
                details["observationStatus"] = action.observation_status
                details["automaticRead"] = action.observation.text if action.observation is not None else None
            record(details)
            return action

        def reached(**expected):
            deadline = time.monotonic() + 2
            while True:
                state = events(folder)[-1]["state"]
                if all(state[key] == count for key, count in expected.items()):
                    return
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"Expected {expected}, browser receiver recorded {state}")
                time.sleep(0.05)

        app.read(full=True, window=window)
        reached(opened=0, selected=0, start=0, drop=0, end=0)
        if (folder / "cover-drop").exists():
            verify_covered_drop(
                folder, lambda: app.drag(element("Parcel seven").target, element("Dispatch bay").target, window=window)
            )
            run("close", lambda: app.close_window(window))
            return
        opener = element("Delivery options")
        if read_after:
            if read_after == "click":
                action = run("plain click", opener.click)
                expected = {"opened": 1}
            else:
                action = run(
                    "plain drag",
                    lambda: app.drag(element("Parcel seven").target, element("Dispatch bay").target, window=window),
                )
                expected = {"start": 1, "drop": 1, "end": 1}
            # Capture the very first read before waiting on the independent HTTP receiver.
            first = app.read(full=True, window=window).text
            reached(**expected)
            actual = events(folder)[-1]["state"]
            record({"firstRead": first, "DOM": actual})
            expected_value = json.dumps(json.dumps(actual, separators=(",", ":")))
            assert action.observation_status == "available" and action.observation is not None
            assert expected_value in action.observation.text, (
                "The automatic AX observation missed the actual DOM counters"
            )
            assert expected_value in first, "The first AX read did not include the actual DOM counters"
            if read_after == "click":
                assert "Express shipping" in action.observation.text and "Express shipping" in first
            elif (folder / "pointer-drag").exists():
                observed = events(folder)
                assert not any(row["event"] in {"dragstart", "drop", "dragend"} for row in observed)
                commits = [row for row in observed if row["event"] == "pointerCommit"]
                assert (
                    len(commits) == 1 and commits[0]["trusted"] and commits[0]["state"]["pointerDestination"] == "dock"
                )
            else:
                ends = [row for row in events(folder) if row["event"] == "dragend"]
                assert len(ends) == 1 and ends[0]["trusted"] and ends[0]["dropEffect"] == "move"
            run("close", lambda: app.close_window(window))
            return
        run("open", opener.open_menu)
        reached(opened=1)
        second = result_receipt(run("already open", opener.open_menu))
        assert second["status"] == "verified"
        assert all(a["dispatch"] == "notDispatched" for a in second["impact"]["attempts"])
        run("choose Express", lambda: element("Express shipping").click())
        reached(opened=1, selected=1)
        run("drag", lambda: app.drag(element("Parcel seven").target, element("Dispatch bay").target, window=window))
        reached(opened=1, selected=1, start=1, drop=1, end=1)
        received = events(folder)
        assert [e["target"] for e in received if e["event"] == "click"] == ["choose", "express"]
        assert [e["target"] for e in received if e["event"] == "pointerdown"] == ["choose", "express", "parcel"]
        assert all(e["trusted"] for e in received if e["event"] != "ready")
        run("close", lambda: app.close_window(window))
        deadline = time.monotonic() + 2
        while any(w.title == title for w in desktop.list_windows(app_name="Google Chrome").windows):
            if time.monotonic() >= deadline:
                raise RuntimeError("Original Chrome window remained after close")
            time.sleep(0.05)
        record({"uid": uid, "windowClosed": True, "DOM": received})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("receiver", "verify"):
        sub = commands.add_parser(command)
        sub.add_argument("evidence", type=Path)
        if command == "receiver":
            sub.add_argument(
                "--delay-drag-start", action="store_true", help="Make the first pointer-down handler busy for 650 ms"
            )
            sub.add_argument("--cover-drop", action="store_true", help="Obscure the destination after drag starts")
            sub.add_argument("--pointer-drag", action="store_true", help="Handle the drag with pointer capture")
        else:
            sub.add_argument("--account", required=True)
            sub.add_argument("--read-after", choices=["click", "drag"])
    args = parser.parse_args()
    if args.command == "receiver":
        start_receiver(
            args.evidence.resolve(),
            cover_drop=args.cover_drop,
            delay_drag_start=args.delay_drag_start,
            pointer_drag=args.pointer_drag,
        )
    else:
        verify(args.evidence.resolve(), args.account, args.read_after)
