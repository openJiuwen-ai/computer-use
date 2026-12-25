# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise optional native reads and the production held-input lifecycle together."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS optional AX observation")
def test_optional_observation_finishes_without_releasing_held_input(tmp_path):
    compiler = os.environ.get("SWIFTC") or shutil.which("swiftc")
    if not compiler:
        pytest.skip("Swift compiler is unavailable")
    root = Path(__file__).resolve().parents[2]
    native = root / "os_adapter/macos/Sources"

    def method(path, signature):
        source = (native / path).read_text()
        start = source.index(signature)
        end = source.index("{", start) + 1
        depth = 1
        while depth:
            depth += (source[end] == "{") - (source[end] == "}")
            end += 1
        return source[start:end]

    production = tmp_path / "ProductionOptionalObservation.swift"
    production.write_text(
        "import Foundation\nimport ApplicationServices\n"
        + "extension ReadPipeline {\n"
        + method("Read/ReadPipeline.swift", "static func collect(_ raw:")
        + "\n}\nextension NativeOperation {\n"
        + "\n".join(
            method("Runtime/NativeOperation.swift", signature)
            for signature in ["func check(", "func stop(_ reason:", "func finish()", "private func close()"]
        )
        + "\n}\n@MainActor extension AXMessaging {\n"
        + method("Objects/AXMessaging.swift", "static func optionalObservation<T>(")
        + "\n}\n"
        + """
@MainActor func identityFallbackTimeout(anchoredRoot: Bool?, branchSeconds: TimeInterval?) -> Float {
    let clock: @Sendable () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
    let started = clock(), deadline = started + 0.1
    let branchDeadline = branchSeconds.map { started + $0 }
    let budget = ObservationBudget(deadline: deadline, startedAt: started, boundsAXReads: true)
    let element = AXUIElementCreateApplication(getpid())
    var sampled: Float = 0
    let readIdentity: (AXUIElement) -> AXRead<ElementIdentity.Facts> = { proxy in
        AXMessaging.optionalObservation(proxy, unavailable: .unavailable(.cannotComplete)) {
            sampled = AXMessaging.configured
            return .value(.init())
        }
    }
"""
        + method("Read/NativeFactCollector.swift", "func identityWithinBudget(")
        + """
    _ = RequestDiagnostics.$observationBudget.withValue(budget) { identityWithinBudget(element) }
    return sampled
}
"""
    )
    sources = [
        native / name
        for name in [
            "Runtime/Failure.swift", "Runtime/Protocol.swift", "Runtime/RequestLifetime.swift",
            "Runtime/NativeMetrics.swift", "Runtime/ObservationBudget.swift", "Control/NativeDragPair.swift",
            "Control/NativeDirectedInputDelay.swift",
            "Contracts/NativePointerActivity.swift", "Control/NativeDragSession.swift", "Read/NativeReadModel.swift",
            "Read/Passes/ResolveNativeReadRequest.swift",
        ]
    ]
    sources += [root / "tests/native/NativeOptionalObservationTest.swift", production]
    executable = tmp_path / "native-optional-observation-test"
    sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    result = subprocess.run(
        [compiler, "-swift-version", "6", "-sdk", sdk, *map(str, sources), "-o", str(executable)],
        capture_output=True, text=True, timeout=120, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=15, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "NativeOptionalObservation:" in result.stdout
