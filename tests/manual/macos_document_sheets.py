# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise retained button and screenshot clicks through critical and queued AppKit sheets."""

import argparse
import hashlib
import json
import platform
import re
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from computer_use.paths import native_driver
from intent_execution_workflow import read_state


def binding(app, name, recognize_point, window=None):
    tree = app.read(view="tree", window=window, allow_foreground=False).text
    assert f"{name} controls" in tree, tree
    ref = window if window is not None else int(re.search(r"window=(\d+)\nAX: collected", tree)[1])
    node = int(re.search(r"(\d+) button Run document command", tree)[1])
    element = app.element(node)
    image = app.read(view="image", window=ref, allow_foreground=False).screenshot
    xy = tuple(json.loads(subprocess.check_output([recognize_point, "Run document command"], input=image)))
    return element, app.point(xy, window=ref), node


def run(directory):
    directory.mkdir(parents=True)
    identifier = f"local.computer-use.sheet-{uuid4().hex}"
    bundle = build_fixture(directory, "DocumentSheetProbe", identifier)
    recognize_point = directory / "ImagePoint"
    subprocess.run(["swiftc", Path(__file__).with_name("fixtures") / "IntentImagePoint.swift", "-o", recognize_point],
                   check=True)
    driver = Path(native_driver()["command"]).resolve()
    evidence = {
        "macOS": platform.mac_ver()[0], "build": subprocess.check_output(["sw_vers", "-buildVersion"], text=True).strip(),
        "driver": str(driver), "sha256": hashlib.sha256(driver.read_bytes()).hexdigest(), "steps": [],
    }

    def advance(command, sheets):
        (directory / "command").write_text(command)
        return read_state(directory, lambda s: s["last"] == command and s["sheets"] == sheets
                          and s["attached"] == next(iter(sheets), "")
                          and all(name in s["order"] for name in sheets if name != "Second" or name == s["attached"]))

    def act(label, mode, target, command=None, errors=()):
        before = read_state(directory, lambda _: True)
        try:
            result = target[0].click() if mode == "element" else app.click(at=target[1], force_pointer=True)
            status = result.status
            detail = result.detail
        except ComputerUseError as error:
            status, detail = error.code, error.detail
            assert error.effect == "none", error
        if command and status == "dispatched":
            read_state(directory, lambda s: len(s["calls"]) > len(before["calls"]))
        # The target app logs both NSWindow.sendEvent and the control command.
        # Leave a short observation interval for a late callback or extra press.
        time.sleep(0.25)
        after = read_state(directory, lambda _: True)
        calls, downs = after["calls"][len(before["calls"]):], after["downs"][len(before["downs"]):]
        step = {
            "label": label, "mode": mode, "status": status, "detail": detail, "calls": calls, "downs": downs,
            "sheets": after["sheets"], "order": after["order"], "foregrounds": after["foregrounds"],
        }
        evidence["steps"].append(step)
        assert not after["frontmostSeen"] and not after["crossedForeground"], step
        assert after["observedForegroundOrder"], step
        if status in errors:
            assert calls == downs == [], step
        else:
            assert command and status == "dispatched" and calls == [command], step
            assert downs in ([], [command]), step

    subprocess.run(["open", "-gn", bundle, "--args", directory], check=True)
    try:
        evidence["initial"] = read_state(directory, lambda s: s["observedForegroundOrder"])
        with Computer(allow_global_input=False) as client:
            app = client.app(identifier)
            tree = app.read(view="tree", full=True, allow_foreground=False).text
            neighbor = int(re.search(r'Window (\d+): "Sheet Probe Neighbor"', tree)[1])
            host = binding(app, "Host", recognize_point)
            neighbor_button = binding(app, "Neighbor", recognize_point, neighbor)
            # Prime a real binding from the very same Second NSWindow before queuing it.
            # Dismissing it can invalidate an AXSheet proxy independently of the CG window.
            advance("+Second", ["Second"])
            earlier_second = binding(app, "Second", recognize_point)
            advance("-Second", [])
            advance("+First", ["First"])
            first = binding(app, "First", recognize_point)
            advance("+Second", ["First", "Second"])
            for mode in ("element", "image"):
                act("queued Second", mode, earlier_second, errors=("observation_incomplete", "stale_target", "blocked_by_modal"))
                act("blocked document", mode, host, errors=("blocked_by_modal",))
            advance("+Critical", ["Critical", "First", "Second"])
            critical = binding(app, "Critical", recognize_point)
            for mode in ("element", "image"):
                act("covered First", mode, first, errors=("blocked_by_modal",))
                act("independent document", mode, neighbor_button, "Neighbor")
                act("critical sheet", mode, critical, "Critical")
            advance("-Critical", ["First", "Second"])
            for mode in ("element", "image"):
                act("restored First", mode, first, "First")
            advance("-First", ["Second"])
            act("previous presentation of Second", "element", earlier_second, "Second",
                errors=("observation_incomplete", "stale_target"))
            act("same Second window", "image", earlier_second, "Second")
            current_second = binding(app, "Second", recognize_point)
            act("current Second", "element", current_second, "Second")
            if earlier_second[2] != current_second[2]:
                act("earlier Second after fresh binding", "element", earlier_second, errors=("stale_target",))
            else:
                act("unchanged Second binding", "element", earlier_second, "Second")
            advance("-Second", [])
            for mode in ("element", "image"):
                act("restored document", mode, host, "Host")
    finally:
        (directory / "stop").touch()
        if (directory / "state.json").exists():
            evidence["final"] = json.loads((directory / "state.json").read_bytes())
        (directory / "result.json").write_text(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    run(parser.parse_args().directory)
