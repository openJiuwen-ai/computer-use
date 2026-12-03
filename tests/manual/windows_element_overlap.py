# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Validate Windows hit ownership on sibling controls sharing a real WPF HWND."""

import argparse
import json
import os
import re
import subprocess
import time
import uuid
from pathlib import Path

from computer_use import Computer, ComputerUseError
from intent_execution_workflow import read_state


def run(output):
    output.mkdir(parents=True)
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    name = "IntentOverlapProbe"
    program = output / f"{name}.exe"
    source = Path(__file__).with_name("fixtures") / f"{name}.cs"
    libraries = [
        "System.Xaml.dll",
        "System.Web.Extensions.dll",
        "WPF/WindowsBase.dll",
        "WPF/PresentationCore.dll",
        "WPF/PresentationFramework.dll",
        "WPF/UIAutomationProvider.dll",
        "WPF/UIAutomationTypes.dll",
    ]
    subprocess.run(
        [
            framework / "csc.exe",
            "/nologo",
            "/target:winexe",
            f"/out:{program}",
            *(f"/reference:{framework / item}" for item in libraries),
            source,
        ],
        check=True,
    )
    for mode in ("partial", "covered"):
        directory = output / mode
        directory.mkdir()
        title = f"Overlap {uuid.uuid4().hex}"
        process = subprocess.Popen([program, directory, title, mode])
        result = {}
        try:
            read_state(directory, lambda state: state["sharedWindow"] and state["centerCovered"])
            with Computer(allow_global_input=True) as desktop:
                app = desktop.app(name)
                view = str(app.read().text)
                result["view"] = view
                assert title in view
                (ref,) = re.findall(r"^[ \t]*(\d+) [^\n]+ Original(?:,|$)", view, re.MULTILINE)
                try:
                    reply = app.element(int(ref)).click()
                    result["status"] = reply.status
                    result["impact"] = json.loads(json.dumps(reply.impact, default=dict))
                except ComputerUseError as error:
                    result["error"] = {"code": error.code, "effect": error.effect, "detail": error.detail}
                # Retain late WPF callbacks, including those following an SDK refusal.
                time.sleep(0.5)
                state = read_state(directory, lambda _: True)
                result["actual"] = state
                assert state["coverCount"] == 0
                if "status" in result or mode == "partial":
                    assert state["originalCount"] == 1 and "status" in result
                else:
                    assert result["error"]["effect"] == "none" and state["originalCount"] == 0
        finally:
            (directory / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            (directory / "stop").touch()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
