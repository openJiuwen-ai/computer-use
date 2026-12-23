# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise element and captured clicks on an isolated Windows desktop fixture."""

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import struct
import subprocess
import time
import uuid
from pathlib import Path

from computer_use import Computer, ComputerUseError
from intent_execution_workflow import published_window, read_state


def run(output, case):
    output.mkdir(parents=True)
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    program = output / "WindowsClickRecoveryProbe.exe"
    source = Path(__file__).with_name("fixtures") / (program.stem + ".cs")
    libraries = ["System.Xaml", "System.Web.Extensions", "WPF/WindowsBase", "WPF/PresentationCore",
                 "WPF/PresentationFramework", "WPF/UIAutomationTypes"]
    subprocess.run([framework / "csc.exe", "/nologo", "/target:winexe", f"/out:{program}",
                    *(f"/reference:{framework / (item + '.dll')}" for item in libraries), source], check=True)
    title = "Click recovery " + uuid.uuid4().hex
    process = subprocess.Popen([program, output, title])
    evidence = {}
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.SetProcessDpiAwarenessContext(wt.HANDLE(-4))
    user.GetForegroundWindow.restype = wt.HWND
    original = wt.POINT()
    assert user.GetCursorPos(ctypes.byref(original))
    try:
        read_state(output, lambda state: state["checks"] == 0, timeout=15)
        with Computer() as computer:
            app = computer.app(program.stem)
            ref = published_window(str(app.read().text), title)
            if case == "smoke":
                target = app.element("Original checkbox", window=ref)
                samples = []
                evidence["samples"] = samples
                for index in range(10):
                    start = time.perf_counter()
                    result = target.click()
                    samples.append({"elapsedMs": round((time.perf_counter() - start) * 1000, 2),
                                    "attempts": len(result.impact["attempts"]), "status": result.status})
                    read_state(output, lambda state, expected=index + 1: state["checks"] == expected)
                assert all(item["attempts"] == 1 and item["status"] == "dispatched" for item in samples)
                return
            if case != "covered":
                view = app.read(window=ref, view="image")
                width, height = struct.unpack(">II", view.screenshot[16:24])
                # The checkbox occupies the center of the owned fixture.
                point = app.point((width // 2, height // 2), window=ref)
                if case == "resized":
                    (output / "resize-on-restore").touch()
                (output / "minimize").touch()
                evidence["before"] = read_state(output, lambda state: state["minimized"])
                try:
                    result = computer.click(target=point)
                except ComputerUseError as error:
                    evidence["failure"] = {"code": error.code, "effect": error.effect, "detail": error.detail}
                    if case != "resized" or error.code != "snapshot_expired":
                        raise
                    assert read_state(output, lambda state: not state["minimized"])["checks"] == 0
                    return
                assert case != "resized", "A resized restored window cannot reuse the original capture"
            else:
                element = app.element("Original checkbox", window=ref)
                (output / "cover").touch()
                evidence["before"] = read_state(output, lambda state: state["covered"])
                result = element.click()
            evidence["impact"] = json.loads(json.dumps(result.impact, default=dict))
            evidence["status"] = result.status
            state = read_state(output, lambda state: state["checks"] == 1)
            assert state["coverInputs"] == 0 and not state["minimized"]
            assert result.impact["global_input_allowed"]
            attempt = result.impact["attempts"][-1]
            moved = attempt["actual"]["desktop_changes"]["global_input"]
            assert moved == ("yes" if case == "minimized" else "no")
            current = wt.POINT()
            assert user.GetCursorPos(ctypes.byref(current))
            if case == "covered":
                assert (current.x, current.y) == (original.x, original.y)
            elif user.GetForegroundWindow() == state["hwnd"] and [current.x, current.y] == state["clickPosition"]:
                assert user.SetCursorPos(original.x, original.y)
    finally:
        evidence["actual"] = read_state(output, lambda _: True)
        (output / "result.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        (output / "stop").touch()
        try:
            process.wait(8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("case", choices=["minimized", "covered", "resized", "smoke"])
    args = parser.parse_args()
    run(args.output.resolve(), args.case)
