# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Observe one public button click that opens an owned NSMenu while its AXPress handler is still pending."""

import argparse
import json
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from computer_use.diagnostics import set_diagnostic_handler
from intent_execution_workflow import read_state


def stamp():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)


def run(directory, live, quick):
    directory.mkdir(parents=True)
    identifier = f"local.computer-use.menu-press-{uuid4().hex}"
    bundle = build_fixture(directory, "TimedMenuPressProbe", identifier)
    if not live:
        return
    report = {"status": "incomplete", "returnBeforeTracking": quick, "native": []}

    def diagnostic(event):
        if event.get("kind") == "connection":
            report["runtime"] = event["runtime"]
        row = event.get("value")
        if (
            isinstance(row, dict)
            and row.get("kind") == "input_activity"
            and row.get("phase") in ("willCall", "didReturn")
        ):
            fields = (
                "activityId",
                "effectId",
                "phase",
                "stage",
                "device",
                "mechanism",
                "eventType",
                "transport",
                "monotonicNs",
                "nativeInvoked",
                "nativeStatus",
                "nativeInvokedAtNs",
                "nativeReturnedAtNs",
            )
            report["native"].append({k: row[k] for k in fields if k in row})

    flags = ["--return-before-tracking"] if quick else []
    process = subprocess.Popen(["open", "-gnW", bundle, "--args", directory, *flags])
    set_diagnostic_handler(diagnostic)
    try:
        before = report["before"] = read_state(directory, lambda s: not s["tracking"])
        assert not before["events"]
        with Computer(allow_global_input=False) as client:
            app = client.app(identifier)
            assert "Open timed choices" in app.read(view="tree", full=True, allow_foreground=False).text
            button = app.element("Open timed choices")
            report["startNs"] = stamp()
            try:
                receipt = button.click()
                report["receipt"] = json.loads(json.dumps(receipt, default=dict))
            except ComputerUseError as error:
                report["failureReceipt"] = {
                    "code": error.code,
                    "effect": error.effect,
                    "detail": error.detail,
                    "impact": json.loads(json.dumps(error.impact, default=dict)) if error.impact else None,
                }
            report["endNs"] = stamp()
            tracked = report["afterClick"] = read_state(directory, lambda s: s["tracking"])
            try:
                view = app.read(view="tree", full=True, allow_foreground=False)
                report["publishedMenuItem"] = "Timed press choice" in view.text
                report["publishedTree"] = view.text
            except ComputerUseError as error:
                report["observationFailure"] = {"code": error.code, "detail": error.detail}
        closed = stamp()
        final = report["afterClose"] = read_state(directory, lambda s: s["sampleNs"] > closed + 150_000_000)
        observed = [e["event"] for e in final["events"]]
        assert (
            observed.count("axPressEntered")
            == observed.count("presentationRequest")
            == observed.count("menuBegan")
            == 1
        )
        assert not any(name in observed for name in ("menuEnded", "buttonAction", "buttonMouseDown"))
        assert (
            tracked["tracking"]
            and final["tracking"]
            and (final["customMenuItemWindowVisible"] or report.get("publishedMenuItem"))
        )
        calls = [r for r in report["native"] if r["phase"] == "willCall" and r["stage"] == "input"]
        assert [r["mechanism"] for r in calls] == ["AXPress"], calls
        (returned,) = [
            r
            for r in report["native"]
            if r["phase"] == "didReturn"
            and (r["activityId"], r["effectId"]) == (calls[0]["activityId"], calls[0]["effectId"])
        ]
        assert returned["nativeInvoked"] and returned["nativeStatus"] == (0 if quick else -25204), returned
        if quick:
            assert report["receipt"]["status"] in ("verified", "dispatched")
        else:
            opened = next(e["ns"] for e in final["events"] if e["event"] == "menuBegan")
            assert calls[0]["monotonicNs"] <= opened < returned["monotonicNs"]
            assert "axPressReturned" not in observed and (
                report.get("failureReceipt", {}).get("effect") == "possible"
                or report.get("receipt", {}).get("status") in ("verified", "dispatched")
            )
        report["status"] = "verified"
    except BaseException as error:
        report["failure"] = repr(error)
        raise
    finally:
        if (directory / "state.json").exists():
            report["lastBeforeFixtureStop"] = json.loads((directory / "state.json").read_bytes())
        (directory / "stop").touch()
        set_diagnostic_handler(None)
        try:
            process.wait(timeout=8)
        finally:
            if (directory / "state.json").exists():
                report["afterFixtureStop"] = json.loads((directory / "state.json").read_bytes())
            (directory / "evidence.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--run", action="store_true", help="start the owned menu on the test desktop")
    parser.add_argument(
        "--quick", action="store_true", help="control in which AXPress returns before menu tracking starts"
    )
    args = parser.parse_args()
    run(args.directory.resolve(), args.run, args.quick)
