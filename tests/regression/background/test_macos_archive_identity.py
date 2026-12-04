# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from pathlib import Path

from computer_use_native_tools import backend_artifacts

ROOT = Path(__file__).resolve().parents[3]


def test_macos_native_archive_fingerprint_tracks_the_executable_target(tmp_path):
    for name in (
        "scripts/native.py", "scripts/backend_artifacts.py", "scripts/distribution.py", "scripts/macos_signing.py",
        "scripts/pointer.py", "computer_use_engine/json.py", "computer_use_engine/protocol/session.py",
        "computer_use_engine/interaction/read/presentation/formatting.py",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / name).read_bytes())
    mac = tmp_path / "os_adapter/macos"
    source = mac / "Sources/Driver.swift"
    test = mac / "Tests/DriverTests.swift"
    for path in (source, test):
        path.parent.mkdir(parents=True)
        path.write_text("// original\n")
    (mac / "Package.swift").write_bytes((ROOT / "os_adapter/macos/Package.swift").read_bytes())
    initial = backend_artifacts.fingerprint(tmp_path, "macos-arm64")
    test.write_text("// only the test target changed\n")
    assert backend_artifacts.fingerprint(tmp_path, "macos-arm64") == initial
    source.write_text("// executable source changed\n")
    assert backend_artifacts.fingerprint(tmp_path, "macos-arm64") != initial
