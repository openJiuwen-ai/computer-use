# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Time Windows desktop Device.refresh through the agent's Base64 JPEG.

Run on an unlocked desktop with a UIA-readable app in front. No model calls or
archives. Only --click-toggle sends input, to its own disposable test window.
Keep the desktop idle for that test. Setup, input and validation are outside the timer.

    uv run python tests/manual/windows_async_agent_latency.py --count 80
    uv run python tests/manual/windows_async_agent_latency.py --count 80 --pause-ms 100
    uv run python tests/manual/windows_async_agent_latency.py --count 20 --input-floor
    uv run python tests/manual/windows_async_agent_latency.py --count 30 --click-toggle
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
import tempfile
import threading
import time
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.realtime_interface import Runtime
from PIL import Image
from windows_async_agent import check_image, compile_fixture, foreground, start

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


def click_toggle(runtime, frame, process):
    """Stop if the disposable target is no longer the foreground receiver."""
    tree = frame.view.state()["tree"]
    ref = re.search(r"(?m)^[ \t]*(\d+) .*TestToggle", tree)
    if not ref or Path(process.args[0]).stem not in tree:
        raise SystemExit("Test control not found in the delivered tree")
    if process.poll() is not None or foreground() != process.pid:
        raise SystemExit("Fixture lost foreground")
    if not runtime.execute(f"click {ref[1]}", frame=frame.view).ok:
        raise SystemExit("Test click failed")
    return runtime._floor  # pylint: disable=protected-access


def check_toggle(frame, log, index):
    """Verify the actual application event, UIA state and delivered indicator."""
    expected = bool(index % 2)
    events = log.read_text(encoding="utf-8").splitlines()
    if len(events) != index + 1 or events[-1] != f"seed|{expected}":
        raise SystemExit("Unexpected checkbox events")
    state = frame.view.state()
    value = "on" if expected else "off"
    if not re.search(rf"(?m)\({value}[,)].*TestToggle", state["tree"]):
        raise SystemExit("Checkbox state mismatch")
    part = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + frame.image}}
    check_image([part], state, (50, 205, 50) if expected else (30, 144, 255))


async def measure(count, input_floor, pause_ms, *, toggle=None):
    """Time one initial refresh and count back-to-back repeats in the same session."""
    journal = Journal()
    journal.begin(Trace(None, PROVIDERS["deepseek"]))
    elapsed = []
    images = []
    active = ctypes.windll.user32.GetForegroundWindow
    active.restype = ctypes.c_void_p
    window = active()
    hits = tree_cache.stats()["hits"]
    with Runtime("hybrid", interval=None, action_gap=0.02, prefer_diff=True, allow_image_fallback=True) as runtime:
        device = Device(runtime, journal, threading.Event())
        for index in range(count + 1):
            if index and pause_ms:
                await asyncio.sleep(pause_ms / 1000)
            floor = mark_input(runtime) if input_floor and index else 0.0
            if toggle and index:
                floor = click_toggle(runtime, device.current, toggle[0])
            started = time.perf_counter_ns()
            await device.refresh()
            elapsed.append((time.perf_counter_ns() - started) / 1e6)
            if not window or active() != window:
                raise SystemExit("Foreground window changed during measurement")
            images.append(check(device.current, floor))
            if toggle:
                check_toggle(device.current, toggle[1], index)
    # Decode every delivered image without adding decoder time to the gap
    # between agent requests. The requested cadence affects UIA cache expiry.
    for jpeg in images:
        with Image.open(BytesIO(jpeg)) as image:
            image.load()
    repeats = sorted(elapsed[1:])
    return {
        "count": count,
        "input_floor": input_floor,
        "click_toggle": toggle is not None,
        "tree_cache_hits": tree_cache.stats()["hits"] - hits,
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
    parser.add_argument("--count", type=int, help="repeat count excluding the first frame (80, or 30 for clicks)")
    parser.add_argument("--pause-ms", type=int, default=0, help="delay between agent requests, outside the timer")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--input-floor", action="store_true", help="require post-input freshness on every repeat")
    inputs.add_argument("--click-toggle", action="store_true", help="click the test app's checkbox before each repeat")
    args = parser.parse_args()
    if args.count is None:
        args.count = 30 if args.click_toggle else 80
    if args.count < 1 or sys.platform != "win32":
        parser.error("Requires Windows and a positive repeat count")
    if args.pause_ms < 0:
        parser.error("Pause must be nonnegative")
    logging.disable(logging.CRITICAL)
    try:
        with ExitStack() as stack:
            toggle = None
            if args.click_toggle:
                directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
                exe = directory / f"Probe{uuid4().hex[:8]}.exe"
                compile_fixture(exe)
                toggle = start(stack, exe, "activate")
                if foreground() != toggle[0].pid:
                    raise SystemExit("Test window did not acquire foreground")
            result = asyncio.run(measure(args.count, args.input_floor, args.pause_ms, toggle=toggle))
    except Exception as exc:  # noqa: BLE001 - never echo native errors containing private desktop content
        raise SystemExit(f"Measurement failed ({type(exc).__name__})") from None
    sys.stdout.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
