# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the Windows native decision and receipt paths with controlled providers."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_native_intent_mechanisms(tmp_path):
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        pytest.skip("The portable Windows mechanism tests require the .NET SDK.")
    project = Path(__file__).resolve().parents[2] / "native/windows/IntentTests.csproj"
    subprocess.run([dotnet, "build", project, "--artifacts-path", tmp_path, "--nologo", "-v:q"], check=True)
    subprocess.run([dotnet, tmp_path / "bin/IntentTests/debug/IntentTests.dll"], check=True)
