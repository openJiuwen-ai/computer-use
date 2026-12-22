# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise public background input against two overlapping processes on an interactive Windows desktop."""

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import itertools
import json
import os
import platform
import subprocess
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from computer_use import ClickOption, Computer, ComputerUseError
from computer_use.paths import native_driver
from windows_app_held_drag import marker, wait_until
from windows_clipboard_fixture import ClipboardFixture


class KeyboardInput(ctypes.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD), ("time", wt.DWORD), ("extra", wt.WPARAM)]


class InputUnion(ctypes.Union):
    # sizeof(MOUSEINPUT) on the supported Windows x64 driver.
    _fields_ = [("key", KeyboardInput), ("mouse", ctypes.c_byte * 32)]


class Input(ctypes.Structure):
    _fields_ = [("kind", wt.DWORD), ("data", InputUnion)]


class GuiThread(ctypes.Structure):
    _fields_ = [
        ("size", wt.DWORD),
        ("flags", wt.DWORD),
        *((name, wt.HWND) for name in ("active", "focus", "capture", "menu", "move", "caret")),
        ("rect", wt.RECT),
    ]


def foreground_identity(hwnd, targets):
    """Attribute unexpected activation without collecting any window captions or typed data."""
    api = ctypes.WinDLL("user32", use_last_error=True)
    pid = wt.DWORD()
    cls = ctypes.create_unicode_buffer(256)
    api.GetClassNameW(wt.HWND(hwnd), cls, len(cls))
    api.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
    return {"class": cls.value, "pid": pid.value, "isTarget": hwnd in targets}


