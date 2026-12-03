# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run the driver's XCTest suites in the full macOS regression job."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="the macOS driver uses AppKit")
def test_macos_driver_xctest():
    swift = shutil.which("swift")
    if swift is None:
        pytest.skip("the native macOS regression requires the Swift toolchain")
    package = Path(__file__).resolve().parents[3] / "os_adapter/macos"
    subprocess.run([swift, "test", "--package-path", package], check=True)
