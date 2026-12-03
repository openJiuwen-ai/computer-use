# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the read engine with the toolchain declared by its crate."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def test_rust_accessibility_suite():
    cargo = shutil.which("cargo")
    if cargo is None:
        pytest.skip("the native accessibility regression requires Cargo")
    crate = Path(__file__).resolve().parents[3] / "computer_use_engine/interaction/read/accessibility"
    subprocess.run([cargo, "test", "--locked"], cwd=crate, env={**os.environ, "PYO3_PYTHON": sys.executable}, check=True)