def run(output, keyboard=False, scenario=None, repeat=1):
    keyboard = keyboard or scenario is not None
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = wt.HWND
    user.WindowFromPoint.argtypes, user.WindowFromPoint.restype = [wt.POINT], wt.HWND
    user.GetAncestor.argtypes, user.GetAncestor.restype = [wt.HWND, wt.UINT], wt.HWND
    user.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user.SetForegroundWindow.argtypes = [wt.HWND]
    user.ShowWindowAsync.argtypes = [wt.HWND, ctypes.c_int]
    user.IsIconic.argtypes = [wt.HWND]
    user.SendMessageW.argtypes, user.SendMessageW.restype = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM], wt.LPARAM
    user.SetProcessDpiAwarenessContext.argtypes = [wt.HANDLE]
    user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

    def desktop():
        point, gui = wt.POINT(), GuiThread(size=ctypes.sizeof(GuiThread))
        assert user.GetGUIThreadInfo(0, ctypes.byref(gui)) and user.GetCursorPos(ctypes.byref(point))
        return (user.GetForegroundWindow(), gui.focus, point.x, point.y)

    binary = output / "WindowsBackgroundClick.exe"
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    source = Path(__file__).with_name("fixtures") / "WindowsBackgroundClick.cs"
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/target:winexe",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            f"/out:{binary}",
            source,
        ],
        check=True,
    )
    title = "Background click " + uuid4().hex
    with ExitStack() as stack:

        def launch(role):
            process = subprocess.Popen([binary, output, title + " " + role, role, "keyboard" if keyboard else "click"])
            stack.callback(process.wait, 10)
            stack.callback(process.terminate)
            state = output / role
            wait_until(lambda: state.exists() and len(state.read_text().split()) == 4)
            return tuple(map(int, state.read_text().split()))

        back, _pad, x, y = launch("back")
        computer = stack.enter_context(Computer())
        app = computer.app(window_title=title + " back")
        if keyboard and scenario != "handoff":
            # A deactivated WinForms thread has no live hwndFocus. Start the SDK while its
            # original receiver is observable, then let a separate process cover it completely.
            app.read(view="image")
        front, editor, _, _ = launch("front")
        user.SetForegroundWindow(front)
        wait_until(lambda: desktop()[:2] == (front, editor))

        def covered():
            return user.GetAncestor(user.WindowFromPoint(wt.POINT(x, y)), 2) == front

        wait_until(covered)  # DWM may still be animating the newly opened foreground window.
        outer, inner = wt.RECT(), wt.RECT()
        assert user.GetWindowRect(front, ctypes.byref(outer)) and user.GetWindowRect(back, ctypes.byref(inner))
        assert outer.left <= inner.left < inner.right <= outer.right
        assert outer.top <= inner.top < inner.bottom <= outer.bottom
        baseline = desktop()
        assert max(abs(x - baseline[2]), abs(y - baseline[3])) > 30, "Keep the real cursor away from the target"
        (output / "watch-focus").touch()
        stop = threading.Event()
        sent, samples, errors, cases = [], [], [], {}
        phase = "session setup"

        def type_in_foreground():
            try:
                for char in itertools.cycle("abcdefghijklmnop"):
                    if stop.is_set():
                        return
                    current = desktop()
                    samples.append(current)
                    if current != baseline:
                        raise AssertionError((phase, foreground_identity(current[0], (back,)), current, baseline))
                    keys = (Input * 2)(
                        Input(1, InputUnion(key=KeyboardInput(0, ord(char), 4, 0, 0))),
                        Input(1, InputUnion(key=KeyboardInput(0, ord(char), 6, 0, 0))),
                    )
                    assert user.SendInput(2, keys, ctypes.sizeof(Input)) == 2
                    sent.append(char)
                    stop.wait(0.015)
            except (AssertionError, OSError) as error:
                errors.append(repr(error))

        typist = threading.Thread(target=type_in_foreground)
        typist.start()

        def stop_typing():
            stop.set()
            typist.join(3)

        stack.callback(stop_typing)

        def received_length():
            return user.SendMessageW(editor, 0x000E, 0, 0)

        def contents(hwnd):
            size = user.SendMessageW(hwnd, 0x000E, 0, 0) + 1
            value = ctypes.create_unicode_buffer(size)
            user.SendMessageW(hwnd, 0x000D, size, ctypes.addressof(value))
            return value.value

        def check(name, operation):
            nonlocal phase
            phase = name
            before = received_length()
            started = time.perf_counter()
            result = operation()
            elapsed = round((time.perf_counter() - started) * 1000, 1)
            assert result.status in ("dispatched", "verified")
            assert result.impact["global_input_allowed"] is True, "Exercise the default globally enabled session"
            during = received_length() - before
            attempts = result.impact["attempts"]
            assert not errors and during > 0, (errors, name, [dict(item) for item in attempts])
            assert len(attempts) == 1 and attempts[0]["declared_global_input"] == "no", attempts
            assert not attempts[0]["foreground_requested"]
            if name.endswith("Paste"):
                assert attempts[0]["actual"]["clipboard_restoration"] == "restored", dict(attempts[0])
            impact = attempts[0]["actual"]
            assert impact and impact["foreground_changed"] == "no", (name, impact)
            desktop_changes = dict(impact["desktop_changes"])
            assert desktop_changes["global_input"] == "no", desktop_changes
            assert desktop_changes["keyboard_focus"] == desktop_changes["cursor"] == "no", desktop_changes
            cases[name] = {
                "desktopChanges": desktop_changes,
                "receivedDuringCall": during,
                "elapsedMs": elapsed,
                "route": attempts[0]["route"],
                "dispatch": attempts[0]["dispatch"],
                "foregroundChanged": impact["foreground_changed"] if impact else "unknown",
                "clipboardRestoration": impact["clipboard_restoration"] if impact else "unknown",
                "effects": [dict(effect) for effect in impact["effects"]] if impact else [],
            }
            assert not any(e["transport"] == "globalHID" for e in cases[name]["effects"])

        def events():
            path = output / "events"
            return [line.split() for line in path.read_text().splitlines()] if path.exists() else []

        phase = "app.read(image)"
        image = app.read(view="image").screenshot
        keyboard_results = {}
        if keyboard:
            current, other = map(int, (output / "editors").read_text().split())
            gui = GuiThread(size=ctypes.sizeof(GuiThread))
            tid = user.GetWindowThreadProcessId(wt.HWND(back), None)
            assert user.GetGUIThreadInfo(tid, ctypes.byref(gui))
            keyboard_results["localFocusAtStart"] = gui.focus
            keyboard_results["currentEditor"] = current
            phase = "app.element"
            field = app.element("Addressed editor")

            def edit(name, operation, first, second):
                check(name, operation)
                actual = (contents(current), contents(other))
                assert actual == (first, second), (name, actual)

            if scenario == "shortcuts":

                def selection(hwnd):
                    packed = user.SendMessageW(hwnd, 0x00B0, 0, 0)
                    return packed & 0xFFFF, packed >> 16

                check("appAll", lambda: app.press_key("ctrl+a"))
                assert selection(current) == (0, 6), selection(current)
                edit("appInsert", lambda: app.type_text("x"), "x", "other")
                edit("appUndo", lambda: app.press_key("ctrl+z"), "abcXYZ", "other")
                check("elementAll", lambda: field.press_key("ctrl+a"))
                assert selection(other) == (0, 5), selection(other)
                edit("elementInsert", lambda: field.type_text("y"), "abcXYZ", "y")
                edit("elementUndo", lambda: field.press_key("ctrl+z"), "abcXYZ", "other")
                assert (output / "control-chars").read_text().splitlines() == ["1", "26", "1", "26"]
                check("appHome", lambda: app.press_key("Home"))
                check("appExtend", lambda: app.press_key("shift+Right"))
                assert selection(current) == (0, 1), selection(current)
                check("appExtendWord", lambda: app.press_key("ctrl+shift+Right"))
                assert selection(current) == (0, 6), selection(current)
                check("elementEnd", lambda: field.press_key("End"))
                check("elementWord", lambda: field.press_key("ctrl+Left"))
                assert selection(other) == (0, 0), selection(other)
                check("elementExtend", lambda: field.press_key("shift+Right"))
                assert selection(other) == (0, 1), selection(other)
                check("elementPlain", lambda: field.press_key("Right"))
                assert selection(other) == (1, 1), selection(other)
                assert selection(current) == (0, 6) and (contents(current), contents(other)) == ("abcXYZ", "other")
                (output / "watch-chord").touch()
                expected = []
                for receiver, hwnd, key, vk, mask in (
                    (app, current, "ctrl+n", 78, 2),
                    (field, other, "ctrl+n", 78, 2),
                    (field, other, "ctrl+shift+p", 80, 3),
                    (app, current, "shift+F2", 113, 1),
                    (app, current, "shift+alt+F1", 112, 5),
                    (field, other, "alt+Left", 37, 4),
                    (field, other, "ctrl+alt+Right", 39, 6),
                    (field, other, "super+e", 69, 8),
                ):
                    check(f"{hwnd}-{key}", lambda receiver=receiver, key=key: receiver.press_key(key))
                    system = int((mask & 6) == 4)
                    down = 0x104 if system else 0x100
                    expected.extend([[hwnd, down, vk, mask, 1, system], [hwnd, down + 1, vk, mask, 0, system]])
                    actual = [list(map(int, row.split())) for row in (output / "chords").read_text().splitlines()]
                    assert actual == expected, (key, actual)
                keyboard_results["chords"] = expected
                # A second SDK has never observed the active child. The
                # App can still process an application-level shortcut.
                with Computer() as fresh:
                    window = fresh.app(window_title=title + " back")
                    window.read(view="image")
                    check("coldWindowChord", lambda: window.press_key("ctrl+n"))
                    keyboard_results["windowChord"] = (output / "window-chord").read_text().splitlines()
                    assert keyboard_results["windowChord"] == ["256", "257"]
                    assert len((output / "chords").read_text().splitlines()) == len(expected)
                assert (contents(current), contents(other)) == ("abcXYZ", "other")
                check("unknownWritable", lambda: app.element("Custom input").type_text("a搜"))
                assert (output / "custom-input").read_text(encoding="utf-8") == "a搜"
                assert user.SendMessageW(other, 0xCF, 1, 0)  # EM_SETREADONLY on the owned Edit.
                try:
                    field.type_text("wrong")
                except ComputerUseError as error:
                    assert error.code == "input_unavailable" and error.effect == "none", error
                    keyboard_results["readOnly"] = {"code": error.code, "effect": error.effect}
                else:
                    raise AssertionError("Explicitly read-only Edit accepted text")
                assert contents(other) == "other"
            elif scenario == "editing":
                multi, rich, _ = map(int, (output / "more-editors").read_text().split())
                long_text = "ab搜索😀" * 256
                box = app.element("Multiline box")
                length = len(long_text.encode("utf-16-le")) // 2
                keyboard_results.update(repeat=repeat, utf16Units=length, changes=[])
                for i in range(repeat):
                    name = "longInsert" if not i else f"longInsert{i + 1}"
                    start = len(events())
                    check(name, lambda: box.type_text(long_text))
                    changes = [e[0] for e in events()[start:] if e[0] == "multi-change"]
                    assert contents(multi) == long_text
                    assert len(changes) == 1, (len(changes), cases[name])
                    keyboard_results["changes"].append(len(changes))
                    assert cases[name]["route"] == "native_text_edit"
                    assert user.SendMessageW(multi, 0x00B0, 0, 0) == length * 65537
                    assert user.SendMessageW(multi, 0x0304, 0, 0) and not contents(multi)
                    assert not contents(rich) and contents(current) == "abcXYZ" and contents(other) == "other"
            elif scenario == "launch":
                import shutil

                exe = output / ("Launch-" + uuid4().hex + ".exe")
                shutil.copy(binary, exe)
                info = output / "launch-info"
                launched = computer.app(str(exe.resolve()))
                phase = "passive-launch"
                started = time.perf_counter()
                try:
                    first_read = launched.read(view="image")
                    wait_until(lambda: info.exists() and len(info.read_text().split()) == 3)
                    hwnd, flags, show = map(int, info.read_text().split())
                    assert flags & 1 and show == 4, (flags, show)
                    assert desktop() == baseline, (desktop(), baseline)
                    receipt = next(line for line in first_read.text.splitlines() if "SW_SHOWNOACTIVATE" in line)
                    assert "No foreground switch was observed during startup." in receipt, receipt
                    cases["launch"] = {
                        "show": show,
                        "window": hwnd,
                        "receipt": receipt,
                        "elapsedMs": round(1000 * (time.perf_counter() - started), 1),
                    }
                finally:
                    if info.exists():
                        user.PostMessageW(wt.HWND(int(info.read_text().split()[0])), 0x10, 0, 0)
            elif scenario == "pointer":
                start = app.point(marker(image, (30, 144, 255)))
                end = app.point(marker(image, (255, 69, 0)))
                blue = app.element("Blue pad")
                orange = app.element("Drop pad")
                check("scroll", lambda: app.scroll("down", at=start, pages=2.5))
                check("elementScroll", lambda: blue.scroll("right", pages=0.5))
                check("left", lambda: app.scroll("left", at=start, pages=0.25))
                check("up", lambda: blue.scroll("up", pages=1))
                offsets = [e[0] for e in events()]
                assert offsets == [
                    "offset-0-360",
                    "offset-0-720",
                    "offset-0-900",
                    "offset-180-900",
                    "offset-90-900",
                    "offset-90-540",
                ], offsets
                for name, first, last in (
                    ("imageDrag", start, end),
                    ("elementDrag", blue, orange),
                    ("mixedStart", blue.target, end),
                    ("mixedEnd", start, orange),
                ):
                    check(name, lambda first=first, last=last: app.drag(first, last))
                drops = [tuple(map(int, line.split())) for line in (output / "drops").read_text().splitlines()]
                assert len(drops) == 4 and all(
                    abs(dx - 290) <= 2 and abs(dy - 36) <= 2 and (dx, dy) == (upx, upy) for dx, dy, upx, upy in drops
                ), drops
                assert [e[0] for e in events()][6:] == ["pad-201", "pad-202"] * 4, events()
                assert all(tuple(map(int, e[1:])) == (front, *baseline[2:]) for e in events())
                keyboard_results.update(offsets=offsets, drops=drops)
            elif scenario == "delayed":
                render = output / "rendered"
                with ClipboardFixture(back, output) as clip:
                    kind = clip.advertise_delayed()
                    assert not render.exists()
                    edit("delayedPaste", lambda: field.paste("完成"), "abcXYZ", "ot完成her")
                    assert render.read_text().splitlines() == ["render"]
                    clip.verify()
                    with clip.lock():
                        assert clip.matches(kind, ("delayed " + output.name).encode())
                (output / "unavailable").touch()
                with ClipboardFixture(back, output) as clip:
                    kind = clip.advertise_delayed()
                    try:
                        field.paste("incorrect")
                    except ComputerUseError as error:
                        assert (error.code, error.effect) == ("input_unavailable", "none"), error
                        cases["unrenderable"] = {"error": error.code, "effect": error.effect}
                    else:
                        raise AssertionError("overwrote an unrenderable clipboard")
                    clip.verify()
                    assert user.IsClipboardFormatAvailable(kind) and contents(other) == "ot完成her"
            elif scenario == "early-paste":
                with ClipboardFixture(back, output) as clip:
                    (output / "early-reply").touch()
                    edit("earlyPaste", lambda: field.paste("粘贴"), "abcXYZ", "ot粘贴her")
                    assert (output / "replied").read_text() == "yes"
                    clip.verify()
                    assert user.SendMessageW(other, 0x0304, 0, 0) and contents(other) == "other"
            elif scenario == "clipboard":
                multi, rich, combo = map(int, (output / "more-editors").read_text().split())
                with ClipboardFixture(back, output) as clip:
                    multi_box = app.element("Multiline box")
                    check("multiPaste", lambda: multi_box.paste("一\n二\t三"))
                    assert contents(multi) == "一\r\n二\t三", repr(contents(multi))
                    clip.verify()
                    assert user.SendMessageW(multi, 0x0304, 0, 0) and not contents(multi)
                    check("richPaste", lambda: app.element("Rich editor").paste("一\n二\n"))
                    assert contents(rich).replace("\r\n", "\n") == "一\n二\n", repr(contents(rich))
                    clip.verify()
                    check("comboPaste", lambda: app.element([{"identifier": "cuaChoice"}]).paste("组合框"))
                    assert contents(combo) == "组合框", contents(combo)
                    clip.verify()
                    (output / "concurrent").touch()
                    edit("userCopy", lambda: field.paste("!"), "abcXYZ", "ot!her")
                    assert cases["userCopy"]["clipboardRestoration"] == "ownershipLost"
                    with clip.lock():
                        assert clip.concurrent_copy()
                changes = [e[0] for e in events()]
                assert changes == ["multi-change", "multi-change", "rich-change", "combo-change"], changes
                keyboard_results.update(restoredFormats=["HTML", "CF_DIB", "CF_HDROP", "Unicode"], changes=changes)
            elif scenario == "paste":
                initial_formats = user.CountClipboardFormats()
                keyboard_results.update(
                    initialFormats=initial_formats, initialSequence=user.GetClipboardSequenceNumber()
                )
                previous = "other"
                for i in range(repeat):
                    if i:
                        # Keep the selected-range case live on every pass. A
                        # failed read can remove the selection without inserting.
                        user.SendMessageW(current, 0x00B1, 3, -1)
                        user.SendMessageW(other, 0x00B1, 2, 4)
                    value, alternate = ("测试😀", "中文") if i % 2 == 0 else ("Paste乙", "甲乙")
                    first = "abc" + value
                    tag = str(i) if i else ""
                    edit(f"app{tag}Paste", lambda text=value: app.paste(text), first, previous)
                    previous = "ot" + alternate + "her"
                    edit(f"element{tag}Paste", lambda text=alternate: field.paste(text), first, previous)
                    assert user.CountClipboardFormats() == initial_formats
                keyboard_results.update(repeat=repeat, restoredFormats=user.CountClipboardFormats())
                keyboard_results["backgroundText"] = [contents(current), contents(other)]
            elif scenario == "handoff":
                image = app.read(view="image").screenshot
                ax, ay = marker(image, (30, 144, 255))
                tx, ty = map(int, (output / "other-point").read_text().split())
                check("clickEditor", lambda: app.click(at=(ax + tx - x, ay + ty - y)))
                edit("afterClick", lambda: app.type_text("搜索"), "abcXYZ", "other搜索")
                check("enter", lambda: app.press_key("Return"))
                wait_until(lambda: any(e[0] == "submit" for e in events()))
                assert [e[0] for e in events()] == ["submit"]
                keyboard_results["backgroundText"] = [contents(current), contents(other)]
            else:
                edit("appText", lambda: app.type_text("汉😀"), "abc汉😀", "other")
                edit("appFunctionKey", lambda: app.press_key("F8"), "abc汉😀", "other")
                key_events = output / "function-key"
                wait_until(lambda: key_events.exists() and key_events.read_text().splitlines() == ["down", "up"])
                keyboard_results["functionKeyEvents"] = key_events.read_text().splitlines()
                edit("elementText", lambda: field.type_text("é"), "abc汉😀", "otéher")
                edit("appKey", lambda: app.press_key("Home"), "abc汉😀", "otéher")
                edit("appKeyAtCaret", lambda: app.type_text("!"), "!abc汉😀", "otéher")
                edit("elementKey", lambda: field.press_key("BackSpace"), "!abc汉😀", "other")
                edit("elementReplace", lambda: field.type_text("新值", replace=True), "!abc汉😀", "新值")
                # A fresh driver has never observed this deactivated window's last focus.
                # An explicitly addressed element remains usable without picking a default edit.
                with Computer() as cold:
                    cold_app = cold.app(window_title=title + " back")
                    cold_app.read(view="tree")
                    if not gui.focus:
                        try:
                            cold_app.type_text("wrong")
                        except ComputerUseError as error:
                            assert (error.code, error.effect) == ("input_unavailable", "none"), str(error)
                            keyboard_results["unobservedAppReceiver"] = [error.code, error.effect]
                        else:
                            raise AssertionError("A fresh session guessed a receiver in an inactive two-editor window")
                    edit(
                        "coldElementText",
                        lambda: cold_app.element("Addressed editor").type_text("."),
                        "!abc汉😀",
                        "新值.",
                    )
                keyboard_results["backgroundText"] = [contents(current), contents(other)]
                check("addressedChord", lambda: app.press_key("ctrl+n"))
                # The legacy UIA proxy used to focus a checkbox whose sibling was the last editor.
                check("checkboxAfterTyping", lambda: app.click(at=marker(image, (255, 215, 0))))
                check("elementCheckboxAfterTyping", lambda: app.element("Original checkbox").click())
                checkbox_events = events()
                assert [e[0] for e in checkbox_events] == [
                    "toggle-True",
                    "checkbox-click",
                    "toggle-False",
                    "checkbox-click",
                ]
                assert all(tuple(map(int, e[1:])) == (front, *baseline[2:]) for e in checkbox_events)
                keyboard_results["checkboxAfterTyping"] = checkbox_events
        else:
            point = marker(image, (30, 144, 255))
            checkbox_point = marker(image, (255, 215, 0))
            check("app", lambda: app.click(at=point))
            check("appForced", lambda: app.click(at=point, force_pointer=True))
            check("appCheckbox", lambda: app.click(at=checkbox_point))
            check("element", lambda: app.element("Original checkbox").click())
            check("elementRight", lambda: app.element("Blue pad").click(ClickOption(button="right")))
            expected = ["pad-201", "pad-202"] * 2 + [
                "toggle-True",
                "checkbox-click",
                "toggle-False",
                "checkbox-click",
                "pad-204",
                "pad-205",
            ]
            background_events = events()
            assert [e[0] for e in background_events] == expected, background_events
            assert all(tuple(map(int, e[1:])) == (front, *baseline[2:]) for e in background_events)

            # Keep the same addressed point for both calls. A minimized window has no visible client area.
            image = app.read(view="image").screenshot
            target = app.point(marker(image, (30, 144, 255)))
            assert user.ShowWindowAsync(back, 7)  # SW_SHOWMINNOACTIVE
            wait_until(lambda: user.IsIconic(back))
            before = received_length()
            try:
                app.click(at=target)
            except ComputerUseError as error:
                assert (error.code, error.effect) == ("input_unavailable", "none"), str(error)
                unavailable = {"code": error.code, "effect": error.effect, "detail": error.detail}
            else:
                raise AssertionError("An App click restored or dispatched to the minimized window")
            unavailable["receivedDuringCall"] = received_length() - before
            unavailable["windowStillMinimized"] = bool(user.IsIconic(back))
            unavailable["newTargetEvents"] = len(events()) - len(background_events)
            assert unavailable["windowStillMinimized"] and events() == background_events
        stop_typing()
        background_end = desktop()
        assert not errors and background_end == baseline, (errors, background_end, baseline)
        focus_log = output / "lost-focus"
        assert not focus_log.exists(), focus_log.read_text() if focus_log.exists() else ""
        (output / "watch-focus").unlink()
        wait_until(lambda: received_length() == len(sent))
        received = ctypes.create_unicode_buffer(len(sent) + 1)
        user.SendMessageW(editor, 0x000D, len(received), ctypes.addressof(received))
        assert received.value == "".join(sent), (len(received.value), len(sent))
        if keyboard:
            for action, expected_text in (
                (lambda: computer.type_text("!"), received.value + "!"),
                (lambda: computer.press_key("BackSpace"), received.value),
            ):
                result = action()
                assert result.impact["attempts"][0]["route"] == "global_input"
                assert result.impact["attempts"][0]["actual"]["desktop_changes"]["global_input"] == "yes"
                wait_until(lambda expected=expected_text: contents(editor) == expected)
            assert desktop() == baseline
            keyboard_results["explicitGlobalReceiver"] = editor
            global_cases = {"type_text": "global_input", "press_key": "global_input"}
            if scenario == "clipboard":
                # Global paste intentionally leaves the data on the clipboard.
                # Use a unique fixture string and reclaim it only while owned.
                clipboard = ClipboardFixture(front, output)
                with clipboard.lock():
                    assert user.CountClipboardFormats() == 0
                try:
                    result = computer.paste(clipboard.takeover)
                    (attempt,) = result.impact["attempts"]
                    assert attempt["route"] == "global_input"
                    assert attempt["actual"]["desktop_changes"]["global_input"] == "yes"
                    wait_until(lambda: contents(editor) == received.value + clipboard.takeover)
                    with clipboard.lock():
                        assert clipboard.concurrent_copy()
                    global_cases["paste"] = "global_input"
                finally:
                    with clipboard.lock():
                        if clipboard.concurrent_copy():
                            assert user.EmptyClipboard()
        else:
            # The caller now explicitly chooses global input in the original Computer session.
            global_result = computer.click(target=target)
            wait_until(lambda: desktop()[0] == back)
            (global_attempt,) = global_result.impact["attempts"]
            assert global_result.status == "dispatched" and global_attempt["route"] == "global_input"
            assert global_attempt["actual"]["desktop_changes"]["global_input"] == "yes"
            assert global_result.impact["global_input_allowed"] is True and not user.IsIconic(back)
            wait_until(lambda: len(events()) >= len(background_events) + 2)
            new_events = events()[len(background_events) :]
            assert [e[0] for e in new_events] == ["pad-201", "pad-202"]
            assert all(int(e[1]) == back for e in new_events)
            global_end = desktop()
            # Undo only the probe's own final global cursor motion while it still owns this position.
            if global_end[0] == back and global_end[2:] == tuple(map(int, new_events[-1][2:])):
                assert user.SetCursorPos(*baseline[2:])
            global_cases = {
                "status": global_result.status,
                "route": global_attempt["route"],
                "preparation": global_attempt["preparation"],
                "foreground": global_end[0],
                "cursor": global_end[2:],
                "events": new_events,
            }
        driver = Path(native_driver()["command"])
        return {
            "windows": platform.version(),
            "driverSHA256": hashlib.sha256(driver.read_bytes()).hexdigest(),
            "globalInputAllowed": (result if keyboard else global_result).impact["global_input_allowed"],
            "baseline": {"foreground": front, "focus": editor, "cursor": baseline[2:]},
            "backgroundWindow": back,
            "coveredWindowBounds": [inner.left, inner.top, inner.right, inner.bottom],
            "coveredAt": [x, y],
            "foregroundAtBackgroundEnd": background_end[0],
            "focusAtBackgroundEnd": background_end[1],
            "cursorAtBackgroundEnd": background_end[2:],
            "desktopSamples": len(samples),
            "typed": len(sent),
            "received": len(received.value),
            "cases": cases,
            "foregroundFocusLossEvents": 0,
            "keyboard": keyboard_results,
            "global": global_cases,
            **({} if keyboard else {"backgroundEvents": background_events, "backgroundUnavailable": unavailable}),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--keyboard", action="store_true", help="Exercise App and Element text input and keys")
    parser.add_argument(
        "--scenario",
        choices=(
            "pointer",
            "handoff",
            "paste",
            "clipboard",
            "early-paste",
            "delayed",
            "launch",
            "editing",
            "shortcuts",
        ),
    )
    parser.add_argument("--repeat", type=int, default=1, help="Insertion or paste cycles")
    args = parser.parse_args()
    if args.repeat < 1 or (args.repeat != 1 and args.scenario not in ("editing", "paste")):
        parser.error("--repeat requires --scenario editing or paste and a positive count")
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    report = run(folder, args.keyboard, args.scenario, args.repeat)
    (folder / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
