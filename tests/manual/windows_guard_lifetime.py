# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Test independent guard loss with the SDK client still alive on an idle Windows desktop."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from computer_use import Computer, ComputerUseError, windows_guard
from computer_use.paths import native_driver
from windows_app_held_drag import marker, wait_until
from windows_directed_input import compile_fixture, point, window

ENDPOINT = "COMPUTER_USE_WINDOWS_INPUT_GUARD"


def supervise(mode):
    # Capture just this helper's own child handle, never look up or terminate arbitrary processes.
    start = windows_guard._start
    owners = []

    def tracked():
        p = start()
        owners.append(p)
        return p

    try:
        with patch.object(windows_guard, "_start", tracked), windows_guard.windows_input_guard() as env:
            sys.stdout.write(env[ENDPOINT] + "\n")
            sys.stdout.flush()
            if sys.stdin.readline().strip() == "interrupt":
                if mode == "supervisor":
                    os._exit(93)
                if mode == "owner":
                    owners[0].kill()
                    owners[0].wait(3)
    except RuntimeError as e:
        if mode == "owner" and "could not confirm cleanup" in str(e):
            sys.exit(92)
        raise


@contextmanager
def endpoint(mode):
    with subprocess.Popen(
        [sys.executable, "-B", __file__, "--child", mode],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as child:
        try:
            value = child.stdout.readline().strip()
            assert value and ":" in value
            with patch.dict(os.environ, {ENDPOINT: value}):
                yield child
        finally:
            child.stdin.close()
            if child.poll() is None:
                child.wait(9)


def action(client, title):
    app = client.app(window_title=title)
    image = app.read(view="image").screenshot
    return app, marker(image, (30, 144, 255)), marker(image, (255, 69, 0))


def edges(sample):
    return [e["id"] for e in sample["events"] if e["id"] != 512]


def run(mode, record, binary):
    name = "Guard_lifetime_" + uuid4().hex
    with window(binary, name, "drag") as (target, probe), window(binary, "Cover " + name, "cover") as (cover, front):
        wait_until(lambda: front()["focus"])
        assert front("begin")["active"]
        original = point()
        record.update(target=target, cover=cover, cursor=original)
        with endpoint(mode) as child, Computer() as sdk:
            app, start, end = action(sdk, name)
            assert not probe("begin")["active"]
            old = app.begin_drag(start, timeout=15)
            down = record["before"] = probe()
            assert edges(down) == [513] and down["left"] and down["down"] and down["capture"] and not down["active"]
            t = time.monotonic()
            child.stdin.write("interrupt\n")
            child.stdin.flush()
            record["exit"] = child.wait(9)
            assert record["exit"] == {"supervisor": 93, "owner": 92, "close": 0}[mode]

            # Do not request cleanup or issue an SDK status query before observing the target.
            def released():
                seen = record["after"] = probe()
                return not any(seen[k] for k in ("down", "left", "capture"))

            wait_until(released)
            record["observedMs"] = round(1000 * (time.monotonic() - t), 1)
            assert edges(record["after"]) == [513, 31, 533] and not record["after"]["active"]
            wait_until(lambda: old.status()["state"] != "holding")
            state = old.status()
            record["status"] = {k: state[k] for k in ("state", "releaseDispatch", "endReason")}
            assert record["status"] == {
                "state": "released",
                "releaseDispatch": "notDispatched",
                "endReason": "operation_failed",
            }
            try:
                old.move_to(end)
            except ComputerUseError as e:
                record["oldRejected"] = e.code
            else:
                raise AssertionError("gesture survived supervision loss")
            assert probe()["events"] == record["after"]["events"]
        assert front()["focus"] and probe()["events"] == record["after"]["events"]
        # A new, independently supervised connection can operate the original window.
        with (
            windows_guard.windows_input_guard() as env,
            patch.dict(os.environ, {ENDPOINT: env[ENDPOINT]}),
            Computer() as fresh,
        ):
            app, start, end = action(fresh, name)
            gesture = app.begin_drag(start, timeout=12)
            gesture.release()
            record["newDispatch"] = gesture.status()["releaseDispatch"]
        record["resumed"] = probe()
        record["foreground"] = front("end")
        record["finalCursor"] = point()
        assert edges(record["resumed"]) == [513, 31, 533, 513, 514, 533]
        assert record["newDispatch"] == "dispatched" and not any(
            record["resumed"][k] for k in ("down", "left", "capture", "active")
        )
        assert record["finalCursor"] == original and record["foreground"]["focus"] and not record["foreground"]["lost"]
        record["passed"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output.resolve()
    binary = compile_fixture(output)
    archive = {"driver": hashlib.sha256(Path(native_driver()["command"]).read_bytes()).hexdigest(), "cases": []}
    for mode in ("close", "supervisor", "owner"):
        record = {"mode": mode, "passed": False}
        archive["cases"].append(record)
        try:
            run(mode, record, binary)
        except (AssertionError, ComputerUseError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            record["error"] = type(exc).__name__
            traceback.print_exc()
        (output / "result.json").write_text(json.dumps(archive, indent=2), encoding="utf-8")
    assert all(row["passed"] for row in archive["cases"]), archive


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--child":
        supervise(sys.argv[2])
    else:
        main()
