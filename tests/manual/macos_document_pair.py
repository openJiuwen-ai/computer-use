# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run the six W2 chains in a disposable VirtualMac with US keyboard layout.

Only the independent guest fixture generates user digits. It needs Accessibility,
Screen Recording and PyObjC's Cocoa, Quartz and ApplicationServices bindings.
Keep the guest unattended. Any incomplete chain makes the command exit nonzero.
"""

import argparse
import hashlib
import json
import platform
import re
import select
import subprocess
import sys
import time
from pathlib import Path

from computer_use import Computer, ComputerUseError
from computer_use.paths import native_driver

BASE = "alpha beta gamma delta\nline two"
CASES = ("insert", "app", "replace", "proof", "paste", "save")
FIXTURE = Path(__file__).with_name("fixtures") / "TextEditPair.py"


def failures(row):
    case, sent = row["case"], row["sent"]
    replaced = case in ("replace", "proof", "save")
    expected = {
        "user": sent, "userSelection": [len(sent), 0], "diskA": "",
        "target": "Parcel" if replaced else "AbCd" + BASE, "targetSelection": [6 if replaced else 4, 0],
        "diskB": "Parcel" if case == "save" else BASE, "returned": True,
    }
    if case == "proof":
        expected["page"] = "Parcel"
    if row["mode"] == "active" or case not in ("paste", "save"):
        expected["lost"] = 0
    failed = [key for key, value in expected.items() if row.get(key) != value]
    if row["mode"] == "active" and not (sent and row["overlap"]):
        failed.append("noConcurrentDigits")
    for key in ("desktopInput", "pointerMoved", "clipboardChanged"):
        if row.get(key) and (case != "paste" or key != "clipboardChanged"):
            failed.append(key)
    if "error" in row:
        failed.append("error")
    return failed


def act(row, app, entry, window):
    def send(action, *args, **kwargs):
        before = time.monotonic()
        receipt = action(*args, **kwargs)
        elapsed = round(1000 * (time.monotonic() - before), 2)
        row["steps"].append({"status": receipt.status, "impact": receipt.impact, "ms": elapsed})

    row["steps"] = []
    started = time.monotonic()
    try:
        case = row["case"]
        if case == "insert":
            send(entry.type_text, "AbCd")
        elif case == "app":
            send(app.type_text, "AbCd", window=window)
        elif case == "paste":
            send(entry.paste, "AbCd")
        else:
            send(entry.type_text, "Parcel", replace=True)
            if case == "proof":
                row["page"] = entry.read_text().text
            elif case == "save":
                send(app.press_key, "super+s", window=window)
    except ComputerUseError as error:
        row["error"] = {"code": error.code, "effect": error.effect, "detail": error.detail, "impact": error.impact}
    ended = time.monotonic()
    row["start"], row["end"] = started, ended
    row["ms"] = round(1000 * (ended - started), 2)
    return started, ended


def entry_reference(text):
    (ref,) = re.findall(r"^[ \t]*(\d+) [^(\n]+\(text-input\b", text, re.MULTILINE)
    return int(ref)


def trial(client, row):
    with subprocess.Popen([sys.executable, FIXTURE, row["mode"], BASE], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as observer:
        def receive(signal=None):
            if signal:
                observer.stdin.write(signal + "\n")
                observer.stdin.flush()
            if select.select([observer.stdout], [], [], 25)[0] and (line := observer.stdout.readline()):
                return json.loads(line)
            raise RuntimeError("TextEdit fixture stopped before publishing its evidence")

        row.update(receive())
        windows = client.list_windows(app_name=row["app"]).windows
        (choice,) = [w for w in windows if row["title"] in (w.title or "")]
        if not any(row["peer"] in (w.title or "") and w.app_id == choice.app_id for w in windows):
            raise RuntimeError("The SDK did not resolve both temporary files in the same process")
        app, window = client.app(choice.app_id), choice.window_ref
        view = app.read(view="tree", full=True, allow_foreground=False, window=window)
        entry = app.element(entry_reference(view.text), window=window)
        if not receive("arm").get("ready"):
            raise RuntimeError("The user editor is not ready")
        start, end = act(row, app, entry, window)
        row.update(receive("finish"))
        row["overlap"] = sum(start <= t <= end for t in row["digitStarts"])
        row["desktopInput"] = any(
            e["transport"] == "globalHID"
            for step in row["steps"] + [row.get("error", {})]
            for attempt in (step.get("impact") or {}).get("attempts", ())
            for e in (attempt.get("actual") or {}).get("effects", ())
        )
        if observer.wait(timeout=12):
            raise RuntimeError("TextEdit fixture cleanup failed")
        row["failures"] = failures(row)


def run(output, modes, cases):
    if sys.platform != "darwin" or "VirtualMac" not in subprocess.check_output(["sysctl", "-n", "hw.model"], text=True):
        raise RuntimeError("Use a disposable macOS guest")
    output.mkdir(parents=True)
    driver = Path(native_driver()["command"])
    report = {
        "macOS": platform.mac_ver()[0], "driver": hashlib.sha256(driver.read_bytes()).hexdigest(),
        "fixture": hashlib.sha256(FIXTURE.read_bytes()).hexdigest(), "trials": [],
    }
    with Computer(allow_global_input=False) as client:
        for mode in modes:
            for case in cases:
                row = {"case": case, "mode": mode}
                report["trials"].append(row)
                try:
                    trial(client, row)
                finally:
                    (output / "evidence.json").write_text(json.dumps(report, default=dict, indent=2))
    incomplete = [f"{r['mode']}/{r['case']}" for r in report["trials"] if r["failures"]]
    if incomplete:
        raise SystemExit("Incomplete chains " + ", ".join(incomplete))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for evidence.json")
    parser.add_argument("--mode", choices=("idle", "active"), action="append")
    parser.add_argument("--case", choices=CASES, action="append")
    args = parser.parse_args()
    run(args.output.resolve(), args.mode or ("idle", "active"), args.case or CASES)
