# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compile and exercise the real native gesture owner without desktop input."""

import json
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
        native / "Control/NativeDragPair.swift",
        native / "Control/NativeDirectedInputDelay.swift",
        native / "Contracts/NativePointerActivity.swift",
        native / "Control/NativeDragSession.swift",
        native / "Control/NativeAppDragEvents.swift",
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


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS native driver")
def test_native_read_timeout_preserves_pending_click_and_releases_held_drag(tmp_path):
    compiler = os.environ.get("SWIFTC") or shutil.which("swiftc")
    if not compiler:
        pytest.skip("Swift compiler is unavailable")
    root = Path(__file__).resolve().parents[2]
    native = root / "os_adapter/macos/Sources"
    execution = (native / "Runtime/NativeExecution.swift").read_text()

    def production_method(source, signature):
        start = source.index(signature)
        opening = source.index("{", start)
        depth = 1
        end = opening + 1
        while depth:
            depth += (source[end] == "{") - (source[end] == "}")
            end += 1
        return source[start:end]

    # Exercise the real protocol timeout callback and its production fan-out.
    # The receiver fixture substitutes OS windows, never cancellation policy.
    methods = tmp_path / "NativeExecutionCancellation.swift"
    methods.write_text(
        "extension NativeExecution {\n"
        + production_method(execution, "func cancel()")
        + "\n"
        + production_method(execution, "private func stopObservingClicks(")
        + "\n}\n"
        + "extension PendingClick {\n"
        + "\n".join(
            production_method((native / "Runtime/NativeOperation.swift").read_text(), signature)
            for signature in ["func observeCompletedClick()", "func stop(_ reason:", "func finishForegroundReturn("]
        )
        + "\n}\n"
    )
    sources = [
        native / name
        for name in [
            "Runtime/Failure.swift",
            "Runtime/Protocol.swift",
            "Runtime/RequestLedger.swift",
            "Runtime/RequestLifetime.swift",
            "Runtime/NativeMetrics.swift",
            "Runtime/ObservationBudget.swift",
            "Runtime/Driver.swift",
            "Contracts/NativeGlobalInputKind.swift",
            "Control/NativeDragPair.swift",
            "Control/NativeDirectedInputDelay.swift",
            "Contracts/NativePointerActivity.swift",
            "Control/NativeDragSession.swift",
        ]
    ]
    sources.extend([root / "tests/native/NativeDriverTimeoutTest.swift", methods])
    executable = tmp_path / "native-driver-timeout-test"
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
    assert "NativeDriverTimeout:" in result.stdout
    replies = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    hellos = [reply for reply in replies if reply.get("id") == 0]
    expected = {
        "nativeWindowPreviewV1", "nativeApplicationPreviewV1", "nativeOptionalObservationBudgetV1",
        "nativeGlobalInput:drag_begin", "nativeGlobalInput:drag_move", "nativeGlobalInput:drag_end",
    }
    assert hellos and all(expected <= set(reply["result"]["capabilities"]) for reply in hellos)
    operations = {
        "showWindow", "click", "scroll", "drag", "key", "insert", "paste", "drag_begin", "drag_move", "drag_end",
    }
    for reply in hellos:
        advertised = [cap for cap in reply["result"]["capabilities"] if cap.startswith("nativeGlobalInput:")]
        assert sorted(advertised) == sorted("nativeGlobalInput:" + name for name in operations)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS native operation seal")
def test_app_drag_release_matches_actual_dispatch_and_operation_seal(tmp_path):
    compiler = os.environ.get("SWIFTC") or shutil.which("swiftc")
    if not compiler:
        pytest.skip("Swift compiler is unavailable")
    root = Path(__file__).resolve().parents[2]
    native = root / "os_adapter/macos/Sources"
    operation = (native / "Runtime/NativeOperation.swift").read_text()
    start = operation.index("func execute(")
    end = operation.index("\n    func stop(_ reason:", start)
    app_unit = (native / "Control/NativeAppDragUnit.swift").read_text()
    release_start = app_unit.index("        let check:")
    release_end = app_unit.index("        let request =", release_start)
    release = app_unit[release_start:release_end]
    generated = tmp_path / "ProductionAppDragRelease.swift"
    generated.write_text(
        "import Foundation\nimport CoreGraphics\n"
        + "extension NativeOperation {\n" + operation[start:end] + "\n}\n"
        + "extension ReleaseUnit {\n@MainActor static func end(operation: NativeOperation, "
        + "receipt: FixtureReceipt, access: FixtureAccess, scope: NativeDragSession.Scope) async throws {\n"
        + 'let kind = "drag_end"\n' + release + "\n}\n}\n"
    )
    sources = [native / name for name in [
        "Runtime/Failure.swift", "Runtime/Protocol.swift", "Runtime/RequestLedger.swift",
        "Runtime/RequestLifetime.swift", "Runtime/NativeMetrics.swift", "Runtime/ObservationBudget.swift",
        "Control/NativeDragPair.swift", "Control/NativeDirectedInputDelay.swift",
        "Contracts/NativePointerActivity.swift", "Control/NativeDragSession.swift",
    ]]
    sources += [root / "tests/native/NativeAppDragReleaseReceiptTest.swift", generated]
    executable = tmp_path / "native-app-drag-release-receipt"
    sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
    compiled = subprocess.run(
        [compiler, "-swift-version", "6", "-sdk", sdk, *map(str, sources), "-o", str(executable)],
        capture_output=True, text=True, timeout=120, check=False,
    )
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=15, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "NativeAppDragReleaseReceipt:" in result.stdout
