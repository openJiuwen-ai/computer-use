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


def supplement(delay, calls, pause_ms=0):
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
            "-PauseMs",
            str(pause_ms),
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


def test_worker_slower_than_a_short_retry_recovers_the_full_budget():
    # One stall past the whole budget, then snapshots that take 600 ms: longer than the
    # short retry but well inside the normal budget. The pauses let each late reply land.
    result = supplement("1.5,0.6", 4, pause_ms=1700)
    calls = result["calls"]
    assert result["workers"] == 1
    assert not calls[0]["snapshot"] and not calls[1]["snapshot"]
    assert calls[2]["snapshot"] and calls[3]["snapshot"], calls


def test_responsive_worker_still_supplements_every_read():
    result = supplement(0, 2)
    assert result["workers"] == 1
    assert all(call["snapshot"] for call in result["calls"])
