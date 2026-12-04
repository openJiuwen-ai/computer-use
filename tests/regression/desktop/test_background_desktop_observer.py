# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS observer fixture")
def test_original_foreground_window_survives_a_same_process_overlay():
    observer = Path(__file__).resolve().parents[2] / "manual/fixtures/BackgroundDesktopObserver.swift"
    replay = """
func row(_ id: Int, _ owner: pid_t, _ frame: CGRect) -> Window {
    Window([kCGWindowNumber as String: id, kCGWindowOwnerPID as String: owner,
            kCGWindowLayer as String: 0, kCGWindowBounds as String: frame.dictionaryRepresentation])!
}
let document = row(106, 709, CGRect(x: 400, y: 100, width: 1700, height: 1080))
let overlay = row(23387, 709, CGRect(x: 836, y: 37, width: 532, height: 383))
let target = row(6809, 30378, CGRect(x: 1300, y: 500, width: 450, height: 300))
let sibling = row(107, 709, document.frame)
let initial = [overlay, sibling, document, target]
let bound = ForegroundWindowGuard(windows: initial, pid: 709, focusedWindowID: 106)!
emit(["window": bound.window.id, "source": bound.source,
      "initial": bound.state(in: initial, targets: [30378]),
      "raised": bound.state(in: [target, document], targets: [30378]),
      "gone": bound.state(in: [sibling, target], targets: [30378]),
      "reusedByTarget": bound.state(in: [row(106, 30378, document.frame)], targets: [30378])])
for id: Int? in [nil, target.id, 999] {
    let fallback = ForegroundWindowGuard(windows: initial, pid: 709, focusedWindowID: id)!
    emit(["window": fallback.window.id, "source": fallback.source])
}
"""
    execution = subprocess.run(
        ["swift", "-D", "DESKTOP_OBSERVER_TEST", "-"],
        input=observer.read_text() + "\n" + replay, text=True, capture_output=True, timeout=60, check=False,
    )
    assert execution.returncode == 0, execution.stderr
    selected, *fallbacks = map(json.loads, execution.stdout.splitlines())
    assert selected["window"] == 106
    assert selected["source"] == "AXFocusedWindow"
    assert selected["initial"]["overlapAbove"] == []
    assert selected["initial"]["overlappingTargetWindowIDs"] == [6809]
    assert selected["initial"]["sameOwnerOverlapAbove"] == [23387, 107]
    assert selected["raised"]["overlapAbove"] == [6809]
    assert selected["gone"]["guardPresent"] is False
    assert selected["reusedByTarget"]["guardPresent"] is False
    assert [(row["window"], row["source"]) for row in fallbacks] == [(23387, "CGWindowList")] * 3
