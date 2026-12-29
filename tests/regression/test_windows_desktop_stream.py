# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only desktop capture checks against the built Windows driver and the SDK's real clock."""

import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from computer_use import Computer
from computer_use.frames.ring import FrameRing, new_ring_name

BUILD = Path(__file__).resolve().parents[2] / "os_adapter/windows/.build"

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop capture"),
    pytest.mark.skipif(not (BUILD / "computer-use-capture.exe").is_file(), reason="build the Windows driver first"),
]


def test_capture_worker_handles_zero_fps_on_its_private_pipe():
    # Public watches reject invalid rates. The worker historically clamps a
    # zero rate to 1 FPS and exits cleanly when its parent closes the pipe.
    params = {"name": new_ring_name(), "kind": "desktop", "fps": 0, "slots": 3}
    subprocess.run(
        [BUILD / "computer-use-capture.exe", "--frame-stream"],
        input=json.dumps(params) + "\n", text=True, capture_output=True, timeout=5, check=True,
    )


def test_wgc_checkpoint_can_request_a_sample_between_scheduled_frames():
    # At 1 FPS the next regular sample will miss the deadline. Even on a
    # static display an explicit request should get new compositor evidence.
    with Computer(allow_global_input=False) as computer, computer.watch(fps=1) as stream:
        first = stream.latest(timeout=2)
        before = time.perf_counter_ns()
        mark = stream.checkpoint()
        assert before <= mark <= time.perf_counter_ns()
        after = stream.latest(confirmed_after=mark, timeout=0.75)
        assert first.confirmed_monotonic_ns < mark <= after.confirmed_monotonic_ns <= time.perf_counter_ns()
        assert after.captured_monotonic_ns <= after.confirmed_monotonic_ns
        assert after.frame_id.partition(":")[0] == first.frame_id.partition(":")[0]
        qpc_age = (time.perf_counter_ns() - after.confirmed_monotonic_ns) / 1e9
        assert abs(time.time() - after.confirmed_at - qpc_age) < 0.05
        # Alternate another checkpoint with frame delivery. A stale pool
        # wakeup must neither satisfy the mark nor swallow the next request.
        for _ in range(4):
            mark = stream.checkpoint()
            frame = stream.latest(confirmed_after=mark, timeout=0.75)
            assert frame.confirmed_monotonic_ns >= mark
            assert len(frame.pixels) == 4 * frame.width * frame.height
            assert frame.frame_id.partition(":")[0] == first.frame_id.partition(":")[0]


def test_desktop_screen_copy_publishes_fresh_full_monitor_pixels_on_the_original_ring():
    """Exercise the fallback directly even on Windows hosts where WGC starts normally."""
    name = new_ring_name()
    params = {"name": name, "kind": "desktop", "fps": 1, "slots": 3, "screenCopy": True}
    with ThreadPoolExecutor(max_workers=1) as reader, subprocess.Popen(
        [BUILD / "computer-use-capture.exe", "--frame-stream"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as worker:
        try:
            started = time.perf_counter_ns()
            worker.stdin.write(json.dumps(params) + "\n")
            worker.stdin.flush()
            ready = reader.submit(worker.stdout.readline).result(timeout=5)
            assert ready.startswith("ready ")
            width, height = map(int, ready.split()[1:])
            ring = FrameRing.open(name)
            try:
                initial = ring.header()
                assert initial["kind"] == "desktop" and initial["window_id"] == 0
                assert initial["scale"] == (1, 1)
                assert (initial["width"], initial["height"]) == (width, height)
                assert initial["latest"] >= 1
                mark = time.perf_counter_ns()
                assert started <= initial["captured_monotonic_ns"] <= initial["confirmed_monotonic_ns"] <= mark
                worker.stdin.write(f"{mark}\n")
                worker.stdin.flush()
                deadline = time.monotonic() + 0.85
                slot = ring.latest(confirmed_after=mark)
                while slot is None and time.monotonic() < deadline:
                    time.sleep(0.005)
                    slot = ring.latest(confirmed_after=mark)
                assert slot is not None
                assert len(slot["pixels"]) == width * height * 4
                assert mark <= slot["header"]["confirmed_monotonic_ns"] <= time.perf_counter_ns()
                assert slot["header"]["origin"] == initial["origin"]
            finally:
                ring.close()
            worker.stdin.close()
            assert worker.wait(timeout=3) == 0
        finally:
            if worker.poll() is None:
                worker.kill()
