# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise one SDK menu click against AppKit replacing a submenu during local activation."""

import json
import plistlib
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from computer_use import Computer, ComputerUseError


def build_fixture(folder):
    name = "MenuActivationProbe"
    bundle = folder / f"{name}.app"
    binary = bundle / "Contents/MacOS" / name
    binary.parent.mkdir(parents=True)
    source = Path(__file__).with_name("fixtures") / f"{name}.swift"
    subprocess.run(["swiftc", source, "-o", binary], check=True)
    info = {
        "CFBundleIdentifier": "local.computer-use.menu-activation-probe",
        "CFBundleName": name,
        "CFBundleExecutable": name,
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
        "LSUIElement": True,
    }
    (bundle / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    subprocess.run(["codesign", "--force", "--sign", "-", bundle], check=True)
    return bundle


def item_from(app, view, title="Execute Probe"):
    match = re.search(rf"(?m)^\s*(\d+) .*{re.escape(title)}(?:,|$)", view.text)
    assert match, view.text
    return app.element(int(match[1]))


def check_click(item, *, expected_error=None):
    try:
        result = item.click()
    except ComputerUseError as error:
        if not expected_error:
            raise
        assert error.code == expected_error, error
        assert all(a.dispatch == "notDispatched" for a in error.impact.attempts), error
    else:
        assert not expected_error and result.status == "dispatched", result
        assert [a.dispatch for a in result.impact.attempts] == ["dispatched"], result


def exercise(computer, bundle, mode, expected, *, stable_first=False):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        state = folder / "state.json"
        process = subprocess.Popen(["open", "-gnW", bundle, "--args", folder, mode])
        try:
            # A newly signed fixture may spend time in macOS launch services
            # before its first instruction. This wait precedes the SDK operation.
            deadline = time.monotonic() + 75
            window = None
            while process.poll() is None and time.monotonic() < deadline:
                if state.exists():
                    windows = computer.list_windows(app_name=bundle.stem).windows
                    window = next((w for w in windows if w.title == f"MenuProbe {folder.name}"), None)
                    if window:
                        break
                time.sleep(0.05)
            assert window, f"Test window not ready for {mode}"
            app = computer.app(window.app_id)
            path = ["Commands", "Group"] if mode in ("nested", "ancestor-identifier") else ["Commands"]
            view = app.read(window=window.window_ref, menu_path=path, full=True)
            item = item_from(app, view)
            siblings = {"reused-swap": ["Other"], "reused-rotate": ["Other", "Third"]}
            others = [item_from(app, view, name) for name in siblings.get(mode, ())]
            stable = item_from(app, view, "Stable") if mode == "reused-rotate" else None
            assert json.loads(state.read_bytes()) == {"activations": 0, "calls": [], "front": False}
            error = "input_unavailable" if mode == "disabled" else "stale_target"
            check_click(stable if stable_first else item, expected_error=None if expected else error)
            if mode == "ancestor-identifier":
                # The first click must leave the selected Element usable without a new read.
                check_click(item)
            if mode == "rebuilt" or mode.startswith("reused"):
                # The operation's replacement must never change the caller's old Element.
                check_click(item, expected_error="stale_target")
            for other in others:
                check_click(other, expected_error="stale_target")
            if stable is not None and not stable_first:
                check_click(stable)
                expected = ["new", "stable"]
            if mode == "rebuilt":
                # A fresh click on an active app must not post another activation.
                fresh = app.read(window=window.window_ref, menu_path=path, full=True)
                check_click(item_from(app, fresh))
                expected = ["new", "new"]
        finally:
            (folder / "stop").touch()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise
        # The fixture publishes its final callback log on the AppKit thread before exiting.
        observed = json.loads(state.read_bytes())
        assert observed == {"activations": 1, "calls": expected, "front": False}, (mode, observed)
        scenario = "stable-first" if stable_first else mode
        sys.stdout.write(f"{scenario} {observed}\n")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as build, Computer(allow_global_input=False) as sdk:
        fixture = build_fixture(Path(build))
        for scenario in (
            "rebuilt",
            "reused",
            "reused-id",
            "reused-swap",
            "reused-rotate",
            "nested",
            "no-shortcut",
            "other-shortcut",
        ):
            exercise(sdk, fixture, scenario, ["new"])
        exercise(sdk, fixture, "intact", ["old"])
        exercise(sdk, fixture, "ancestor-identifier", ["old", "old"])
        exercise(sdk, fixture, "reused-rotate", ["stable"], stable_first=True)
        for scenario in (
            "removed",
            "duplicate",
            "reused-removed",
            "reused-duplicate",
            "old-twin",
            "identifier",
            "leaf-identifier",
            "changed",
            "modifier",
            "disabled",
        ):
            exercise(sdk, fixture, scenario, [])
