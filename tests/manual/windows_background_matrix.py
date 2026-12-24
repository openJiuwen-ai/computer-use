# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Cross-framework acceptance on an isolated interactive Windows test desktop.

Run one owned scenario at a time. A separate foreground process covers the
target. No business result is inferred from a successful dispatch alone.
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import io
import itertools
import json
import os
import platform
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager, nullcontext
from pathlib import Path
from uuid import uuid4

from background_form_parity import FORM, exercise, exercise_search, form_state
from background_form_parity import marker as form_marker
from computer_use import ClickOption, Computer, ComputerUseError
from computer_use.client.execution import execution_scope
from computer_use.paths import native_driver
from PIL import Image
from windows_app_held_drag import marker, probe_driver, wait_until
from windows_background_click import GuiThread, Input, InputUnion, KeyboardInput, foreground_identity
from windows_clipboard_fixture import ClipboardFixture

user = ctypes.WinDLL("user32", use_last_error=True)
user.GetForegroundWindow.restype = wt.HWND
user.SetProcessDpiAwarenessContext(wt.HANDLE(-4))
user.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user.SendMessageW.restype = wt.LPARAM
user.WindowFromPoint.argtypes = [wt.POINT]
user.WindowFromPoint.restype = wt.HWND
user.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user.GetAncestor.restype = wt.HWND
user.GetAsyncKeyState.argtypes = [ctypes.c_int]
user.GetAsyncKeyState.restype = wt.SHORT


def build(folder, name, libraries):
    system = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    binary = folder / (name + ".exe")
    source = Path(__file__).with_name("fixtures") / (name + ".cs")
    subprocess.run(
        [
            system / "csc.exe",
            "/nologo",
            "/target:winexe",
            f"/out:{binary}",
            *(f"/reference:{system / (lib + '.dll')}" for lib in libraries),
            source,
        ],
        check=True,
    )
    return binary


def bounds(hwnd):
    rect = wt.RECT()
    assert user.GetWindowRect(wt.HWND(hwnd), ctypes.byref(rect))
    return [rect.left, rect.top, rect.right, rect.bottom]


def desktop():
    cursor, gui = wt.POINT(), GuiThread(size=ctypes.sizeof(GuiThread))
    assert user.GetGUIThreadInfo(0, ctypes.byref(gui)) and user.GetCursorPos(ctypes.byref(cursor))
    return [user.GetForegroundWindow(), gui.focus, cursor.x, cursor.y]


def input_state(hwnds):
    """Observe control keys, capture and clipboard activity without reading typed text or clipboard data."""
    def capture(thread):
        info = GuiThread(size=ctypes.sizeof(GuiThread))
        if thread is None or not user.GetGUIThreadInfo(thread, ctypes.byref(info)):
            return None
        return info.capture or 0

    keys = (1, 2, 4, 16, 17, 18, 91, 92)
    return {
        "foregroundCapture": capture(0),
        "targetCapture": [capture(user.GetWindowThreadProcessId(wt.HWND(hwnd), None) or None) for hwnd in hwnds],
        "buttonsAndModifiers": [key for key in keys if user.GetAsyncKeyState(key) & 0x8000],
        "clipboardSequence": user.GetClipboardSequenceNumber() & 0xFFFFFFFF,
    }


def background_queue(hwnd, expected_thread=None):
    thread = user.GetWindowThreadProcessId(wt.HWND(hwnd), None)
    assert thread and (expected_thread is None or thread == expected_thread)
    gui = GuiThread(size=ctypes.sizeof(GuiThread))
    assert user.GetGUIThreadInfo(thread, ctypes.byref(gui))
    assert not any((gui.capture, gui.menu, gui.move))
    return gui


def window_text(hwnd):
    size = user.SendMessageW(hwnd, 0x000E, 0, 0) + 1
    text = ctypes.create_unicode_buffer(size)
    user.SendMessageW(hwnd, 0x000D, size, ctypes.addressof(text))
    return text.value


def read_json(path, predicate=lambda _: True, timeout=5):
    deadline = time.monotonic() + timeout
    state = None
    while time.monotonic() < deadline:
        try:
            state = json.loads(path.read_text(encoding="utf-8-sig"))
            if predicate(state):
                return state
        except (OSError, ValueError):
            pass
        time.sleep(0.03)
    raise AssertionError(("fixture state did not converge", state))


def stop_process(process):
    if process.poll() is None:
        process.terminate()
    process.wait(5)


@contextmanager
def foreground_modifier(matrix, code):
    """Hold a modifier on the owned quiet guard, outside the directed SDK operation."""
    assert matrix.report["quiet"] and desktop() == matrix.report["baseline"]
    assert code in (0x10, 0x11, 0x12)
    assert user.GetAsyncKeyState(code) >= 0

    def send(flags):
        event = Input(1, InputUnion(key=KeyboardInput(code, 0, flags, 0, 0)))
        assert user.SendInput(1, ctypes.byref(event), ctypes.sizeof(Input)) == 1

    send(0)
    try:
        wait_until(lambda: user.GetAsyncKeyState(code) < 0)
        yield
        assert user.GetAsyncKeyState(code) < 0
    finally:
        send(2)
        wait_until(lambda: user.GetAsyncKeyState(code) >= 0)


