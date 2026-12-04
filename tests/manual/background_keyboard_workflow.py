# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise scoped keyboard and text paste through the public SDK against an independently running AppKit fixture."""

import argparse
import json
import plistlib
import subprocess
import uuid
from pathlib import Path

from background_pointer_workflow import read_state
from computer_use import Computer


def build_fixture(output, name="BackgroundKeyboardProbe", identifier="local.computer-use.background-keyboard-probe",
                  *, ui_element=True):
    bundle = output / f"{name}.app"
    binary = bundle / "Contents/MacOS" / name
    binary.parent.mkdir(parents=True)
    subprocess.run(["swiftc", str(Path(__file__).with_name("fixtures") / f"{name}.swift"), "-o", binary], check=True)
    (bundle / "Contents/Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleIdentifier": identifier,
                "CFBundleName": name,
                "CFBundleExecutable": name,
                "CFBundlePackageType": "APPL",
                "CFBundleVersion": "1",
                "LSUIElement": ui_element,
            }
        )
    )
    subprocess.run(["codesign", "--force", "--sign", "-", bundle], check=True)
    return bundle


def run(output, build_only=False):
    output.mkdir(parents=True)
    bundle = build_fixture(output)
    if build_only:
        return
    title = f"Keyboard Probe {uuid.uuid4().hex}"
    subprocess.run(["open", "-gn", bundle, "--args", output, title], check=True)
    evidence = {}
    try:
        before = read_state(output, lambda _: True)
        initial = before["models"]["target"]["text"]
        with Computer(allow_global_input=False) as computer:
            windows = computer.list_windows(app_name=bundle.stem).windows
            (target,) = [row for row in windows if row.title == f"{title} target" and row.app_is_foreground is False]
            (sibling,) = [row for row in windows if row.title == f"{title} sibling" and row.app_id == target.app_id]
            app = computer.app(target.app_id)

            def measure(name, perform, matches, receiver="target"):
                peer = "sibling" if receiver == "target" else "target"
                evidence[name] = {"before": read_state(output, lambda _: True)}
                receipt = perform()
                evidence[name]["receipt"] = json.loads(json.dumps(receipt, default=dict))
                after = read_state(output, lambda state: matches(state["models"][receiver]))
                evidence[name]["after"] = after
                assert after["models"][peer] == evidence[name]["before"]["models"][peer] and not after["frontChanged"]
                assert receipt.status in ("dispatched", "verified")
                assert receipt.impact and all(
                    item.actual and item.actual.foreground_changed == "no" and not item.foreground_requested
                    for item in receipt.impact.attempts
                )
                return after["models"][receiver]

            ref = target.window_ref
            measure(
                "select-all",
                lambda: app.press_key("super+a", window=ref),
                lambda model: model["text"] == initial and model["selection"] == [0, len(initial)],
            )
            measure("select-sibling", lambda: app.press_key("super+a", window=sibling.window_ref),
                    lambda model: model["selection"] == [0, len(model["text"])], receiver="sibling")
            measure("return-target", lambda: app.press_key("Right", window=ref),
                    lambda model: model["selection"] == [len(initial), 0])
            measure("repeat-target", lambda: app.press_key("super+a", window=ref),
                    lambda model: model["selection"] == [0, len(initial)])
            assert not any(item["preparation"] for item in evidence["repeat-target"]["receipt"]["impact"]["attempts"])
            edited = measure(
                "unicode",
                lambda: app.type_text("中🙂", window=ref),
                lambda model: model["text"] == "中🙂" and model["changes"] and model["changes"][-1] == "中🙂",
            )
            literal = " /tmp/图片.png"
            final = measure(
                "paste",
                lambda: app.paste(literal, window=ref),
                lambda model: model["text"] == "中🙂" + literal and model["changes"][-1:] == ["中🙂" + literal],
            )
            assert final["changes"][len(edited["changes"]) :] == ["中🙂" + literal]
            attempts = evidence["paste"]["receipt"]["impact"]["attempts"]
            assert any(item["actual"] and item["actual"]["clipboard_restoration"] == "restored" for item in attempts)
            (output / "verified.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
    finally:
        (output / "steps.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
        (output / "stop").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the fixture and evidence")
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    run(args.output.resolve(), args.build_only)
