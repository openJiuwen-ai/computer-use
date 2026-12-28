# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Benchmark public discovery calls. --launches also opens a disposable AppKit app."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import plistlib
import subprocess
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from computer_use import Computer, paths
from computer_use.session.results import display_read_results


def measure(function, *args, **kwargs):
    start = time.perf_counter()
    result = function(*args, **kwargs)
    return result, (time.perf_counter() - start) * 1000


def stats(times):
    values = sorted(times)

    def percentile(fraction):
        return round(values[math.ceil(fraction * len(values)) - 1], 2)

    return {"samples": len(times), "p50": percentile(0.5), "p95": percentile(0.95), "maximum": percentile(1)}


def finder(apps):
    (entry,) = [item for item in apps if item.is_running and item.identifier == "com.apple.finder"]
    return entry


def first_calls(current, baseline, samples):
    """Alternate the order of the two drivers. Each first call starts a fresh SDK session."""
    drivers = [("current", current)]
    if baseline:
        drivers.append(("prior", baseline.resolve(strict=True)))
    times = {label: [] for label, _ in drivers}
    try:
        for _ in range(samples):
            for label, driver in drivers:
                paths.MACOS_PARENT_DRIVER = driver
                with Computer(input_mode="foreground") as computer, display_read_results(lambda _: None):
                    apps, duration = measure(computer.list_apps)
                    finder(apps)
                    times[label].append(duration)
            drivers.reverse()
    finally:
        paths.MACOS_PARENT_DRIVER = current
    return {label: stats(values) for label, values in times.items()}


def catalogue(computer, samples):
    apps, first = measure(computer.list_apps)
    anchor = finder(apps)
    alias = "Finder" if "Finder" in anchor.aliases else anchor.display_name
    result = {"first_call_ms": round(first, 2), "total": len(apps), "running": sum(a.is_running for a in apps)}
    tasks = {
        "list_apps": computer.list_apps,
        "desktop_tree": lambda: computer.read(view="tree", full=True).text,
        "windows_exact": lambda: computer.list_windows(app_name=anchor.display_name),
        "windows_alias": lambda: computer.list_windows(app_name=alias),
        "windows_absent": lambda: computer.list_windows(app_name="Unavailable-" + uuid4().hex),
    }
    for key, function in tasks.items():
        times = []
        for _ in range(samples):
            value, duration = measure(function)
            times.append(duration)
            if key == "list_apps":
                assert finder(value).id == anchor.id
                assert len({item.id for item in value}) == len(value)
                assert all(item.visible_window_count is None or item.is_running for item in value)
            elif key == "desktop_tree":
                assert f"computer.app({anchor.id})" in value and anchor.display_name in value
            else:
                assert not value.stop_reasons
                assert all(w.app_id == anchor.id for w in value.windows)
                if key == "windows_absent":
                    assert not value.windows
                if key == "windows_exact":
                    exact = value.windows
                elif key == "windows_alias":
                    assert value.windows == exact
        result[key] = stats(times)
    result["alias_distinct"] = alias != anchor.display_name
    return result


def compare(before, after):
    """Compare all delivered fields except session-local reference numbers. Keep duplicates."""

    def rows(computer):
        return Counter(
            (a.display_name, a.identifier, a.is_running, a.aliases, a.visible_window_count, a.window_titles)
            for a in computer.list_apps()
        )

    old, new = rows(before), rows(after)
    return {"count": sum(old.values()), "missing": sum((old - new).values()), "extra": sum((new - old).values())}