class Matrix:
    def __init__(self, folder, report, computer, stack):
        self.folder, self.report, self.computer, self.stack = folder, report, computer, stack
        self.title = "CUA " + uuid4().hex[:14]
        self.sent, self.errors = [], []
        self.samples = 0
        self.phase = "startup"
        self.guard = build(folder, "WindowsBackgroundClick", ["System.Drawing", "System.Windows.Forms"])

    def start(self, *args):
        process = subprocess.Popen(list(args))
        self.stack.callback(stop_process, process)
        return process

    @contextmanager
    def cover(self, *hwnds):
        guard_mode = "floating" if self.report["floating"] else "cover"
        self.start(self.guard, self.folder, self.title + " foreground", "front", "keyboard", guard_mode)
        state = self.folder / "front"
        wait_until(lambda: state.exists() and len(state.read_text().split()) == 4)
        front, editor, _, _ = map(int, state.read_text().split())
        user.SetForegroundWindow(wt.HWND(front))
        wait_until(lambda: desktop()[:2] == [front, editor])
        baseline = desktop()
        outer = bounds(front)
        targets = [bounds(hwnd) for hwnd in hwnds]
        for left, top, right, bottom in targets:
            assert outer[0] <= left < right <= outer[2] and outer[1] <= top < bottom <= outer[3], (targets, outer)
        samples = []
        for left, top, right, bottom in targets:
            xs = (left + 2, (left + right) // 2, right - 3)
            ys = (top + 2, (top + bottom) // 2, bottom - 3)
            samples.extend(wt.POINT(x, y) for x, y in itertools.product(xs, ys))

        def covering_window(point):
            return user.GetAncestor(user.WindowFromPoint(point), 2)

        # The editor can have focus while DWM is still bringing its window
        # into view. Start the load only once all target points are covered.
        wait_until(lambda: all(covering_window(point) == front for point in samples))
        assert desktop() == baseline, "setup changed the original desktop"
        self.report.update(baseline=baseline, guard=outer, covered=targets, sampledPoints=len(samples))
        stop = threading.Event()
        watch = self.folder / "watch-focus"
        watch.touch()
        changes = self.report["inputState"] = [{"sample": 0, "phase": "before", "state": input_state(hwnds)}]

        def type_continuously():
            try:
                for char in itertools.cycle("abcdefghijklmno"):
                    if stop.is_set():
                        return
                    now = desktop()
                    if now != baseline:
                        raise AssertionError((self.phase, foreground_identity(now[0], hwnds), baseline, now))
                    sample = samples[self.samples % len(samples)]
                    self.samples += 1
                    state = input_state(hwnds)
                    if state != changes[-1]["state"]:
                        changes.append({"sample": self.samples, "phase": self.phase, "state": state})
                    covering = covering_window(sample)
                    if covering != front:
                        hit = foreground_identity(covering, hwnds)
                        raise AssertionError((self.phase, "target no longer covered", sample.x, sample.y, hit))
                    if self.report["quiet"]:
                        stop.wait(0.015)
                        continue
                    keys = (Input * 2)(
                        *(Input(1, InputUnion(key=KeyboardInput(0, ord(char), flag, 0, 0))) for flag in (4, 6))
                    )
                    assert user.SendInput(2, keys, ctypes.sizeof(Input)) == 2
                    self.sent.append(char)
                    stop.wait(0.015)
            except (AssertionError, OSError) as error:
                self.errors.append(repr(error))

        worker = threading.Thread(target=type_continuously)
        worker.start()
        start = time.perf_counter()
        try:
            yield
        finally:
            stop.set()
            worker.join(3)
            final = desktop()
            changes.append({"sample": self.samples, "phase": "after", "state": input_state(hwnds)})
            try:
                wait_until(lambda: len(window_text(editor)) >= len(self.sent) or bool(self.errors))
            except AssertionError:
                self.errors.append("foreground readback timed out")
            received = window_text(editor)
            lost = self.folder / "lost-focus"
            focus_loss = len(lost.read_text().splitlines()) if lost.exists() else 0
            watch.unlink()
            exact = received == "".join(self.sent)
            self.report.update(
                end=final,
                samples=self.samples,
                sent=len(self.sent),
                received=len(received),
                exact=exact,
                focusLoss=focus_loss,
                errors=self.errors,
                elapsedMs=round(1000 * (time.perf_counter() - start), 1),
            )
            assert self.samples > 0 and (self.report["quiet"] or self.sent)
            assert exact and not self.errors and not focus_loss and final == baseline, self.report

    def call(self, name, operation, verify=None, *, refusal=False, read=False, foreground_window=None):
        assert not self.errors, self.errors
        self.phase = name
        entry = {"name": name, "read": read, "expectedRefusal": refusal}
        self.report["cases"].append(entry)
        before = len(self.sent)
        started = time.perf_counter()
        try:
            result = operation()
        except ComputerUseError as error:
            entry.update(error=error.code, effect=error.effect, reason=error.detail)
            if getattr(error, "impact", None):
                for field in ("attempts", "decisions"):
                    entry[field] = json.loads(json.dumps(error.impact.get(field, ()), default=dict))
            if not refusal or error.code not in ("input_unavailable", "stale_target") or error.effect != "none":
                raise
            result = None
        finally:
            entry.update(
                elapsedMs=round(1000 * (time.perf_counter() - started), 1), foregroundCharacters=len(self.sent) - before
            )
        if refusal and result is not None:
            entry.update(status=result.status, attempts=json.loads(json.dumps(result.impact["attempts"], default=dict)))
            raise AssertionError(f"unexpected input on {name}")
        if refusal:
            return None
        if not read:
            if self.report["scenario"] in ("forms-menu", "menu") and getattr(result, "observation", None):
                (self.folder / ("tree-" + name)).write_text(str(result.observation.text), encoding="utf-8")
            entry.update(
                status=result.status,
                observation=result.observation_status,
                attempts=json.loads(json.dumps(result.impact["attempts"], default=dict)),
                decisions=json.loads(json.dumps(result.impact.get("decisions", ()), default=dict)),
            )
            assert result.status in ("dispatched", "verified"), entry
            already_open = (
                result.status == "verified" and name == "reopen" and entry["decisions"]
                and entry["decisions"][-1]["reason"] == "alreadyOpen"
            )
            assert result.impact["global_input_allowed"] and (entry["attempts"] or already_open), entry
            for attempt in entry["attempts"]:
                assert attempt["declared_global_input"] != "yes" and not attempt["foreground_requested"], entry
                actual = attempt["actual"]
                assert actual and actual["foreground_changed"] == "no", entry
                changes = actual["desktop_changes"]
                assert changes["global_input"] == changes["cursor"] == "no", changes
                if foreground_window is None:
                    assert changes["keyboard_focus"] == "no", changes
                else:
                    # A foreground flyout can focus its own menu items.
                    assert desktop()[0] == foreground_window
                    assert all(sample["foreground"] == "target" for sample in actual["observations"])
            if self.report["scenario"] == "wpf":
                attempt = entry["attempts"][-1]
                effects = [(e["stage"], e["mechanism"], e["state"]) for e in attempt["actual"]["effects"]]
                if name in ("forced", "pointer-right", "pointer-drag", "image-wheel", "right", "element-wheel"):
                    drag = name == "pointer-drag"
                    assert attempt["preparation"] == (["dragHandoff"] if drag else []) + ["localMouseEntry"], entry
                    if drag:
                        # The handoff prompt can time out before the drag. Its visibility is independent
                        # of the input receipt and the target's press, release and click counters below.
                        assert effects and effects[0] in (
                            ("preparation", "dragHandoff", "invoked"),
                            ("preparation", "dragHandoff", "possible"),
                        ), entry
                        effects = effects[1:]
                    assert effects == [
                        ("preparation", "SetCapture + WM_MOUSEMOVE", "invoked"),
                        ("preparation", "PostThreadMessageW(WM_MOUSEMOVE)", "invoked"),
                        ("input", "SendMessageTimeoutW", "invoked"),
                    ], entry
                if name == "image-button":
                    assert effects == [("input", "Invoke.Invoke", "invoked")], entry
        if verify:
            entry["effectVerified"] = False
            verify()
            entry["effectVerified"] = True
        return result


def build_wpf(matrix, fixture):
    return build(
        matrix.folder,
        fixture,
        [
            "System.Xaml",
            "System.Web.Extensions",
            "WPF/WindowsBase",
            "WPF/PresentationCore",
            "WPF/PresentationFramework",
            "WPF/UIAutomationTypes",
        ],
    )


def lazy_menu(matrix):
    import comtypes.client

    process = matrix.start(build_wpf(matrix, "WindowsLazyMenu"), matrix.folder, matrix.title)
    path = matrix.folder / "events.txt"
    wait_until(lambda: path.exists() and "ready" in path.read_text())
    hwnd = locate_window(lambda title: title == matrix.title)
    assert hwnd and window_pid(hwnd) == process.pid
    # Establish the initial test focus only on the disposable window.
    uia = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
    root = client.ElementFromHandle(hwnd)
    editor = root.FindFirst(
        uia.TreeScope_Descendants, client.CreatePropertyCondition(uia.UIA_ControlTypePropertyId, uia.UIA_EditControlTypeId)
    )
    editor.SetFocus()
    wait_until(lambda: desktop()[0] == hwnd and editor.CurrentHasKeyboardFocus)
    app = matrix.computer.app(window_title=matrix.title)
    app.read(view="tree")
    matrix.call("navigation", lambda: app.press_key("ctrl+Left"))
    assert path.read_text().splitlines() == ["ready"]
    for chord in ("Ctrl+Shift+K", "Ctrl+S"):
        assert desktop()[0] == hwnd
        matrix.call(
            chord, lambda key=chord: app.press_key(key.lower()),
            lambda key=chord: wait_until(lambda: "execute " + key in path.read_text().splitlines()),
            foreground_window=hwnd,
        )
    matrix.call("ambiguous", lambda: app.press_key("ctrl+j"), foreground_window=hwnd)
    events = path.read_text().splitlines()
    assert events[-4:] == ["open Workspace", "close Workspace", "open Tools", "close Tools"]
    header = root.FindFirst(
        uia.TreeScope_Descendants,
        client.CreateAndCondition(
            client.CreatePropertyCondition(uia.UIA_ControlTypePropertyId, uia.UIA_MenuItemControlTypeId),
            client.CreatePropertyCondition(uia.UIA_NamePropertyId, "Tools"),
        ),
    )
    menu = header.GetCurrentPattern(uia.UIA_ExpandCollapsePatternId).QueryInterface(
        uia.IUIAutomationExpandCollapsePattern
    )
    menu.Expand()
    wait_until(lambda: menu.CurrentExpandCollapseState == 1)
    matrix.call("already-open", lambda: app.press_key("ctrl+s"), foreground_window=hwnd)
    assert menu.CurrentExpandCollapseState == 1
    assert path.read_text().splitlines() == [*events, "open Tools"]
    assert [e for e in events if e.startswith("execute ")] == ["execute Ctrl+Shift+K", "execute Ctrl+S"]


def wpf(matrix):
    matrix.start(build_wpf(matrix, "WindowsSharedWindow"), matrix.folder, matrix.title, matrix.report["scenario"])
    path = matrix.folder / "state"
    initial = read_json(path)
    app = matrix.computer.app(window_title=matrix.title)
    app.read(view="tree")
    with matrix.cover(initial["hwnd"], initial["sibling"]):
        image = matrix.call("read", lambda: app.read(view="both"), read=True).screenshot
        if matrix.report["scenario"] == "wpf-return":
            matrix.call("cold-return", lambda: app.press_key("Return"))
            matrix.report["state"] = read_json(path, lambda s: s["neighborKeys"] == 1 and not s["submissions"])
            return
        if matrix.report["scenario"] == "wpf-horizontal":
            start = app.point(marker(image, (226, 113, 27)))
            matrix.call("horizontal", lambda: app.scroll("right", at=start, pages=1))
            state = read_json(path, lambda s: s["horizontal"] == 360)
            assert state["wheel"] == state["adjacentWheel"] == 0
            matrix.report["state"] = state
            return
        if matrix.report["scenario"] == "wpf-accelerators":
            # Both buttons advertise a unique accelerator in the same HWND.
            # Only the one outside the embedded document may be invoked.
            matrix.call("frame-command", lambda: app.press_key("ctrl+s"))
            state = read_json(path, lambda s: s["saves"] > 0)
            assert (state["saves"], state["saveKeys"]) == (1, 0)
            matrix.call("document-shortcut", lambda: app.press_key("ctrl+n"))
            state = read_json(path, lambda s: s["newUp"] or s["adjacent"])
            matrix.report["state"] = state
            assert (state["adjacent"], state["newDown"], state["newUp"]) == (0, 1, 1)
            assert (state["saves"], state["saveKeys"]) == (1, 0)
            return
        if matrix.report["scenario"] == "wpf-chords":
            # The host has no Ctrl+N command. Its own preview handlers
            # still need both edges, including on the first inactive call.
            for n, receiver in enumerate((app, app.element("Neighbor field")), 1):
                matrix.call(f"unbound-{n}", lambda target=receiver: target.press_key("ctrl+n"))
                state = read_json(path, lambda s, count=n: s["newUp"] == count)
                assert state["newDown"] == n and state["recipient"] == "neighbor"
                assert (state["text"], state["neighbor"]) == ("one two", "neighbor")
                matrix.report["cases"][-1]["after"] = state
            return
        if matrix.report["scenario"] in ("wpf-tab-app", "wpf-tab-element"):
            # A valid Tab changes the logical focus. Exercise it on a fresh
            # window so the original editing scenario can still test its caret.
            element = matrix.report["scenario"] == "wpf-tab-element"
            if element:
                matrix.call(
                    "prepare", lambda: app.type_text("AX"), lambda: read_json(path, lambda s: s["neighbor"] == "neighborAX")
                )
            receiver = app.element("Neighbor field") if element else app
            with foreground_modifier(matrix, 0x10) if matrix.report["quiet"] else nullcontext():
                matrix.call("tab", lambda: receiver.press_key("Tab"))
                state = read_json(path, lambda s: s["tabUp"] == 1)
                matrix.report["tab"] = state
                assert state["tabDown"] == 1 and state["tabFrom"] == "neighbor"
                assert state["tabMask"] == state["tabReleaseMask"] == 0
                assert state["recipient"] == "Button"
            # The resulting button may ignore text. App still addresses this
            # live window, without switching back to the previous field.
            sent = matrix.call("after-tab", lambda: app.type_text("BY"))
            assert not any(step["reason"] == "inspectAddress" for step in sent.impact["decisions"])
            state = read_json(path)
            assert state["text"] == "one two" and state["neighbor"] == ("neighborAX" if element else "neighbor")
            matrix.report["state"] = state
            return
        # Only the original WPF source knows that Neighbor field was last.
        # The SDK must not choose the first edit or leak the first character.
        queue = background_queue(initial["hwnd"])
        matrix.report["beforeTyping"] = [queue.active, queue.focus]
        result = matrix.call(
            "background-typing",
            lambda: app.type_text("AX"),
            lambda: read_json(path, lambda s: s["neighbor"] == "neighborAX" and s["text"] == "one two"),
        )
        attempts = result.impact["attempts"]
        if queue.focus:
            assert queue.focus == initial["hwnd"]
            (sent,) = attempts
        else:
            prep, sent = attempts
            assert prep["dispatch"] == "notDispatched" and prep["mechanism_family"] == "virtualRuntime"
        assert sent["input_progress"]["accepted_at_least"] == 2
        assert all(item["actual"]["desktop_changes"]["capture"] == "no" for item in attempts)
        matrix.call("different-field", lambda: app.element("Search field").type_text("wrong"), refusal=True)
        neighbor = app.element("Neighbor field")

        def caret(name, receiver, key, position):
            def verify():
                state = read_json(path, lambda s: s["neighborSelection"] == [position, 0])
                assert state["neighbor"] == "neighborAX" and state["text"] == "one two"
                assert state["recipient"] == "neighbor"
                matrix.report["cases"][-1]["after"] = state

            matrix.call(name, lambda: receiver.press_key(key), verify)

        caret("home", app, "Home", 0)
        caret("next-word", app, "ctrl+Right", 10)
        if matrix.report["quiet"]:
            with foreground_modifier(matrix, 0x10):
                caret("local-shift-arrow", app, "Left", 9)
                caret("local-shift-home", neighbor, "Home", 0)
                caret("local-document-end", neighbor, "ctrl+End", 10)
            with foreground_modifier(matrix, 0x11):
                caret("local-ctrl-arrow", neighbor, "Left", 9)
            caret("neutral-right", app, "Right", 10)
            caret("neutral-left", app, "Left", 9)
            caret("return-to-end", app, "Right", 10)
        matrix.call(
            "local-neighbor",
            lambda: neighbor.type_text("BY"),
            lambda: read_json(path, lambda s: s["neighbor"] == "neighborAXBY" and s["text"] == "one two"),
        )
        matrix.call(
            "local-key", lambda: neighbor.press_key("Return"), lambda: read_json(path, lambda s: s["neighborKeys"] == 1)
        )
        x, y = marker(image, (226, 113, 27))
        start, end = app.point((x, y)), app.point((x + 35, y))
        # Preview events distinguish a real addressed gesture from a control
        # command. A button press and release inside the same button clicks it.
        matrix.call(
            "forced",
            lambda: app.click(at=start, force_pointer=True),
            lambda: read_json(path, lambda s: s["presses"] == s["releases"] == s["clicks"] == 1),
        )
        matrix.call(
            "pointer-right",
            lambda: app.click(ClickOption(button="right"), at=start),
            lambda: read_json(path, lambda s: s["right"] == 1),
        )
        matrix.call(
            "pointer-drag",
            lambda: app.drag(start, end),
            lambda: read_json(path, lambda s: s["presses"] == s["releases"] == s["clicks"] == 2),
        )
        matrix.call(
            "image-wheel",
            lambda: app.scroll("down", at=start, pages=2),
            lambda: read_json(path, lambda s: s["wheel"] == -720),
        )
        matrix.call("image-button", lambda: app.click(at=start), lambda: read_json(path, lambda s: s["clicks"] == 3))
        primary = app.element([{"identifier": "cuaPrimary"}])
        matrix.call(
            "right",
            lambda: primary.click(ClickOption(button="right")),
            lambda: read_json(path, lambda s: s["right"] == 2),
        )
        matrix.call(
            "element-wheel",
            lambda: primary.scroll("up", pages=0.5),
            lambda: read_json(path, lambda s: s["wheel"] == -540),
        )
        matrix.call("click", primary.click, lambda: read_json(path, lambda s: s["clicks"] == 4))
        matrix.call("find", lambda: app.press_key("ctrl+f"), lambda: read_json(path, lambda s: s["clicks"] == 5))
        matrix.call("save", lambda: app.press_key("ctrl+s"), lambda: read_json(path, lambda s: s["saves"] == 1))
        matrix.call(
            "word", lambda: app.press_key("ctrl+Left"), lambda: read_json(path, lambda s: s["selection"] == [4, 0])
        )
        matrix.call(
            "extend", lambda: app.press_key("shift+Right"), lambda: read_json(path, lambda s: s["selection"] == [4, 1])
        )
        matrix.call("all", lambda: app.press_key("ctrl+a"), lambda: read_json(path, lambda s: s["selection"] == [0, 7]))
        matrix.call(
            "undo",
            lambda: app.press_key("ctrl+z"),
            lambda: read_json(path, lambda s: s["text"] == "one" and s["CanRedo"]),
        )
        matrix.report["afterUndo"] = read_json(path, lambda s: s["redoEnabled"])
        matrix.call(
            "redo",
            lambda: app.press_key("ctrl+y"),
            lambda: read_json(path, lambda s: s["text"] == "one two" and not s["CanRedo"]),
        )
        # A disabled command cannot be invoked via UIA. The key binding
        # remains the application's decision, even when redo is a no-op.
        before_redo = read_json(path, lambda s: not s["redoEnabled"])
        matrix.call("disabled-redo", lambda: app.press_key("ctrl+y"))
        after_redo = read_json(path, lambda s: s["redoUp"] == before_redo["redoUp"] + 1)
        assert after_redo["redoDown"] == before_redo["redoDown"] + 1
        assert after_redo["text"] == before_redo["text"] and not after_redo["CanRedo"]
        matrix.report["cases"][-1]["after"] = after_redo
        # The application has explicit command targets. A chord without
        # such a binding must still reach the current keyboard recipient.
        before = matrix.report["beforeUnbound"] = read_json(path)

        def unbound():
            state = read_json(path, lambda s: s["rightUp"] > before["rightUp"])
            matrix.report["cases"][-1]["after"] = state
            assert state["rightDown"] == before["rightDown"] + 1 and state["rightUp"] == before["rightUp"] + 1
            assert before["recipient"] and state["downReceiver"] == state["upReceiver"] == before["recipient"]
            assert state["downMask"] == state["upMask"] == 2
            assert state["text"] == before["text"] and state["neighbor"] == before["neighbor"]
            assert state["selection"] == before["selection"]
            assert state["neighborSelection"] == before["neighborSelection"]

        matrix.call("unbound", lambda: app.press_key("ctrl+Right"), unbound)
        matrix.call(
            "nested",
            lambda: app.element("Inner viewport").scroll("down", pages=0.5),
            lambda: read_json(path, lambda s: s["inner"] > 0 and s["outer"] == 0),
        )
        covered = app.element([{"identifier": "cuaCovered"}])
        matrix.call("overlap", lambda: covered.click(ClickOption(button="right")), refusal=True)
        end = matrix.report["state"] = read_json(path)
        assert end["clicks"] == 5 and end["saves"] == 1 and end["neighbor"] == "neighborAXBY"
        assert end["presses"] == end["releases"] == 2 and end["submissions"] == 0 and end["neighborKeys"] == 1
        matrix.call(
            "replace",
            lambda: neighbor.type_text("First", replace=True),
            lambda: read_json(path, lambda s: s["neighbor"] == "First" and s["text"] == "one two"),
        )
        assert end["wheel"] == -540 and end["adjacentWheel"] == 0
        assert end["right"] == 2 and end["adjacent"] == end["outer"] == 0 and end["siblingText"] == "unchanged", end


def expect_handoff(matrix, receiver, text, index=0):
    """The original editor changes after the first UTF-16 unit in these fixtures."""
    path = matrix.folder / "state"
    matrix.phase = "handoff"
    started = time.perf_counter()
    item = {"name": "handoff", "iteration": index + 1, "requested": len(text)}
    matrix.report["cases"].append(item)
    try:
        result = receiver.type_text(text)
    except ComputerUseError as error:
        item.update(error=error.code, effect=error.effect)
        assert error.effect == "partial", error
        progress = item["progress"] = dict(error.impact["attempts"][-1]["input_progress"])
        assert progress["accepted_at_least"] == 1 and progress["planned"] == len(text), progress
        assert progress["stop_reason"] == "recipientChanged" and not progress["more_may_have_run"], progress
    else:
        item["status"] = result.status
        matrix.report["state"] = read_json(path)
        raise AssertionError("typing continued after the local editor changed")
    finally:
        item["elapsedMs"] = round(1000 * (time.perf_counter() - started), 1)


def wpf_late_response(matrix):
    """Freeze what the caller received, then compare it to the app's independent event log."""
    kind = matrix.report["scenario"].removeprefix("wpf-late-")
    exact = kind == "title"
    if exact:
        kind = "owned"
    matrix.start(build_wpf(matrix, "WindowsDelayedResponse"), matrix.folder, matrix.title, kind)
    path = matrix.folder / "state"
    initial = read_json(path, lambda s: s["hwnd"])
    with matrix.cover(initial["hwnd"]):
        if exact:
            app, window = matrix.computer.app(window_title=matrix.title), None
        else:
            rows = matrix.computer.list_windows(app_name="WindowsDelayedResponse").windows
            row = next(item for item in rows if item.title == matrix.title)
            app, window = matrix.computer.app(row.app_id), row.window_ref
        first = app.read(view="both", window=window)
        assert "Initial page" in first.text
        reset = app.element([{"identifier": "FormReset"}], window=window)
        if kind == "owned":
            point = marker(first.screenshot, (226, 113, 27))

            def show():
                return app.click(at=point, window=window, force_pointer=True)
        elif kind == "inline":

            def show():
                return app.press_key("F5", window=window)
        else:
            show = app.element([{"identifier": "PopupStart"}], window=window).click

        def evidence(obs):
            image = Image.open(io.BytesIO(obs.screenshot)).convert("RGB")
            pixel_count = sum(
                count for count, (r, g, b) in image.getcolors(image.width * image.height)
                if r > 163 and g < 68 and b > 163
            )
            return "LATE RESPONSE" in obs.text, pixel_count > 800

        delivered = {}

        def perform(action, explicit):
            with execution_scope(app._executor):
                result = action()
                if explicit:
                    observed = app.read(view="both", full=True, window=window)
            if explicit:
                delivered["explicit"] = evidence(observed)
            return result

        response = matrix.call("delayed", lambda: perform(show, exact or kind == "inline"))
        delivered["automatic"] = evidence(response.observation)
        matrix.report["delivered"] = delivered
        event = read_json(path, lambda s: s["shows"])
        matrix.report["delayMs"] = event["elapsed"]
        assert event["opens"] == event["shows"] == 1 and event["owned"] == (kind == "owned"), event
        if exact:
            assert "owned window is open" in response.observation.text
        expected = kind != "silent" and not exact
        assert all(pair == (expected, expected) for pair in delivered.values()), delivered
        closed = matrix.call("clear", lambda: perform(reset.click, False))
        delivered["clear"] = evidence(closed.observation)
        event = read_json(path, lambda s: s["resets"])
        assert event["opens"] == event["shows"] == event["resets"] == 1 and not event["owned"], event
        assert delivered["clear"] == (False, False), delivered
        assert "owned window is open" not in closed.observation.text


def wpf_navigation(matrix):
    """A plain navigation key can be the first command after deactivation."""
    scenario = matrix.report["scenario"]
    variant = "navigate-tab" if scenario == "wpf-move-tab" else "navigate"
    matrix.start(build_wpf(matrix, "WindowsDirectedForm"), matrix.folder, matrix.title, variant)
    path = matrix.folder / "state"
    initial = read_json(path, lambda s: s["focusA"] and s["caretA"] == 4)
    # A process launched behind the guard can start with a locally focused
    # editor. This scenario specifically exercises a real loss of focus.
    user.SetForegroundWindow(wt.HWND(initial["hwnd"]))
    wait_until(lambda: desktop()[0] == initial["hwnd"])
    with matrix.cover(initial["hwnd"], initial["sibling"]):
        app = matrix.computer.app(window_title=matrix.title)
        matrix.call("read", lambda: app.read(view="tree"), read=True)
        element = scenario != "wpf-move-app"
        target = app.element("First") if element else app

        def check(position, focused, *, wait_for_release=False):
            # The form can publish a new caret on button-down. Wait for
            # the matching release before checking the final capture state.
            state = read_json(
                path,
                lambda s: s["focusA"] == focused and s["caretA"] == position and (not wait_for_release or s["ups"] > 0),
            )
            matrix.report["cases"][-1]["after"] = state
            assert not state["selectionA"] and not state["focusB"] and not state["captured"]
            assert all(state[k] == initial[k] for k in ("a", "b", "other", "caretB", "selectionB", "tabs", "commits"))

        check(4, False)
        steps = [("Home", 0), ("Right", 1), ("End", 4), ("Left", 3)]
        order = steps if element else steps[-1:] + steps[:-1]
        first_name = order[0][0]
        if matrix.report["quiet"]:
            first_name = "left-with-foreground-shift"
            with foreground_modifier(matrix, 0x10):
                matrix.call(first_name, lambda: target.press_key("Left"), lambda: check(3, True))
                matrix.call("end-with-foreground-shift", lambda: target.press_key("End"), lambda: check(4, True))

        for key, expected in order:
            matrix.call(key, lambda key=key: target.press_key(key), lambda expected=expected: check(expected, True))
        first = next(case for case in matrix.report["cases"] if case["name"] == first_name)
        prep, sent = first["attempts"]
        assert prep["dispatch"] == "notDispatched" and prep["mechanism_family"] == "virtualRuntime"
        assert sent["input_progress"]["unit"] == "keyEvent" and sent["input_progress"]["accepted_at_least"] == 2

        if element:
            # The caret is one character short of the end. The center of this
            # wide field is beyond its text, even when another app covers it.
            def clicked():
                check(4, True, wait_for_release=True)
                state = matrix.report["cases"][-1]["after"]
                assert state["downs"] == state["ups"] == 1

            matrix.call("click-covered-field", target.click, clicked)


def wpf_peer(matrix):
    """The active receiver on the same GUI thread belongs to another frame."""
    matrix.start(build_wpf(matrix, "WindowsDirectedForm"), matrix.folder, matrix.title, "navigate")
    path = matrix.folder / "state"
    initial = read_json(path, lambda s: s["focusA"] and s["caretA"] == 4)
    hwnd, peer = initial["hwnd"], initial["sibling"]
    thread = user.GetWindowThreadProcessId(wt.HWND(hwnd), None)
    user.SetForegroundWindow(wt.HWND(hwnd))
    wait_until(lambda: desktop()[0] == hwnd)
    app = matrix.computer.app(window_title=matrix.title)
    app.read(view="tree")
    with matrix.cover(hwnd, peer):
        receiver = app if matrix.report["scenario"] == "wpf-peer-app" else app.element("First")
        # Seed only the sibling. The SDK must recover the original frame.
        assert not background_queue(hwnd, thread).focus
        user.SendMessageW(wt.HWND(peer), 6, 1, 0)  # WM_ACTIVATE, WA_ACTIVE
        gui = background_queue(peer, thread)
        assert gui.active == gui.focus == peer
        matrix.report.update(target=hwnd, peer=peer, beforeTyping=[gui.active, gui.focus])
        for name, text, expected in (("switch", "X", "baseX"), ("reuse", "Y", "baseXY")):
            matrix.call(name, lambda value=text: receiver.type_text(value))
            state = read_json(path, lambda s, value=expected: s["a"] == value and s["focusA"])
            assert state["b"] == "adjacent" and state["other"] == "sibling"
            gui = background_queue(hwnd, thread)
            assert gui.active == gui.focus == hwnd
            case = matrix.report["cases"][-1]
            case["after"] = state
            effects = [e["mechanism"] for a in case["attempts"] for e in a["actual"]["effects"]]
            assert effects.count("WM_SETFOCUS") == int(name == "switch")


def wpf_form(matrix):
    """Test the keyboard chain independently of unsupported pointer gestures."""
    variant = matrix.report["scenario"].removeprefix("wpf-")
    matrix.start(build_wpf(matrix, "WindowsDirectedForm"), matrix.folder, matrix.title, variant)
    path = matrix.folder / "state"
    initial = read_json(path, lambda s: s["focusA"] and s["a"] == "base" and s["b"] == "adjacent")
    with matrix.cover(initial["hwnd"], initial["sibling"]):
        app = matrix.computer.app(window_title=matrix.title)
        matrix.call("read", lambda: app.read(view="tree"), read=True)
        first = app.element("First") if variant == "element" else app
        second = app.element("Second") if variant in ("element", "replace") else app

        def step(name, operation, predicate):
            def verify():
                s = read_json(path, predicate)
                matrix.report["cases"][-1]["after"] = s
                assert s["other"] == "sibling" and not s["captured"], s
                assert s["downs"] == s["ups"] == 0 and s["commits"] == int(name == "submit"), s

            matrix.call(name, operation, verify)

        step("select-a", lambda: first.press_key("ctrl+a"), lambda s: s["selectionA"] == 4)
        step("write-a", lambda: first.type_text("42测试"), lambda s: s["a"] == "42测试" and s["b"] == "adjacent")
        step("tab", lambda: first.press_key("Tab"), lambda s: s["focusB"] and not s["focusA"] and s["tabs"] == 1)
        if variant == "replace":
            (matrix.folder / "replace").touch()
            read_json(path, lambda s: s["retired"] == "adjacent" and s["focusB"])
            matrix.call("old-b", lambda: second.type_text("wrong"), refusal=True)
            assert read_json(path)["b"] == "new"
            second = app
        length = 3 if variant == "replace" else 8
        step("select-b", lambda: second.press_key("ctrl+a"), lambda s: s["selectionB"] == length)
        if variant == "replace-on-edit":
            expect_handoff(matrix, second, "#X")
            final = matrix.report["state"] = read_json(path, lambda s: s["retired"] == "#" and s["focusB"])
            assert final["b"] == "new" and final["a"] == "42测试" and final["other"] == "sibling", final
            step("continue", lambda: app.type_text("Y"), lambda s: s["b"] == "newY" and s["retired"] == "#")
            return
        step("write-b", lambda: second.type_text("附录Text"), lambda s: s["a"] == "42测试" and s["b"] == "附录Text")
        step("submit", app.element([{"identifier": "SubmitForm"}]).click, lambda s: s["commits"] == 1)
        final = matrix.report["state"] = read_json(path)
        assert final["savedA"] == "42测试" and final["savedB"] == "附录Text", final
        assert final["tabs"] == 1 and final["commits"] == 1 and final["other"] == "sibling", final


def global_menu(matrix, process, app, path, root):
    """Use a fresh menu. Never repeat a possibly dispatched open on an existing target."""
    with matrix.cover(root):
        matrix.call("read", lambda: app.read(view="both"), read=True)
        item = app.element("File actions")
        # Only a semantic menu request may use the directed menu owner.
        # Explicit provider actions must not synthesize desktop keys.
        matrix.call("system-expand", lambda: item.perform_action("ExpandCollapse.Expand"), refusal=True)
        assert "desktop keys" in matrix.report["cases"][-1]["reason"]
        assert not read_json(path)["opens"]
    user.GetMenu.restype = wt.HMENU
    rect = wt.RECT()
    assert user.GetMenuItemRect(wt.HWND(root), user.GetMenu(wt.HWND(root)), 0, ctypes.byref(rect))
    menu_center = [(rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2]
    cover = matrix.report["baseline"]

    def owns_menu():
        gui = GuiThread(size=ctypes.sizeof(GuiThread))
        return (
            user.GetForegroundWindow() == root
            and window_pid(root) == process.pid
            and user.GetGUIThreadInfo(0, ctypes.byref(gui))
            and gui.menu == root
        )

    def record(key, result):
        attempt = result.impact["attempts"][-1]
        assert attempt["route"] == "global_input" and attempt["actual"]["desktop_changes"]["global_input"] == "yes"
        matrix.report.setdefault("globalControls", []).append({"key": key, "route": attempt["route"]})

    def press(key):
        assert owns_menu(), "menu ownership changed before the next control key"
        record(key, matrix.computer.press_key(key))

    assert desktop() == cover and window_pid(root) == process.pid
    try:
        record("click", matrix.computer.click(target=item))
        wait_until(owns_menu)
        read_json(path, lambda s: s["opens"] == 1 and s["menuOpen"])
        # Closing the popup can activate another window. Return the test
        # pointer while this menu still owns the exact position we clicked.
        if desktop()[2:] == menu_center and owns_menu():
            assert user.SetCursorPos(*cover[2:])
        press("Down")
        if not read_json(path)["submenus"]:
            press("Right")
        read_json(path, lambda s: s["submenus"] == 1)
        press("Return")
        state = read_json(path, lambda s: s["popup"] and not s["menuOpen"])
        assert window_pid(state["popup"]) == process.pid
        observed = app.read(view="tree")
        assert "Save file" in observed.text, "the live dialog tree was lost after the menu changed windows"
        app.element([{"identifier": "401"}]).type_text("报告.txt", replace=True)
        app.element("Save file").click()
        end = read_json(path, lambda s: s["saves"] == 1 and s["saved"] == "报告.txt" and not s["popup"])
        assert end["opens"] == end["submenus"] == 1
        assert desktop()[2:] == cover[2:]
    finally:
        matrix.report["state"] = read_json(path)
        now = desktop()
        if (window_pid(now[0]) == process.pid or now[:2] == cover[:2]) and now[2:] == menu_center and desktop() == now:
            assert user.SetCursorPos(*cover[2:])


@contextmanager
def transient_windows(report):
    """Let unrelated Win32 hints expire while the SDK resolves the stable application."""
    create = user.CreateWindowExW
    create.argtypes = [
        wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
    ]
    create.restype = wt.HWND
    user.DestroyWindow.argtypes = [wt.HWND]
    ready, stop = threading.Event(), threading.Event()

    def churn():
        report["expired"] = 0
        while not stop.is_set():
            # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW, WS_POPUP | WS_VISIBLE
            hwnd = create(0x08000080, "STATIC", "", 0x90000000, 0, 0, 1, 1, None, None, None, None)
            if not hwnd:
                return
            ready.set()
            stop.wait(0.025)
            if not user.DestroyWindow(hwnd):
                return
            report["expired"] += 1

    worker = threading.Thread(target=churn, daemon=True)
    worker.start()
    try:
        assert ready.wait(2)
        yield
    finally:
        stop.set()
        worker.join(2)
        assert report["expired"] and not worker.is_alive()


def crowded_catalogue(matrix):
    """The read response budget of an unrelated app must not hide a later target."""
    binary = build(
        matrix.folder, "WindowsNativeMenu", ["System.Windows.Forms", "System.Web.Extensions", "System.Drawing"]
    )
    matrix.start(binary, matrix.folder, matrix.title, "win32")
    path = matrix.folder / "state"
    initial = read_json(path)
    ready, done = threading.Event(), threading.Event()

    def fill():
        api = ctypes.WinDLL("user32", use_last_error=True)
        api.CreateWindowExW.argtypes = [
            wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p,
        ]
        api.CreateWindowExW.restype = wt.HWND
        api.DestroyWindow.argtypes = [wt.HWND]
        api.GetWindow.argtypes, api.GetWindow.restype = [wt.HWND, wt.UINT], wt.HWND
        handles = set()
        try:
            for _ in range(513):
                # Tiny non-activating tool windows, off-screen and without taskbar entries.
                h = api.CreateWindowExW(0x08000080, "STATIC", "CUA catalogue test", 0x90000000, -30000, -30000,
                                        1, 1, None, None, None, None)
                assert h
                handles.add(h)
            current = initial["hwnd"]
            seen = set()
            while current and current not in seen:
                seen.add(current)
                current = api.GetWindow(current, 3)
            matrix.report["precedingWindows"] = len(seen & handles)
            assert len(seen & handles) == 513
            ready.set()
            msg = wt.MSG()
            while not done.wait(0.005):
                while api.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    api.DispatchMessageW(ctypes.byref(msg))
        finally:
            for h in handles:
                api.DestroyWindow(h)

    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(fill)
        try:
            assert ready.wait(12)
            with matrix.cover(initial["hwnd"]):
                rows = matrix.call("catalogue", lambda: matrix.computer.list_windows(app_name=binary.stem), read=True)
                matrix.report["matchCount"] = len(rows.windows)
                row, = [x for x in rows.windows if x.title == matrix.title]
                app = matrix.computer.app(row.app_id)
                matrix.call("bound-read", lambda: app.read(window=row.window_ref, view="tree"), read=True)
                matrix.call("exact-click", app.element("Apply format").click,
                            lambda: read_json(path, lambda data: data["pressed"] == 1))
        finally:
            done.set()
            worker.result(8)


FIRST_RESERVATION = ("win32-slow-owner", "win32-slow-reserve", "win32-owner-unavailable")


def delay_first_reservation(code, phase, marker):
    """Delay only the first idle owner. No key may have been submitted yet."""
    trigger = 'output.WriteLine(Wire.Json(Wire.Obj("ready", true)));'
    pause = "Thread.Sleep(4800);"
    if phase == "win32-slow-reserve":
        trigger = "active = new DirectedPair(command, beforeButton: BeforeButton);"
        pause = "Thread.Sleep(4270);"
    elif phase == "win32-owner-unavailable":
        pause = '''output.WriteLine(Wire.Json(Wire.Obj("ready", false)));
                output.Flush();
                Thread.Sleep(2700);
                return 0;'''
    assert code.count(trigger) == 1
    path = str(marker).replace('"', '""')
    return code.replace(
        trigger,
        f'''if (!System.IO.File.Exists(@"{path}"))
            {{
                System.IO.File.WriteAllText(@"{path}", "waiting");
                {pause}
            }}
            {trigger}''',
    )


def win32(matrix):
    scenario = matrix.report["scenario"]
    name = "WindowsMenuFlow" if scenario in ("forms-menu", "forms-point") else "WindowsNativeMenu"
    binary = build(matrix.folder, name, ["System.Windows.Forms", "System.Web.Extensions", "System.Drawing"])
    fixture = "menu-traverse" if scenario in ("menu-disabled", "menu-existing") else scenario
    parent_command = scenario in ("menu-parent", "menu-parent-key", "menu-back-key")
    if parent_command:
        fixture = "menu-parent"
    process = matrix.start(binary, matrix.folder, matrix.title, fixture)
    path = matrix.folder / "state"
    initial = read_json(path)
    app = matrix.computer.app(binary.stem)
    if scenario in FIRST_RESERVATION:
        handle = initial["editor"]
        user.SendMessageW(handle, 0xB1, 3, 3)
        with matrix.cover(initial["hwnd"]):
            try:
                matrix.call("first-key", lambda: app.element([{"identifier": "301"}]).press_key("5"))
            finally:
                matrix.report["editorAfter"] = window_text(handle)
            assert (matrix.folder / "owner.pending").is_file()
            assert matrix.report["editorAfter"] == "abc5"
            attempts = matrix.report["cases"][-1]["attempts"]
            if scenario == "win32-owner-unavailable":
                # No input was possible before the negative acknowledgement.
                assert [a["dispatch"] for a in attempts] == ["notDispatched", "dispatched"], attempts
            else:
                # A fallback can type here but miss application accelerators.
                assert [(a["route"], a["dispatch"]) for a in attempts] == [("key_sequence", "dispatched")], attempts
            assert all(a["cleanup"] == "complete" for a in attempts), attempts
        return
    if scenario == "forms-point":
        with matrix.cover(initial["hwnd"]):
            image = matrix.call("image", lambda: app.read(view="image"), read=True).screenshot
            point = marker(image, (226, 113, 27))
            matrix.call("button", lambda: app.click(at=point))
            try:
                read_json(path, lambda s: s["saves"] == 1)
            finally:
                matrix.report["state"] = read_json(path)
            assert matrix.report["state"]["saves"] == 1
        return
    if matrix.report["scenario"] == "menu-global":
        return global_menu(matrix, process, app, path, initial["hwnd"])
    if matrix.report["scenario"] == "win32":
        # Some native Edit builds ignore Ctrl+A even when focused. Compare
        # the actual control's response, independently of EM_SETSEL.
        handle = initial["editor"]
        user.SetForegroundWindow(wt.HWND(initial["hwnd"]))
        wait_until(lambda: desktop()[:2] == [initial["hwnd"], handle])
        reference = matrix.computer.press_key("ctrl+a")
        assert reference.impact["attempts"][0]["route"] == "global_input"
        wait_until(lambda: desktop()[:2] == [initial["hwnd"], handle])
        time.sleep(0.15)
        selection = user.SendMessageW(handle, 0xB0, 0, 0)
        matrix.report["foregroundSelection"] = selection
        user.SendMessageW(handle, 0xB1, 0, 0)
    with matrix.cover(initial["hwnd"]):
        if scenario == "menu-first":
            matrix.call(
                "first-name", lambda: app.element("File actions").open_menu(),
                lambda: read_json(path, lambda facts: facts["menuOpen"] and facts["opens"] == 1),
            )
            return
        with transient_windows(matrix.report) if scenario == "menu-transient" else nullcontext():
            before = matrix.call("read", lambda: app.read(view="both"), read=True)
        (matrix.folder / "owned-tree").write_text(str(before.text), encoding="utf-8")
        if matrix.report["scenario"] == "win32":
            field = app.element([{"identifier": "301"}])
            combo = app.element([{"identifier": "302"}])
            assert field.read_text().text == "abc"
            matrix.call("all", lambda: field.press_key("ctrl+a"))
            assert user.SendMessageW(handle, 0xB0, 0, 0) == selection
            start, end = selection & 65535, selection >> 16
            expected = "abc"[:start] + "native文本" + "abc"[end:]
            matrix.call(
                "insert",
                lambda: field.type_text("native文本"),
                lambda: read_json(path, lambda s: s["text"] == expected and s["edits"] == initial["edits"] + 1),
            )
            assert field.read_text().text == expected
            matrix.call(
                "undo", lambda: field.press_key("ctrl+z"), lambda: read_json(path, lambda s: s["text"] == "abc")
            )
            matrix.call(
                "combo", lambda: combo.type_text("format"), lambda: read_json(path, lambda s: s["combo"] == "format")
            )
            matrix.call(
                "button", app.element("Apply format").click, lambda: read_json(path, lambda s: s["pressed"] == 1)
            )
        else:
            # A menu opened by a shortcut or another session has no
            # reservation in this client's directed input owner.
            opener = app
            if scenario == "menu-existing":
                other = matrix.stack.enter_context(Computer())
                opener = other.app(binary.stem)
                opener.read(view="tree")
            file_item = opener.element("File actions")
            matrix.call(
                "open", file_item.click if scenario == "menu-traverse" else file_item.open_menu,
                lambda: read_json(path, lambda s: s["menuOpen"] and s["opens"] == 1),
            )
            if name == "WindowsNativeMenu":
                # The legacy edit supplement has already run in this worker.
                # The same tree must still contain the active USER popup.
                assert "Export options" in app.read(view="tree").text
            if scenario in ("menu-keyboard", "menu-hybrid", "menu-parent-key"):
                matrix.call(
                    "expand-by-key", lambda: app.press_key("Right"),
                    lambda: read_json(path, lambda s: s["menuOpen"] and s["submenus"] == 1),
                )
            else:
                matrix.call(
                    "submenu",
                    app.element("Export options").open_menu,
                    lambda: read_json(path, lambda s: s["submenus"] == 1),
                )
            if scenario == "menu-back-key":
                matrix.call(
                    "back", lambda: app.press_key("Left"),
                    lambda: read_json(path, lambda s: s["menuOpen"] and not s["submenuOpen"]),
                )
            if scenario == "menu-keyboard":
                matrix.call(
                    "select-by-key", lambda: app.press_key("Return"),
                    lambda: read_json(path, lambda s: not s["menuOpen"] and s["popup"] != 0),
                )
                final = matrix.report["state"] = read_json(path)
                assert final["opens"] == final["submenus"] == 1 and not final["unexpected"] and not final["edits"]
                assert final["command"] == 503
                return
            if name == "WindowsMenuFlow":
                # The MSAA default action toggles this submenu. Reopening
                # must not collapse it or dispatch an unqualified Invoke.
                reopened = matrix.call("already-open", app.element("Export options").open_menu)
                assert reopened.status == "verified"
                assert all(a["dispatch"] == "notDispatched" for a in reopened.impact["attempts"])
                assert read_json(path)["submenuOpen"]
            if scenario == "menu-disabled":
                # This is a real selection request. Let the owned menu loop
                # handle the disabled item. Never issue a WM_COMMAND directly.
                result = matrix.call("disabled", app.element("Unavailable copy").click)
                assert result.status == "dispatched"
                state = read_json(path, lambda s: s["disabledHighlight"] > 0 and not s["menuOpen"])
                matrix.report["disabled"] = state
                assert state["opens"] == state["submenus"] == 1
                assert not state["unexpected"] and not state["popup"] and not state["saves"]
                return
            # A user can leave a nested popup and select a sibling
            # command of its still-open parent without re-entering File.
            retained = app.element("Save from parent" if parent_command else "Save a copy")
            matrix.call(
                "select", retained.click, lambda: read_json(path, lambda s: not s["menuOpen"] and s["popup"] != 0)
            )
            field = "File name" if name == "WindowsMenuFlow" else [{"identifier": "401"}]
            matrix.call("name", lambda: app.element(field).type_text("报告.txt", replace=True))
            matrix.call(
                "save",
                app.element("Save file").click,
                lambda: read_json(path, lambda s: s["saves"] == 1 and s["saved"] == "报告.txt" and not s["popup"]),
            )
            matrix.call("closed-submenu", retained.click, refusal=True)
            if name == "WindowsMenuFlow":
                last = matrix.report["cases"][-1]["decisions"][-1]
                assert last["reason"] == "stale_target" or last.get("address_issue") == "noMenuSurface"
            assert read_json(path)["saves"] == 1 and not read_json(path)["popup"]
            if name == "WindowsNativeMenu":
                final = read_json(path)
                assert final["opens"] == final["submenus"] == 1 and not final["unexpected"] and not final["edits"]
                assert final["command"] == (508 if parent_command else 503)
        matrix.report["state"] = read_json(path)


def qt(matrix):
    path = matrix.folder / "state"
    matrix.start(sys.executable, Path(__file__).with_name("fixtures") / "windows_qt.py", matrix.folder, matrix.title)
    initial = read_json(path)
    app = matrix.computer.app(window_title=matrix.title)
    app.read(view="tree")
    with matrix.cover(initial["hwnd"]):
        matrix.call("read", lambda: app.read(view="both"), read=True)
        primary = app.element("Primary action")
        matrix.call(
            "right",
            lambda: primary.click(ClickOption(button="right")),
            lambda: read_json(path, lambda s: s["right"] == 1),
        )
        matrix.call("click", primary.click, lambda: read_json(path, lambda s: s["left"] == 1))
        matrix.call(
            "double", lambda: primary.click(ClickOption(count=2)), lambda: read_json(path, lambda s: s["double"] == 1)
        )
        covered = app.element("Covered action")
        matrix.call("overlap", lambda: covered.click(ClickOption(button="right")), refusal=True)
        matrix.call("overlap-drag", lambda: app.drag(covered, primary), refusal=True)
        assert not matrix.report["cases"][-1]["decisions"][-1]["remaining"]
        matrix.call("overlap-held", lambda: app.begin_drag(covered), refusal=True)
        search = app.element("Search field")
        neighbor = app.element("Neighbor field")
        matrix.call("edit", search.click, lambda: read_json(path, lambda s: s["focused"]))
        matrix.call("local-focus", search.focus, lambda: read_json(path, lambda s: s["focused"]))
        matrix.call("wrong-focus", neighbor.focus, refusal=True)
        assert not matrix.report["cases"][-1]["decisions"][-1]["remaining"]
        matrix.call("text", lambda: app.type_text("test"), lambda: read_json(path, lambda s: s["text"] == "test"))
        matrix.call("neighbor", lambda: neighbor.type_text("wrong"), refusal=True)
        matrix.call(
            "element-text", lambda: search.type_text("搜索"), lambda: read_json(path, lambda s: s["text"] == "test搜索")
        )
        matrix.call("submit", lambda: app.press_key("Return"), lambda: read_json(path, lambda s: s["submitted"] == 1))
        with Computer() as fresh:
            cold = fresh.app(window_title=matrix.title)
            cold.read(view="tree")
            matrix.call(
                "cold", lambda: cold.type_text("!"), lambda: read_json(path, lambda s: s["text"] == "test搜索!")
            )
        # A new receiver after a completed unit must stop the rest of this
        # call. A second *App* call may then use the new receiver.
        for index in range(matrix.report["repeat"]):
            if index:
                matrix.call("reselect", search.click, lambda: read_json(path, lambda s: s["focused"]))
            expect_handoff(matrix, app, "#\u0301X" if index % 2 else "#X", index)
            end = matrix.report["state"] = read_json(path, lambda s: not s["focused"])
            assert end["text"].replace("#", "") == "test搜索!" and end["text"].count("#") == index + 1, end
            assert end["adjacent"] == 0 and end["right"] == 1 and end["neighbor"] == "neighbor", end
        original = end["text"]
        matrix.call(
            "continue",
            lambda: app.type_text("Y"),
            lambda: read_json(path, lambda s: s["text"] == original and s["neighbor"] == "neighborY"),
        )
        matrix.report["handoffs"] = matrix.report["repeat"]


def locate_window(predicate):
    matches = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def add(hwnd, _):
        if user.IsWindowVisible(wt.HWND(hwnd)):
            name = caption(hwnd)
            if predicate(name):
                matches.append(hwnd)
        return True

    user.EnumWindows(add, 0)
    return matches[0] if len(matches) == 1 else None


def caption(hwnd):
    text = ctypes.create_unicode_buffer(2048)
    user.GetWindowTextW(wt.HWND(hwnd), text, len(text))
    return text.value


def window_pid(hwnd):
    pid = wt.DWORD()
    user.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
    return pid.value


def entry_pause(code, path):
    """Pause only the test sender while the target's capture is established."""
    move = "                Pointer(original, 0x200, 0, packed, p, 150, command);"
    assert code.count(move) == 1
    return code.replace(
        move,
        f"""
                string gate = @"{path}";
                using (System.IO.File.Open(gate, System.IO.FileMode.CreateNew)) {{ }}
                var clock = System.Diagnostics.Stopwatch.StartNew();
                while (System.IO.File.Exists(gate) && clock.ElapsedMilliseconds < 650)
                    System.Threading.Thread.Sleep(1);
                if (System.IO.File.Exists(gate)) throw new System.IO.IOException("test did not resume entry");
"""
        + move,
    )


def wpf_entry_press(matrix):
    """A separate foreground editor takes its own capture before the approach MOVE."""
    matrix.start(build_wpf(matrix, "WindowsSharedWindow"), matrix.folder, matrix.title)
    path = matrix.folder / "state"
    initial = read_json(path)
    app = matrix.computer.app(window_title=matrix.title)
    gate = matrix.folder / "entry.pending"
    with matrix.cover(initial["hwnd"], initial["sibling"]), ThreadPoolExecutor(1) as pool:
        image = matrix.call("read", lambda: app.read(view="image"), read=True).screenshot
        point = marker(image, (226, 113, 27))
        baseline = matrix.report["baseline"]
        gui = GuiThread(size=ctypes.sizeof(GuiThread))

        def click():
            operation = pool.submit(app.click, at=point, force_pointer=True)
            wait_until(lambda: gate.exists() or operation.done())
            assert gate.exists() and not operation.done()
            assert desktop() == baseline and user.WindowFromPoint(wt.POINT(*baseline[2:])) == baseline[1]
            assert not any(user.GetAsyncKeyState(k) < 0 for k in (1, 2, 4, 16, 17, 18))
            user.mouse_event(2, 0, 0, 0, 0)
            try:
                wait_until(lambda: user.GetGUIThreadInfo(0, ctypes.byref(gui)) and gui.capture == baseline[1])
                gate.unlink()
                result = operation.result(timeout=10)
                assert user.GetGUIThreadInfo(0, ctypes.byref(gui)) and gui.capture == baseline[1]
                assert user.GetAsyncKeyState(1) < 0
                return result
            finally:
                user.mouse_event(4, 0, 0, 0, 0)
                wait_until(lambda: user.GetGUIThreadInfo(0, ctypes.byref(gui)) and not gui.capture)

        def verify():
            after = matrix.report["state"] = read_json(path, lambda s: s["clicks"] == 1)
            assert after["presses"] == after["releases"] == 1 and not after["captured"] and not after["adjacent"]

        matrix.call("concurrent-press", click, verify)


def wpf_handoff(matrix):
    """Race a user click on the adjacent button against the old SDK press."""
    process = matrix.start(build_wpf(matrix, "WindowsSharedWindow"), matrix.folder, matrix.title)
    path = matrix.folder / "state"
    info = read_json(path)
    hwnd = info["hwnd"]
    p = wt.POINT(*info["nextButton"])
    app = matrix.computer.app(window_title=matrix.title)
    with matrix.cover(hwnd, info["sibling"]):
        if matrix.report["scenario"] == "wpf-delayed-frame":
            # Isolate handoff timing from the availability of compositor pixels.
            start = matrix.call("lookup", lambda: app.element([{"identifier": "cuaPrimary"}]), read=True)
        else:
            image = matrix.call("read", lambda: app.read(view="image"), read=True).screenshot
            start = marker(image, (226, 113, 27))
        held = app.begin_drag(start, timeout=15)
        read_json(path, lambda state: state["presses"] == 1 and state["captured"])
        tip = locate_window(lambda title: title == "ComputerUse.DragHandoff.v1")
        assert tip and held.status()["state"] == "holding"

    # Expose only the test-owned window. First click may be consumed by
    # takeover. It must never invoke the old button. Immediately leave the
    # window again so a later cursor sample cannot reconstruct the handoff.
    front, _, x, y = matrix.report["baseline"]
    assert caption(front) == matrix.title + " foreground"
    assert user.SetWindowPos(wt.HWND(front), 0, matrix.report["guard"][2] - 222, 20, 202, 140, 0x14)
    wait_until(lambda: user.WindowFromPoint(p) == tip)
    assert desktop() == matrix.report["baseline"] and window_pid(hwnd) == process.pid

    def click(targets):
        assert user.SetCursorPos(p.x, p.y)
        assert user.WindowFromPoint(p) in targets and window_pid(hwnd) == process.pid
        assert not any(user.GetAsyncKeyState(v) < 0 for v in (1, 2, 4, 16, 17, 18))
        user.mouse_event(2, 0, 0, 0, 0)
        user.mouse_event(4, 0, 0, 0, 0)

    def leave():
        if desktop()[2:] == [p.x, p.y]:
            user.SetCursorPos(x, y)

    try:
        click((tip, hwnd))
    finally:
        leave()
    wait_until(lambda: held.status()["state"] == "released" and user.WindowFromPoint(p) == hwnd)
    status = held.status()
    assert status["endReason"] == "user_takeover" and status["releaseDispatch"] == "notDispatched"
    after = read_json(path, lambda state: not state["captured"])
    assert not after["clicks"] and after["adjacent"] in (0, 1)
    matrix.report.update(handedBack=True, oldClicks=after["clicks"], firstClick=after["adjacent"])
    try:
        click((hwnd,))
        final = read_json(path, lambda state: state["adjacent"] > after["adjacent"])
        assert final["adjacent"] == after["adjacent"] + 1 and not final["clicks"] and not final["captured"]
        matrix.report["userAfter"] = final["adjacent"]
    finally:
        leave()


def wpf_drag_response(matrix):
    """A busy receiver can accept either edge without returning immediately."""
    scenario = matrix.report["scenario"]
    blocked = "timeout" in scenario
    at_press = scenario.endswith("-down")
    process = matrix.start(build_wpf(matrix, "WindowsSharedWindow"), matrix.folder, matrix.title, scenario)
    path = matrix.folder / "state"
    initial = read_json(path)
    hwnd = initial["hwnd"]
    app = matrix.computer.app(window_title=matrix.title)
    with matrix.cover(hwnd, initial["sibling"]):
        image = matrix.call("read", lambda: app.read(view="image"), read=True).screenshot
        started = time.perf_counter()
        try:
            held = app.begin_drag(marker(image, (226, 113, 27)), timeout=15)
            matrix.report["pressMs"] = round(1000 * (time.perf_counter() - started), 1)
            read_json(path, lambda state: state["presses"] == 1 and state["captured"])
            started = time.perf_counter()
            held.release()
            matrix.report["releaseMs"] = round(1000 * (time.perf_counter() - started), 1)
        except ComputerUseError as error:
            attempt = error.impact["attempts"][-1]
            matrix.report.update(
                code=error.code, dispatch=attempt["dispatch"], cleanup=attempt["cleanup"], detail=str(error)
            )
        time.sleep(0.3)
        final = read_json(path, lambda state: state["presses"] > 0)
        matrix.report.update(
            visible=bool(locate_window(lambda title: title == "ComputerUse.DragHandoff.v1")),
            captured=final["captured"],
            presses=final["presses"],
            releases=final["releases"],
            clicks=final["clicks"],
        )
        assert window_pid(hwnd) == process.pid and not final["adjacent"]
        assert not matrix.report["visible"] and not final["captured"], matrix.report
        assert final["presses"] == 1 and final["releases"] == int(not (blocked and at_press)), matrix.report
        if blocked:
            assert matrix.report["code"] == "execution_unknown" and matrix.report["dispatch"] == "unknown"
            assert ("pressMs" not in matrix.report) == at_press and "releaseMs" not in matrix.report
        else:
            assert "code" not in matrix.report and "releaseMs" in matrix.report
            assert matrix.report["pressMs" if at_press else "releaseMs"] >= 200


def stall_handoff(code, scenario):
    """Only modify the disposable SDK test copy, keeping the target unchanged."""
    if scenario == "wpf-delayed-frame":
        # Keep the first frame just outside the old 300 ms cutoff, regardless
        # of how much time WinForms initialization took on this machine.
        changes = (
            ("double showUntil;", "double showUntil, earliestFrame;"),
            ("thread.Start();", "earliestFrame = NativeDragSession.Uptime + 360; thread.Start();"),
            (
                "if (stop.IsSet || NativeDragSession.Uptime",
                (
                    "if (!shown) Thread.Sleep((int)Math.Max(0, earliestFrame - NativeDragSession.Uptime));\n"
                    "                if (stop.IsSet || NativeDragSession.Uptime"
                ),
            ),
        )
        for original, replacement in changes:
            assert code.count(original) == 1
            code = code.replace(original, replacement)
        return code
    trigger = "using (var surface = new DesktopDecorationWindow"
    if scenario == "wpf-stalled-exit":
        trigger = "ready.Set();"
        signal = code.index(trigger, code.index("shown = true;")) + len(trigger)
        return code[:signal] + " Thread.Sleep(4200);" + code[signal:]
    else:
        delay = 760 if scenario == "wpf-slow-entry" else 4200
        replacement = f"Thread.Sleep({delay});\n                " + trigger
    assert code.count(trigger) == 1
    return code.replace(trigger, replacement)


def wpf_handoff_deadline(matrix):
    scenario = matrix.report["scenario"]
    process = matrix.start(build_wpf(matrix, "WindowsSharedWindow"), matrix.folder, matrix.title)
    path = matrix.folder / "state"
    info = read_json(path)
    hwnd = info["hwnd"]
    app = matrix.computer.app(window_title=matrix.title)
    slow = scenario == "wpf-slow-entry"
    with matrix.cover(hwnd, info["sibling"]):
        image = matrix.call("read", lambda: app.read(view="image"), read=True).screenshot
        # A delayed notice cannot veto an addressable press. Check the
        # receiver before release, even if cleanup will time out afterwards.
        held = app.begin_drag(marker(image, (226, 113, 27)), timeout=15)
        read_json(path, lambda state: state["presses"] == 1 and state["captured"])
        assert held.status()["state"] == "holding"
        try:
            result = held.release()
        except ComputerUseError as error:
            assert not slow
            attempt = error.impact["attempts"][-1]
            matrix.report.update(
                code=error.code, effect=error.effect, dispatch=attempt["dispatch"], cleanup=attempt["cleanup"]
            )
            assert attempt["cleanup"] in ("failed", "unknown")
            assert attempt["dispatch"] != "notDispatched"
        else:
            assert slow and result.status == "dispatched"
        # A late notice must not intercept input once the pair has ended.
        time.sleep(0.35)
        final = read_json(path)
        matrix.report.update(
            visible=bool(locate_window(lambda title: title == "ComputerUse.DragHandoff.v1")),
            captured=final["captured"],
            presses=final["presses"],
            releases=final["releases"],
        )
        assert window_pid(hwnd) == process.pid
        assert not matrix.report["visible"] and not final["captured"]
        assert final["presses"] == final["releases"] == 1 and not final["adjacent"]


def browser_values(hwnd, token):
    return json.loads(caption(hwnd).split(token + "|", 1)[1].split("|")[0])


def browser_late_response(matrix, app, hwnd, token):
    """A covered document can have a live but stale accessibility tree and frozen pixels."""
    matrix.call("read", lambda: app.read(view="tree", full=True), read=True)
    show, reset = app.element("Open notice"), app.element("Reset notice")
    observations = {}

    def press(name, button):
        with execution_scope(app._executor):
            result = button.click()
            view = app.read(view="both", full=True)
        observations[name] = ("LATE RESPONSE" in view.text, "may predate" in view.text)
        assert view.screenshot
        return result

    matrix.call("delayed", lambda: press("open", show))
    wait_until(lambda: browser_values(hwnd, token)[0] == "late")
    state = browser_values(hwnd, token)
    matrix.report.update(delivered=observations, delayMs=state[3], documentHidden=state[4])
    assert state[1:3] == [1, 0] and observations["open"][0], (state, observations)
    matrix.call("reset", lambda: press("close", reset))
    wait_until(lambda: browser_values(hwnd, token)[0] == "base")
    state = browser_values(hwnd, token)
    assert state[1:3] == [1, 1] and not observations["close"][0], (state, observations)


def browser_hit(matrix, app, hwnd, token, variant):
    def observe():
        values = browser_values(hwnd, token)
        matrix.report["state"] = values
        return values

    view = "image" if variant in ("cold-image", "cold-key") else "both"
    observed = matrix.call("read", lambda: app.read(view=view), read=True)
    if variant == "cold":
        assert "Search field" in observed.text and "Untouched" in observed.text
    at = form_marker(observed.screenshot, (30, 144, 255))
    tid = user.GetWindowThreadProcessId(wt.HWND(hwnd), None)
    assert tid

    def check_queue(*, active=True):
        gui = background_queue(hwnd, tid)
        assert gui.active == gui.focus and gui.active in (None, hwnd), (gui.active, gui.focus)
        if active is not None:
            assert bool(gui.active) == active, (gui.active, active)
        return int(bool(gui.active))

    def check_click(expected, focus_index=3):
        # A default action can click without local activation. A pointer
        # event can establish it. In both cases the document should agree
        # with its own GUI thread and keep the original receiver.
        expected[focus_index] = check_queue(active=None)
        wait_until(lambda: observe() == expected)

    if variant == "cold-key":
        # The page established its own edit before occlusion. No SDK
        # tree read or click has populated a document receiver yet.
        assert observe() == [0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0]
        matrix.call("cold-type", lambda: app.type_text("test搜索"))
        check_queue()
        typed = [0, 1, 1, 1, 6, 6, 1]
        wait_until(lambda: observe() == [*typed, 0, 0, 0, 0])
        matrix.call("cold-key", lambda: app.press_key("Return"))
        check_queue()
        wait_until(lambda: observe() == [*typed, 1, 1, 1, 1])
        return
    if variant.endswith("-replace"):
        field = app.element("Search field")
        assert observe() == [1, 1, 0, 0, 0, 0, 0, 0, 0, 0]
        if variant == "shrink-replace":
            # The page shrinks the first selection once, without changing
            # editors. A second, addressed selection must replace all eight
            # characters. Assert the text and the untouched adjacent field.
            matrix.call("replace", lambda: field.type_text("替换ok", replace=True))
            check_queue()
            wait_until(lambda: observe() == [2, 1, 1, 4, 0, 4, 0, 0, 1, 0])
            entry = matrix.report["cases"][-1]
            entry["after"] = observe()
            attempt = entry["attempts"][-1]
            assert attempt["input_progress"]["accepted_at_least"] == 4
            assert any(e["mechanism"] == "Ctrl+A" for e in attempt["actual"]["effects"])
            return
        if variant == "redirect-replace":
            try:
                field.type_text("替换ok", replace=True)
            except ComputerUseError as error:
                attempt = error.impact["attempts"][-1]
                matrix.report["interrupted"] = {
                    "code": error.code, "effect": error.effect, "progress": dict(attempt["input_progress"])
                }
                assert attempt["dispatch"] == "notDispatched" and attempt["cleanup"] == "complete"
                assert matrix.report["interrupted"]["progress"]["accepted_at_least"] == 0
            else:
                raise AssertionError("replacement continued after focus moved to another editor")
            check_queue()
            time.sleep(0.5)
            assert observe() == [1, 1, 1, 0, 0, 0, 0, 0, 1, 0]
            return
        for name, text, state in (
            ("replace", "替换ok", [2, 1, 1, 4, 0, 4, 0, 0, 0, 0]),
            ("clear", "", [0, 1, 1, 4, 1, 5, 1, 1, 0, 0]),
            ("replace-empty", "替换ok", [2, 1, 1, 8, 1, 9, 1, 1, 0, 0]),
        ):
            matrix.call(name, lambda t=text: field.type_text(t, replace=True))
            check_queue()
            wait_until(lambda expected=state: observe() == expected)
            entry = matrix.report["cases"][-1]
            entry["after"] = observe()
            attempt = entry["attempts"][-1]
            assert attempt["input_progress"]["accepted_at_least"] == (4 if text else 2)
            assert attempt["input_progress"]["unit"] == ("utf16" if text else "keyEvent")
            assert any(e["mechanism"] in ("TextRange.Select", "Ctrl+A") for e in attempt["actual"]["effects"])
        return
    if variant == "paste-cancel":
        formats = user.CountClipboardFormats()
        field = app.element("Search field")
        result = matrix.call("cancelled-paste", lambda: field.paste("粘贴🐟"))
        check_queue()
        assert user.CountClipboardFormats() == formats
        wait_until(lambda: observe() == [1, 0, 0, 1, 1, 1, 1, 0])
        # The page received and cancelled one paste. The absence of a
        # value change cannot retract the dispatch or trigger a replay.
        receipt = result.impact["attempts"][-1]
        assert receipt["dispatch"] == "dispatched" and receipt["cleanup"] == "complete"
        assert receipt["actual"]["clipboard_restoration"] == "restored"
        return
    if variant == "occupied":
        # Never seed over a user's copy. An already populated desktop is
        # itself a valid test. The page only reports matches to test data.
        front = matrix.report["baseline"][0]
        seeded = not user.CountClipboardFormats()
        with ClipboardFixture(front, matrix.folder) if seeded else nullcontext() as clip:
            field = app.element("Search field")
            for n, receiver in enumerate((field, app), 1):
                result = matrix.call(f"occupied-{n}", lambda target=receiver: target.paste("粘贴🐟"))
                check_queue()
                actual = result.impact["attempts"][-1]["actual"]
                assert actual["clipboard_restoration"] == "restored"
                if clip:
                    clip.verify()
                assert user.CountClipboardFormats() > 0
                wait_until(lambda count=n: observe() == [count, count, count, 1, 1, 1, 1, 0])
                matrix.report["cases"][-1].update(after=observe(), seeded=seeded)
        return
    if variant == "paste":
        assert observe() == [0, 0, 0, 1, 1, 0, 0, 0]
        field = app.element("Search field")
        front = matrix.report["baseline"][0]
        for n, receiver in enumerate((field, app), start=1):
            assert user.CountClipboardFormats() == 0
            result = matrix.call(f"paste-{n}", lambda target=receiver: target.paste("粘贴🐟"))
            check_queue()
            assert user.CountClipboardFormats() == 0
            actual = result.impact["attempts"][-1]["actual"]
            assert actual["clipboard_restoration"] == "restored", actual
            wait_until(lambda count=n: observe() == [count, count, count, 1, 1, 1, 1, 0])
            matrix.report["cases"][-1]["after"] = observe()
        # An explicit chord uses the current clipboard, with no publication.
        current = ClipboardFixture(front, matrix.folder)
        current.payloads = {13: "粘贴🐟\0".encode("utf-16-le")}
        with current:
            sequence = user.GetClipboardSequenceNumber()
            for n, receiver in enumerate((field, app), start=3):
                matrix.call(f"shortcut-{n}", lambda target=receiver: target.press_key("ctrl+v"))
                check_queue()
                current.verify()
                assert user.GetClipboardSequenceNumber() == sequence
                wait_until(lambda count=n: observe() == [count, count, count, 1, 1, 1, 1, 0])
                matrix.report["cases"][-1]["after"] = observe()
        return
    if variant == "rich-click":
        field = app.element("Search field")
        initial = [0, 1, 0, 0, 0, 0, 0, 0]
        assert observe() == initial
        matrix.call("point", lambda: app.click(at=at))
        check_click([1, *initial[1:-1], 1], 2)
        matrix.call("element", field.click)
        check_click([1, *initial[1:-1], 2], 2)
        matrix.call("edit", lambda: app.type_text("test搜索"))
        check_queue()
        expected = [1, 1, 1, 6, 6, 0, 1, 2]
        wait_until(lambda: observe() == expected)
        # The default action cannot place a caret in a nonempty region.
        # The raw click route can still deliver the requested position.
        matrix.call("nonempty", lambda: app.click(at=at))
        check_queue()
        wait_until(lambda: observe() == [*expected[:-1], 3])
        return
    if variant in ("rich", "rich-switch"):
        # These controls both expose a focusable Group. Only one
        # offers a writable text range, and neither has role=textbox.
        assert observe() == [0, 1, 0, 0, 0, 0, 0, 0]
        field = app.element("Search field")
        matrix.call("plain-group", lambda: app.element("Plain group").type_text("wrong"), refusal=True)
        check_queue(active=False)
        if variant == "rich-switch":
            try:
                field.type_text("test搜索")
            except ComputerUseError as error:
                matrix.report["switch"] = {"code": error.code, "effect": error.effect, "detail": str(error)}
                progress = matrix.report["progress"] = dict(error.impact["attempts"][-1]["input_progress"])
                assert progress["accepted_at_least"] == 1 and not progress["more_may_have_run"]
                assert progress["stop_reason"] == ("observation" if error.code == "execution_unknown" else "recipientChanged")
            else:
                raise AssertionError("delivery continued after the editor changed")
            check_queue()
            time.sleep(0.5)
            assert observe() == [0, 1, 1, 1, 1, 0, 0, 0]
            assert matrix.report["switch"]["effect"] == "partial"
            return
        matrix.call("first", lambda: field.type_text("test"))
        check_queue()
        wait_until(lambda: observe() == [1, 1, 1, 4, 4, 0, 0, 0])
        matrix.call("rest", lambda: app.type_text("搜索"))
        check_queue()
        wait_until(lambda: observe() == [1, 1, 1, 6, 6, 0, 1, 0])
        return
    if variant == "progress":
        field = app.element("Search field")
        matrix.call("one", lambda: field.type_text("x"))
        check_queue()
        wait_until(lambda: observe()[5:8] == ["x", 1, 1])
        matrix.call("select", lambda: field.press_key("ctrl+a"))
        check_queue()
        wait_until(lambda: observe()[5:8] == ["x", 0, 1])
        # Replacing x with x does not increase the length. A filtered
        # character can leave both the text and the caret unchanged.
        for action, text, expected, filtered in (("equal", "xy", "xy", 0), ("filter", "!z", "xyz", 1)):
            matrix.call(action, lambda t=text: field.type_text(t))
            check_queue()
            wait_until(lambda e=expected: observe()[5:8] == [e, len(e), len(e)])
            assert observe()[9:] == [1, 1, 1, filtered, 0] and observe()[4] == 0
            matrix.report["cases"][-1]["after"] = observe()
        return
    if variant == "keys":
        field = app.element("Search field")
        matrix.call("start", lambda: field.type_text("one two"))
        check_queue()
        wait_until(lambda: observe() == [0, 0, None, None, 0, "one two", 7, 7, 0, 1, 1, 1])
        # Check trusted Down/Up pairs, real modifier flags, selection,
        # history, default action, untouched sibling and final focus.
        actions = [
            ("Left", 37, 0, "one two", 6, 6),
            ("shift+Left", 37, 1, "one two", 5, 6),
            ("ctrl+End", 35, 2, "one two", 7, 7),
            ("BackSpace", 8, 0, "one tw", 6, 6),
            ("ctrl+a", 65, 2, "one tw", 0, 6),
            ("z", 90, 0, "z", 1, 1),
            ("ctrl+z", 90, 2, "one tw", 0, 6),
            ("ctrl+y", 89, 2, "z", 1, 1),
            ("Return", 13, 0, "z", 1, 1),
            ("Tab", 9, 0, "z", 1, 1),
        ]
        for n, (key, code, modifiers, text, start, end) in enumerate(actions, 1):
            receiver = app if n % 2 else field
            pair = [code, modifiers]
            expected = [n, n, pair, pair, 0, text, start, end, int(n >= 9), 1, 1, int(key != "Tab")]
            # With the quiet foreground fixture, hold a real modifier
            # different from the requested one. Check both edges and
            # selection (Ctrl+Left would move a word instead of one char).
            held = None
            if matrix.report["quiet"] and key != "Tab":
                held = 0x11 if n < 3 else 0x10 if n <= 5 else 0x12
            with foreground_modifier(matrix, held) if held is not None else nullcontext():
                matrix.call(key, lambda k=key, t=receiver: t.press_key(k))
                check_queue()
                wait_until(lambda e=expected: observe() == e)
                matrix.report["cases"][-1].update(events=observe(), held=held)
        return

    blank = [0] * 7
    assert observe() == [0, 0, 1, 0, *blank]
    if variant in ("field", "same", "redirect", "stale", "switch", "slow-switch", "app-switch"):
        field = app.element("Untouched" if variant == "stale" else "Search field")
        if variant in ("stale", "app-switch"):
            matrix.call("point", lambda: app.click(at=at))
            check_click([1, 1, 1, 0, *blank])
        if variant in ("switch", "slow-switch", "app-switch"):
            receiver = app if variant == "app-switch" else field
            try:
                receipt = receiver.type_text("test搜索")
            except ComputerUseError as error:
                matrix.report["switch"] = {"code": error.code, "effect": error.effect, "detail": str(error)}
                progress = matrix.report["progress"] = dict(error.impact["attempts"][-1]["input_progress"])
                assert progress["accepted_at_least"] == 1 and not progress["more_may_have_run"]
                assert progress["stop_reason"] == ("observation" if error.code == "execution_unknown" else "recipientChanged")
            else:
                matrix.report["switch"] = {"status": receipt.status}
            check_queue()
            time.sleep(0.5)
            assert observe() == [int(receiver is app), 0, 1, 1, 1, 1, 0, 0, 0, 0, 0], matrix.report["switch"]
            assert matrix.report["switch"]["effect"] == "partial"
            return
        if variant in ("redirect", "stale"):
            # The original editor can redirect focus from script, even
            # when the accessibility provider accepted the focus request.
            for name, attempt in (("redirect-text", lambda: field.type_text("test搜索")),
                                  ("redirect-key", lambda: field.press_key("Return"))):
                try:
                    receipt = attempt()
                except ComputerUseError as error:
                    matrix.report.setdefault("redirect", []).append(
                        {"name": name, "code": error.code, "effect": error.effect, "detail": error.detail}
                    )
                    assert error.code == "input_unavailable"
                else:
                    raise AssertionError(f"input against a redirected editor: {receipt.status}")
                check_queue()
                time.sleep(0.25)
                expected = int(variant == "stale")
                assert observe() == [expected, expected, 1, 1, *blank]
            return
        matrix.call("field", lambda: field.type_text("test搜索"))
        check_queue()
        typed = [0, 1, 1, 1, 6, 6, 1]
        wait_until(lambda: observe() == [*typed, 0, 0, 0, 0])
        matrix.call("field-key", lambda: field.press_key("Return"))
        check_queue()
        wait_until(lambda: observe() == [*typed, 1, 1, 1, 1])
        return
    if variant == "raw":
        matrix.call("forced", lambda: app.click(at=at, force_pointer=True))
        wait_until(lambda: observe() == [1, 1, 1, 1, *blank])
        check_queue()
        return
    matrix.call("point", lambda: app.click(at=at))
    check_click([1, 1, 1, 0, *blank])
    matrix.call("element", app.element("Search field").click)
    check_click([2, 1, 1, 0, *blank])
    # A cached native frame may acknowledge every WM_CHAR without a DOM
    # input. Check the original edit, the neighbour, return key pair and
    # the document's own focus independently of the native queue.
    typed = [2, 1, 1, 1, 6, 6, 1]
    matrix.call("retained-document", lambda: app.type_text("test搜索"))
    check_queue()
    wait_until(lambda: observe() == [*typed, 0, 0, 0, 0])
    matrix.call("enter", lambda: app.press_key("Return"))
    check_queue()
    wait_until(lambda: observe() == [*typed, 1, 1, 1, 1])


def wait_for_search_field(matrix, hwnd, token):
    # The document can have focus before the browser processes autofocus.
    # Opening the peer at that point can leave the first page focused on
    # the body. Establish the intended App receiver before covering it.
    def ready():
        state = browser_values(hwnd, token)
        if desktop()[0] != hwnd or not state[2] or not state[7]:
            return False
        matrix.report.setdefault("initialFields", []).append(state)
        return True

    wait_until(ready)


def browser_peers(matrix, exe, profile, page, hwnd, token):
    """Two independent documents on the same GUI thread must not share a receiver."""
    peer_token = token + "B"
    matrix.start(exe, "--user-data-dir=" + str(profile), "--new-window", "--app=" + page + "#" + peer_token)
    wait_until(lambda: locate_window(lambda title: peer_token + "|" in title))
    peer = locate_window(lambda title: peer_token + "|" in title)
    pid = window_pid(hwnd)
    thread = user.GetWindowThreadProcessId(wt.HWND(hwnd), None)
    assert peer and peer != hwnd and window_pid(peer) == pid
    assert thread and user.GetWindowThreadProcessId(wt.HWND(peer), None) == thread
    matrix.report.update(targets=[hwnd, peer], thread=thread)

    def close_peer():
        if window_pid(peer) == pid and peer_token + "|" in caption(peer):
            user.PostMessageW(wt.HWND(peer), 0x10, 0, 0)

    matrix.stack.callback(close_peer)
    user.SetForegroundWindow(wt.HWND(peer))
    wait_for_search_field(matrix, peer, peer_token)
    wait_until(lambda: not browser_values(hwnd, token)[2])
    first, second = (matrix.computer.app(window_title=caption(h)) for h in (hwnd, peer))
    first.read(view="image")
    second.read(view="image")
    with matrix.cover(hwnd, peer):
        for name, receiver, frame, char, expected in (
            ("first", first, hwnd, "a", ["a", ""]),
            ("second", second, peer, "b", ["a", "b"]),
            ("first-element", first.element("Search field"), hwnd, "c", ["ac", "b"]),
            ("second-element", second.element("Search field"), peer, "d", ["ac", "bd"]),
        ):
            matrix.call(name, lambda target=receiver, text=char: target.type_text(text))

            def matched(values=expected, target=frame):
                fields = [browser_values(hwnd, token), browser_values(peer, peer_token)]
                pair = [field[3] for field in fields]
                matrix.report["cases"][-1]["fields"] = fields
                matrix.report["cases"][-1]["values"] = pair
                current = fields[0 if target == hwnd else 1]
                return pair == values and current[2] == current[7] == 1

            wait_until(matched)
            gui = background_queue(frame, thread)
            matrix.report["cases"][-1]["receiver"] = [gui.active, gui.focus]
            assert gui.active == gui.focus == frame


def browser(matrix):
    name, _, variant = matrix.report["scenario"].partition("-")
    install = "Google/Chrome/Application/chrome.exe" if name == "chrome" else "Microsoft/Edge/Application/msedge.exe"
    paths = (Path(os.environ[root]) / install for root in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"))
    exe = next(path for path in paths if path.is_file())
    repeat = matrix.report["repeat"]
    cold = variant in ("cold", "cold-image", "cold-key")
    query = {"tab": "hit", "raw": "hit", "occupied": "paste", "app-switch": "slow-switch"}.get(variant, variant)
    page = FORM.resolve().as_uri() + ("?" + query if query else "?repeat" if repeat > 1 else "")
    token = matrix.title.replace(" ", "")
    if variant in ("continuity", "peers"):
        fixture = matrix.folder / "continuity.html"
        fixture.write_text(
            """<!doctype html><input autofocus aria-label="Search field"><script>
            const field = document.querySelector('input');
            let focus = 0, blur = 0, open = false, selected = false, commits = 0;
            function publish() {
                const state = [focus, blur, +document.hasFocus(), field.value, +open, +selected, commits,
                               +(document.activeElement === field)];
                document.title = location.hash.slice(1) + '|' + JSON.stringify(state) + '|';
            }
            window.onfocus = () => { focus++; publish(); };
            window.onblur = () => { blur++; open = selected = false; publish(); };
            field.onfocus = field.onblur = publish;
            field.oninput = () => { open = true; publish(); };
            field.onkeydown = e => {
                if (e.key === 'ArrowDown') selected = open;
                if (e.key === 'Enter' && selected) commits++;
                publish();
            };
            publish();
            </script>""",
            encoding="utf-8",
        )
        page = fixture.resolve().as_uri()
    if variant == "late":
        fixture = matrix.folder / "response.html"
        fixture.write_text(
            """<!doctype html><button id="start">Open notice</button><button id="reset">Reset notice</button>
            <p id="status">Initial page</p><script>
            const label = document.getElementById("status");
            let opens = 0, resets = 0, elapsed = 0;
            function publish(status) {
                const data = [status, opens, resets, elapsed, document.hidden];
                document.title = location.hash.slice(1) + '|' + JSON.stringify(data) + '|';
            }
            document.getElementById("start").onclick = () => {
                opens++;
                const start = performance.now();
                label.textContent = "Preparing";
                publish("pending");
                setTimeout(() => {
                    label.textContent = "LATE RESPONSE";
                    elapsed = Math.round(performance.now() - start);
                    publish("late");
                }, 320);
            };
            document.getElementById("reset").onclick = () => {
                resets++;
                label.textContent = "Initial page";
                publish("base");
            };
            publish("base");
            </script>""",
            encoding="utf-8",
        )
        page = fixture.resolve().as_uri()
    if variant == "chord":
        # An application can consume Ctrl+V outside an editor. Never
        # inspect the clipboard or let the browser perform a paste.
        fixture = matrix.folder / "chord.html"
        fixture.write_text(
            """<!doctype html><button autofocus>Command</button><script>
            const token = location.hash.slice(1);
            document.title = token + '|';
            for (const type of ['keydown', 'keyup']) addEventListener(type, event => {
                event.preventDefault();
                if (event.ctrlKey && event.code === 'KeyV') document.title += type + '|';
            });
            addEventListener('paste', event => event.preventDefault());
            </script>""",
            encoding="utf-8",
        )
        page = fixture.resolve().as_uri()
    profile = matrix.folder / "browser-profile"
    if variant == "custom":
        fixture = matrix.folder / "custom.html"
        fixture.write_text(
            """<!doctype html><div role="application" tabindex="0" autofocus>Custom receiver</div><script>
            document.title = location.hash.slice(1) + '|';
            addEventListener('keypress', e => {
                e.preventDefault();
                document.title += e.key;
            });
            </script>""",
            encoding="utf-8",
        )
        page = fixture.resolve().as_uri()
    if variant == "silent":
        fixture = matrix.folder / "silent.html"
        fixture.write_text(
            """<!doctype html><style>textarea { position:fixed; inset:0; width:100%; height:100%; }</style>
            <textarea autofocus aria-label="Silent editor"></textarea><script>
            const token = location.hash.slice(1);
            document.title = token + '|';
            const field = document.querySelector('textarea');
            field.addEventListener('beforeinput', e => {
                if (e.data === '!') e.preventDefault();
            });
            field.addEventListener('input', () => document.title = token + '|' + field.value + '|');
            </script>""",
            encoding="utf-8",
        )
        page = fixture.resolve().as_uri()
    tab_cases = ("tab", "rich", "rich-switch", "rich-click", "paste", "occupied", "paste-cancel", "progress", "slow-switch")
    tab = cold or variant.endswith("-replace") or variant in tab_cases or variant == "tab-keys"
    pages = [("" if tab else "--app=") + page + "#" + token]
    if variant == "tab-keys":
        pages = []
        for label in ("A", "B", "C"):
            fixture = matrix.folder / f"{label}.html"
            fixture.write_text(f"<title>{token}|{label}|</title><p>{label}</p>", encoding="utf-8")
            pages.append(fixture.resolve().as_uri())
    process = matrix.start(
        exe,
        "--user-data-dir=" + str(profile),
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-sync",
        "--disable-extensions",
        "--window-size=920,690",
        "--window-position=300,120",
        *([] if tab or variant == "keys" else ["--force-renderer-accessibility"]),
        *pages,
    )
    wait_until(lambda: locate_window(lambda title: token + "|" in title))
    hwnd = locate_window(lambda title: token + "|" in title)
    assert hwnd
    pid = window_pid(hwnd)

    def close_owned():
        if window_pid(hwnd) == pid and token + "|" in caption(hwnd):
            user.PostMessageW(wt.HWND(hwnd), 0x10, 0, 0)
            try:
                process.wait(4)
            except subprocess.TimeoutExpired:
                pass

    matrix.stack.callback(close_owned)

    def state():
        return form_state(caption(hwnd), token)

    # Establish a genuine transition to the foreground guard. A browser
    # launched behind another app may initially report document.hasFocus()
    # even though its top-level window never received foreground input.
    user.SetForegroundWindow(wt.HWND(hwnd))
    wait_until(lambda: desktop()[0] == hwnd)

    if variant == "tab-keys":
        # A window can keep its local HWND focus while the new, fully
        # covered document stops processing the next accelerator.
        wait_until(lambda: token + "|A|" in caption(hwnd))
        with matrix.cover(hwnd):
            app = matrix.computer.app(window_title=caption(hwnd))
            matrix.call("read", lambda: app.read(view="tree"), read=True)
            for key, label in (
                ("ctrl+tab", "B"),
                ("ctrl+tab", "C"),
                ("ctrl+shift+tab", "B"),
                ("ctrl+1", "A"),
                ("ctrl+9", "C"),
                ("ctrl+2", "B"),
                ("ctrl+pagedown", "C"),
                ("ctrl+pageup", "B"),
            ):
                matrix.call(
                    f"{key}-{label}",
                    lambda chord=key: app.press_key(chord),
                    lambda expected=label: wait_until(lambda: f"{token}|{expected}|" in caption(hwnd)),
                )
        return

    if variant in ("continuity", "peers"):
        wait_for_search_field(matrix, hwnd, token)
        if variant == "peers":
            return browser_peers(matrix, exe, profile, page, hwnd, token)

    if cold:
        # Start with an already occluded tab. No accessibility query,
        # app binding or SDK screenshot while the page was in front.
        with matrix.cover(hwnd):
            time.sleep(0.7)
            assert window_pid(hwnd) == pid and token + "|" in caption(hwnd)
            app = matrix.computer.app(window_title=caption(hwnd))
            browser_hit(matrix, app, hwnd, token, variant)
        return
    initial = caption(hwnd)
    app = matrix.computer.app(window_title=initial)
    app.read(view="image")
    with matrix.cover(hwnd):
        if variant == "late":
            return browser_late_response(matrix, app, hwnd, token)
        if variant == "continuity":
            wait_until(lambda: browser_values(hwnd, token)[2] == 0)
            before = matrix.report["before"] = browser_values(hwnd, token)
            focus, blur = before[:2]
            matrix.call("open", lambda: app.type_text("a"))
            matrix.call("read", lambda: app.read(view="image"), read=True)
            matrix.computer.close()
            wait_until(lambda: browser_values(hwnd, token)[3] == "a")
            matrix.report["closed"] = browser_values(hwnd, token)
            # A new client must rebind the document, without losing the popup
            # or reporting a new activation on every call.
            with Computer() as client:
                resumed = client.app(window_title=caption(hwnd))
                matrix.call("read-again", lambda: resumed.read(view="image"), read=True)
                matrix.call("select", lambda: resumed.press_key("Down"))
                matrix.call("accept", lambda: resumed.element("Search field").press_key("Return"))

            def committed():
                after = matrix.report["after"] = browser_values(hwnd, token)
                return after == [focus + 1, blur, 1, "a", 1, 1, 1, 1]

            wait_until(committed)
            assert matrix.report["closed"] == [focus + 1, blur, 1, "a", 1, 0, 0, 1]
            attempts = itertools.chain.from_iterable(case.get("attempts", []) for case in matrix.report["cases"])
            mechanisms = [effect["mechanism"] for attempt in attempts for effect in attempt["actual"]["effects"]]
            assert mechanisms.count("WM_ACTIVATE") == 1 and "local keyboard release" not in mechanisms, mechanisms
            assert "LegacyIAccessible.Select" not in mechanisms, mechanisms
            return
        if variant == "custom":
            matrix.call("custom-receiver", lambda: app.type_text("xy"))
            wait_until(lambda: token + "|xy" in caption(hwnd))
            matrix.report["customText"] = "xy"
            return
        if variant == "silent":
            matrix.call("filtered-prefix", lambda: app.element("Silent editor").type_text("!xy"))
            wait_until(lambda: token + "|xy|" in caption(hwnd))
            matrix.report["inserted"] = "xy"
            return
        if variant == "chord":
            matrix.call("ctrl+v", lambda: app.press_key("ctrl+v"))
            wait_until(lambda: token + "|keydown|keyup|" in caption(hwnd))
            matrix.report["events"] = caption(hwnd).split(token + "|", 1)[1].split("|")[:2]
            return
        if variant == "keys":
            # This page also reports effects through its caption. Before
            # any input the initial binding must survive focus changes.
            assert window_pid(hwnd) == pid and token + "|" in initial
            first = initial.split(token + "|", 1)[1].split("|")[0]
            covered = caption(hwnd).split(token + "|", 1)[1].split("|")[0]
            assert first == covered, (first, covered)
        if variant:
            browser_hit(matrix, app, hwnd, token, variant)
        else:
            exercise(app, matrix.call, state, matrix.report, repeat)


def search_form(matrix):
    binary = build(
        matrix.folder, "WindowsSearchForm", ["System.Windows.Forms", "System.Web.Extensions", "System.Drawing"]
    )
    matrix.start(binary, matrix.folder, matrix.title)
    path = matrix.folder / "search.json"
    initial = read_json(path)
    app = matrix.computer.app(window_title=matrix.title)
    app.read(view="image")
    with matrix.cover(initial["hwnd"]):
        exercise_search(app, matrix.call, lambda: read_json(path), matrix.report, matrix.report["repeat"])


def grid_editor(matrix):
    binary = build(
        matrix.folder, "WindowsGridEditor", ["System.Windows.Forms", "System.Web.Extensions", "System.Drawing"]
    )
    matrix.start(binary, matrix.folder, matrix.title)
    path = matrix.folder / "state"
    initial = read_json(path)
    app = matrix.computer.app(window_title=matrix.title)
    app.read(view="tree")
    with matrix.cover(initial["hwnd"]):
        view = matrix.call("read", lambda: app.read(view="tree"), read=True)
        # WinForms localizes the row suffix on this control.
        row = "行" if "Code 行 0" in view.text else "Row"
        first = app.element(f"Code {row} 0")
        neighbor = app.element(f"Note {row} 0")
        sibling = app.element(f"Code {row} 1")
        matrix.call(
            "edit",
            lambda: app.press_key("F2"),
            lambda: read_json(path, lambda s: s["editor"] and s["editValue"] == "old"),
        )
        matrix.call("wrong-cell", lambda: neighbor.type_text("wrong"), refusal=True)
        assert matrix.report["cases"][-1]["decisions"][-1]["address_issue"] == "sharedReceiver"
        matrix.call(
            "replace",
            lambda: first.type_text("42", replace=True),
            lambda: read_json(path, lambda s: s["editValue"] == "42"),
        )
        matrix.call(
            "append", lambda: first.type_text("产品"), lambda: read_json(path, lambda s: s["editValue"] == "42产品")
        )
        matrix.call(
            "commit",
            lambda: first.press_key("Return"),
            lambda: read_json(path, lambda s: s["commits"] == 1 and s["data"][0] == "42产品"),
        )
        matrix.call(
            "edit-next",
            lambda: app.press_key("F2"),
            lambda: read_json(path, lambda s: s["row"] == 1 and s["editValue"] == "sibling"),
        )
        matrix.call("old-cell", lambda: first.type_text("wrong"), refusal=True)
        assert matrix.report["cases"][-1]["decisions"][-1]["address_issue"] == "sharedReceiver"
        matrix.call(
            "new-cell",
            lambda: sibling.type_text("新值", replace=True),
            lambda: read_json(path, lambda s: s["editValue"] == "新值"),
        )
        matrix.call(
            "cancel-edit", lambda: sibling.press_key("Escape"), lambda: read_json(path, lambda s: not s["editor"])
        )
        final = matrix.report["state"] = read_json(path)
        assert final["data"] == ["42产品", "neighbor", "sibling", "untouched"]
        assert final["begins"] == final["ends"] == 2 and final["commits"] == 1


def activation(matrix):
    # No typing load here. This test deliberately changes the foreground
    # window during a directed action and is excluded from strict passes.
    takeover = matrix.report["scenario"] == "takeover"
    if takeover:
        (matrix.folder / "takeover").touch()
    matrix.start(matrix.guard, matrix.folder, matrix.title, "back", "pointer", "activation")
    for name in ("back", "front"):
        path = matrix.folder / name
        wait_until(lambda path=path: path.exists() and len(path.read_text().split()) == 4)
    original, editor, _, _ = map(int, (matrix.folder / "front").read_text().split())
    target, _, x, y = map(int, (matrix.folder / "back").read_text().split())
    # The fixture can be locally active while some other process owns
    # the foreground. Establish the promised baseline before measuring.
    user.SetForegroundWindow(wt.HWND(original))
    wait_until(lambda: desktop()[:2] == [original, editor])
    baseline = desktop()
    assert user.GetAncestor(user.WindowFromPoint(wt.POINT(x, y)), 2) == original
    app = matrix.computer.app(window_title=matrix.title)
    image = app.read(view="image").screenshot
    assert desktop() == baseline
    result = app.click(at=marker(image, (30, 144, 255)))
    actual = result.impact["attempts"][-1]["actual"]
    events = [row.split() for row in (matrix.folder / "events").read_text().splitlines()]
    final = desktop()
    matrix.report.update(
        baseline=baseline, end=final, events=events, target=target, actual=json.loads(json.dumps(actual, default=dict))
    )
    assert [(e[0], int(e[1])) for e in events if e[0] == "self-activation"] == [("self-activation", target)]
    assert [e[0] for e in events if e[0].startswith("pad-")] == ["pad-201", "pad-202"]
    assert actual["foreground_changed"] == "yes" and actual["desktop_changes"]["global_input"] == "no"
    assert baseline[2:] == final[2:]
    if takeover:
        assert [int(e[1]) for e in events if e[0] == "takeover"] == [final[0]] and final[0] not in (original, target)
        assert actual["foreground_restoration"] == "ownershipLost"
        assert not any(e["mechanism"] == "SetForegroundWindow" for e in actual["effects"])
    else:
        assert actual["foreground_restoration"] == "restored" and final == baseline


SCENARIOS = {
    "crowded": crowded_catalogue,
    "grid": grid_editor,
    "activation": activation,
    "takeover": activation,
    "search": search_form,
    "forms-menu": win32,
    "forms-point": win32,
    "win32": win32,
    "win32-slow-owner": win32,
    "win32-slow-reserve": win32,
    "win32-owner-unavailable": win32,
    "menu": win32,
    "menu-global": win32,
    "menu-focus": win32,
    "menu-transient": win32,
    "menu-parent": win32,
    "menu-traverse": win32,
    "menu-disabled": win32,
    "menu-existing": win32,
    "menu-keyboard": win32,
    "menu-hybrid": win32,
    "menu-parent-key": win32,
    "menu-back-key": win32,
    "menu-first": win32,
    "wpf": wpf,
    "wpf-lazy-menu": lazy_menu,
    "wpf-chords": wpf,
    "wpf-accelerators": wpf,
    "wpf-tab-app": wpf,
    "wpf-tab-element": wpf,
    "wpf-horizontal": wpf,
    "wpf-return": wpf,
    "wpf-handoff": wpf_handoff,
    "wpf-delayed-frame": wpf_handoff,
    "wpf-slow-down": wpf_drag_response,
    "wpf-slow-up": wpf_drag_response,
    "wpf-timeout-down": wpf_drag_response,
    "wpf-timeout-up": wpf_drag_response,
    "wpf-entry-press": wpf_entry_press,
    "wpf-slow-entry": wpf_handoff_deadline,
    "wpf-stalled-entry": wpf_handoff_deadline,
    "wpf-stalled-exit": wpf_handoff_deadline,
    "wpf-move-app": wpf_navigation,
    "wpf-move-element": wpf_navigation,
    "wpf-move-tab": wpf_navigation,
    "wpf-late-owned": wpf_late_response,
    "wpf-late-title": wpf_late_response,
    "wpf-late-inline": wpf_late_response,
    "wpf-late-silent": wpf_late_response,
    "wpf-peer-app": wpf_peer,
    "wpf-peer-element": wpf_peer,
    "wpf-app": wpf_form,
    "wpf-element": wpf_form,
    "wpf-replace": wpf_form,
    "wpf-replace-on-edit": wpf_form,
    "qt": qt,
    "chrome": browser,
    "edge": browser,
    "chrome-continuity": browser,
    "edge-continuity": browser,
    "chrome-peers": browser,
    "edge-peers": browser,
    "chrome-hit": browser,
    "edge-hit": browser,
    "chrome-keys": browser,
    "edge-keys": browser,
    "edge-chord": browser,
    "edge-occupied": browser,
    "edge-raw": browser,
    "chrome-raw": browser,
    "edge-silent": browser,
    "edge-custom": browser,
    "chrome-chord": browser,
    "chrome-field": browser,
    "edge-field": browser,
    "chrome-redirect": browser,
    "edge-redirect": browser,
    "chrome-stale": browser,
    "edge-stale": browser,
    "chrome-paste-cancel": browser,
    "edge-paste-cancel": browser,
    "chrome-late": browser,
    "edge-late": browser,
    "chrome-paste": browser,
    "edge-paste": browser,
    "chrome-rich-click": browser,
    "edge-rich-click": browser,
    "chrome-rich": browser,
    "edge-rich": browser,
    "chrome-rich-switch": browser,
    "edge-rich-switch": browser,
    "chrome-cold-key": browser,
    "edge-cold-key": browser,
    "chrome-cold": browser,
    "edge-cold": browser,
    "chrome-cold-image": browser,
    "edge-cold-image": browser,
    "chrome-tab": browser,
    "edge-tab": browser,
    "chrome-tab-keys": browser,
    "edge-tab-keys": browser,
    "chrome-app-switch": browser,
    "edge-app-switch": browser,
    "chrome-redirect-replace": browser,
    "edge-redirect-replace": browser,
    "chrome-shrink-replace": browser,
    "edge-shrink-replace": browser,
    "chrome-rich-replace": browser,
    "edge-rich-replace": browser,
    "chrome-aria-replace": browser,
    "edge-aria-replace": browser,
    "chrome-form-replace": browser,
    "edge-form-replace": browser,
    "chrome-slow-switch": browser,
    "edge-slow-switch": browser,
    "chrome-progress": browser,
    "edge-progress": browser,
    "chrome-switch": browser,
    "edge-switch": browser,
    "chrome-same": browser,
    "edge-same": browser,
}


def client_conversion_fault(source, scenario):
    """Remove one coordinate provider or both in a private driver copy."""
    if scenario != "editor-no-window-map":
        legacy = '[DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr window, ref Native.POINT point);'
        assert source.count(legacy) == 1
        source = source.replace(
            legacy, "static bool ScreenToClient(IntPtr window, ref Native.POINT p) { return false; }"
        )
    if scenario != "editor-no-screen-conversion" and "MapWindowPoints" in source:
        mapping = '[DllImport("user32.dll", SetLastError = true)] static extern int MapWindowPoints('
        start = source.index(mapping)
        end = source.index(";", start) + 1
        source = source[:start] + (
            "static int MapWindowPoints(IntPtr from, IntPtr to, ref Native.POINT point, uint count) "
            "{ point.X = 34567; return 0; }"
        ) + source[end:]
        source = source.replace(
            "PointerFrame.Mapped(offset, Marshal.GetLastWin32Error())", "PointerFrame.Mapped(offset, 5)"
        )
    return source


def main(scenarios=SCENARIOS):
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("scenario", choices=scenarios)
    parser.add_argument("--repeat", type=int, default=1, help="Form submissions or shared Qt editor handoffs")
    parser.add_argument("--quiet", action="store_true", help="Observe without the typing load, for comparison")
    parser.add_argument("--ascii", action="store_true")
    parser.add_argument("--floating", action="store_true")
    args = parser.parse_args()
    if args.repeat < 1 or (args.repeat != 1 and scenarios[args.scenario] not in (browser, search_form, qt)):
        parser.error("--repeat requires a form or Qt scenario and a positive count")
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    report = {
        "windows": platform.version(),
        "scenario": args.scenario,
        "quiet": args.quiet,
        "repeat": args.repeat,
        "cases": [],
        "driverSHA256": hashlib.sha256(Path(native_driver()["command"]).read_bytes()).hexdigest(),
    }
    report["floating"] = args.floating
    report["payload"] = "test42" if args.ascii else "test搜索"
    try:
        with ExitStack() as stack:
            if args.scenario in FIRST_RESERVATION:
                build_copy = probe_driver(
                    "Runtime/Directed/DirectedInputHost.cs",
                    lambda code: delay_first_reservation(code, args.scenario, folder / "owner.pending"),
                )
                report["testDriverSHA256"] = hashlib.sha256(stack.enter_context(build_copy).read_bytes()).hexdigest()
            if args.scenario in ("native-menu-no-map", "editor-no-screen-conversion", "editor-no-window-map"):
                build_copy = probe_driver(
                    "Control/NativeClientPoint.cs", lambda code: client_conversion_fault(code, args.scenario)
                )
                report["testDriverSHA256"] = hashlib.sha256(stack.enter_context(build_copy).read_bytes()).hexdigest()
            if scenarios[args.scenario] is wpf_handoff_deadline or args.scenario == "wpf-delayed-frame":
                build_copy = probe_driver(
                    "Control/Directed/DirectedDragHandoff.cs", lambda code: stall_handoff(code, args.scenario)
                )
                report["testDriverSHA256"] = hashlib.sha256(stack.enter_context(build_copy).read_bytes()).hexdigest()
            if scenarios[args.scenario] is wpf_entry_press:
                report["quiet"] = True
                build_copy = probe_driver(
                    "Control/Directed/DirectedPair.cs", lambda code: entry_pause(code, folder / "entry.pending")
                )
                report["testDriverSHA256"] = hashlib.sha256(stack.enter_context(build_copy).read_bytes()).hexdigest()
            computer = stack.enter_context(Computer())
            scenarios[args.scenario](Matrix(folder, report, computer, stack))
        report["passed"] = True
    except Exception:
        report.update(passed=False, failure=traceback.format_exc(limit=5))
        raise
    finally:
        (folder / "result.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
