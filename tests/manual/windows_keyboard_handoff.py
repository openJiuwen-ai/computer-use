# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise an Element key and directed text while two real WPF fields exchange focus."""

import argparse
import json
import os
import subprocess
from pathlib import Path


def run(output):
    source_root = Path(__file__).resolve().parents[2]
    native = source_root / "os_adapter/windows"
    interop = native / ".build/Interop.NativeUIA.dll"
    if not interop.is_file():
        raise RuntimeError("Build the Windows backend before running this desktop regression")
    output.mkdir(parents=True)
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    libraries = [
        "System.dll",
        "System.Core.dll",
        "System.Web.Extensions.dll",
        "System.Drawing.dll",
        "System.Windows.Forms.dll",
        "System.Xaml.dll",
        "WPF/WindowsBase.dll",
        "WPF/UIAutomationClient.dll",
        "WPF/UIAutomationClientsideProviders.dll",
        "WPF/UIAutomationTypes.dll",
        "WPF/UIAutomationProvider.dll",
        "WPF/PresentationCore.dll",
        "WPF/PresentationFramework.dll",
    ]
    executable = output / "KeyboardFocusHandoff.exe"
    arguments = [
        "/nologo",
        "/target:exe",
        "/platform:x64",
        "/warnaserror+",
        "/main:ComputerUse.Windows.KeyboardFocusHandoff",
        f"/out:{executable}",
        *(f"/reference:{framework / name}" for name in libraries),
        f"/reference:{interop}",
        *sorted((native / "Sources").rglob("*.cs")),
        Path(__file__).with_name("fixtures") / "KeyboardFocusHandoff.cs",
    ]
    response = output / "compile.rsp"
    response.write_text("".join(f'"{option}"\n' for option in arguments), encoding="utf-8-sig")
    subprocess.run([framework / "csc.exe", f"@{response}"], check=True)
    (output / interop.name).write_bytes(interop.read_bytes())
    report = output / "received.json"
    subprocess.run([executable, report], timeout=45, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    cases = json.loads(report.read_bytes())["cases"]
    changed_key, stable_key, changed_sequence, stable_sequence = cases
    assert changed_key["switches"] == 1 and changed_key["dispatch"] == "notDispatched", cases
    assert changed_key["originalKeys"] == changed_key["neighborKeys"] == 0, cases
    assert stable_key["error"] is None and stable_key["dispatch"] == "dispatched", cases
    assert stable_key["originalKeys"] == 1 and stable_key["neighborKeys"] == 0, cases
    assert changed_sequence["moved"] and changed_sequence["error"] == "input_unavailable", cases
    assert changed_sequence["originalAdded"] == changed_sequence["neighborAdded"] == 0, cases
    assert stable_sequence["error"] is None and stable_sequence["originalAdded"] == 1, cases
    assert stable_sequence["neighborAdded"] == 0, cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
