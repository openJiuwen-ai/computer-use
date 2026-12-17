# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Interrupt a dedicated SDK test job while an independently supervised input owner survives.

Run on an idle Windows test desktop with an empty clipboard. The supervisor, target
and foreground fixture are outside the anonymous job that the test client creates.
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import subprocess
import sys
import threading
import time
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from computer_use import Computer, ComputerUseError
from computer_use.windows_guard import windows_input_guard
from windows_app_held_drag import marker, wait_until
from windows_clipboard_fixture import ClipboardFixture
from windows_directed_input import compile_fixture, point, window


def client(mode, title):
    """Join only this child and its newly started SDK processes to a private job."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wt.HANDLE
    kernel.GetCurrentProcess.restype = wt.HANDLE
    job = wt.HANDLE(kernel.CreateJobObjectW(None, None))
    if not job or not kernel.AssignProcessToJobObject(job, wt.HANDLE(kernel.GetCurrentProcess())):
        raise ctypes.WinError(ctypes.get_last_error())

    with Computer() as computer:
        app = computer.app(window_title=title)
        if mode == "drag":
            start = marker(app.read(view="image").screenshot, (30, 144, 255))
        else:
            app.read(view="tree")
            field = app.element("Directed editor")
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        if sys.stdin.readline().strip() != "start":
            return
        stopped = threading.Event()

        def interrupt():
            if sys.stdin.readline().strip() == "stop":
                kernel.TerminateJobObject(job, 98)
            stopped.set()

        threading.Thread(target=interrupt, daemon=True).start()
        if mode == "drag":
            held = app.begin_drag(start, timeout=15)
            assert held.status()["state"] == "holding"
            sys.stdout.write("held\n")
            sys.stdout.flush()
        elif mode == "key-crash":
            field.press_key("ctrl+shift+Right")
        else:
            field.paste("temporary-" + title)
        stopped.wait(12)
        raise AssertionError("The disposable SDK job did not terminate")


def drive(process, mode, target):
    replies = queue.Queue()

    def read_output():
        for text in process.stdout:
            replies.put(text.strip())

    threading.Thread(target=read_output, daemon=True).start()
    assert replies.get(timeout=20) == "ready"
    assert not target("begin")["active"]
    process.stdin.write("start\n")
    process.stdin.flush()
    if mode == "drag":
        assert replies.get(timeout=15) == "held"
        before = target()
        assert before["capture"] and before["down"] and before["left"]
    else:
        before = target(None)
        assert before["entering"] == (0x100 if mode == "key-crash" else 0x302)
    process.stdin.write("stop\n")
    process.stdin.flush()
    assert process.wait(6) == 98
    return before


def exercise(binary, mode):
    title = "CUA-job-" + uuid4().hex
    paste = mode.startswith("paste-")
    with window(binary, title, mode) as (hwnd, target), window(binary, "Cover " + title, "cover") as (_, foreground):
        wait_until(lambda: foreground()["focus"])
        assert foreground("begin")["active"]
        location = point()
        result = {"mode": mode, "window": hwnd}
        with ClipboardFixture(hwnd, Path(title)) if paste else nullcontext() as clip:
            with windows_input_guard() as environment:
                assert environment["COMPUTER_USE_WINDOWS_INPUT_GUARD"] != os.getenv("COMPUTER_USE_WINDOWS_INPUT_GUARD")
                with subprocess.Popen(
                    [sys.executable, "-B", __file__, "--client", mode, title],
                    env=environment,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    text=True,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                ) as process:
                    try:
                        result["before"] = drive(process, mode, target)
                    finally:
                        process.stdin.close()
                        if process.poll() is None:
                            process.terminate()
                            process.wait(6)
                    result["exit"] = process.returncode
            # Wait for a real reply from the original target after the
            # cleanup owner has exited. No second SDK action is performed.
            state = target("check abctemporary-" + title if paste else "sample")
            result["after"] = state
            ids = [event["id"] for event in state["events"] if event["id"] != 0x200]
            assert not any(state[key] for key in ("capture", "down", "left", "ctrl", "shift", "arrow", "active"))
            if mode == "drag":
                assert ids == [0x201, 0x1F, 0x215], ids
            elif mode == "key-crash":
                assert ids == [0x100, 0x101] and state["events"][0]["arrow"] and not state["events"][1]["arrow"]
            else:
                assert ids == [0x302] and state["matched"]
                with clip.lock():
                    result["restored"] = all(clip.matches(k, v) for k, v in clip.payloads.items())
                    temporary = ("temporary-" + title + "\0").encode("utf-16-le")
                    assert temporary != clip.payloads[13]
                    result["temporary"] = clip.matches(13, temporary)
                    if result["temporary"]:
                        assert clip.user.EmptyClipboard()  # Only this test's unique temporary marker.
                    assert result["restored"] and not result["temporary"]
            assert point() == location and foreground()["focus"] and not foreground("end")["lost"]
            result["passed"] = True
            return result


def stale_owner(binary):
    """A dead supervisor cannot be replaced by a silent ordinary input owner."""
    key = "COMPUTER_USE_WINDOWS_INPUT_GUARD"
    with windows_input_guard() as environment:
        endpoint = environment[key]
    title = "CUA-stale-" + uuid4().hex
    with window(binary, title, "drag") as (hwnd, target), window(binary, "Cover " + title, "cover") as (_, front):
        wait_until(lambda: front()["focus"])
        assert front("begin")["active"]
        location = point()
        with patch.dict(os.environ, {key: endpoint}), Computer() as computer:
            app = computer.app(window_title=title)
            start = marker(app.read(view="image").screenshot, (30, 144, 255))
            assert not target("begin")["active"]
            try:
                app.begin_drag(start)
            except ComputerUseError as error:
                attempt = error.impact["attempts"][-1]
                assert attempt["dispatch"] == "notDispatched" and error.effect == "none"
                result = {"code": error.code, "dispatch": attempt["dispatch"], "effect": error.effect}
            else:
                raise AssertionError("unexpected unsupervised input")
        state = target()
        assert not state["events"] and not state["down"] and not state["capture"] and not state["left"]
        assert point() == location and front()["focus"] and not front("end")["lost"]
        return dict(mode="stale-owner", window=hwnd, after=state, passed=True, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output.resolve()
    binary = compile_fixture(output)
    results = []
    for mode in ("drag", "key-crash", "paste-late-driver", "stale-owner"):
        started = time.monotonic()
        item = stale_owner(binary) if mode == "stale-owner" else exercise(binary, mode)
        results.append(dict(item, elapsedMs=round(1000 * (time.monotonic() - started), 1)))
        (output / "result.json").write_text(json.dumps({"cases": results}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--client":
        client(*sys.argv[2:])
    else:
        main()
