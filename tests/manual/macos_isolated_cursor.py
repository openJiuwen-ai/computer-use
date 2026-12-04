# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Measure A's cursor during scoped B clicks. Run on A with the viewer closed.

In B's graphical session, with a fresh A-readable evidence directory, run

  python tests/manual/macos_isolated_cursor.py receiver --evidence /Users/Shared/cursor-test

On A, keep the managed B login running, close Apple's viewer, and run

  python tests/manual/macos_isolated_cursor.py verify --account cuaagent --evidence /Users/Shared/cursor-test

The A sampler opens no windows and posts no events. Results summarize cursor
movement, hardware activity and how closely A approached each actual B click.
"""

import argparse
import ctypes
import json
import math
import os
import plistlib
import pwd
import subprocess
import sys
import threading
import time
from itertools import pairwise
from pathlib import Path


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class Sampler:
    def __init__(self):
        quartz = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        self.create = quartz.CGEventCreate
        self.create.argtypes, self.create.restype = [ctypes.c_void_p], ctypes.c_void_p
        self.position = quartz.CGEventGetLocation
        self.position.argtypes, self.position.restype = [ctypes.c_void_p], Point
        self.counter = quartz.CGEventSourceCounterForEventType
        self.counter.argtypes, self.counter.restype = [ctypes.c_int32, ctypes.c_uint32], ctypes.c_uint32
        self.release = cf.CFRelease
        self.release.argtypes, self.release.restype = [ctypes.c_void_p], None
        self.rows = []
        self.error = None
        self.done = threading.Event()

    def collect(self):
        # MouseMoved, mouse drags, then left/right/other button pairs.
        pointer_types = (5, 6, 7, 27, 1, 2, 3, 4, 25, 26)
        try:
            while not self.done.is_set():
                event = self.create(None)
                if not event:
                    raise RuntimeError("Quartz cursor sampler could not obtain a location")
                try:
                    point = self.position(event)
                finally:
                    self.release(event)
                hardware = tuple(self.counter(1, kind) for kind in pointer_types)
                self.rows.append((time.monotonic(), (point.x, point.y), hardware))
                self.done.wait(0.005)
        except (RuntimeError, OSError, ctypes.ArgumentError) as error:
            self.error = error

    def interval(self, begin, end):
        if self.error:
            raise self.error
        samples = [row for row in self.rows if begin <= row[0] <= end]
        if len(samples) < 2:
            raise RuntimeError("Insufficient passive cursor samples")
        return samples


def events(path):
    # A concurrent append may still have an unterminated last line.
    return [json.loads(line) for line in path.read_bytes().split(b"\n")[:-1]]


def summarize(samples, click=None):
    gaps = [following[0] - prior[0] for prior, following in pairwise(samples)]
    points = [row[1] for row in samples]
    hardware_changes = sum(a != b for (_, _, a), (_, _, b) in pairwise(samples))
    result = {
        "samples": len(samples),
        "maxGapMs": round(1000 * max(gaps), 1),
        "cursorChanges": sum(a != b for a, b in pairwise(points)),
        "hardwareChanges": hardware_changes,
    }
    if click:
        target = (click["x"], click["y"])
        result["bPoint"] = target
        near = [math.dist(p, target) <= 2 for p in points]
        result["approachedBPoint"] = any(b and not a for a, b in pairwise(near))
        result["minimumDistanceToBPoint"] = round(min(math.dist(p, target) for p in points))
    return result


def start_receiver(evidence):
    evidence.mkdir(mode=0o755)
    binary = evidence / "CursorProbe.app/Contents/MacOS/CursorProbe"
    binary.parent.mkdir(parents=True)
    source = Path(__file__).with_name("fixtures") / "CursorIsolationProbe.swift"
    subprocess.run(["swiftc", str(source), "-o", str(binary)], check=True)
    info = {
        "CFBundleIdentifier": "local.jiuwen.desktop.cursorisolation",
        "CFBundleName": "CursorProbe",
        "CFBundleExecutable": "CursorProbe",
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
    }
    (binary.parents[1] / "Info.plist").write_bytes(plistlib.dumps(info))
    subprocess.run(["codesign", "-s", "-", "-f", str(binary.parents[2])], check=True)
    subprocess.run(["open", "-n", str(binary.parents[2]), "--args", str(evidence)], check=True)


def run(account, evidence):
    from computer_use import AgentComputer

    log = evidence / "cursor-events.jsonl"
    uid = pwd.getpwnam(account).pw_uid
    first = events(log)[0]
    if uid == os.getuid() or evidence.stat().st_uid != uid or first.get("uid") != uid or first["kind"] != "ready":
        raise RuntimeError("Expected the probe from the dedicated graphical account")
    sampler = Sampler()
    thread = threading.Thread(target=sampler.collect)
    thread.start()
    results = []
    try:
        time.sleep(0.4)
        begin = time.monotonic()
        with AgentComputer(account) as desktop:
            desktop.start()
            controller = desktop._controller  # The test matches B's live driver handshake to its receiver.
            hello = controller.transport._hello["isolatedDesktop"]
            if hello != {"uid": uid, "securitySession": first["audit"]}:
                raise RuntimeError("B probe and SDK are in different graphical sessions")
            app = desktop.app(str(evidence / "CursorProbe.app"))
            app.read()
            targets = {name: app.element([{"identifier": f"probe-{name.lower()}"}]) for name in ("Left", "Right")}
            results.append({"phase": "connectAndRead", **summarize(sampler.interval(begin, time.monotonic()))})
            for name in ["Left", "Right"] * 4:
                idle = time.monotonic()
                time.sleep(0.35)
                results.append({"phase": "idle", **summarize(sampler.interval(idle, time.monotonic()))})
                count = len(events(log))
                # Bracket dispatch with a quiet baseline and a tail for asynchronous delivery.
                begin = time.monotonic() - 0.08
                targets[name].click()
                due = time.monotonic() + 2
                while len(events(log)) == count and time.monotonic() < due:
                    time.sleep(0.01)
                time.sleep(0.15)
                received = events(log)[count:]
                if len(received) != 1 or received[0].get("button") != name or not received[0].get("active"):
                    raise RuntimeError("B did not receive exactly one foreground click on the original button")
                end = time.monotonic()
                if not begin <= received[0]["uptime"] <= end:
                    raise RuntimeError("The receiver and sampler timestamps do not overlap")
                result = {"phase": name, **summarize(sampler.interval(begin, end), received[0])}
                results.append(result)
                if result["approachedBPoint"] and not result["hardwareChanges"]:
                    break
            disconnect = time.monotonic()
        time.sleep(0.2)
        results.append({"phase": "closeClient", **summarize(sampler.interval(disconnect, time.monotonic()))})
    finally:
        sampler.done.set()
        thread.join()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    receiver = commands.add_parser("receiver")
    receiver.add_argument("--evidence", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--account", required=True)
    verify.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "receiver":
        start_receiver(args.evidence.resolve())
    else:
        measured = run(args.account, args.evidence.resolve())
        sys.stdout.write(json.dumps(measured, indent=2) + "\n")
        if any(row.get("approachedBPoint") and not row["hardwareChanges"] for row in measured):
            sys.exit("A cursor approached B's button during a hardware-quiet click. Inspect the recorded phases.")
