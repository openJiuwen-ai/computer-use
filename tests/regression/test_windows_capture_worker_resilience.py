# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Warm Windows capture helper survival and low-latency post-input capture."""

import base64
import io
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "os_adapter/windows/.build/computer-use-capture.exe"
DRIVER = ROOT / "os_adapter/windows/.build/computer-use-driver.exe"
FIXTURES = Path(__file__).with_name("windows_fixtures")
CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="Windows capture worker"),
    pytest.mark.skipif(not HELPER.is_file() or not DRIVER.is_file(), reason="Windows capture helper is unavailable"),
]


def _tiny_png_b64() -> str:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (255, 255, 255)).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def test_capture_worker_stays_warm_after_request_failure():
    proc = subprocess.Popen(
        [str(HELPER)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(
            json.dumps(
                {
                    "id": 1,
                    "route": "wgc",
                    "handle": 0,
                    "pid": 0,
                    "started": "0",
                    "maxDimension": 512,
                    "visualText": False,
                }
            )
            + "\n"
        )
        proc.stdin.flush()
        first = json.loads(proc.stdout.readline())
        assert first["id"] == 1
        assert "error" in first
        assert proc.poll() is None

        proc.stdin.write(
            json.dumps(
                {
                    "id": 2,
                    "route": "ocr",
                    "png": _tiny_png_b64(),
                    "width": 16,
                    "height": 16,
                }
            )
            + "\n"
        )
        proc.stdin.flush()
        second_line = proc.stdout.readline()
        assert second_line, "capture helper exited after the first failed request"
        second = json.loads(second_line)
        assert second["id"] == 2
        assert "visualText" in second
    finally:
        proc.kill()
        proc.wait(timeout=5)


def test_stream_frame_confirmed_before_the_input_is_not_reused_as_post_input_pixels():
    output = subprocess.run(
        [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(FIXTURES / "frame_stream_fresh.ps1"), "-Driver", str(DRIVER),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout
    result = json.loads(output.strip().splitlines()[-1])
    assert result == {"stale": False, "fresh": True}


@pytest.mark.skipif(not CSC.is_file(), reason="csc is unavailable")
def test_static_window_post_input_observations_avoid_double_half_second_stall(tmp_path):
    from computer_use import Computer

    exe = tmp_path / "static_target.exe"
    subprocess.run(
        [
            str(CSC), "/nologo", "/target:winexe", f"/out:{exe}", "/r:System.Windows.Forms.dll",
            str(FIXTURES / "static_target.cs"),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    ready = tmp_path / "ready"
    proc = subprocess.Popen([str(exe), str(ready), f"CUA capture {uuid.uuid4().hex[:8]}"])
    try:
        deadline = time.monotonic() + 10.0
        while not ready.is_file() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.is_file()

        with Computer() as computer:
            app = computer.app("static_target")
            target = app.element("Static target")
            app.read(view="image")  # Warm up window binding & live stream.
            durations = []
            for _ in range(3):
                t0 = time.perf_counter()
                res = target.click()
                durations.append(time.perf_counter() - t0)
                assert res.status in ("dispatched", "verified")
            # Previously each post-input observed click stalled >= 0.6s–1.0s
            # (500ms SettleRecentInput + 500ms WaitFresh timeout + WGC fallback).
            assert min(durations) < 0.45, f"post-input observed click remained stalled: {durations}"
    finally:
        proc.kill()
        proc.wait(timeout=5)
