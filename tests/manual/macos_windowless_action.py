# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify addressed AppKit object actions on a retained element outside every window."""

import argparse
import json
import subprocess
import uuid
from pathlib import Path

from background_keyboard_workflow import build_fixture
from background_pointer_workflow import read_state
from computer_use import Computer, ComputerUseError
from computer_use_native_tools.evaluation.provenance import source_parent_runtime_snapshot
from maps_obsidian_background_workflow import verified_driver


def run(output):
    expected = source_parent_runtime_snapshot(Path(__file__).resolve().parents[2])
    identifier = f"local.computer-use.windowless-action-{uuid.uuid4().hex}"
    output.mkdir(parents=True)
    bundle = build_fixture(output, "WindowlessActionProbe", identifier)
    launch = subprocess.Popen(["open", "-gnW", bundle, "--args", output])
    evidence = {}
    try:
        before = read_state(output, lambda _: True)
        with Computer(allow_global_input=False) as computer:
            app = computer.app(identifier)
            observation = app.read(view="tree", full=True)
            evidence["driver"] = verified_driver(computer, expected["driver"], None)
            evidence["tree"] = observation.text
            assert "Windowless action" in observation.text and "Click: unavailable" not in observation.text
            element = app.element("Windowless action")
            for expected_count, action in enumerate((element.click, lambda: element.perform_action("AXPress")), 1):
                assert action().status == "dispatched"
                receipt = read_state(output, lambda s, n=expected_count: s["original"] == n)
                assert receipt["replacement"] == 0 and receipt["windows"] == 0 and receipt["front"] == before["front"]
            (output / "replace").touch()
            read_state(output, lambda s: s["replaced"])
            for action in (element.click, lambda: element.perform_action("AXPress")):
                try:
                    action()
                except ComputerUseError as error:
                    assert error.code == "stale_target" and error.effect == "none", error
                else:
                    raise AssertionError("The removed element received an action")
            # A fresh reference may operate on the newly published, identically named button.
            app.read(view="tree", full=True)
            app.element("Windowless action", fresh=True).click()
            after = read_state(output, lambda s: s["replacement"] == 1)
            assert after["original"] == 2 and after["front"] == before["front"] and after["windows"] == 0
            evidence["after"] = after
    finally:
        (output / "stop").touch()
        launch.wait(timeout=5)
        (output / "result.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
