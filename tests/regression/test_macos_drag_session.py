# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compile and exercise the real native gesture owner without desktop input."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="CoreGraphics gesture owner is macOS native")
def test_native_drag_session_keeps_pair_across_observation_and_cleans_up(tmp_path):
    compiler = os.environ.get("SWIFTC") or shutil.which("swiftc")
    if not compiler:
        pytest.skip("Swift compiler is unavailable")
    root = Path(__file__).resolve().parents[2]
    native = root / "os_adapter/macos/Sources"
    sources = [
        native / "Runtime/Failure.swift",
        native / "Runtime/Protocol.swift",
        native / "Runtime/RequestLifetime.swift",
        native / "Runtime/NativeMetrics.swift",
        native / "Runtime/ObservationBudget.swift",
        native / "Contracts/NativeTarget.swift",
        native / "Contracts/NativePointerIntent.swift",
        native / "Control/PairedInput.swift",
        native / "Control/NativeDragSession.swift",
        root / "tests/native/NativeDragSessionTest.swift",
    ]
    executable = tmp_path / "native-drag-session-test"
    sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    compiled = subprocess.run(
        [compiler, "-swift-version", "6", "-sdk", sdk, *map(str, sources), "-o", str(executable)],
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    result = subprocess.run([str(executable)], check=False, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "NativeDragSession:" in result.stdout
