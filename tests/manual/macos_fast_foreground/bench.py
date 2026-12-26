# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""End-to-end macOS foreground experiment. Only the spawned fixture accepts global input."""

import argparse
import json
import math
import os
import select
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from computer_use import Computer, paths
from computer_use.session.results import display_read_results

PAGE_SIZE = 60
clock = time.perf_counter


def ms(since):
    return round(1000 * (clock() - since), 3)


def describe(values):
    samples = sorted(values)
    return {
        "n": len(samples),
        "p50": samples[math.ceil(len(samples) * 0.5) - 1],
        "p95": samples[math.ceil(len(samples) * 0.95) - 1],
        "max": samples[-1],
        "ge100": sum(t >= 100 for t in samples),
    }


@contextmanager
def launch(*args):
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            yield proc
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()


def launch_reader(args):
    flags = ["--all-rows"] if args.all_rows else []
    return launch(args.bin / "read", str(args.workers), *flags)


def request(reader, command="read"):
    reader.stdin.write((command + "\n").encode())
    reader.stdin.flush()
    if not select.select([reader.stdout], [], [], 15)[0]:
        raise TimeoutError("No AX reader response")
    return json.loads(reader.stdout.readline())


def visible(frame, pid, page):
    if not frame or frame["pid"] != pid or frame["limited"] or frame["failures"]:
        raise RuntimeError("Foreground changed or AX traversal incomplete")
    buttons = [node for node in frame["items"] if node["role"] == "AXButton" and node["label"].startswith("Probe-")]
    targets = {int(node["label"][6:]): node for node in buttons}
    expected = set(range(page * PAGE_SIZE, (page + 1) * PAGE_SIZE))
    if len(buttons) != PAGE_SIZE or targets.keys() != expected:
        raise ValueError(
            f"Page {page}: missing {len(expected - targets.keys())}, extra {len(targets.keys() - expected)}"
        )
    return targets


def has_global_hid(result):
    if not result.impact:
        return False
    attempts = (attempt.actual for attempt in result.impact.attempts if attempt.actual)
    return any(effect.transport == "globalHID" for actual in attempts for effect in actual.effects)


def input_and_check(client, reader, fixture, node, key, expected):
    start = clock()
    left, top, width, height = node["rect"]
    x, y = round(left + width / 2), round(top + height / 2)
    hit = request(reader, f"guard {fixture.pid} {x} {y}")
    if not hit or hit["owner"] != fixture.pid or node["label"] not in hit["labels"]:
        raise RuntimeError("Probe is no longer the foreground hit target, stopping before dispatch")
    dispatch = clock()
    result = client.press_key("n") if key else client.click(at=(x, y))
    sdk_ms = ms(dispatch)
    if not select.select([fixture.stdout], [], [], 1)[0]:
        raise TimeoutError("No receipt from fixture")
    receipt = tuple(map(int, fixture.stdout.readline().split()))
    duration = ms(start)
    if receipt[:2] != expected:
        raise RuntimeError(f"Expected {expected} at {(x, y)}, received id/page/origin/cursor {receipt}")
    if not key and (x, y) != receipt[4:]:
        raise RuntimeError(f"Pointer moved from {(x, y)}, received id/page/origin/cursor {receipt}")
    if not has_global_hid(result):
        raise RuntimeError("Missing global input evidence")
    return sdk_ms, duration


