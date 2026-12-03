# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check text submission and a popup choice against independent per-window event logs."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

from background_keyboard_workflow import build_fixture
from computer_use import Computer


def read_state(output, matches, *, timeout=5):
    deadline = time.monotonic() + timeout
    state = {}
    while time.monotonic() < deadline:
        path = output / "state.json"
        try:
            state = json.loads(path.read_bytes())
        except (FileNotFoundError, PermissionError):
            # Windows can briefly lock the old name during an atomic replacement.
            pass
        else:
            if matches(state):
                return state
        time.sleep(0.05)
    raise AssertionError(f"Fixture state did not reach the expected result: {state}")


def published_window(text, title):
    """Use the window reference in the delivered application observation."""
    section = None
    found = set()
    for line in text.splitlines():
        header = re.match(r"^Window (\d+)(?:[:,]|$)", line)
        if header:
            section = int(header[1])
        if section is not None and title in line:
            found.add(section)
    (window,) = found
    return window


def choose_child_option(app, ref, evidence):
    evidence["options"] = str(app.read(window=ref).text)
    # A choice may appear in both the owner's tree and the published child.
    sections = re.split(r"(?m)(?=^(?:Popup for window=|Window \d+:))", evidence["options"])
    children = [
        section for section in sections
        if section.startswith(f"Popup for window={ref}:") or re.match(rf"^Window \d+: \(parent={ref}\)", section)
    ]
    (choice,) = re.findall(r"^[ \t]*(\d+) [^\n]+ Use blue$", "\n".join(children or sections), re.MULTILINE)
    return app.element(int(choice)).click()


def start_windows_fixture(output, title):
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    executable = output / "IntentWorkflowProbe.exe"
    source = Path(__file__).with_name("fixtures") / "IntentWorkflowProbe.cs"
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/target:winexe",
            "/reference:System.Windows.Forms.dll",
            "/reference:System.Drawing.dll",
            "/reference:System.Web.Extensions.dll",
            f"/out:{executable}",
            source,
        ],
        check=True,
    )
    return subprocess.Popen([executable, output, title])


def run(output, scoped_text, screenshot=False):
    output.mkdir(parents=True)
    title = f"Intent Probe {uuid.uuid4().hex}"
    app_name = "IntentWorkflowProbe"
    if sys.platform == "win32":
        start_windows_fixture(output, title)
    else:
        bundle = build_fixture(output, app_name, "local.computer-use.intent-workflow")
        subprocess.run(["open", "-gn", bundle, "--args", output, title, "--observe-foreground"], check=True)
    evidence = {}
    try:
        if screenshot:
            recognizer = output / "IntentImagePoint"
            source = Path(__file__).with_name("fixtures") / "IntentImagePoint.swift"
            subprocess.run(["swiftc", source, "-o", recognizer], check=True)
        before = read_state(output, lambda _: True)
        with Computer(allow_global_input=sys.platform == "win32") as computer:
            if sys.platform == "win32":
                app = computer.app(app_name)
                discovery = str(app.read().text)
                evidence["windows"] = discovery
                ref = published_window(discovery, f"{title} target")
            else:
                windows = computer.list_windows(app_name=app_name).windows
                (target,) = [row for row in windows if row.title == f"{title} target"]
                app = computer.app(target.app_id)
                ref = target.window_ref

            def step(name, callback):
                receipt = callback()
                evidence[name] = {
                    key: receipt.get(key)
                    for key in ("target", "status", "detail", "impact", "observationStatus")
                    if key in receipt
                }
                evidence[name] = json.loads(json.dumps(evidence[name], default=dict))
                return receipt

            def click(label):
                if screenshot:
                    view = app.read(window=ref, view="image", allow_foreground=False)
                    xy = tuple(json.loads(subprocess.check_output([recognizer, label], input=view.screenshot)))
                    evidence.setdefault("imagePoints", {})[label] = {"xy": xy, "observation": str(view.text)}
                    return app.click(at=app.point(xy, window=ref), force_pointer=True)
                if label == "Use blue":
                    return choose_child_option(app, ref, evidence)
                return app.element(label, window=ref).click()

            if screenshot:
                step("select", lambda: click("B2"))
            else:
                evidence["initial"] = str(app.read(window=ref).text)
                field = app.element("B2", window=ref)
                step("select", field.click)
            if sys.platform == "darwin":
                evidence["selection_result"] = read_state(output, lambda record: record["targetB2IsResponder"])
                assert evidence["selection_result"]["sibling"] == before["sibling"]
            if scoped_text or screenshot:
                step("type", lambda: app.type_text("X", window=ref))
                step("submit", lambda: app.press_key("Return", window=ref))
            else:
                step("type", lambda: field.type_text("X"))
                step("submit", lambda: field.press_key("Return"))
            state = read_state(output, lambda record: "commit B2" in record["target"]["events"])
            assert state["target"]["B2"] == "X" and state["target"]["A1"] == before["target"]["A1"]
            assert state["target"]["events"] == ["B2=X", "commit B2"]
            assert state["sibling"] == before["sibling"]
            evidence["text_result"] = state

            step("open", lambda: click("Options"))
            choice = step("choose", lambda: click("Use blue"))
            if screenshot:
                child = re.fullmatch(r"Window (\d+)", choice.target)
                assert child and int(child[1]) != ref, choice.target
                assert re.search(
                    rf"^(?:Window|Interface source) {child[1]}: [^\n]*\bparent={ref}\b",
                    evidence["imagePoints"]["Use blue"]["observation"], re.MULTILINE,
                )
            step("continue", lambda: click("Continue"))
            final = read_state(output, lambda record: "continue" in record["target"]["events"])
            assert final["target"]["events"] == ["B2=X", "commit B2", "open", "blue", "continue"]
            assert final["sibling"] == before["sibling"] and not final["target"]["open"]
        if sys.platform == "darwin":
            state_after_continue = final["target"]
            sample = json.loads((output / "state.json").read_bytes())["samples"]
            final = read_state(output, lambda record: record["samples"] > sample)
            assert not final["foregroundSeen"] and final["sibling"] == before["sibling"]
            assert final["target"] == state_after_continue
        (output / "verified.json").write_text(json.dumps(final, ensure_ascii=False, indent=2))
    finally:
        (output / "steps.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
        (output / "stop").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scoped-text", action="store_true")
    parser.add_argument("--screenshot", action="store_true", help="Locate each click in the delivered macOS screenshot")
    args = parser.parse_args()
    if args.screenshot and sys.platform != "darwin":
        parser.error("--screenshot uses Apple Vision on macOS")
    run(args.output.resolve(), args.scoped_text, args.screenshot)
