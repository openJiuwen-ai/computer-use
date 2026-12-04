# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check operator keyboard delivery while the SDK clicks a background table or types into a background editor.

Run with --interactive and type each digit once when shown in the Original Editor window. Keep it focused
until it closes. With --background-typing, the SDK sends letters to a separately owned background window.
Run --check for a local editor callback control with both windows hidden.
"""

import argparse
import hashlib
import json
import platform
import re
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer
from computer_use.diagnostics import set_diagnostic_handler


def stamp():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)


def state(path):
    return json.loads((path / "state.json").read_bytes())


def until(path, predicate, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if (path / "state.json").exists():
            observed = state(path)
            if predicate(observed):
                return observed
        time.sleep(0.02)
    raise TimeoutError(f"Timed out waiting for the {path.name} fixture")


def ask(original, phase):
    signal = original / "phase.next"
    signal.write_text(phase)
    signal.replace(original / "phase")


def verdict(original, target, clicks, closed, *, typing=False):
    edits = original["edits"]
    if target["received"] or original.get("sdkKeyDowns", 0) or original["foregroundLost"] or target["front"]:
        return "interference"
    if [edit["phase"] for edit in edits] != ["before", "during", "after"]:
        return "missingOrDuplicateEdit"
    if original["received"] != ["before", "during", "after"]:
        return "missingOrDuplicateKey"
    if not all(edit["front"] and edit["responder"] for edit in edits) or not edits[0]["key"]:
        return "editorIdentityChanged"
    if typing:
        if not clicks or not target["onlySdkText"] or target["typedCount"] != sum(c["length"] for c in clicks):
            return "backgroundEffectMismatch"
    else:
        expected = [i % 2 for i in range(len(clicks))]
        if not clicks or target["downs"] != expected or target["selections"] != expected:
            return "backgroundEffectMismatch"
    before, during, after = edits
    if before["editNs"] > clicks[0]["startNs"] or after["downNs"] < closed or target["sampleNs"] < after["editNs"]:
        return "incompleteCoverage"
    if not any(c["startNs"] <= during["downNs"] <= during["editNs"] <= c["endNs"] for c in clicks):
        return "markerOutsideClick"
    return "verified"


def run(directory, interactive, typing=False):
    directory.mkdir(parents=True)
    name = "KeyboardRouteProbe"
    original, target = directory / "original", directory / "target"
    token = uuid4().hex
    target_id = f"local.computer-use.route-target-{token}"
    bundles = [
        (original, build_fixture(original, name, f"local.computer-use.route-editor-{token}")),
        (target, build_fixture(target, name, target_id)),
    ]
    evidence_file = directory / "evidence.json"
    if not interactive:
        binary = bundles[0][1] / "Contents/MacOS" / name
        control = subprocess.check_output([binary, original, "check-editor"], timeout=10)
        fixture = Path(__file__).with_name("fixtures") / f"{name}.swift"
        evidence_file.write_text(
            json.dumps(
                {
                    "status": "localFixtureControlPassed",
                    "systemKeyboardRouting": "unverified",
                    "macOS": platform.mac_ver()[0],
                    "fixtureSha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
                    "control": json.loads(control),
                },
                indent=2,
            )
            + "\n"
        )
        return
    report = {"status": "incomplete", "source": "operator keyboard", "macOS": platform.mac_ver()[0], "clicks": []}

    def diagnostic(event):
        if event.get("kind") == "connection":
            report["sdkVersion"] = event["sdkVersion"]
            report["runtime"] = event["runtime"]
            report["globalInputAllowed"] = event["globalInputAllowed"]

    set_diagnostic_handler(diagnostic)
    try:
        for path, bundle in bundles:
            role = "typing" if typing and path == target else path.name
            subprocess.run(["open", "-gn", bundle, "--args", path, role], check=True)
            until(path, lambda _: True)
        with Computer(allow_global_input=False) as client:
            app = client.app(target_id)
            observation = app.read(view="tree", full=True, allow_foreground=False)
            if typing:
                (window,) = [
                    w for w in client.list_windows(app_name=name).windows
                    if w.title == "CUA Keyboard Route — Background Editor"
                ]
                report["backgroundOperation"] = "App.type_text(window=...)"
            else:
                rows = [app.element(int(re.search(rf"(\d+) text Route row {i}\b", observation.text)[1])) for i in (0, 1)]
            ask(original, "before")
            sys.stderr.write("Follow the three prompts in the Original Editor window.\n")
            baseline = until(original, lambda s: s["edits"], seconds=100)
            if not baseline["front"] or not baseline["edits"][0]["responder"]:
                raise RuntimeError("The baseline marker did not reach the foreground editor")
            ask(original, "during")
            payload = "z" * 8
            for index in range(32):
                entry = {"length": len(payload)} if typing else {"row": index % 2}
                entry["startNs"] = stamp()
                report["clicks"].append(entry)
                receipt = app.type_text(payload, window=window.window_ref) if typing else rows[index % 2].click()
                entry.update(endNs=stamp(), status=receipt.status)
                if typing:
                    entry["routes"] = [a.route for a in receipt.impact.attempts]
                    expected_count = (index + 1) * len(payload)
                    observed = until(target, lambda s, n=expected_count: s["typedCount"] >= n)
                else:
                    observed = until(target, lambda s, count=index + 1: len(s["selections"]) >= count)
                current = state(original)
                if observed["received"] or current["sdkKeyDowns"] or current["foregroundLost"] or observed["front"]:
                    report["status"] = "interference"
                    raise RuntimeError("Fixture reported keyboard or foreground interference")
                if receipt.status not in ("verified", "dispatched"):
                    raise RuntimeError("The background operation failed")
                if not typing and observed["downs"] != [n % 2 for n in range(index + 1)]:
                    raise RuntimeError("The background click did not reach the expected row")
                if any(e["phase"] == "during" for e in current["edits"]):
                    break
            else:
                raise TimeoutError("No during-operation marker")
        closed = report["closedNs"] = stamp()
        ask(original, "after")
        last = until(original, lambda s: any(e["phase"] == "after" for e in s["edits"]), seconds=45)
        sampled = until(target, lambda s: s["sampleNs"] >= last["sampleNs"])
        report.update(original=last, target=sampled)
        report["status"] = verdict(last, sampled, report["clicks"], closed, typing=typing)
        if report["status"] != "verified":
            raise AssertionError(report["status"])
    except Exception as error:
        report["failure"] = str(error)
        raise
    finally:
        for path, _ in bundles:
            if path.name not in report and (path / "state.json").exists():
                report[path.name] = state(path)
            (path / "stop").touch()
        if report["status"] == "incomplete" and (
            report.get("target", {}).get("received") or report.get("original", {}).get("foregroundLost")
        ):
            report["status"] = "interference"
        evidence_file.write_text(json.dumps(report, indent=2) + "\n")
        set_diagnostic_handler(None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new fixture and evidence directory")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="build both bundles and check the hidden editor")
    mode.add_argument("--interactive", action="store_true", help="start the owned windows for manual marker input")
    parser.add_argument("--background-typing", action="store_true", help="send SDK text to the background editor")
    args = parser.parse_args()
    run(args.directory.resolve(), args.interactive, args.background_typing)