def run_fixture(args, client):
    samples = []
    with (
        launch(args.bin / "fixture", args.ui, str(args.pages)) as fixture,
        launch_reader(args) as reader,
    ):
        wait_start = clock()
        while True:
            frame = request(reader, f"read {fixture.pid}")
            if frame and frame["pid"] == fixture.pid:
                try:
                    visible(frame, fixture.pid, 0)
                    break
                except ValueError:
                    pass
            if ms(wait_start) > 15000 or fixture.poll() is not None:
                raise TimeoutError("Fixture not ready")
            time.sleep(0.05)
        startup = ms(wait_start)
        page = 0
        for i in range(args.samples + args.keys):
            start = clock()
            frame = request(reader, f"read {fixture.pid}")
            read_ms = ms(start)
            targets = visible(frame, fixture.pid, page)
            key = i >= args.samples
            button_id = PAGE_SIZE * page + (i * 17 + 7) % PAGE_SIZE
            page = (page + 1) % args.pages
            sdk, ack = input_and_check(
                client, reader, fixture, targets[button_id], key, (-1 if key else button_id, page)
            )
            samples.append(
                {"read": read_ms, "sdk": sdk, "ack": ack, "cycle": ms(start), "visited": frame["visited"], "key": key}
            )
        visible(request(reader, f"read {fixture.pid}"), fixture.pid, page)
    return {"ready_ms": startup, "samples": samples}


def run_front(args):
    # No input or activation. Keep only counts and timings for real applications.
    samples = []
    pid = None
    start = clock()
    with launch_reader(args) as reader:
        for i in range(args.samples + 1):
            frame = request(reader, f"read {pid}" if pid else "read")
            read_ms = ms(start)
            if not frame or not frame["items"] or (pid and pid != frame["pid"]):
                raise RuntimeError("No stable front window")
            pid = frame["pid"]
            items = frame["items"]
            sample = {
                "read": read_ms,
                "visited": frame["visited"],
                "delivered": len(items),
                "labeled": sum(bool(n.get("value") or n["label"]) for n in items),
                "clipped": frame["clipped"],
                "failures": frame["failures"],
                "limited": frame["limited"],
            }
            if i:
                samples.append(sample)
            else:
                first = sample
            start = clock()
    return {"first": first, "samples": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ui", choices=["native", "web", "table", "front"])
    parser.add_argument("--bin", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--all-rows", action="store_true", help="Follow both table indexes for comparison")
    parser.add_argument("--driver", type=Path, help="Direct executable of the SDK driver to test")
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--keys", type=int, default=10)
    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument("--cold", action="store_true", help="Include lazy driver launch in the first input")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 1 <= args.workers <= 16:
        parser.error("Need 1 to 16 workers")
    if args.pages < 2 or args.keys < 0 or args.samples < 1:
        parser.error("Need at least 2 pages, 1 click and a nonnegative number of keys")
    summary = {"ui": args.ui, "workers": args.workers, "all_rows": args.all_rows}
    if args.ui == "front":
        report = run_front(args)
        rows = report["samples"]
        summary.update(
            first=report["first"],
            read=describe([row["read"] for row in rows]),
            incomplete=sum(bool(row["limited"] or row["failures"]) for row in rows),
            visited=[min(r["visited"] for r in rows), max(r["visited"] for r in rows)],
            delivered=[min(r["delivered"] for r in rows), max(r["delivered"] for r in rows)],
        )
    else:
        if args.driver:
            os.environ["COMPUTER_USE_MACOS_DRIVER"] = "parent"
            paths.MACOS_PARENT_DRIVER = args.driver.resolve(strict=True)
        summary.update(
            driver=paths.native_driver()["command"], pages=args.pages, overlay=os.getenv("COMPUTER_USE_POINTER") != "0"
        )
        with Computer(allow_global_input=True, input_mode="foreground") as client, display_read_results(lambda _: None):
            if not args.cold:
                start = clock()
                client.list_apps()
                summary["sdk_list_apps_ms"] = ms(start)
            report = run_fixture(args, client)
        summary["ready_ms"] = report["ready_ms"]
        for key in (False, True):
            rows = [r for r in report["samples"] if r["key"] == key]
            if rows:
                summary["keys" if key else "clicks"] = {
                    k: describe([r[k] for r in rows]) for k in ("read", "sdk", "ack", "cycle")
                }
    if args.output:
        args.output.write_text(json.dumps({"summary": summary, **report}, indent=2) + "\n")
    sys.stdout.write(json.dumps(summary) + "\n")


if __name__ == "__main__":
    main()
