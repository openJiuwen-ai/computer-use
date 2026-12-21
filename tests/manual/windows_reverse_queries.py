# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Measure native queries on a covered Windows receiver with no SDK integration.

Run on a dedicated interactive desktop. The 'observe' and 'nested' scenarios
assert the directed-message contract. 'parity' additionally requires independent
cursor position and hit tests. All observations survive a failed assertion.
"""

import ctypes.wintypes as wt
import hashlib
import json
import os

from computer_use import ClickOption, Computer, ComputerUseError
from windows_app_held_drag import marker, probe_driver, wait_until
from windows_background_matrix import desktop, main, user
from windows_directed_input import compile_fixture, window


def measure(matrix):
    report = matrix.report
    scenario = report["scenario"]
    nested = scenario in ("parity", "nested")
    surface = scenario.startswith("surface")
    mode = scenario if surface else "nested-positions" if nested else "positions"
    binary = compile_fixture(matrix.folder / "receiver")
    title = matrix.title + " receiver"
    events = report["events"] = []
    with window(binary, title, mode) as (hwnd, target), matrix.cover(hwnd):
        app = matrix.computer.app(window_title=title)
        image = app.read(view="image").screenshot
        start = marker(image, (30, 144, 255))
        end = marker(image, (255, 69, 0))
        report["receiver"] = hwnd
        for name, action in (
            ("click", lambda: app.click(at=start, force_pointer=True)),
            ("drag", lambda: app.drag(start, end)),
        ):
            assert not target("begin")["active"]
            try:
                matrix.call(name, action)
            finally:
                state = target("end")
                rows = [e for e in state["events"] if "messagePoint" in e]
                events.extend(rows)
            assert not state["down"] and not state["capture"] and not state["active"]
            if scenario == "surface-busy":
                report.setdefault("buttonAtReturn", []).append(state["buttonAtReturn"])
                assert state["buttonAtReturn"], "the sender cleared the button while DOWN was still running"
            assert [e["id"] for e in rows if e["id"] != 0x200] == [0x201, 0x202], rows
            if surface:
                assert {e["name"] for e in rows} == {"root"}
                assert all(e["capture"] == (0 if scenario == "surface-vacant" else hwnd) for e in rows[1:])
            elif name == "drag":
                assert {e["name"] for e in rows} == {"root", "A", "B"}
            # A and B take capture below the path. A point on the path
            # continues to hit the parent regardless of the message recipient.
            assert all(70 <= e["local"][1] < 94 for e in rows)
            assert 90 <= rows[0]["local"][0] < 114
            last = 370 if name == "drag" else 90
            assert last <= rows[-1]["local"][0] < last + 24
    hits = [hit for e in events for hit in e["hits"] or []]
    later = [e["nested"] for e in events if e["nested"]]
    counts = report["agreements"] = {
        "events": len(events),
        "message": sum(e["point"] == e["messagePoint"] for e in events),
        "cursor": sum(e["point"] == e["cursorPoint"] for e in events),
        "hit": sum(e["hit"] == hwnd for e in events),
        "synchronous": sum(e["left"] == e["table"] == bool(e["buttons"] & 1) for e in events),
        "asynchronous": sum(e["asyncLeft"] == bool(e["buttons"] & 1) for e in events),
        "held": sum(bool(e["buttons"] & 1) for e in events),
        "asynchronousHeld": sum(e["asyncLeft"] and bool(e["buttons"] & 1) for e in events),
        "nested": sum(e["point"] == e["messagePoint"] and e["time"] == e["messageTime"] for e in later),
        "samples": len(hits),
        "sampleHits": sum(hit["hit"] == hit["expected"] for hit in hits),
        "queuedEdges": sum(e["id"] != 0x200 and e["send"] == 0 for e in events),
        "synchronousMoves": sum(e["id"] == 0x200 and e["left"] and e["table"] for e in events),
    }
    if surface:
        queued = os.getenv("COMPUTER_USE_WINDOWS_QUEUED_POINTER") == "1"
        assert counts["queuedEdges"] == (4 if queued else 0)
        assert all(e["left"] == e["table"] == bool(e["buttons"] & 1) for e in events)
        assert all(e["left"] == (e["id"] == 0x201) for e in events if e["id"] != 0x200)
        # The endpoint notification carries a neutral mask after release
        # preparation. All actual drag samples must still see the button.
        neutral = [e for e in events if e["id"] == 0x200 and not e["left"]]
        if queued:
            assert neutral == [events[-2]] and neutral[0]["local"] == events[-1]["local"]
        else:
            assert not neutral
        for case in report["cases"]:
            effects = case["attempts"][-1]["actual"]["effects"]
            inputs = [e["mechanism"] for e in effects if e["stage"] == "input"]
            assert inputs and any("PostMessageW" in m for m in inputs) == queued
        return
    assert all(bool(e["buttons"] & 1) == (e["id"] != 0x202) for e in events)
    assert counts["message"] == counts["synchronous"] == len(events), counts
    if nested:
        assert counts["nested"] == len(events) and len(hits) == 3 * len(events), counts
    if report["scenario"] == "parity":
        assert counts["cursor"] == counts["hit"] == counts["asynchronous"] == len(events), counts
        assert counts["sampleHits"] == len(hits), counts


def edges(matrix):
    """Check the event stream around a press with no subsequent move."""
    report = matrix.report
    blocked = report["scenario"] == "surface-blocked"
    binary = compile_fixture(matrix.folder / "receiver")
    title = matrix.title + " receiver"
    with window(binary, title, report["scenario"]) as (hwnd, target), matrix.cover(hwnd):
        app = matrix.computer.app(window_title=title)
        start = marker(app.read(view="image").screenshot, (30, 144, 255))
        assert not target("begin")["active"]
        if blocked:
            try:
                app.click(at=start, force_pointer=True)
            except ComputerUseError as error:
                report.update(code=error.code, effect=error.effect, detail=error.detail)
                report["impact"] = json.loads(json.dumps(error.impact, default=dict))
            state = report["after"] = target("end")
            assert state["fired"] and not state["down"] and not state["capture"] and not state["left"]
            assert state["moves"] == 0 and not state["events"], state
            assert report["code"] == "input_unavailable"
            assert all(attempt["dispatch"] == "notDispatched" for attempt in report["impact"]["attempts"])
            assert not target("begin")["capture"]
            matrix.call("fresh", lambda: app.click(at=start, force_pointer=True))
        else:
            drag = app.begin_drag(start, timeout=15)
            matrix.call("release", drag.release)
        state = report["returned"] = target("end")
        assert not state["down"] and not state["capture"] and not state["left"]
        assert [e["id"] for e in state["events"] if "messagePoint" in e] == [0x201, 0x202]
        if os.getenv("COMPUTER_USE_WINDOWS_QUEUED_POINTER") == "1":
            assert state["moves"] == 0
            effects = report["cases"][0]["attempts"][-1]["actual"]["effects"]
            assert [e["mechanism"] for e in effects if e["stage"] == "input"] == ["PostMessageW"]


def buttons(matrix):
    """Neither half of a double click, nor another button, should use queued left-click delivery."""
    binary = compile_fixture(matrix.folder / "receiver")
    title = matrix.title + " receiver"
    with window(binary, title, "surface-buttons") as (hwnd, target), matrix.cover(hwnd):
        app = matrix.computer.app(window_title=title)
        start = marker(app.read(view="image").screenshot, (30, 144, 255))
        for name, option, expected in (
            ("double", ClickOption(count=2), ([0x201, 0x202, 0x203, 0x202], [0x201, 0x202] * 2)),
            ("right", ClickOption(button="right"), ([0x204, 0x205],)),
            ("middle", ClickOption(button="middle"), ([0x207, 0x208],)),
        ):
            assert not target("begin")["active"]
            matrix.call(name, lambda option=option: app.click(option, at=start, force_pointer=True))
            state = matrix.report["cases"][-1]["after"] = target("end")
            assert [e["id"] for e in state["events"]] in expected
            assert all(e["send"] != 0 for e in state["events"])
            assert not state["capture"] and not state["left"] and not state["active"]


def refused(matrix):
    """Simulate a Win32 refusal in a private copy of the SDK, keeping the receiver unchanged."""
    release = matrix.report["scenario"] == "surface-refuse-up"

    def reject(code):
        edge = "if (!PostMessage(window.Handle, release ? up : down,"
        assert code.count(edge) == 1
        return code.replace(edge, "if (" + ("release" if release else "!release") + " || " + edge[4:])

    assert os.getenv("COMPUTER_USE_WINDOWS_QUEUED_POINTER") == "1"
    title = matrix.title + " receiver"
    binary = compile_fixture(matrix.folder / "receiver")
    with probe_driver("Control/Directed/DirectedPair.cs", reject) as driver, Computer() as sdk:
        matrix.report["testDriverSHA256"] = hashlib.sha256(driver.read_bytes()).hexdigest()
        with window(binary, title, "surface") as (hwnd, target), matrix.cover(hwnd):
            app = sdk.app(window_title=title)
            start = marker(app.read(view="image").screenshot, (30, 144, 255))
            assert not target("begin")["active"]
            try:
                app.click(at=start, force_pointer=True)
            except ComputerUseError as error:
                matrix.report.update(code=error.code, effect=error.effect, detail=error.detail)
                matrix.report["impact"] = json.loads(json.dumps(error.impact, default=dict))
            state = matrix.report["after"] = target("end")
            assert not state["down"] and not state["capture"] and not state["left"]
            assert [e["id"] for e in state["events"] if e["id"] != 0x215] == ([0x201, 0x1F] if release else [])
            attempts = matrix.report["impact"]["attempts"]
            assert len(attempts) == 1 and attempts[0]["dispatch"] == ("partial" if release else "notDispatched")
            assert not any(e["stage"] == "preparation" for e in attempts[0]["actual"]["effects"])


def probes(matrix):
    """Compare physical point queries and held capture on two receiver threads."""
    report = matrix.report
    report["order"] = ["parent", "A", "B", "disabled", "hidden", "popup", "peer"]
    binary = compile_fixture(matrix.folder / "receiver")
    title = matrix.title + " receiver"
    with window(binary, title, "probes") as (hwnd, target):
        wait_until(lambda: desktop()[0] == hwnd)
        before = report["visible"] = target("probe")
        expected = before["expectedHits"]
        assert before["ui"]["hit"] == before["background"]["hit"] == expected
        original = desktop()[2:]
        position = before["points"][0]
        assert target("begin")["active"]
        assert user.WindowFromPoint(wt.POINT(*position)) == desktop()[0] == hwnd
        try:
            matrix.computer.click(at=tuple(position))
            control = report["control"] = target("end")
            buttons = [e for e in control["events"] if e["id"] in (0x201, 0x202)]
            assert len(buttons) == 2 and not control["capture"]
            assert all(e["hit"] == hwnd and e["cursorPoint"] == e["messagePoint"] == position for e in buttons)
        finally:
            if desktop()[0] == hwnd and desktop()[2:] == position:
                assert user.SetCursorPos(*original)
        with matrix.cover(hwnd, *expected[-2:]):
            app = matrix.computer.app(window_title=title)
            image = app.read(view="image").screenshot
            start = marker(image, (30, 144, 255))
            end = marker(image, (255, 69, 0))
            assert not target("begin")["active"]
            drag = app.begin_drag(start, timeout=15)
            try:
                report["pressed"] = target("probe")
                drag.move_to(end)
                report["moved"] = target("probe")
            finally:
                drag.release()
            report["released"] = target("probe")
            report["after"] = target("end")
            assert not report["after"]["down"] and not report["after"]["capture"]
            for name, capture in (("pressed", expected[1]), ("moved", expected[2]), ("released", 0)):
                sample = report[name]
                assert not sample["active"] and sample["expectedHits"] == expected
                assert sample["ui"]["capture"] == capture and sample["ui"]["left"] == bool(capture)
                assert not sample["background"]["capture"]
                for thread in ("ui", "background"):
                    sample[thread]["agreements"] = sum(
                        a == b for a, b in zip(sample[thread]["hit"], expected, strict=True)
                    )


def interrupted(matrix):
    """The queue may change ownership before or during point preparation."""
    binary = compile_fixture(matrix.folder / "receiver")
    title = matrix.title + " receiver"
    posted = matrix.report["scenario"] == "marker"
    mode = "capture-at-marker" if posted else "capture-at-turn"
    with window(binary, title, mode) as (hwnd, target), matrix.cover(hwnd):
        app = matrix.computer.app(window_title=title)
        start = marker(app.read(view="image").screenshot, (30, 144, 255))
        assert not target("begin")["active"]
        try:
            app.click(at=start, force_pointer=True)
        except ComputerUseError as error:
            matrix.report.update(code=error.code, effect=error.effect, detail=error.detail)
            matrix.report["impact"] = json.loads(json.dumps(error.impact, default=dict))
        finally:
            state = matrix.report["after"] = target("end")
            target("release")
        assert state["fired"] and state["claimed"] and state["claimed"] == state["capture"]
        assert state["moves"] == int(posted) and not state["left"] and not state["down"] and not state["events"], state
        assert matrix.report.get("code") == "input_unavailable"
        # The receiver saw a temporary button bit and the owner cancelled
        # its reservation. The overall effect includes this preparation.
        assert matrix.report.get("effect") == "possible"
        attempts = matrix.report["impact"]["attempts"]
        assert attempts and all(step["dispatch"] == "notDispatched" for step in attempts)
        effects = [e for step in attempts for e in step["actual"]["effects"]]
        assert not any(e["stage"] == "input" for e in effects)
        assert [e["state"] for e in effects if e["mechanism"] == "PostThreadMessageW(WM_MOUSEMOVE)"] == (
            ["invoked"] if posted else []
        )
        assert any(e["mechanism"] == "DirectedInput.Cancel" and e["state"] == "invoked" for e in effects)
        # A fresh operation on the same receiver is still available.
        assert not target("begin")["capture"]
        matrix.call("next", lambda: app.click(at=start, force_pointer=True))
        second = matrix.report["next"] = target("end")
        assert [e["id"] for e in second["events"] if e["id"] in (0x201, 0x202)] == [0x201, 0x202]
        assert not second["capture"] and not second["down"] and not second["left"]


if __name__ == "__main__":
    main(
        {
            "observe": measure,
            "nested": measure,
            "parity": measure,
            "probes": probes,
            "interrupted": interrupted,
            "marker": interrupted,
            "surface": measure,
            "surface-vacant": measure,
            "surface-busy": measure,
            "surface-blocked": edges,
            "surface-still": edges,
            "surface-buttons": buttons,
            "surface-refuse-down": refused,
            "surface-refuse-up": refused,
        }
    )
