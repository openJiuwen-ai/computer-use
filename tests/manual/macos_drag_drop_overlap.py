# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compare local canvas drop receivers under same-window overlap, using actual AppKit mouse events."""

import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from background_pointer_workflow import build_fixture, read_state
from computer_use import Computer, ComputerUseError
from computer_use.diagnostics import set_diagnostic_handler


def run(directory, bundle, driver, cover):
    directory.mkdir()
    title = uuid4().hex
    calls = []
    packets = []
    connections = []
    result = {"driver": str(driver), "cover": cover, "calls": calls, "packets": packets, "connections": connections}
    result["sha256"] = hashlib.sha256(driver.read_bytes()).hexdigest()

    def diagnostic(event):
        if event.get("kind") == "connection":
            connections.append(str(Path(event["executable"]).resolve()))
        value = event.get("value")
        if (isinstance(value, dict) and value.get("kind") == "input_activity"
                and value.get("phase") == "willCall" and value.get("eventType") in (1, 2, 6)):
            packets.append({k: value.get(k) for k in ("stage", "eventType", "monotonicNs")})

    set_diagnostic_handler(diagnostic)
    process = subprocess.Popen(["open", "-gnW", str(bundle), "--args", directory, title, "--element-drags",
                                "--covered-window", "--side-by-side", f"--{cover}-drop-cover"])
    try:
        before = result["before"] = read_state(directory, lambda s: s["order"]["samples"] > 0)
        with (
            patch("computer_use.native.connection.native_driver", return_value={"command": str(driver), "args": []}),
            Computer(allow_global_input=False) as computer,
        ):
            scope, = [row for row in computer.list_windows(app_name=bundle.stem).windows
                      if row.title == title + " target" and not row.app_is_foreground]
            app, ref = computer.app(scope.app_id), scope.window_ref
            result["tree"] = app.read(view="tree", full=True, window=ref).text
            source = app.element("Probe drag source", window=ref).target
            target = app.element("Probe drag destination", window=ref).target
            try:
                receipt = app.drag(source, target, window=ref)
                calls.append({"status": receipt.status, "detail": receipt.detail})
            except ComputerUseError as error:
                calls.append({"code": error.code, "effect": error.effect, "detail": error.detail})
        posted = calls[0].get("status") in ("dispatched", "verified")
        if not posted:
            time.sleep(0.25)
        after = result["after"] = read_state(
            directory, lambda state: not posted or any(model["commits"] for model in state["models"].values()))
        actual = after["models"]["target"]
        assert connections and all(path == str(driver) for path in connections), connections
        assert after["models"]["sibling"] == before["models"]["sibling"] and not after["order"]["raised"]
        if cover == "full":
            return (actual["drops"] == {"target": 0, "competitor": 0} and not actual["events"]
                    and not packets and calls[0].get("code") == "input_unavailable")
        packet_types = [packet["eventType"] for packet in packets]
        return (actual["drops"] == {"target": 1, "competitor": 0} and actual["events"].count("down") == 1
                and actual["events"].count("up") == 1 and "dragged" in actual["events"]
                and packet_types.count(1) == 1 and packet_types.count(2) == 1
                and calls[0].get("status") in ("dispatched", "verified"))
    finally:
        snapshot = directory / "state.json"
        if "after" not in result and snapshot.exists():
            result["last_observed"] = json.loads(snapshot.read_bytes())
        (directory / "stop").touch()
        process.wait(timeout=5)
        set_diagnostic_handler(None)
        (directory / "delivery.json").write_text(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--fixture", type=Path)
    args = parser.parse_args()
    os.environ.setdefault("COMPUTER_USE_DIAGNOSE_WINDOW_ORDER", "1")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    bundle = args.fixture.resolve() if args.fixture else build_fixture(output)
    outcomes = {}
    for version, driver in (("baseline", args.baseline), ("candidate", args.candidate)):
        if driver is None:
            continue
        for cover in ("partial", "full"):
            key = f"{version}-{cover}"
            try:
                outcomes[key] = run(output / key, bundle, driver.resolve(), cover)
            except (AssertionError, ComputerUseError, ValueError, OSError, subprocess.SubprocessError) as exc:
                outcomes[key] = {"error": repr(exc)}
    (output / "results.json").write_text(json.dumps(outcomes, indent=2))
    return all(outcomes[f"candidate-{cover}"] is True for cover in ("partial", "full"))


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
