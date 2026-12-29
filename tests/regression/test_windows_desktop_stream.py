# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only WGC check against the built Windows driver and the SDK's real clock."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from computer_use import Computer
from computer_use.frames.ring import new_ring_name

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
