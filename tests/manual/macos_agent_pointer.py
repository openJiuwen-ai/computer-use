# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify real background editing with a stopped, then terminated, pointer helper."""

import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from computer_use import Computer
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.paths import native_driver
from macos_activity_transitions import bind, fixture, observe, select


def pointer_pid(parent, executable):
    # Only the private renderer of the driver started by this test may receive a signal.
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        children = subprocess.run(
            ["pgrep", "-P", str(parent), "-f", "--", "--agent-pointer"], capture_output=True, text=True, check=False
        )
        for pid in children.stdout.splitlines():
            command = subprocess.check_output(["ps", "-p", pid, "-o", "command="], text=True).strip()
            if command == f"{executable} --agent-pointer":
                return int(pid)
        time.sleep(0.025)
    raise AssertionError("The driver did not start its pointer helper")


def run(directory):
    executable = Path(native_driver()["command"]).resolve()
    drivers = []

    def connected(event):
        if event.get("kind") == "connection" and Path(event["executable"]).resolve() == executable:
            drivers.append(event["pid"])

    def check_text(expected):
        state = observe(directory, lambda item: item["editing"] and item["text"] == expected)
        assert state["selections"] == 1 and state["down"] == [1], state

    set_diagnostic_handler(connected)
    try:
        with fixture(directory, "--editor") as (identifier, _, _), Computer(allow_global_input=False) as client:
            app, row = bind(client, identifier)
            select(row, directory)
            field = app.element("Pending edit")
            field.click()
            field.type_text("sample")
            check_text("sample")
            assert len(drivers) == 1, drivers
            renderer = pointer_pid(drivers[-1], executable)
            os.kill(renderer, signal.SIGSTOP)
            try:
                state = subprocess.check_output(["ps", "-p", str(renderer), "-o", "state="], text=True)
                assert "T" in state, state
                image = app.read(view="image", allow_foreground=False)
                assert image.screenshot
                field.type_text("2")
                check_text("sample2")
            finally:
                os.kill(renderer, signal.SIGKILL)
            field.type_text("3")
            check_text("sample23")
            assert len(drivers) == 1, drivers
    finally:
        set_diagnostic_handler(None)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="computer-use-pointer-") as folder:
        run(Path(folder) / "app")
    sys.stdout.write("Background editing and capture survived pointer suspension and termination.\n")
