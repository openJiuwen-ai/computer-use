# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Time Windows desktop Device.refresh through the agent's Base64 JPEG.

Run on an unlocked desktop with a UIA-readable app in front. No model calls,
input dispatch or archives. Runtime setup and validation are outside the timer.

    uv run python tests/manual/windows_async_agent_latency.py --count 80
    uv run python tests/manual/windows_async_agent_latency.py --count 80 --pause-ms 100
    uv run python tests/manual/windows_async_agent_latency.py --count 20 --input-floor
"""

import argparse
import asyncio
import base64
import ctypes
import json
import logging
import math
import re
import statistics
import sys
import threading
import time
from io import BytesIO

from computer_use.realtime_interface import Runtime
from PIL import Image

from computer_use_agent.async_agent.common import PROVIDERS
from computer_use_agent.async_agent.device import Device
from computer_use_agent.async_agent.journal import Journal
from computer_use_agent.async_agent.wire import Trace


def mark_input(runtime):
    """Reproduce the runtime's post-dispatch freshness barrier without sending input."""
    # pylint: disable=protected-access
    with runtime._state:
        runtime._floor = time.time()
        runtime._epoch += 1
        return runtime._floor


def check(frame, floor):
    """Reject image-only fallback and validate the exact bytes available to the agent."""
    state = frame.view.state()
    if frame.view.issues or not re.search(r"(?m)^Tree: full\b", state.get("tree", "")):
        raise SystemExit("Incomplete foreground accessibility tree")
    shot = frame.view.image
    if not shot or not shot.frame:
        raise SystemExit("Missing desktop frame")
    if shot.frame.kind != "desktop" or shot.frame.confirmed_at < floor:
        raise SystemExit("Missing or stale desktop frame")
    jpeg = base64.b64decode(frame.image, validate=True)
    screen = state["screen"]
    with Image.open(BytesIO(jpeg)) as image:
        if jpeg != shot.jpeg or image.format != "JPEG" or image.size != (screen["width"], screen["height"]):
            raise SystemExit("Invalid delivered JPEG")
    return jpeg


async def measure(count, input_floor, pause_ms):
    """Time one initial refresh and count back-to-back repeats in the same session."""
    journal = Journal()
    journal.begin(Trace(None, PROVIDERS["deepseek"]))
    elapsed = []
    images = []
    foreground = ctypes.windll.user32.GetForegroundWindow
    foreground.restype = ctypes.c_void_p
    window = foreground()
    with Runtime("hybrid", interval=None, action_gap=0.02, prefer_diff=True, allow_image_fallback=True) as runtime:
        device = Device(runtime, journal, threading.Event())
        for index in range(count + 1):
            if index and pause_ms:
                await asyncio.sleep(pause_ms / 1000)
            floor = mark_input(runtime) if input_floor and index else 0.0
            start = time.perf_counter_ns()
            await device.refresh()
            elapsed.append((time.perf_counter_ns() - start) / 1e6)
            if not window or foreground() != window:
                raise SystemExit("Foreground window changed during measurement")
            images.append(check(device.current, floor))
    # Decode every delivered image without adding decoder time to the gap
    # between agent requests. The requested cadence affects UIA cache expiry.
    for jpeg in images:
        with Image.open(BytesIO(jpeg)) as image:
            image.load()
    repeats = sorted(elapsed[1:])
    return {
        "count": count,
        "input_floor": input_floor,
        "pause_ms": pause_ms,
        "first_ms": round(elapsed[0], 2),
        "p50_ms": round(statistics.median(repeats), 2),
        "p95_ms": round(repeats[math.ceil(0.95 * count) - 1], 2),
        "max_ms": round(repeats[-1], 2),
        "at_least_100_ms": sum(value >= 100 for value in repeats),
    }


def main():
    """Report aggregate latency only, even when a native error includes desktop content."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=80, help="repeat count excluding the first frame")
    parser.add_argument("--pause-ms", type=int, default=0, help="delay between agent requests, outside the timer")
    parser.add_argument("--input-floor", action="store_true", help="require post-input freshness on every repeat")
    args = parser.parse_args()
    if args.count < 1 or sys.platform != "win32":
        parser.error("Requires Windows and a positive repeat count")
    if args.pause_ms < 0:
        parser.error("Pause must be nonnegative")
    logging.disable(logging.CRITICAL)
    try:
        result = asyncio.run(measure(args.count, args.input_floor, args.pause_ms))
    except Exception as exc:  # noqa: BLE001 - never echo native errors containing private desktop content
        raise SystemExit(f"Measurement failed ({type(exc).__name__})") from None
    sys.stdout.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
