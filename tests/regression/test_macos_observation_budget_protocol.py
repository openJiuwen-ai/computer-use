# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the native optional observation wire contract with a controlled operation receiver."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS native observation protocol")
def test_optional_observation_budget_protocol_preserves_operation_and_legacy_contracts(tmp_path):
    compiler = os.environ.get("SWIFTC") or shutil.which("swiftc")
    if not compiler:
        pytest.skip("Swift compiler is unavailable")
    root = Path(__file__).resolve().parents[2]
    native = root / "os_adapter/macos/Sources"
    # NativeInspectQuery uses this production enum; the AX action collector
    # itself is unrelated to request parsing and needs no OS fixture here.
    action_detail = tmp_path / "NativeActionDetail.swift"
    action_detail.write_text(
        next(line for line in (native / "Read/AXActionCatalogue.swift").read_text().splitlines()
             if line.startswith("enum NativeActionDetail:")) + "\n"
    )
    sources = [native / name for name in [
        "Runtime/Failure.swift", "Runtime/Protocol.swift", "Runtime/RequestLifetime.swift",
        "Runtime/NativeMetrics.swift", "Runtime/ObservationBudget.swift", "Contracts/NativeInspectQuery.swift",
        "Read/NativeReadModel.swift", "Read/Passes/ResolveNativeReadRequest.swift",
    ]]
    sources.extend([action_detail, root / "tests/native/NativeObservationBudgetProtocolTest.swift"])
    executable = tmp_path / "native-observation-budget-protocol-test"
    sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    compiled = subprocess.run(
        [compiler, "-swift-version", "6", "-sdk", sdk, *map(str, sources), "-o", str(executable)],
        check=False, capture_output=True, text=True, timeout=120,
    )
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    result = subprocess.run([str(executable)], check=False, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "NativeObservationBudgetProtocol:" in result.stdout
