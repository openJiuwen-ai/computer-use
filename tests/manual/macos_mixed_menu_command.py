# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compare menu command callbacks on a closed or presented mixed AppKit menu.

Pass the path to an installed Electron Framework executable. The fixture loads the
image without starting Electron and switches one item's callback between ordinary
and mouse-source-dependent behavior. --foreground-control also presents two owned
foreground menus, including a separately authorized explicit desktop click.
The summary reports each observed business effect. Use --require-commands to
also require all scoped menu routes to complete the command.
"""

import argparse
import json
import subprocess
import time
import uuid
from pathlib import Path

from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from computer_use_native_tools.evaluation.provenance import source_parent_runtime_snapshot
from maps_obsidian_background_workflow import verified_driver


def state(folder, matches=lambda _: True):
    expires = time.monotonic() + 5
    path = folder / "state.json"
    while time.monotonic() < expires:
        if path.exists():
            current = json.loads(path.read_text())
            if matches(current):
                return current
        time.sleep(0.025)
    raise AssertionError(f"Missing fixture state in {path}")


def trial(folder, framework, scenario, expected):
    folder.mkdir(parents=True)
    identifier = f"local.computer-use.mixed-menu-{uuid.uuid4().hex}"
    name = "MixedMenuCommandProbe"
    bundle = build_fixture(folder, name, identifier, ui_element=False)
    binary = bundle / "Contents/MacOS" / name
    subprocess.run(["install_name_tool", "-add_rpath", framework.parents[3], binary], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", bundle], check=True)
    process = subprocess.Popen(["open", "-gnW", bundle, "--args", folder, framework])
    evidence = {"scenario": scenario}
    desktop = scenario == "foreground-desktop"
    try:
        evidence["before"] = state(folder)
        with Computer(allow_global_input=desktop) as computer:
            app = computer.app(identifier)
            app.read(view="tree", menu_path=["Commands"])
            leaf = app.element("Original menu item")
            evidence["driver"] = verified_driver(computer, expected, None)
            if scenario != "closed":
                (folder / "sensitive").touch()
                if scenario.startswith("foreground"):
                    subprocess.run(["open", "-a", bundle], check=True)
                    state(folder, lambda x: x["front"] == x["pid"])
                (folder / "present").touch()
                evidence["presented"] = state(folder, lambda x: bool(x["popups"]))
            try:
                if desktop:
                    point = subprocess.check_output([binary, folder, "verify-hit", str(evidence["before"]["pid"])], text=True)
                    result = computer.click(at=tuple(map(int, point.split())))
                else:
                    result = leaf.click()
                evidence["click"] = {"status": result.status, "impact": result.impact}
            except ComputerUseError as error:
                evidence["click"] = {"error": str(error), "effect": error.effect, "impact": error.impact}
            after = state(folder, lambda x: scenario == "closed" or x["finished"])
            evidence["afterClick"] = after
            commands = [call["command"] for call in after["calls"]]
            assert commands in ([], ["menu"]), f"Wrong or repeated menu effect: {commands}"
            if scenario in ("closed", "background"):
                assert after["observedFronts"] == [evidence["before"]["front"]]
            if scenario == "closed":
                # No change to the object, PID, selector, shortcut or AX actions.
                leaf.perform_action("AXPress")
                count = len(commands) + 1
                assert state(folder, lambda x: len(x["calls"]) == count)["calls"][-1]["command"] == "menu"
                (folder / "sensitive").touch()
                leaf.perform_action("AXPress")
                evidence["sensitivePress"] = state(folder, lambda x: len(x["calls"]) == count + 1)
                assert evidence["sensitivePress"]["calls"][-1]["command"] == "key binding"
            attempts = evidence["click"]["impact"].get("attempts", ())
            input_attempts = [a for a in attempts if a.get("dispatch") in ("dispatched", "partial", "unknown")]
            assert len(input_attempts) <= 1, "The SDK replayed an input that may have executed"
            if scenario == "closed" and not input_attempts:
                for attempt in attempts:
                    effects = attempt["actual"]["effects"]
                    if any(e["stage"] == "preparation" and e["mechanism"] == "AXPress" for e in effects):
                        assert any(e["stage"] == "cleanup" and e["mechanism"] == "AXCancel" for e in effects)
            if desktop:
                assert commands == ["menu"], "The independent physical menu control did not execute the expected command"
            outcome = (
                "commandObserved" if commands else
                "dispatchedWithoutObservedCommand" if input_attempts else
                "notDispatched"
            )
            evidence["outcome"] = outcome
            return outcome
    finally:
        (folder / "stop").touch()
        process.wait(timeout=6)
        (folder / "result.json").write_text(json.dumps(evidence, default=str, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("framework", type=Path, help="Path to the installed Electron Framework executable")
    parser.add_argument("--foreground-control", action="store_true", help="Permit owned foreground and desktop controls")
    parser.add_argument("--require-commands", action="store_true", help="Require the menu callback in every scenario")
    args = parser.parse_args()
    cases = ["closed", "background"]
    if args.foreground_control:
        cases += ["foreground-addressed", "foreground-desktop"]
    parent = source_parent_runtime_snapshot(Path(__file__).resolve().parents[2])["driver"]
    outcomes = {case: trial(args.output.resolve() / case, args.framework.resolve(), case, parent) for case in cases}
    (args.output / "summary.json").write_text(json.dumps(outcomes, indent=2) + "\n")
    if args.require_commands and any(value != "commandObserved" for value in outcomes.values()):
        raise SystemExit(1)