def build_fixture(root):
    bundle_id = f"org.openjiuwen.test.cua-{uuid4().hex}"
    name = "CuaLaunchTest"
    bundle = root / f"{name}.app"
    contents = bundle / "Contents"
    binary = contents / "MacOS" / name
    binary.parent.mkdir(parents=True)
    info = {
        "CFBundleExecutable": name,
        "CFBundleName": name,
        "CFBundleIdentifier": bundle_id,
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
        "NSPrincipalClass": "NSApplication",
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    source = Path(__file__).with_name("LaunchFixture.swift")
    subprocess.run(["swiftc", "-swift-version", "6", "-O", source, "-o", binary], check=True)
    subprocess.run(["codesign", "--sign", "-", "-f", bundle], check=True)
    return bundle, bundle_id


def wait_for(predicate, seconds=3):
    end = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() >= end:
            raise RuntimeError("Fixture did not reach the requested state")
        time.sleep(0.015)


def exited(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def lifecycle(computer, samples, root):
    bundle, identifier = build_fixture(root)
    times = {"start_and_read": [], "existing_window": [], "reopen_and_read": []}
    identities = set()
    statuses = Counter()

    def live():
        return [a for a in computer.list_apps() if a.identifier == identifier and a.is_running]

    def start():
        app = computer.app(str(bundle))
        return app, app.read(view="tree", full=True).text

    def reopen():
        result = app.reopen()
        return result.status, result.observation_status, result.observation.text

    for _ in range(samples):
        assert not live()
        try:
            (app, tree), duration = measure(start)
            times["start_and_read"].append(duration)
            (marker,) = root.glob("started-*")
            pid = int(marker.name.removeprefix("started-"))
            assert "Foreground activation was requested." in tree
            assert f"FixtureReady {pid} generation 1" in tree
            (entry,) = live()
            assert entry.id not in identities
            identities.add(entry.id)
            windows = computer.list_windows(app_name=entry.display_name).windows
            assert len(windows) == 1 and windows[0].app_id == entry.id and windows[0].app_is_foreground
            (status, coverage, tree), duration = measure(reopen)
            times["existing_window"].append(duration)
            statuses[coverage] += 1
            assert status == "verified" and f"FixtureReady {pid} generation 1" in tree

            signal = root / "close"
            signal.touch()
            wait_for(lambda signal=signal: not signal.exists())
            # An animating window may still be visible in WindowServer.
            wait_for(lambda name=entry.display_name: not computer.list_windows(app_name=name).windows)
            (status, coverage, tree), duration = measure(reopen)
            times["reopen_and_read"].append(duration)
            statuses[coverage] += 1
            assert status == "dispatched" and f"FixtureReady {pid} generation 2" in tree
            assert [item.id for item in live()] == [entry.id]
            assert list(root.glob("started-*")) == [marker]
        finally:
            for marker in root.glob("started-*"):
                pid = int(marker.name.removeprefix("started-"))
                marker.unlink()
                wait_for(lambda pid=pid: exited(pid))
    assert not live()
    return dict(identities=len(identities), coverage=dict(statuses), **{k: stats(v) for k, v in times.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=50)
    parser.add_argument("--sessions", type=int, default=0, help="Extra fresh sessions per driver for first-call timing")
    parser.add_argument("--launches", type=int, default=0)
    parser.add_argument("--baseline", type=Path, help="Local pre-change macOS parent driver for comparison")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 1 or min(args.launches, args.sessions) < 0 or os.getenv("COMPUTER_USE_MACOS_DRIVER") != "parent":
        parser.error("Use COMPUTER_USE_MACOS_DRIVER=parent, positive --samples and nonnegative --launches and --sessions")
    current = paths.MACOS_PARENT_DRIVER
    report = {"driver": hashlib.sha256(current.read_bytes()).hexdigest()}
    with Computer(input_mode="foreground") as computer, display_read_results(lambda _: None):
        report["current"] = catalogue(computer, args.samples)
        if args.baseline:
            old = args.baseline.resolve(strict=True)
            report["prior_driver"] = hashlib.sha256(old.read_bytes()).hexdigest()
            try:
                paths.MACOS_PARENT_DRIVER = old
                with Computer(input_mode="foreground") as previous:
                    report["prior"] = catalogue(previous, args.samples)
                    report["comparison"] = compare(previous, computer)
            finally:
                paths.MACOS_PARENT_DRIVER = current
        if args.launches:
            with TemporaryDirectory(prefix="cua-launch-") as folder:
                report["fixture"] = lifecycle(computer, args.launches, Path(folder))
    if args.sessions:
        report["new_sessions"] = first_calls(current, args.baseline, args.sessions)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
