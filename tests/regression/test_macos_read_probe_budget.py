# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise production read-budget callbacks against a synchronous slow AX provider."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS AX read budget")
def test_native_optional_probe_caps_single_ax_getter_without_narrowing_ordinary_reads(tmp_path):
    compiler = os.environ.get("SWIFTC") or shutil.which("swiftc")
    if not compiler:
        pytest.skip("Swift compiler is unavailable")
    root = Path(__file__).resolve().parents[2]
    native = root / "os_adapter/macos/Sources"
    source = (native / "Read/NativeFactCollector.swift").read_text()
    start = source.index("        func reading() throws -> Bool {")
    end = source.index("        func identityWithinBudget(", start)
    callbacks = source[start:end]
    fixture = tmp_path / "CollectorProbe.swift"
    fixture.write_text(
        """import ApplicationServices
import Foundation

@MainActor func collectProbe(
    _ element: AXUIElement, budgetSeconds: TimeInterval, anchoredRoot: Bool? = nil,
    branchSeconds: TimeInterval? = nil, sampleDelay: TimeInterval
) throws -> ProbeResult {
    let clock: @Sendable () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
    let started = clock()
    let budget = ObservationBudget(deadline: started + budgetSeconds, startedAt: started, clock: clock)
    let deadline = budget.collectionDeadline
    let branchDeadline = branchSeconds.map { started + $0 }
"""
        + callbacks
        + """
    AXMessaging.configure(element)
    var timeout: Float = 0
    let api = AXAttributeReader.API(batch: { proxy, fields in
        timeout = AXMessaging.timeouts[ObjectIdentifier(proxy)] ?? AXMessaging.timeoutSeconds
        Thread.sleep(forTimeInterval: min(sampleDelay, Double(timeout)))
        return sampleDelay > Double(timeout)
            ? (.cannotComplete, nil) : (.success, fields.map { _ in "available" } as CFArray)
    }, single: { _, _ in preconditionFailure("exhausted probe must not retry its getter") })
    let result = try AXAttributeReader.read(element, fields: ["AXTitle"], api: api) { try reading(element) }
    return ProbeResult(elapsed: clock() - started, timeout: timeout, queried: result.queried,
                       value: result.fields.first?.value as? String)
}
"""
    )
    sources = [
        native / "Runtime/ObservationBudget.swift",
        native / "Objects/AXRead.swift",
        native / "Read/AXAttributeReader.swift",
        root / "tests/native/NativeReadProbeBudgetTest.swift",
        fixture,
    ]
    executable = tmp_path / "native-read-probe-budget"
    sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    compiled = subprocess.run(
        [compiler, "-swift-version", "6", "-sdk", sdk, *map(str, sources), "-o", str(executable)],
        check=False, capture_output=True, text=True, timeout=120,
    )
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    result = subprocess.run([str(executable)], check=False, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "NativeReadProbeBudget:" in result.stdout
