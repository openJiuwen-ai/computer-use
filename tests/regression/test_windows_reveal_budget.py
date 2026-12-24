# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window input never restores a minimized window when the request cannot also send to it."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "os_adapter/windows/.build/computer-use-driver.exe"
FIXTURE = Path(__file__).with_name("windows_fixtures") / "reveal_budget.ps1"

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="Windows window restore"),
    pytest.mark.skipif(not DRIVER.is_file(), reason="Windows driver is not built"),
]


def reveal(budget_ms):
    output = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(FIXTURE),
         "-Driver", str(DRIVER), "-BudgetMs", str(budget_ms)],
        capture_output=True, text=True, check=True, timeout=60,
    ).stdout
    return json.loads(output.strip().splitlines()[-1])


def test_tight_budget_fails_before_restoring_the_minimized_window():
    result = reveal(100)
    assert result == {"minimizedBefore": True, "code": "deadline_exceeded", "effect": False, "minimizedAfter": True}


def test_ample_budget_still_restores_the_minimized_window():
    result = reveal(3000)
    assert result == {"minimizedBefore": True, "code": None, "effect": True, "minimizedAfter": False}
