# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows directed paste failures. Run only on a dedicated desktop with an empty clipboard."""

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, suppress
from pathlib import Path
from uuid import uuid4

from computer_use import Computer, ComputerUseError
from windows_app_held_drag import wait_until
from windows_clipboard_fixture import ClipboardFixture
from windows_directed_input import compile_fixture, input_process, point, window


def exercise(binary, mode, report):
    empty = mode in ("paste-empty", "paste-blocked")
    title = "CUA-paste-" + uuid4().hex
    payload = "CUA-temporary-" + uuid4().hex
    marker = (payload + "\0").encode("utf-16-le")
    user = ctypes.windll.user32
    user.GetClipboardOwner.restype = wt.HWND
    with window(binary, title, mode) as (hwnd, target), window(binary, "Cover " + title, "cover") as (_, guard):
        wait_until(lambda: guard()["focus"])
        assert guard("begin")["active"]
        cursor = point()
        sdk = Computer()
        try:
            app = sdk.app(window_title=title)
            app.read(view="tree")
            field = app.element("Directed editor")
            with ThreadPoolExecutor(1) as pool, ExitStack() as stack:
                if mode == "paste-owner":
                    field.press_key("Home")
                    terminate = stack.enter_context(input_process(sdk))
                elif mode in ("paste-worker", "paste-late-worker"):
                    terminate = stack.enter_context(input_process(sdk, worker=True))
                else:

                    def terminate():
                        sdk._executor.call(lambda: sdk._controller.transport._child.kill())

                assert not target("begin")["active"]
                with ClipboardFixture(hwnd, Path(title)) as clip:
                    report["initialFormats"] = user.CountClipboardFormats()
                    try:
                        task = pool.submit(field.paste, payload)
                        if empty:
                            assert target(None) == {"entering": 0x302, "length": 0}
                            if mode == "paste-blocked":
                                wait_until(lambda: clip.user.OpenClipboard(None))
                                try:
                                    assert clip.matches(13, marker)
                                    report["reader"] = target("consume")
                                finally:
                                    assert clip.user.CloseClipboard()
                            else:
                                report["reader"] = target("consume")
                        elif mode != "paste-deleted":
                            notice = target(None)
                            expected_length = 6 if mode.startswith("paste-late-") else 3 + len(payload)
                            assert notice == {"entering": 0x302, "length": expected_length}, notice
                            report["published"] = user.GetClipboardSequenceNumber()
                            if mode != "paste-late-timeout":
                                terminate()
                        try:
                            outcome = task.result(timeout=12)
                        except (ComputerUseError, RuntimeError) as error:
                            report["error"] = {
                                "type": type(error).__name__,
                                "code": getattr(error, "code", None),
                                "effect": getattr(error, "effect", None),
                            }
                        else:
                            report["status"] = outcome.status
                        expected = "" if empty else "abc"
                        if mode not in ("paste-deleted", "paste-blocked"):
                            expected += payload
                        final = target("check " + expected)
                        report.update(
                            events=[item["id"] for item in final["events"]],
                            length=final["length"],
                            exact=final["matched"],
                        )
                        assert report["exact"]
                        assert report["events"] == [0x302] and not final["active"]
                        assert guard("end")["lost"] == 0 and point() == cursor
                        deadline = time.monotonic() + 2.5
                        while True:
                            with clip.lock():
                                report["oldFormats"] = all(clip.matches(k, v) for k, v in clip.payloads.items())
                                report["concurrent"] = clip.concurrent_copy()
                                report["temporary"] = clip.matches(13, marker)
                                report["sequence"] = user.GetClipboardSequenceNumber()
                                report["ownerPresent"] = bool(user.GetClipboardOwner())
                            if report["oldFormats"] or report["concurrent"] or time.monotonic() >= deadline:
                                break
                            time.sleep(0.02)
                        assert not report["temporary"]
                        assert report["concurrent"] if mode == "paste-copy" else report["oldFormats"]
                        assert report["length"] == len(expected)
                        if empty:
                            assert report["reader"] == {"consumed": len(expected)}
                        if mode in ("paste-deleted", "paste-blocked"):
                            assert (
                                report["error"]["code"] == "execution_unknown" and report["error"]["effect"] != "none"
                            )
                        elif mode == "paste-empty":
                            assert report["status"] in ("dispatched", "verified")
                    finally:
                        # A failing pre-fix build can strand its unique test publication.
                        with clip.lock():
                            if clip.matches(13, marker):
                                assert user.EmptyClipboard()
        finally:
            with suppress(ComputerUseError, RuntimeError):
                sdk.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output.resolve()
    binary = compile_fixture(output)
    results = []
    for mode in (
        "paste-blocked",
        "paste-empty",
        "paste-deleted",
        "paste-driver",
        "paste-worker",
        "paste-owner",
        "paste-copy",
        "paste-late-driver",
        "paste-late-worker",
        "paste-late-timeout",
    ):
        result = {"mode": mode, "passed": False}
        results.append(result)
        try:
            exercise(binary, mode, result)
        except (AssertionError, ComputerUseError, KeyError) as error:
            result["failure"] = type(error).__name__
        else:
            result["passed"] = True
        (output / "result.json").write_text(json.dumps({"cases": results}, indent=2), encoding="utf8")
    assert all(case["passed"] for case in results), results


if __name__ == "__main__":
    main()
