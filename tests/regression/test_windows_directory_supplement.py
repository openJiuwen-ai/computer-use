# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A slow UIA desktop directory worker costs one read budget, not one budget and a cold restart per read."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "os_adapter/windows/.build/computer-use-driver.exe"
FIXTURE = Path(__file__).with_name("windows_fixtures") / "directory_supplement.ps1"

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="Windows directory worker"),
    pytest.mark.skipif(not DRIVER.is_file(), reason="Windows driver is not built"),
]


def supplement(delay, calls):
    output = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(FIXTURE),
            "-Driver",
            str(DRIVER),
            "-Python",
            sys.executable,
            "-DelaySeconds",
            str(delay),
            "-Calls",
            str(calls),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout
    return json.loads(output.strip().splitlines()[-1])


def test_slow_worker_is_kept_and_later_reads_do_not_wait_again():
    result = supplement(1.5, 3)
    first, *later = result["calls"]
    assert result["workers"] == 1
    assert not first["snapshot"] and first["ms"] >= 1000
    assert all(not call["snapshot"] and call["ms"] < 300 for call in later)


def test_responsive_worker_still_supplements_every_read():
    result = supplement(0, 2)
    assert result["workers"] == 1
    assert all(call["snapshot"] for call in result["calls"])
