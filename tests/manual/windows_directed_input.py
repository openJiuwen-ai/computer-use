# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Interactive Windows-only regression for background queue state, transfer and crash recovery.

Launches only owned windows. The crash case terminates this test's own SDK child.
Run on an idle dedicated desktop with the SDK driver already built.
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import os
import queue
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from uuid import uuid4

from computer_use import ClickOption, Computer, ComputerUseError
from windows_app_held_drag import marker, probe_driver, wait_until


@contextmanager
def window(binary, title, mode):
    with subprocess.Popen(
        [binary, title, mode],
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as process:
        replies = queue.Queue()

        def receive():
            for line in process.stdout:
                replies.put(line)

        threading.Thread(target=receive, daemon=True).start()

        def call(command="sample"):
            if command is not None:
                process.stdin.write(command + "\n")
                process.stdin.flush()
            return json.loads(replies.get(timeout=10))

        try:
            info = call(None)
            assert info["pid"] == process.pid
            yield info["window"], call
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.terminate()


def point():
    p = wt.POINT()
    assert ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def use_fixture_window(guard, hwnd):
    # SetForegroundWindow alone also happens when an application activates
    # itself. Provide real input activity on the newly focused, owned test
    # window. The two F24 strokes span the sender's 20 ms observation tick.
    guard(f"take {hwnd}")
    api = ctypes.WinDLL("user32")
    api.GetForegroundWindow.restype, api.GetAsyncKeyState.restype = wt.HWND, ctypes.c_short
    wait_until(lambda: api.GetForegroundWindow() == hwnd)
    for _ in range(2):
        time.sleep(0.027)
        assert api.GetForegroundWindow() == hwnd and api.GetAsyncKeyState(0x87) >= 0
        try:
            api.keybd_event(0x87, 0, 0, 0)
        finally:
            api.keybd_event(0x87, 0, 2, 0)


@contextmanager
def input_process(sdk, *, worker=False):
    """Hold a handle to this driver's own input process while the test induces a failure."""
    import _winapi

    from computer_use.paths import native_driver

    parent = sdk._executor.call(lambda: sdk._controller.transport._child.pid)
    suffix = "--native-worker" if worker else f"--directed-input-owner {parent}"
    command = (
        f"Get-CimInstance Win32_Process -Filter \"ParentProcessId={parent} AND Name='computer-use-driver.exe'\""
        f" | Where-Object {{$_.CommandLine -like '*{suffix}'}}"
        " | Select-Object -ExpandProperty ProcessId"
    )
    pid = int(
        subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    )
    process = _winapi.OpenProcess(0x1001, False, pid)  # query image and terminate
    try:
        name = ctypes.create_unicode_buffer(32768)
        length = wt.DWORD(len(name))
        assert ctypes.windll.kernel32.QueryFullProcessImageNameW(wt.HANDLE(process), 0, name, ctypes.byref(length))
        assert Path(name.value).samefile(native_driver()["command"])
        yield lambda: _winapi.TerminateProcess(process, 93)
    finally:
        _winapi.CloseHandle(process)


def interrupt_editor(sdk, app, mode, hwnd, target, guard):
    field = app.element("Directed editor")
    key = mode != "text-takeover"
    with ThreadPoolExecutor(1) as pool, ExitStack() as stack:
        if mode == "owner-crash":
            field.press_key("Home")
            terminate = stack.enter_context(input_process(sdk))
        assert not target("begin")["active"]
        operation = (
            pool.submit(field.press_key, "ctrl+shift+Right") if key else pool.submit(field.type_text, "abcdef" * 40)
        )
        assert target(None)["entering"] == (0x100 if key else 0x102)
        if mode == "owner-crash":
            terminate()
        elif key:
            sdk._executor.call(lambda: sdk._controller.transport._child.kill())
        else:
            assert not guard("end")["lost"]
            use_fixture_window(guard, hwnd)
        try:
            operation.result(10)
        except (ComputerUseError, RuntimeError) as exc:
            error = {"type": type(exc).__name__, "effect": getattr(exc, "effect", None)}
        else:
            raise AssertionError("interrupted keyboard action reported full delivery")
    if key:
        wait_until(lambda: any(e["id"] == 0x101 for e in target()["events"]))
    else:
        wait_until(lambda: target()["active"])
    final = target()
    events = final["events"]
    assert not final["ctrl"] and not final["shift"] and not final["arrow"]
    if key:
        assert [e["id"] for e in events] == [0x100, 0x101]
        assert events[0]["ctrl"] and events[0]["shift"] and events[0]["arrow"]
        assert not events[0]["physical"] and not events[1]["arrow"]
        assert guard()["focus"] and not guard("end")["lost"]
    else:
        assert 6 < final["length"] < 246, final
        time.sleep(0.2)
        assert target()["length"] == final["length"]
    return {"mode": mode, "target": hwnd, "error": error, "after": final}


def interrupt_blocked_press(sdk, app, target, guard, start):
    with ThreadPoolExecutor(1) as pool:
        operation = pool.submit(app.click, at=start, force_pointer=True)
        assert target(None)["entering"] == 0x201
        sdk._executor.call(lambda: sdk._controller.transport._child.kill())
        try:
            operation.result(10)
        except (ComputerUseError, RuntimeError):
            pass
        else:
            raise AssertionError("abandoned button press reported a click")
    wait_until(lambda: not target()["down"])
    final = target()
    assert not final["capture"] and not final["left"]
    assert [e["id"] for e in final["events"] if e["id"] != 0x200] == [0x201, 0x1F, 0x215]
    assert guard()["focus"] and not guard("end")["lost"]
    return final


def yield_to_pointer(target, guard, hwnd, gesture, cursor, tap):
    # Only uncover the fixture on this test's dedicated desktop. Enter it
    # with and without an immediate click. A user UP must not finish our drag.
    api = ctypes.windll.user32
    assert point() == cursor and guard("aside")["active"]
    sample = target()
    p = wt.POINT(sample["x"], sample["y"])
    api.WindowFromPoint.restype = wt.HWND
    api.GetWindow.restype = wt.HWND

    def covered():
        cover = api.WindowFromPoint(p)
        title = ctypes.create_unicode_buffer(100)
        api.GetWindowTextW(wt.HWND(cover), title, len(title))
        if title.value == "ComputerUse.DragHandoff.v1" and api.GetWindow(wt.HWND(hwnd), 3) == cover:
            return cover
        return None

    # The guard has moved synchronously. A user can click immediately after
    # DOWN, without waiting for a second frame or for caption rendering.
    tip = covered()
    assert tip, "the original control is exposed during the first drag frame"
    assert guard()["active"] and point() == cursor
    try:
        assert not any(api.GetAsyncKeyState(k) < 0 for k in (1, 2, 4, 16, 17, 18))
        assert api.SetCursorPos(p.x, p.y)
        if tap:
            assert api.WindowFromPoint(p) in (tip, hwnd)
            _, press, release = primary_button(api)
            api.mouse_event(press, 0, 0, 0, 0)
            api.mouse_event(release, 0, 0, 0, 0)
        wait_until(lambda: not target()["capture"] and api.WindowFromPoint(p) == hwnd)
        wait_until(lambda: gesture.status()["state"] == "released")
        after = target()
        assert not after["down"] and not after["left"]
        edges = [e["id"] for e in after["events"] if e["id"] in (0x1F, 0x201, 0x202)]
        assert edges[:2] == [0x201, 0x1F], after
        if not tap:
            assert not after["active"] and guard()["focus"] and not guard("end")["lost"]
            assert edges == [0x201, 0x1F], after
        state = gesture.status()
        assert state["endReason"] == "user_takeover" and state["releaseDispatch"] == "notDispatched"
        return after
    finally:
        if point() == (p.x, p.y):
            api.SetCursorPos(*cursor)


def foreground_navigation(app, start, guard, front, target, cursor):
    """Only on a dedicated desktop. Send End followed by text to the covering editor."""
    from windows_background_click import GuiThread, Input, InputUnion, KeyboardInput

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = wt.HWND
    user.GetAsyncKeyState.restype = ctypes.c_short
    user.WindowFromPoint.restype = wt.HWND
    user.GetAncestor.argtypes, user.GetAncestor.restype = (wt.HWND, wt.UINT), wt.HWND
    editor = guard("navigation")["edit"]
    aim = target()
    assert user.GetAncestor(user.WindowFromPoint(wt.POINT(aim["x"], aim["y"])), 2) == front
    gui = GuiThread(size=ctypes.sizeof(GuiThread))

    def press(vk, scan, flags):
        if (
            not user.GetGUIThreadInfo(0, ctypes.byref(gui))
            or user.GetForegroundWindow() != front
            or gui.focus != editor
            or point() != cursor
            or any(user.GetAsyncKeyState(k) < 0 for k in (1, 2, 4, 16, 17, 18, 91, 92))
        ):
            raise AssertionError("The test editor is no longer isolated")
        pair = (Input * 2)(*(Input(1, InputUnion(key=KeyboardInput(vk, scan, f, 0, 0))) for f in (flags, flags | 2)))
        if user.SendInput(2, pair, ctypes.sizeof(Input)) != 2:
            raise AssertionError("Incomplete foreground test input")

    sent = 0
    calls = 48
    with ThreadPoolExecutor(1) as pool:
        for index in range(calls):
            op = pool.submit(app.click, at=start, force_pointer=True)
            time.sleep((index % 7) * 0.002)
            until = time.monotonic() + 10
            while not op.done():
                if time.monotonic() > until:
                    raise TimeoutError("Covered click did not finish")
                press(0x23, 0x4F, 1)  # extended End
                press(0, ord("x"), 4)  # VK_PACKET
                sent += 1
                time.sleep(0.022 if sent % 2 else 0.008)
            result = op.result()
            assert all(a["declared_global_input"] == "no" for a in result.impact["attempts"])
    wait_until(lambda: guard("navigation")["Characters"] >= sent)
    counts = guard("navigation")
    state = target("end")
    assert not state["down"] and not state["capture"] and not state["active"] and cursor == point()
    assert [e["id"] for e in state["events"] if e["id"] in (0x201, 0x202)] == [0x201, 0x202] * calls
    return {"sent": sent, "clicks": calls, "received": counts}


def primary_button(api):
    # User32's injection flags and async queries refer to physical buttons.
    return (2, 8, 16) if api.GetSystemMetrics(23) else (1, 2, 4)  # SM_SWAPBUTTON


def concurrent_button(sdk, app, mode, start, end, target, guard, front, cursor, probe=None):
    """A separate foreground edit holds or releases its button during a background press."""
    api = ctypes.windll.user32
    api.GetAsyncKeyState.restype = ctypes.c_short
    assert guard()["focus"] and not any(api.GetAsyncKeyState(k) < 0 for k in (1, 2, 4, 16, 17, 18))
    assert point() == cursor and api.GetAncestor(api.WindowFromPoint(wt.POINT(*cursor)), 2) == front
    physical, press, release = primary_button(api)
    click = mode == "foreground-click-before"
    interrupted = mode.startswith("foreground-break-")
    initial = target() if interrupted else None
    pressed = False
    try:
        api.mouse_event(press, 0, 0, 0, 0)
        pressed = True
        wait_until(lambda: guard()["capture"] and guard()["left"])
        prepared = target() if interrupted or click else None
        if click or mode in ("foreground-before", "foreground-during"):
            # Pause the disposable sender after queue preparation, or
            # just the recipient during DOWN in the foreground-during case.
            marker = probe.with_name("press-gap.owned") if probe is not None else None
            with ThreadPoolExecutor(1) as pool:
                assert marker is None or not marker.exists()
                if click:
                    assert marker is not None
                    op = pool.submit(app.click, at=start, force_pointer=True)
                else:
                    op = pool.submit(app.begin_drag, start, timeout=10)
                if marker is not None:
                    wait_until(lambda: marker.exists() or op.done())
                    assert marker.exists() and not op.done()
                else:
                    pending = target(None)
                    assert pending["entering"] == 0x201 and pending["capture"] and pending["left"]
                try:
                    assert guard()["left"] and guard()["capture"] and point() == cursor
                    api.mouse_event(release, 0, 0, 0, 0)
                    pressed = False
                    wait_until(lambda: not guard()["capture"] and not guard()["left"])
                finally:
                    if marker is not None:
                        marker.unlink()
                    else:
                        assert target("resume-step")["opened"]
                if click:
                    result = op.result(timeout=10)
                    after = target("end")
                    cover = guard("end")
                    data = {"mode": mode, "before": prepared, "after": after, "guard": cover}
                    events = [e for e in after["events"] if e["id"] in (0x201, 0x202, 0x1F)]
                    assert [e["id"] for e in events] == [0x201, 0x202], data
                    assert all(e["left"] == e["table"] == (e["id"] == 0x201) for e in events), data
                    assert not after["down"] and not after["capture"] and not after["left"], data
                    assert point() == cursor and not cover["lost"] and cover["active"] and cover["focus"], data
                    assert not cover["left"] and not cover["capture"] and api.GetAsyncKeyState(physical) >= 0, data
                    assert [a["declared_global_input"] for a in result.impact["attempts"]] == ["no"]
                    return data
                gesture = op.result(timeout=10)
        else:
            gesture = app.begin_drag(start, timeout=10)
        before = target()
        assert before["down"] and before["capture"] and before["left"], before
        if mode == "foreground-release":
            api.mouse_event(release, 0, 0, 0, 0)
            pressed = False
            wait_until(lambda: not guard()["capture"] and not guard()["left"])
        if interrupted:
            state = None
            if mode == "foreground-break-sender":
                with input_process(sdk) as terminate:
                    terminate()
                wait_until(lambda: gesture.status()["state"] != "holding")
                state = gesture.status()
            else:
                assert mode == "foreground-break-driver"
                sdk._executor.call(lambda: sdk._controller.transport._child.kill())
                wait_until(lambda: not target()["down"])
            held = target()
        else:
            drag = gesture.move_to(end)
            finish = gesture.release()
        visible = guard()
        assert visible["left"] == pressed and bool(visible["capture"]) == pressed
        assert (api.GetAsyncKeyState(physical) < 0) == pressed
    finally:
        if pressed:
            api.mouse_event(release, 0, 0, 0, 0)
    wait_until(lambda: not guard()["left"] and not guard()["capture"])
    after = target("end")
    cover = guard("end")
    data = {"mode": mode, "before": before, "after": after, "guard": cover, "during": visible, "physical": physical}
    if interrupted:
        # The covering window still held the physical button. Read the
        # target before our press to separate that bit from a stuck drag.
        data.update(initial=initial, prepared=prepared, held=held, user=visible, state=state)
        assert not initial["left"] and not initial["capture"] and not initial["down"], data
        assert visible["focus"] and visible["left"] == prepared["left"] == held["left"], data
        assert not held["down"] and not held["capture"], data
        assert [e["id"] for e in after["events"] if e["id"] in (0x201, 0x202, 0x1F)] == [0x201, 0x1F], data
        if state is not None:
            assert state["releaseDispatch"] == "notDispatched", data
    else:
        for result in (drag, finish):
            assert [a["declared_global_input"] for a in result.impact["attempts"]] == ["no"]
    if mode == "foreground-during":
        assert before["continued"] and before["buttonAtReturn"], data
    assert point() == cursor and not cover["lost"] and cover["active"] and cover["focus"], data
    assert not after["down"] and not after["capture"] and not after["left"], data
    if interrupted:
        return data
    messages = [e for e in after["events"] if e["id"] in (0x200, 0x201, 0x202)]
    assert messages[0]["id"] == 0x201 and messages[-1]["id"] == 0x202, data
    assert {e["id"] for e in messages[1:-1]} == {0x200}, data
    assert all(e["left"] == e["table"] == (e["id"] != 0x202) for e in messages), data
    return data


def concurrent_double_click(app, guard, target, start, standby):
    hwnd, active = standby
    with ThreadPoolExecutor(1) as pool:
        operation = pool.submit(app.click, ClickOption(count=2), at=start, force_pointer=True)
        assert target(None)["entering"] == 0x202
        use_fixture_window(guard, hwnd)
        wait_until(lambda: active()["focus"])
        result = operation.result(10)
        assert result.status in ("verified", "dispatched")
        assert all(a["declared_global_input"] == "no" for a in result.impact["attempts"])
    final = target()
    edges = [e["id"] for e in final["events"] if e["id"] not in (0x200, 0x215)]
    assert edges in ([0x201, 0x202, 0x203, 0x202], [0x201, 0x202, 0x201, 0x202]), final
    assert active()["focus"] and not final["left"] and not final["capture"]
    return final


def activation_gap(code):
    """Hold a captured GUI sample until the test recipient has ended that capture."""
    edge = "            bool ended = captureToken != null && captureToken.Ended;"
    assert code.count(edge) == 1
    return code.replace(
        edge,
        """
            if (acknowledged && held && foreground && gui.Capture == capture.Handle && captureToken != null &&
                SpinWait.SpinUntil(() => captureToken.Ended, 500))
            {
                var path = System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "activation-gap.observed");
                System.IO.File.WriteAllText(path, "ended");
            }
"""
        + edge,
    )


def press_gap(code):
    """Synchronize only a disposable test driver with the foreground editor before button dispatch."""
    edge = "            Entering(pair);"
    assert code.count(edge) == 1
    return code.replace(
        edge,
        """
            Entering(pair);
            if (pair.Borrowed && DirectedQueueState.PhysicalKeyDown(1))
            {
                var marker = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "press-gap.owned");
                using (File.Open(marker, FileMode.CreateNew)) { }
                var clock = System.Diagnostics.Stopwatch.StartNew();
                while (File.Exists(marker) && clock.ElapsedMilliseconds < 650) Thread.Sleep(1);
                if (File.Exists(marker)) throw new IOException("test did not resume the press");
            }""",
    )


def click_gap(code):
    """Pause only in a disposable test copy, after the owner has acknowledged DOWN."""
    edge = "                    op.Click.Returned(1, 1, r);\n                    op.CheckOwnership();"
    assert code.count(edge) == 1
    paused = edge.replace("op.CheckOwnership();", "System.Threading.Thread.Sleep(280); op.CheckOwnership();")
    return code.replace(edge, paused)


def capture_between_click_edges(app, mode, target, guard, start):
    with ThreadPoolExecutor(1) as pool:
        operation = pool.submit(app.click, at=start, force_pointer=True)
        wait_until(lambda: target()["down"] or operation.done())
        time.sleep(0.055)
        pressed = target()
        assert pressed["down"] and bool(pressed["capture"]) == (mode != "single-vacant") and not operation.done(), (
            pressed
        )
        original = mode == "single-original"
        claimed = target() if original else target("recapture")
        assert claimed["capture"] and (claimed["capture"] != pressed["capture"]) == (
            mode in ("single-new-receiver", "single-vacant")
        )
        try:
            operation.result(10)
        except ComputerUseError as error:
            assert not original and error.effect != "none"
            attempt = error.impact["attempts"][-1]
            assert attempt["dispatch"] == "partial" and attempt["cleanup"] == "failed"
            click = {
                "ok": False,
                "code": error.code,
                "effect": error.effect,
                "dispatch": attempt["dispatch"],
                "cleanup": attempt["cleanup"],
            }
        else:
            assert original, "the old click completed against a new capture"
            click = {"ok": True}
    after = target()
    assert not after["left"] and not after["down"] and not guard("end")["lost"], after
    if original:
        assert not after["capture"] and [a["id"] for a in after["events"]] == [0x201, 0x202, 0x215]
    else:
        assert after["capture"] == claimed["capture"] and after["events"] == claimed["events"], after
        assert not target("release")["capture"]
    return {"mode": mode, "before": pressed, "claimed": claimed, "after": after, "click": click}


def changed_capture(sdk, gesture, mode, pressed, target, guard, cursor):
    """A new application gesture can start before the foreground changes."""
    action, receiver = mode.split("-", 1)
    with ExitStack() as stack:
        if action == "sender":
            terminate = stack.enter_context(input_process(sdk))
        claimed = target() if receiver == "original" else target("recapture")
        assert claimed["capture"] and claimed["down"] == (receiver == "original")
        assert (claimed["capture"] != pressed["capture"]) == (receiver in ("new-receiver", "vacant"))
        rejected = retired = None
        if action == "driver":
            sdk._executor.call(lambda: sdk._controller.transport._child.kill())
            wait_until(lambda: not target()["left"])
            state = None
        else:
            if action == "sender":
                terminate()
                wait_until(lambda: gesture.status()["state"] != "holding")
            else:
                try:
                    gesture.release()
                except ComputerUseError as error:
                    assert error.code == "execution_unknown" and error.effect == "none"
                    attempt = error.impact["attempts"][-1]
                    assert attempt["dispatch"] == "notDispatched" and attempt["cleanup"] == "failed"
                    rejected = error.code
                else:
                    raise AssertionError("a replaced capture was sent the previous gesture's release")
            try:
                state = gesture.status()
            except ComputerUseError as error:
                # Unconfirmed cleanup can retire the original connection.
                # A state read must never start a new session in its place.
                assert rejected and error.code == "stale_target"
                retired, state = error.code, None
        try:
            sdk.close()
        except (ComputerUseError, RuntimeError) as error:
            if action != "driver":
                assert isinstance(error, ComputerUseError) and error.code == "execution_unknown"
        after = target()
        result = {
            "mode": mode,
            "before": pressed,
            "claimed": claimed,
            "after": after,
            "status": state,
            "rejected": rejected,
            "retired": retired,
        }
        assert not after["down"] and not after["left"] and point() == cursor and not guard("end")["lost"], result
        if receiver == "original":
            assert not after["capture"] and [a["id"] for a in after["events"]] == [0x201, 0x1F, 0x215], result
            assert state["state"] == "released" and state["releaseDispatch"] == "notDispatched", result
        else:
            assert after["capture"] == claimed["capture"] and after["events"] == claimed["events"], result
            if state is not None:
                assert state["state"] == "unknown" and state["releaseDispatch"] == "notDispatched", result
            assert not target("release")["capture"]
        return result


def takeover_in_handler(sdk, mode, app, hwnd, target, guard, start, end, front, scope):
    """Activate the target during an outstanding synchronous message. Check both old and new captures."""
    modifier = "-ctrl-" in mode
    click = "-click-" in mode
    down = "-press-" in mode or click
    gesture = None if down else app.begin_drag(start, timeout=10)
    if gesture is not None:
        pre = target()
        assert pre["capture"] and pre["down"]
    api = ctypes.windll.user32
    api.GetForegroundWindow.restype = wt.HWND
    api.GetAsyncKeyState.restype = ctypes.c_short
    origin = point()
    error = None
    with ThreadPoolExecutor(1) as pool, ExitStack() as owners:
        if "-sender-" in mode:
            terminate = owners.enter_context(input_process(sdk))
        elif "-driver-" in mode:
            terminate = sdk._executor.call(lambda: sdk._controller.transport._child.kill)
        else:
            terminate = None
        if click:
            op = pool.submit(app.click, at=start, force_pointer=True)
        else:
            op = pool.submit(app.begin_drag, start, timeout=10) if down else pool.submit(gesture.move_to, end)
        before = target(None)
        assert before["entering"] == (0x201 if down else 0x200), before
        assert bool(before["capture"]) == ("-vacant-" not in mode) and before["down"] and before["left"], before
        assert guard("end")["lost"] == 0
        assert api.GetForegroundWindow() == front and guard()["focus"] and point() == origin
        assert not any(api.GetAsyncKeyState(k) < 0 for k in (1, 2, 4, 16, 17, 18))
        if modifier:
            scope.callback(api.keybd_event, 17, 29, 2, 0)
            api.keybd_event(17, 29, 0, 0)
            wait_until(lambda: api.GetAsyncKeyState(17) < 0 and guard()["ctrl"])
        try:
            use_fixture_window(guard, hwnd)
            wait_until(lambda: api.GetForegroundWindow() == hwnd)
            if terminate is not None:
                terminate()
        finally:
            assert target("resume-step")["opened"]
        try:
            result = op.result(timeout=10)
            if down and not click:
                gesture = result
        except ComputerUseError as exc:
            error = {
                "code": exc.code,
                "effect": exc.effect,
                "attempts": [
                    {k: v[k] for k in ("dispatch", "cleanup") if k in v} for v in (exc.impact or {}).get("attempts", [])
                ],
            }
    state = None
    if gesture is not None:
        try:
            wait_until(lambda: gesture.status()["state"] != "holding")
            state = gesture.status()
        except ComputerUseError as exc:
            state = {"code": exc.code}
    wait_until(lambda: target()["fired"])
    first = target()
    close = None
    try:
        sdk.close()
    except ComputerUseError as exc:
        close = {"code": exc.code, "effect": exc.effect}
    after = target()
    info = {
        "mode": mode,
        "before": before,
        "after": after,
        "first": first,
        "error": error,
        "status": state,
        "close": close,
        "physical": api.GetAsyncKeyState(17) < 0,
    }
    if modifier:
        assert info["physical"] and after["ctrl"] and first["ctrl"], info
    if click:
        assert error is not None, info
    if state is not None and "state" in state:
        assert state["releaseDispatch"] == "notDispatched", info
        if not mode.endswith("-original"):
            assert state["state"] == "unknown", info
    assert after["frontAtReturn"] and after["active"] and point() == origin, info
    assert not after["left"] and not after["down"] and not any(e["id"] == 514 for e in after["events"]), info
    cancels = [e["name"] for e in after["events"] if e["id"] == 31]
    if mode.endswith("-original"):
        assert not after["capture"] and cancels == ["A"], info
    else:
        assert after["capture"] and after["claimed"] == after["capture"] == first["capture"], info
        assert (after["capture"] == before["capture"]) == mode.endswith("-same"), info
        assert not cancels, info
        assert not target("release")["capture"]
    return info


@contextmanager
def held_key(guard, name):
    api = ctypes.windll.user32
    api.GetAsyncKeyState.restype = ctypes.c_short
    code, scan = {"shift": (16, 42), "ctrl": (17, 29), "alt": (18, 56), "arrow": (39, 77)}[name]
    flags = 1 if name == "arrow" else 0  # KEYEVENTF_EXTENDEDKEY
    assert guard()["focus"] and not any(api.GetAsyncKeyState(k) < 0 for k in (1, 2, 4, 16, 17, 18, code))
    try:
        api.keybd_event(code, scan, flags, 0)
        wait_until(lambda: api.GetAsyncKeyState(code) < 0 and guard()[name])
        yield
        assert api.GetAsyncKeyState(code) < 0 and guard()[name]
    finally:
        api.keybd_event(code, scan, flags | 2, 0)
        wait_until(lambda: api.GetAsyncKeyState(code) >= 0 and not guard()[name])


def key_modifiers(app, target, guard, cursor):
    app.read(view="tree")
    field = app.element("Directed editor")
    observations = []
    for name in ("shift", "ctrl", "alt", "arrow"):
        with held_key(guard, name):
            for key, selection in (("Right", [1, 0]), ("shift+Right", [0, 1]), ("ctrl+Right", [6, 0])):
                assert not target("begin")["active"]
                field.press_key(key)
                state = target("end")
                cover = guard()
                assert cover[name] and cover["focus"] and not cover["lost"] and point() == cursor
                assert state["selection"] == selection, (name, key, state)
                events = state["events"]
                assert [e["id"] for e in events] == [0x100, 0x101], events
                for event in events:
                    assert event["ctrl"] == ("ctrl" in key) and event["shift"] == ("shift" in key), event
                    assert not event["alt"], event
                    assert event["leftShift"] == event["shift"] and not event["rightShift"], event
                    assert event["leftCtrl"] == event["ctrl"] and not event["rightCtrl"], event
                    # A physical key in the foreground has a separate lifetime from the background pair.
                    assert event["arrow"] == (event["id"] == 0x100) and event["physical"] == (name == "arrow"), event
                observations.append({"user": name, "key": key, "events": events, "selection": selection})
    return {"mode": "key-modifiers", "observations": observations}


def key_printable(app, target, guard, cursor):
    """A shifted keystroke must keep its state until CHAR, without borrowing the cover's Ctrl."""
    app.read(view="tree")
    field = app.element("Directed editor")
    assert not target("begin")["active"]
    with held_key(guard, "ctrl"):
        field.press_key("shift+space")
        covered = guard()
        assert covered["focus"] and covered["ctrl"] and not covered["lost"] and point() == cursor
        state = target("end")
    assert state["spaces"] and state["length"] == 7 and state["selection"] == [1, 0], state
    events = state["events"]
    assert [event["id"] for event in events] == [0x100, 0x102, 0x101], events
    for event in events:
        assert event["value"] == 32 and not event["ctrl"] and not event["alt"] and not event["asyncSpace"], event
        assert event["shift"] and event["leftShift"] and not event["rightShift"], event
        assert event["space"] == (event["id"] != 0x101), event
    return {"mode": "key-printable", "events": events}


def foreground_modifiers(app, start, end, target, guard, cursor):
    """The cover owns the key. The unmodified pointer gesture must see no inherited modifier."""
    observations = []
    for name in ("shift", "ctrl", "alt"):
        with held_key(guard, name):
            for action in ("down", "click", "drag", "right"):
                assert not target("begin")["active"]
                if action == "drag":
                    app.drag(start, end)
                elif action == "click":
                    app.click(at=start, force_pointer=True)
                else:
                    app.scroll(action, at=start)
                state = target("end")
                cover = guard()
                assert cover[name] and cover["focus"] and not cover["lost"] and point() == cursor
                assert not state["capture"] and not state["down"]
                events = [e for e in state["events"] if e["id"] in (0x200, 0x201, 0x202, 0x20A, 0x20E)]
                if action in ("click", "drag"):
                    assert events[0]["id"] == 0x201 and events[-1]["id"] == 0x202
                    assert any(e["id"] == 0x200 for e in events) == (action == "drag")
                else:
                    assert [e["id"] for e in events] == [0x20A if action == "down" else 0x20E]
                observations.append({"key": name, "action": action, "events": events})
    for case in observations:
        for event in case["events"]:
            assert event["valid"] and not event["keys"] and not event["keysInTable"], (case["key"], event)
            assert event["left"] == event["table"] == (event["id"] in (0x200, 0x201)) and not event["physical"], event
    return {"mode": "modifiers", "observations": observations}


def message_positions(app, start, end, target, guard, cursor, mode):
    """No registration. Compare signed message coordinates during delivery and capture transfer."""
    samples = []
    for drag in (False, True):
        assert not target("begin")["active"]
        result = app.drag(start, end) if drag else app.click(at=start, force_pointer=True)
        covered = guard()
        assert covered["focus"] and not covered["lost"] and point() == cursor
        state = target("end")
        assert not state["down"] and not state["capture"]
        events = [e for e in state["events"] if "messagePoint" in e]
        assert [e["id"] for e in events if e["id"] != 0x200] == [0x201, 0x202], events
        if drag:
            assert {e["name"] for e in events} == {"root", "A", "B"}, events
        for event in events:
            assert event["point"] == event["messagePoint"], event
        for event, left in ((events[0], 90), (events[-1], 370 if drag else 90)):
            x, y = event["local"]
            assert left <= x < left + 24 and 70 <= y < 94, event
        effects = [effect for attempt in result.impact["attempts"] for effect in attempt["actual"]["effects"]]
        assert any(e["mechanism"] == "PostThreadMessageW(WM_MOUSEMOVE)" and e["state"] == "invoked" for e in effects)
        samples.extend(events)
    for direction, code in (("down", 0x20A), ("right", 0x20E)):
        assert not target("begin")["active"]
        app.scroll(direction, at=start)
        wheel = [e for e in target("end")["events"] if "messagePoint" in e]
        assert len(wheel) == 1 and wheel[0]["id"] == code, wheel
        assert wheel[0]["point"] == wheel[0]["messagePoint"], wheel
        x, y = wheel[0]["local"]
        assert 90 <= x < 114 and 70 <= y < 94, wheel
        covered = guard()
        assert covered["focus"] and not covered["lost"] and point() == cursor
        samples.extend(wheel)
    return {"mode": mode, "events": samples}


def exercise(binary, mode, standby=None, *, probe=None, inside_pointer=False):
    if mode.startswith("covered-"):
        return dict(exercise(binary, mode[8:], inside_pointer=True), mode=mode)
    if mode == "peer-recapture":
        other = "Independent " + uuid4().hex
        with window(binary, other, "recapture") as (_, sample):
            return dict(exercise(binary, "recapture", (other, sample)), mode=mode)
    if mode == "between-clicks" and standby is None:
        with window(binary, "User window " + uuid4().hex, "cover") as recipient:
            return exercise(binary, mode, recipient)
    title = "Input pair " + uuid4().hex
    changed = mode.startswith(("sender-", "driver-", "finish-"))
    fixture = mode.split("-", 1)[1] if changed or mode.startswith("single-") else mode
    if mode == "key-printable":
        fixture = "key-modifiers"
    if mode == "activation-only":
        fixture = "takeover"
    cover_mode = "navigation-cover" if mode == "navigation" else "cover"
    with (
        window(binary, title, fixture) as (hwnd, target),
        window(binary, "Cover " + title, cover_mode) as (front, guard),
    ):
        wait_until(lambda: guard()["focus"])
        cover = guard("begin")
        assert cover["active"]
        origin = cursor = point()
        sdk = Computer()
        try:
            if inside_pointer or mode == "takeover-inside" or mode.startswith("foreground-"):
                # A stationary real pointer over the covering editor can
                # trigger MOVE on the old capture when the target activates.
                api = ctypes.windll.user32
                api.WindowFromPoint.restype = wt.HWND
                api.GetAncestor.argtypes, api.GetAncestor.restype = [wt.HWND, wt.UINT], wt.HWND
                inside = (cover["x"], cover["y"])
                assert api.GetAncestor(api.WindowFromPoint(wt.POINT(*inside)), 2) == front
                assert not any(api.GetAsyncKeyState(k) < 0 for k in (1, 2, 4, 16, 17, 18))
                assert api.SetCursorPos(*inside)
                cursor = inside
            if mode == "activation-only":
                api = ctypes.windll.user32
                bounds = wt.RECT()
                assert api.GetWindowRect(wt.HWND(hwnd), ctypes.byref(bounds))
                if bounds.left <= cursor[0] < bounds.right and bounds.top <= cursor[1] < bounds.bottom:
                    assert not any(api.GetAsyncKeyState(k) < 0 for k in (1, 2, 4, 16, 17, 18))
                    cursor = (0, 0) if min(bounds.left, bounds.top) > 0 else (api.GetSystemMetrics(0) - 1, 0)
                    assert api.SetCursorPos(*cursor)
            app = sdk.app(window_title=title)
            if mode == "key-printable":
                return key_printable(app, target, guard, cursor)
            if mode == "key-modifiers":
                return key_modifiers(app, target, guard, cursor)
            if mode in ("key-crash", "owner-crash", "text-takeover"):
                app.read(view="tree")
                result = interrupt_editor(sdk, app, mode, hwnd, target, guard)
                assert point() == cursor
                return result
            image = app.read(view="image").screenshot
            start = marker(image, (30, 144, 255))
            end = marker(image, (255, 69, 0))
            if mode.startswith("flight-") and "-sender-" in mode and "-move-" not in mode:
                # Start the private input process before retaining its test handle.
                app.click(at=start, force_pointer=True)
            assert not target("begin")["active"]
            if mode in ("positions", "positions-unaware"):
                return message_positions(app, start, end, target, guard, cursor, mode)
            if mode == "modifiers":
                return foreground_modifiers(app, start, end, target, guard, cursor)
            if mode == "navigation":
                return foreground_navigation(app, start, guard, front, target, cursor)
            if mode.startswith("flight-"):
                with ExitStack() as scope:
                    result = takeover_in_handler(sdk, mode, app, hwnd, target, guard, start, end, front, scope)
                    sdk = None
                if "-ctrl-" in mode:
                    wait_until(lambda: not target()["ctrl"] and ctypes.windll.user32.GetAsyncKeyState(17) >= 0)
                    result["returned"] = True
                return result
            if mode.startswith("foreground-"):
                return concurrent_button(sdk, app, mode, start, end, target, guard, front, cursor, probe)
            if mode.startswith("single-"):
                result = capture_between_click_edges(app, mode, target, guard, start)
                assert point() == cursor
                return result
            if mode == "between-clicks":
                final = concurrent_double_click(app, guard, target, start, standby)
                assert point() == cursor
                return {"mode": mode, "target": hwnd, "after": final}
            if mode in ("late-capture", "busy-capture"):
                final = interrupt_blocked_press(sdk, app, target, guard, start)
                assert point() == cursor
                return {"mode": mode, "target": hwnd, "after": final}
            gesture = app.begin_drag(start, timeout=15)
            pressed = target()
            assert pressed["down"] and pressed["left"] and bool(pressed["capture"]) == ("vacant" not in mode), pressed
            assert guard()["active"] and not guard()["left"]
            if changed:
                return changed_capture(sdk, gesture, mode, pressed, target, guard, cursor)
            if mode == "activation-only":
                assert not guard("end")["lost"]
                guard(f"take {hwnd}")
                wait_until(lambda: target()["active"])
                time.sleep(0.08)
                assert gesture.status()["state"] == "holding" and point() == cursor
                gesture.release()
                after = target()
                assert not after["capture"] and not after["left"] and not after["down"]
                assert sum(e["id"] == 0x202 for e in after["events"]) == 1
                return {"mode": mode, "target": hwnd, "before": pressed, "after": after}
            if mode.startswith(("activation-", "cancel-")):
                assert not guard("end")["lost"]
                use_fixture_window(guard, hwnd)
                wait_until(lambda: target()["active"] and gesture.status()["state"] != "holding")
                state = gesture.status()
                after = target()
                assert not after["left"] and point() == cursor
                assert not after["down"] and not any(e["id"] == 0x202 for e in after["events"]), (state, after)
                if mode == "activation-late-focus-same":
                    assert after["earlyFocus"], (state, after)
                cancels = [e["name"] for e in after["events"] if e["id"] == 0x1F]
                # If the SDK itself released A first, A can still have private
                # drag state. Never cancel after the app started a new claim.
                own_release = inside_pointer and mode.endswith("-release") and after["alreadyReleased"]
                assert cancels == (["A"] if mode.startswith("cancel-") or own_release else []), (state, after)
                if mode.endswith("-release"):
                    assert not after["capture"] and state["state"] == "released", (state, after)
                    assert state["endReason"] == "user_takeover" and state["releaseDispatch"] == "notDispatched"
                    return {"mode": mode, "target": hwnd, "before": pressed, "after": after, "status": state}
                assert after["capture"] and (after["capture"] == pressed["capture"]) == mode.endswith("-same"), (
                    state,
                    after,
                )
                assert state["state"] == "unknown" and state["releaseDispatch"] == "notDispatched", (state, after)
                # Closing a live public handle asks for a final release.
                # Preserve the unconfirmed cleanup and never replay it.
                closing, sdk = sdk, None
                try:
                    closing.close()
                except ComputerUseError as error:
                    attempt = error.impact["attempts"][-1]
                    assert error.code == "execution_unknown" and error.effect == "none"
                    assert attempt["dispatch"] == "notDispatched" and attempt["cleanup"] == "failed"
                    close = {"code": error.code, "dispatch": attempt["dispatch"], "cleanup": attempt["cleanup"]}
                else:
                    raise AssertionError("closing the driver lost the unconfirmed handoff")
                final = target()
                assert final["capture"] == after["capture"] and final["events"] == after["events"]
                assert point() == cursor and not target("release")["capture"]
                return {
                    "mode": mode,
                    "target": hwnd,
                    "before": pressed,
                    "after": final,
                    "status": state,
                    "close": close,
                }
            if mode in ("recapture", "new-receiver"):
                if standby is not None:
                    name, sample = standby
                    peer = sdk.app(window_title=name)
                    other = marker(peer.read(view="image").screenshot, (30, 144, 255))
                    assert not sample("begin")["active"]
                    peer.click(at=other, force_pointer=True)
                    clicked = sample()
                    assert not clicked["capture"] and [
                        e["id"] for e in clicked["events"] if e["id"] in (0x201, 0x202)
                    ] == [0x201, 0x202], clicked
                claimed = target("recapture")
                assert claimed["capture"] and not claimed["down"]
                assert (claimed["capture"] == pressed["capture"]) == (mode == "recapture")
                assert not guard("end")["lost"]
                use_fixture_window(guard, hwnd)
                wait_until(lambda: target()["active"] and gesture.status()["state"] == "released")
                state = gesture.status()
                assert state["endReason"] == "user_takeover" and state["releaseDispatch"] == "notDispatched"
                after = target()
                assert after["capture"] == claimed["capture"] and point() == cursor, (claimed, after)
                assert after["events"] == claimed["events"] and not after["left"]
                assert not target("release")["capture"]
                return {"mode": mode, "target": hwnd, "before": pressed, "claimed": claimed, "after": after}
            if mode == "unconfirmed-up":
                try:
                    gesture.release()
                except ComputerUseError as error:
                    assert error.effect != "none"
                else:
                    raise AssertionError("the application did not acknowledge its release")
                wait_until(lambda: not target()["capture"])
                final = target()
                assert [e["id"] for e in final["events"] if e["id"] != 0x200] == [0x201, 0x202, 0x1F, 0x215], final
                assert not final["down"] and not final["left"] and not guard("end")["lost"] and point() == cursor
                assert gesture.status()["state"] == "unknown"
                return {"mode": mode, "target": hwnd, "after": final}
            if mode in ("pointer-entry", "pointer-tap"):
                final = yield_to_pointer(target, guard, hwnd, gesture, cursor, mode == "pointer-tap")
                return {"mode": mode, "target": hwnd, "before": pressed, "after": final}
            if mode in ("switch", "drop", "renew", "vacant-move", "vacant-release"):
                gesture.move_to(end)
                gesture.release()
            elif mode in ("takeover", "takeover-inside"):
                assert guard("end")["lost"] == 0
                use_fixture_window(guard, hwnd)
                wait_until(lambda: target()["active"])
            else:
                # Use only the process object owned by this exact SDK connection.
                sdk._executor.call(lambda: sdk._controller.transport._child.kill())
            deadline = time.monotonic() + 2
            while True:
                final = target()
                if not (final["left"] or final["capture"] or final["down"]):
                    break
                assert time.monotonic() < deadline, final
                time.sleep(0.015)
            events = final["events"]
            assert point() == cursor and events[0]["id"] == 0x201
            for event in events:
                if event["id"] in (0x200, 0x201, 0x202):
                    assert event["left"] == event["table"] == (event["id"] != 0x202)
                    assert not event["physical"] and (event["x"], event["y"]) == cursor
            ups = [event["name"] for event in events if event["id"] == 0x202]
            if mode in ("switch", "drop", "renew", "vacant-move", "vacant-release"):
                moves = [event["name"] for event in events if event["id"] == 0x200]
                first = "root" if mode.startswith("vacant-") else "A"
                assert len(moves) > 1 and moves[0] == first
                owners = {"switch": "B", "renew": "A", "drop": "root", "vacant-move": "A", "vacant-release": "root"}
                owner = owners[mode]
                assert set(moves[1:]) == set(ups) == {owner} and len(ups) == 1
            else:
                assert not ups and [e["name"] for e in events if e["id"] == 0x1F] == ["A"]
            if mode in ("takeover", "takeover-inside"):
                wait_until(lambda: gesture.status()["state"] == "released")
                state = gesture.status()
                assert state["endReason"] == "user_takeover" and state["releaseDispatch"] == "notDispatched"
                try:
                    gesture.move_to(end)
                except ComputerUseError:
                    pass
                else:
                    raise AssertionError("revoked gesture resumed after user takeover")
                assert target()["events"] == events
            else:
                cover = guard("end")
                assert cover["lost"] == 0 and cover["focus"] and cover["active"] and not cover["left"]
            return {"mode": mode, "target": hwnd, "cover": front, "before": pressed, "after": final}
        finally:
            if cursor != origin and point() == cursor:
                ctypes.windll.user32.SetCursorPos(*origin)
            # Keep the failed assertion and its event trace. A cleanup
            # exception must not hide the captured handoff evidence.
            if sdk is not None:
                interrupted = mode in ("crash", "key-crash", "ignore-cancel", "late-capture", "busy-capture")
                if changed or interrupted or mode.startswith("foreground-break-") or sys.exc_info()[0] is not None:
                    with suppress(ComputerUseError, RuntimeError):
                        sdk.close()
                else:
                    sdk.close()


def compile_fixture(output):
    output.mkdir(parents=True, exist_ok=False)
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    binary = output / "WindowsDirectedInput.exe"
    fixture = Path(__file__).with_name("fixtures") / "WindowsDirectedInput.cs"
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/target:exe",
            "/platform:x64",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            "/r:System.Web.Extensions.dll",
            f"/out:{binary}",
            fixture,
        ],
        check=True,
    )
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    return binary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--click-gap", action="store_true", help="Test capture replacement between click messages")
    group.add_argument("--press-gap", action="store_true", help="Release the covering editor's button before DOWN")
    group.add_argument("--activation-gap", action="store_true", help="End capture between two takeover checks")
    group.add_argument("--navigation", action="store_true", help="Check foreground End and text during covered clicks")
    args = parser.parse_args()
    output = args.output.resolve()
    binary = compile_fixture(output)
    results = []
    if args.navigation:
        result = exercise(binary, "navigation")
        (output / "result.json").write_text(json.dumps(result, indent=2), encoding="utf8")
        state = result["received"]
        assert state["exact"] and state["focus"] and not state["lost"] and not state["Unpaired"], result
        assert result["sent"] == state["Presses"] == state["Releases"] == state["Characters"] == state["length"] > 0
        return
    if args.activation_gap:
        with probe_driver("Control/Directed/DirectedPair.cs", activation_gap) as driver:
            report = {"testDriverSHA256": hashlib.sha256(driver.read_bytes()).hexdigest(), "cases": results}
            seen = driver.with_name("activation-gap.observed")
            for mode in ("activation-late-release", "activation-late-same", "activation-late-instant-same"):
                seen.unlink(missing_ok=True)
                result = exercise(binary, mode)
                assert seen.is_file(), "capture did not end between the two samples"
                result["endedDuringCheck"] = True
                results.append(result)
                (output / "result.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        return
    if args.press_gap:
        with probe_driver("Runtime/Directed/DirectedInputHost.cs", press_gap) as driver:
            report = {"testDriverSHA256": hashlib.sha256(driver.read_bytes()).hexdigest(), "cases": results}
            for mode in ("foreground-before", "foreground-click-before"):
                results.append(exercise(binary, mode, probe=driver))
                (output / "result.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        return
    if args.click_gap:
        with probe_driver("Control/Click/NativeWindowMessageClick.cs", click_gap) as driver:
            report = {"testDriverSHA256": hashlib.sha256(driver.read_bytes()).hexdigest(), "cases": results}
            for mode in ("single-original", "single-recapture", "single-new-receiver", "single-vacant"):
                results.append(exercise(binary, mode))
                (output / "result.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        return
    for mode in (
        "positions",
        "positions-unaware",
        "modifiers",
        "key-modifiers",
        "key-printable",
        "recapture",
        "peer-recapture",
        "new-receiver",
        "sender-original",
        "sender-recapture",
        "sender-new-receiver",
        "driver-recapture",
        "driver-new-receiver",
        "finish-recapture",
        "finish-new-receiver",
        "finish-vacant",
        "sender-vacant",
        "driver-vacant",
        "activation-vacant",
        "activation-late-vacant",
        "vacant-move",
        "vacant-release",
        "flight-press-vacant-other",
        "flight-click-vacant-other",
        "between-clicks",
        "unconfirmed-up",
        "late-capture",
        "busy-capture",
        "ignore-cancel",
        "owner-crash",
        "key-crash",
        "text-takeover",
        "switch",
        "renew",
        "drop",
        "takeover",
        "takeover-inside",
        "activation-capture",
        "activation-same",
        "activation-release",
        "activation-late-same",
        "activation-late-release",
        "activation-instant-same",
        "activation-late-instant-same",
        "activation-late-focus-same",
        "cancel-transfer",
        "cancel-same",
        "foreground-release",
        "foreground-held",
        "foreground-during",
        "foreground-break-sender",
        "foreground-break-driver",
        "flight-click-same",
        "flight-click-other",
        "flight-press-original",
        "flight-press-same",
        "flight-move-other",
        "flight-press-sender-ctrl-same",
        "flight-move-sender-original",
        "flight-click-sender-other",
        "flight-press-driver-original",
        "flight-move-driver-same",
        "pointer-entry",
        "pointer-tap",
        "crash",
        "activation-only",
        "covered-activation-capture",
        "covered-activation-instant-same",
        "covered-activation-late-focus-same",
        "covered-activation-late-release",
    ):
        results.append(exercise(binary, mode))
        (output / "result.json").write_text(json.dumps({"cases": results}, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
