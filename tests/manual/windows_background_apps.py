# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows application acceptance. Run only on the dedicated interactive test desktop.

Every write uses a new, random test document/directory or an isolated
profile. The optional WPS history controls explicitly use foreground keys
on the owned document after the background test. Close dialogs that require a human before running this suite.
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from background_form_parity import wait_for
from windows_background_matrix import caption, desktop, locate_window, main, user, window_pid, window_text

user.GetLastActivePopup.argtypes, user.GetLastActivePopup.restype = [wt.HWND], wt.HWND
user.GetWindow.argtypes, user.GetWindow.restype = [wt.HWND, wt.UINT], wt.HWND
user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]


def arrange(hwnd):
    if user.IsZoomed(wt.HWND(hwnd)) or user.IsIconic(wt.HWND(hwnd)):
        user.ShowWindow(wt.HWND(hwnd), 9)
    assert user.SetWindowPos(wt.HWND(hwnd), 0, 160, 130, 1220, 850, 0x14)
    time.sleep(0.3)


def children(hwnd):
    result = {}

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def add(child, _):
        if user.IsWindowVisible(wt.HWND(child)):
            name = ctypes.create_unicode_buffer(256)
            user.GetClassNameW(child, name, len(name))
            result[child] = name.value
        return True

    user.EnumChildWindows(wt.HWND(hwnd), add, 0)
    return result


def locate_owned(token):
    return wait_for(lambda: locate_window(lambda title: token in title), 20)


def verify_owned(hwnd, pid, token):
    return window_pid(hwnd) == pid and token in caption(hwnd)


def close_document(matrix, hwnd, pid, path):
    if not verify_owned(hwnd, pid, path.stem):
        return
    # Only save/close the active disposable tab. No session-wide termination,
    # guessed title, unowned dialog or pre-existing document is used.
    if desktop()[0] != hwnd:
        user.SetForegroundWindow(wt.HWND(hwnd))
    if desktop()[0] != hwnd or not verify_owned(hwnd, pid, path.stem):
        return
    if caption(hwnd).startswith(("*", "●")):
        matrix.computer.press_key("ctrl+s")
        time.sleep(0.4)
    if desktop()[0] == hwnd and verify_owned(hwnd, pid, path.stem):
        matrix.computer.press_key("ctrl+w")
        time.sleep(0.3)


def command_palette(hwnd):
    """Independently inspect the transient palette of the isolated English profile."""
    import comtypes.client

    uia = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
    root = client.ElementFromHandle(hwnd)
    name = client.CreatePropertyCondition(uia.UIA_NamePropertyId, "Type the name of a command to run.")

    def current():
        box = root.FindFirst(uia.TreeScope_Descendants, name)
        if not box or box.CurrentIsOffscreen:
            return None
        return box.GetCurrentPropertyValue(uia.UIA_ValueValuePropertyId)

    return current


def console_host(matrix):
    """A console can accept queued keys without exposing a GUI thread."""
    token = matrix.title.replace(" ", "")
    paste = matrix.report["scenario"] == "conhost-paste"
    reply = matrix.folder / "reported.txt"
    script = matrix.folder / "echo_line.py"
    script.write_text(
        "import ctypes, sys, time\n"
        "from pathlib import Path\n"
        "ctypes.windll.kernel32.SetConsoleTitleW(sys.argv[1])\n"
        "line = input('Read one test line: ')\n"
        "if sys.argv[3] == 'paste':\n"
        "    line += '|' + input('Second test line: ')\n"
        "Path(sys.argv[2]).write_text(line, encoding='utf-8')\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    process = subprocess.Popen(
        ["conhost.exe", sys.executable, "-I", "-B", script, token, reply, "paste" if paste else "keys"],
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
    hwnd = locate_owned(token)
    pid = window_pid(hwnd)

    def close():
        if verify_owned(hwnd, pid, token):
            user.PostMessageW(hwnd, 0x10, 0, 0)
        process.wait(5)

    matrix.stack.callback(close)
    arrange(hwnd)
    app = matrix.computer.app(window_title=caption(hwnd))
    with matrix.cover(hwnd):
        matrix.call("image", lambda: app.read(view="image"), read=True)
        matrix.call("type", lambda: app.type_text("ABC72"))
        for key in ("BackSpace", "3", "Return"):
            matrix.call(key, lambda key=key: app.press_key(key))
        if paste:
            matrix.call("paste", lambda: app.paste("demo42"))
            matrix.call("submit", lambda: app.press_key("Return"))
        expected = "ABC73|demo42" if paste else "ABC73"
        wait_for(lambda: reply.exists() and reply.read_text(encoding="utf-8") == expected)
        matrix.report["line"] = reply.read_text(encoding="utf-8")


def portable_editor(matrix):
    portable = Path(os.environ["CUA_TEST_NOTEPADPP"])
    folder = matrix.folder / "portable"
    folder.mkdir()
    config = ("doLocalConf.xml", "disableNppAutoUpdate.xml", "langs.model.xml", "stylers.model.xml")
    for filename in ("notepad++.exe", *config):
        shutil.copyfile(portable / filename, folder / filename)
    first = matrix.folder / (matrix.title + "-first.txt")
    second = matrix.folder / (matrix.title + "-second.txt")
    first.write_text("FirstA")
    second.write_text("SecondB")
    process = matrix.start(folder / "notepad++.exe", "-multiInst", "-nosession", "-noPlugin", first, second)
    hwnd = locate_owned(second.name)
    assert verify_owned(hwnd, process.pid, second.name)
    arrange(hwnd)
    user.SetForegroundWindow(wt.HWND(hwnd))
    return hwnd, process, second


def packaged_catalogue(matrix):
    """Read only. Leave Windows Calculator open on the dedicated desktop."""
    identifier = "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"
    entries = [
        app for app in matrix.computer.list_apps()
        if app.is_running and (app.identifier or "").casefold() == identifier.casefold()
    ]
    assert entries, "This scenario needs a running packaged Calculator"
    # The first list can show the identifier while the next one already
    # knows the localized display name. Both must address the same windows.
    expected = {app.id for app in entries}
    windows = matrix.computer.list_windows(app_name=entries[0].identifier).windows
    assert expected == {item.app_id for item in windows}
    first = {(item.app_id, item.window_ref) for item in windows}
    again = matrix.computer.list_windows(app_name=entries[0].identifier.swapcase()).windows
    assert first == {(item.app_id, item.window_ref) for item in again}
    matrix.report["catalogue"] = sorted(first)


def calculator_point(matrix):
    """A plain screenshot click should invoke one verified button inside a shared window."""
    import re
    from io import BytesIO

    import comtypes.client
    from PIL import Image

    identifier = "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"

    def windows():
        rows = matrix.computer.list_windows(app_name=identifier).windows
        return {(row.app_id, row.window_ref) for row in rows}

    previous = windows()
    foreground = desktop()[0]
    subprocess.run(["calc.exe"], timeout=8, check=True)
    wait_for(lambda: desktop()[0] != foreground and caption(desktop()[0]) in ("计算器", "Calculator"))
    hwnd = desktop()[0]
    pid = window_pid(hwnd)
    title = caption(hwnd)
    (new,) = wait_for(lambda: windows() - previous)
    app_id, window = new
    app = matrix.computer.app(app_id)
    uia = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
    root = client.ElementFromHandle(hwnd)

    def field(name):
        condition = client.CreatePropertyCondition(uia.UIA_AutomationIdPropertyId, name)
        return root.FindFirst(uia.TreeScope_Descendants, condition)

    def number():
        return re.sub(r"\D", "", field("CalculatorResults").CurrentName)

    wait_for(lambda: field("num6Button"))
    assert verify_owned(hwnd, pid, title) and desktop()[0] == hwnd and number() == "0"
    try:
        arrange(hwnd)
        frame = wt.RECT()
        assert ctypes.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(hwnd), 9, ctypes.byref(frame), ctypes.sizeof(frame)) == 0
        with matrix.cover(hwnd):
            image = matrix.call("read", lambda: app.read(view="image", window=window), read=True)
            width, height = Image.open(BytesIO(image.screenshot)).size
            assert (width, height) == (frame.right - frame.left, frame.bottom - frame.top)
            box = field("num6Button").CurrentBoundingRectangle
            point = ((box.left + box.right) // 2 - frame.left, (box.top + box.bottom) // 2 - frame.top)
            assert verify_owned(hwnd, pid, title) and windows() - previous == {new}
            matrix.call(
                "button-at-point", lambda: app.click(at=point, window=window), lambda: wait_for(lambda: number() == "6")
            )
            matrix.report["display"] = number()
    finally:
        if verify_owned(hwnd, pid, title) and windows() - previous == {new}:
            user.PostMessageW(hwnd, 16, 0, 0)


def reopen_tool(matrix):
    """A retained working window can be a tool window for taskbar purposes."""
    hwnd, process, second = portable_editor(matrix)
    handle = wt.HWND(hwnd)
    with matrix.cover(hwnd):
        assert verify_owned(hwnd, process.pid, second.name)
        rows = matrix.computer.list_windows(app_name="notepad++").windows
        original, = [row for row in rows if row.title == caption(hwnd)]
        app = matrix.computer.app(original.app_id)
        style = user.GetWindowLongW(handle, -20)
        user.SetWindowLongW(handle, -20, style | 0x80)  # WS_EX_TOOLWINDOW
        try:
            assert user.GetWindowLongW(handle, -20) & 0x80
            user.ShowWindow(handle, 0)
            wait_for(lambda: not user.IsWindowVisible(handle))
            matrix.call("reopen", app.reopen)
            wait_for(lambda: user.IsWindowVisible(handle) and not user.IsIconic(handle))
            assert verify_owned(hwnd, process.pid, second.name)
            rows = matrix.computer.list_windows(app_name="notepad++").windows
            assert any(row.window_ref == original.window_ref and row.app_id == original.app_id for row in rows)
        finally:
            if window_pid(hwnd) == process.pid:
                user.SetWindowLongW(handle, -20, style)


def native_menu(matrix):
    """Captured menu bar pixels can be above the window's client origin."""
    from io import BytesIO

    from PIL import Image

    hwnd, process, second = portable_editor(matrix)
    user.GetMenu.argtypes, user.GetMenu.restype = [wt.HWND], wt.HMENU
    user.GetMenuItemRect.argtypes = [wt.HWND, wt.HMENU, wt.UINT, ctypes.POINTER(wt.RECT)]
    bar = user.GetMenu(hwnd)
    rect, frame = wt.RECT(), wt.RECT()
    assert bar and user.GetMenuItemRect(hwnd, bar, 0, ctypes.byref(rect))
    assert ctypes.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(hwnd), 9, ctypes.byref(frame), ctypes.sizeof(frame)) == 0
    center = wt.POINT((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
    with matrix.cover(hwnd):
        assert verify_owned(hwnd, process.pid, second.name)
        app = matrix.computer.app(window_title=caption(hwnd))
        image = matrix.call("image", lambda: app.read(view="image"), read=True)
        width, height = Image.open(BytesIO(image.screenshot)).size
        point = (
            round((center.x - frame.left) * width / (frame.right - frame.left)),
            round((center.y - frame.top) * height / (frame.bottom - frame.top)),
        )
        assert user.ScreenToClient(wt.HWND(hwnd), ctypes.byref(center)) and center.y < 0
        if matrix.report["scenario"].endswith("-drag"):
            assert user.GetMenuItemRect(hwnd, bar, 1, ctypes.byref(rect))
            end = (
                round(((rect.left + rect.right) // 2 - frame.left) * width / (frame.right - frame.left)),
                round(((rect.top + rect.bottom) // 2 - frame.top) * height / (frame.bottom - frame.top)),
            )
            matrix.call("menu-drag", lambda: app.drag(point, end))
            assert verify_owned(hwnd, process.pid, second.name)
            return
        force = matrix.report["scenario"].endswith("-pointer")
        matrix.call("menu", lambda: app.click(at=point, force_pointer=force))
        wait_for(lambda: any(value == "#32768" for value in menu_windows(process.pid)))
        matrix.report.update(clientY=center.y, opened=True)
        matrix.call("dismiss", lambda: app.press_key("Escape"))


def native_menu_element(matrix):
    """Exercise the same menu as an Element, including on the active frame."""
    from computer_use import ClickOption

    hwnd, process, file = portable_editor(matrix)
    user.GetMenu.argtypes, user.GetMenu.restype = [wt.HWND], wt.HMENU
    user.GetMenuStringW.argtypes = [wt.HMENU, wt.UINT, wt.LPWSTR, ctypes.c_int, wt.UINT]
    label = ctypes.create_unicode_buffer(512)
    assert user.GetMenuStringW(user.GetMenu(hwnd), 0, label, len(label), 0x400)
    name = label.value.replace("&", "")
    assert name and verify_owned(hwnd, process.pid, file.name)
    if matrix.report["scenario"] == "native-menu-first":
        with matrix.cover(hwnd):
            rows = matrix.computer.list_windows(app_name="notepad++")
            (target,) = [row for row in rows.windows if row.title == caption(hwnd)]
            assert verify_owned(hwnd, process.pid, file.name)
            app = matrix.computer.app(target.app_id)
            matrix.call(
                "first-name", lambda: app.element([{"role": "menuItem", "name": name}]).open_menu(),
                lambda: wait_for(lambda: "#32768" in menu_windows(process.pid)),
            )
            matrix.call(
                "dismiss", lambda: app.press_key("Escape"),
                lambda: wait_for(lambda: "#32768" not in menu_windows(process.pid)),
            )
        return
    app = matrix.computer.app(window_title=caption(hwnd))
    menu = app.element([{"role": "menuItem", "name": name}])
    if matrix.report["scenario"].endswith("-right"):
        with matrix.cover(hwnd):
            matrix.call("menu-right", lambda: menu.click(ClickOption(button="right")))
        return

    # Native menu tracking can temporarily use the active application's
    # own focus and capture. No foreground switch or global input is needed.
    wait_for(lambda: desktop()[0] == hwnd)
    initial = matrix.report["initial"] = desktop()
    assert "#32768" not in menu_windows(process.pid)
    opening = menu.open_menu if matrix.report["scenario"].endswith("-open") else menu.click
    for step, action, opened in (("open", opening, True), ("dismiss", lambda: app.press_key("Escape"), False)):
        assert verify_owned(hwnd, process.pid, file.name)
        receipt = action()
        attempts = receipt.impact["attempts"]
        matrix.report["cases"].append({
            "name": step, "status": receipt.status,
            "attempts": json.loads(json.dumps(attempts, default=dict)),
            "decisions": json.loads(json.dumps(receipt.impact.get("decisions", ()), default=dict)),
        })
        assert attempts and receipt.status in ("dispatched", "verified")
        for attempt in attempts:
            assert not attempt["foreground_requested"] and attempt["declared_global_input"] == "no"
            changes = attempt["actual"]["desktop_changes"]
            assert changes["global_input"] == changes["cursor"] == "no"
        wait_for(lambda state=opened: ("#32768" in menu_windows(process.pid)) == state)
        assert desktop()[0] == hwnd and desktop()[2:] == initial[2:]
    wait_for(lambda: desktop() == initial)
    matrix.report["final"] = desktop()


def menu_windows(pid):
    names = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def add(handle, _):
        if user.IsWindowVisible(wt.HWND(handle)) and window_pid(handle) == pid:
            name = ctypes.create_unicode_buffer(256)
            user.GetClassNameW(handle, name, len(name))
            names.append(name.value)
        return True

    user.EnumWindows(add, 0)
    return names


def disabled_editor(matrix):
    """A disabled child remains the addressed window, even when it ignores input."""
    from io import BytesIO

    from PIL import Image

    hwnd, process, second = portable_editor(matrix)
    (editor,) = [h for h, name in children(hwnd).items() if name == "Scintilla"]
    assert window_pid(editor) == process.pid and user.IsWindowEnabled(wt.HWND(editor))
    frame, point = wt.RECT(), wt.POINT(80, 10)
    assert user.ClientToScreen(wt.HWND(editor), ctypes.byref(point))
    assert ctypes.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(hwnd), 9, ctypes.byref(frame), ctypes.sizeof(frame)) == 0
    with matrix.cover(hwnd):
        assert verify_owned(hwnd, process.pid, second.name)
        app = matrix.computer.app(window_title=caption(hwnd))
        image = matrix.call("image", lambda: app.read(view="image"), read=True)
        width, height = Image.open(BytesIO(image.screenshot)).size
        at = (
            round((point.x - frame.left) * width / (frame.right - frame.left)),
            round((point.y - frame.top) * height / (frame.bottom - frame.top)),
        )
        user.EnableWindow(wt.HWND(editor), False)
        try:
            assert not user.IsWindowEnabled(wt.HWND(editor))
            click = matrix.call("disabled-click", lambda: app.click(at=at, force_pointer=True))
            assert click.status == "dispatched" and click.impact.attempts[-1].transport.submitted == 2
            wheel = matrix.call("disabled-wheel", lambda: app.scroll("down", at=at, pages=1))
            assert wheel.status == "dispatched"
        finally:
            if window_pid(editor) == process.pid:
                user.EnableWindow(wt.HWND(editor), True)
        assert verify_owned(hwnd, process.pid, second.name)


def cold_editor(matrix):
    """Start the SDK only after the editor has lost its desktop focus."""
    hwnd, process, second = portable_editor(matrix)
    (editor,) = [h for h, name in children(hwnd).items() if name == "Scintilla"]
    wait_for(lambda: desktop()[:2] == [hwnd, editor])

    def query(message, value=0):
        assert verify_owned(hwnd, process.pid, second.name) and window_pid(editor) == process.pid
        return user.SendMessageW(wt.HWND(editor), message, value, 0)

    def text():
        return "".join(chr(query(2007, i)) for i in range(query(2006)))

    assert text() == "SecondB"
    document = query(2357)
    query(2025, 7)  # SCI_GOTOPOS
    with matrix.cover(hwnd):
        wait_for(lambda: query(2381) == 0)  # SCI_GETFOCUS
        app = matrix.computer.app(window_title=caption(hwnd))
        matrix.call("read", lambda: app.read(view="image"), read=True)
        matrix.call("first", lambda: app.type_text("ok"), lambda: wait_for(lambda: text() == "SecondBok"))
        matrix.call("reuse", lambda: app.press_key("Left"), lambda: wait_for(lambda: query(2008) == 8))
        matrix.call("middle", lambda: app.type_text("Z"), lambda: wait_for(lambda: text() == "SecondBoZk"))
        assert query(2357) == document and query(2008) == 9
        matrix.report.update(text=text(), caret=query(2008))
        for case in matrix.report["cases"][-2:]:
            for attempt in case["attempts"]:
                assert all(e["mechanism"] not in ("WM_ACTIVATE", "WM_SETFOCUS") for e in attempt["actual"]["effects"])


def text_editor(matrix):
    code = matrix.report["scenario"] == "vscode"
    path = matrix.folder / (matrix.title.replace(" ", "") + ".txt")
    path.write_bytes(b"")
    if code:
        profile = matrix.folder / "profile"
        config = profile / "User" / "settings.json"
        config.parent.mkdir(parents=True)
        config.write_text(
            json.dumps(
                {
                    "workbench.startupEditor": "none",
                    "window.restoreWindows": "none",
                    "workbench.tips.enabled": False,
                    "telemetry.telemetryLevel": "off",
                    "update.mode": "none",
                    "files.autoSave": "afterDelay",
                    "files.autoSaveDelay": 300,
                    "editor.accessibilitySupport": "on",
                    "workbench.welcomePage.walkthroughs.openOnInstall": False,
                }
            )
        )
        locations = (
            Path(os.environ["LOCALAPPDATA"]) / "Programs/Microsoft VS Code/Code.exe",
            Path(os.environ["ProgramFiles"]) / "Microsoft VS Code/Code.exe",
        )
        exe = next(path for path in locations if path.is_file())
        process = matrix.start(
            exe,
            "--user-data-dir",
            profile,
            "--extensions-dir",
            matrix.folder / "extensions",
            "--disable-extensions",
            "--new-window",
            "--locale=en",
            "--force-renderer-accessibility",
            path,
        )
        hwnd = locate_owned(path.stem)
        pid = window_pid(hwnd)
        assert pid == process.pid, "existing editor process is outside the isolated profile"
        matrix.stack.callback(
            lambda: user.PostMessageW(hwnd, 0x10, 0, 0) if verify_owned(hwnd, pid, path.stem) else None
        )
    else:
        subprocess.Popen([Path(os.environ["WINDIR"]) / "System32/notepad.exe", path])
        hwnd = locate_owned(path.stem)
        pid = window_pid(hwnd)
        matrix.stack.callback(close_document, matrix, hwnd, pid, path)
    foreground = matrix.report["scenario"] in ("notepad-save", "notepad-menu-content")
    if not foreground:
        arrange(hwnd)
    time.sleep(1.8 if code else 0.4)
    assert verify_owned(hwnd, pid, path.stem)
    assert desktop()[0] == hwnd, "owned document did not start in the test foreground"
    observed = children(hwnd)
    matrix.report.update(classes=sorted(set(observed.values())), focusClass=observed.get(desktop()[1]))
    if matrix.report["scenario"] == "notepad-save":
        windows = matrix.computer.list_windows(app_name="notepad").windows
        (document,) = (entry for entry in windows if path.name in (entry.title or ""))
        assert sum(entry.app_id == document.app_id for entry in windows) == 1
        app = matrix.computer.app(document.app_id)
        app.read(view="tree")
    else:
        app = matrix.computer.app(window_title=caption(hwnd))
        app.read(view="image")
    if code:

        def value():
            return path.read_text(encoding="utf-8-sig")
    else:
        (rich,) = [child for child, cls in observed.items() if cls.lower().startswith("richedit")]
        assert window_text(rich) == ""

        def value():
            return window_text(rich).replace("\r\n", "\n").replace("\r", "\n")

    def expect(text):
        def matched():
            current = value()
            matrix.report["state"] = {"text": current}
            return current == text and verify_owned(hwnd, pid, path.stem)

        wait_for(matched)

    if foreground:
        # Keep the test window in front. A covered editor can borrow a
        # separate queue and would miss the foreground accelerator failure.
        assert desktop()[0] == hwnd and verify_owned(hwnd, pid, path.name)
        if matrix.report["scenario"] == "notepad-save":
            from computer_use.session.events import set_observation_handler

            editor = app.element([{"role": "document"}])
            # Like one MCP script, withhold post-write publications until
            # the shortcut has used the previously delivered App read.
            pending = []
            set_observation_handler(pending.append)
            try:
                matrix.call("insert", lambda: editor.type_text("h3llo cua"), lambda: expect("h3llo cua"))
                assert desktop()[0] == hwnd and verify_owned(hwnd, pid, path.name)
                assert path.read_bytes() == b""
                matrix.call(
                    "save", lambda: app.press_key("ctrl+s"),
                    lambda: wait_for(lambda: path.read_bytes() == b"h3llo cua"), foreground_window=hwnd,
                )
            finally:
                set_observation_handler(None)
        else:
            import comtypes.client

            uia = comtypes.client.GetModule("UIAutomationCore.dll")
            auto = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
            root = auto.ElementFromHandle(hwnd)
            item = root.FindFirst(4, auto.CreatePropertyCondition(uia.UIA_AutomationIdPropertyId, "File"))
            expand = item.GetCurrentPattern(uia.UIA_ExpandCollapsePatternId).QueryInterface(
                uia.IUIAutomationExpandCollapsePattern
            )
            button = app.element([{"identifier": "ContentButton", "name": item.CurrentName}])
            assert expand.CurrentExpandCollapseState == 0
            try:
                matrix.call(
                    "file-child", button.click, lambda: wait_for(lambda: expand.CurrentExpandCollapseState == 1),
                    foreground_window=hwnd,
                )
            finally:
                if verify_owned(hwnd, pid, path.name) and expand.CurrentExpandCollapseState == 1:
                    expand.Collapse()
        return

    with matrix.cover(hwnd):
        image = matrix.call("read", lambda: app.read(view="image"), read=True).screenshot
        if code:
            import io

            from PIL import Image

            width, height = Image.open(io.BytesIO(image)).size
            # The optional chat panel occupies the right-hand side of a new profile.
            # Aim inside the document and verify the actual file after typing.
            point = app.point((width * 35 // 100, height * 52 // 100))
            matrix.call("edit", lambda: app.click(at=point))
        matrix.call("type", lambda: app.type_text("test搜索"), lambda: expect("test搜索"))
        matrix.call("return", lambda: app.press_key("Return"), lambda: expect("test搜索\n"))
        matrix.call("append", lambda: app.type_text("42"), lambda: expect("test搜索\n42"))
        if code:
            palette = command_palette(hwnd)
            assert palette() is None
            matrix.call("commands", lambda: app.press_key("F1"), lambda: wait_for(lambda: palette() == ">"))
            matrix.call(
                "filter",
                lambda: app.type_text("CUAtestAction"),
                lambda: wait_for(lambda: palette() == ">CUAtestAction"),
            )
            expect("test搜索\n42")
            matrix.call("dismiss", lambda: app.press_key("Escape"), lambda: wait_for(lambda: palette() is None))
            matrix.call("resume", lambda: app.type_text("!"), lambda: expect("test搜索\n42!"))
        else:
            before = "test搜索\n42"
            for number in range(10):
                chunk = f"粘贴{number}\n第三行"
                after = before + chunk
                result = matrix.call(
                    f"paste-{number}", lambda data=chunk: app.paste(data), lambda text=after: expect(text)
                )
                assert result.impact["attempts"][-1]["actual"]["clipboard_restoration"] == "restored"
                if number == 0:
                    matrix.call("undo", lambda: app.press_key("ctrl+z"), lambda text=before: expect(text))
                    assert user.SendMessageW(rich, 0x455, 0, 0)  # EM_CANREDO
                    matrix.call("redo", lambda: app.press_key("ctrl+y"), lambda text=after: expect(text))
                    assert not user.SendMessageW(rich, 0x455, 0, 0)
                before = after


def notepad_tabs(matrix):
    """Switch two owned files only. Existing tabs must never be picked by position."""
    import comtypes.client

    uia = comtypes.client.GetModule("UIAutomationCore.dll")
    auto = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
    documents = []
    token = matrix.title.replace(" ", "")
    for value in ("First", "Second"):
        path = matrix.folder / (token + value + ".txt")
        path.write_text(value, encoding="utf-8")
        subprocess.Popen([Path(os.environ["WINDIR"]) / "System32/notepad.exe", path])
        hwnd = locate_owned(path.name)
        pid = window_pid(hwnd)
        documents.append((hwnd, pid, path))
        matrix.stack.callback(close_document, matrix, hwnd, pid, path)
        time.sleep(0.35)
    assert documents[0][:2] == documents[1][:2], "Notepad did not reuse its tabbed window"
    root = auto.ElementFromHandle(hwnd)

    def items(kind):
        condition = auto.CreatePropertyCondition(uia.UIA_ControlTypePropertyId, kind)
        result = root.FindAll(uia.TreeScope_Descendants, condition)
        return (result.GetElement(i) for i in range(result.Length))

    def tab(file):
        (match,) = [node for node in items(50019) if (node.CurrentName or "").startswith(file.name)]
        return match

    def active(file):
        if not verify_owned(hwnd, pid, file.name) or not tab(file).GetCurrentPropertyValue(
            uia.UIA_SelectionItemIsSelectedPropertyId
        ):
            return None
        (editor,) = [handle for handle, name in children(hwnd).items() if name.lower().startswith("richedit")]
        return editor if window_text(editor) == file.read_text(encoding="utf-8") else None

    first, second = (d[2] for d in documents)
    wait_for(lambda: active(second))
    app = matrix.computer.app(window_title=caption(hwnd))
    app.read(view="image")
    with matrix.cover(hwnd):
        for name, file in (("first", first), ("second", second)):
            label = tab(file).CurrentName
            matrix.call(
                name,
                lambda target=label: app.element(target).click(),
                lambda expected=file: wait_for(lambda: active(expected)),
            )
        editor = active(second)
        assert editor and user.SendMessageW(editor, 0xB0, 0, 0) != 6 << 16

        def select_all():
            if not verify_owned(hwnd, pid, second.name):
                return None
            matches = [
                n.CurrentName for n in items(50011) if not n.CurrentIsOffscreen and n.CurrentAcceleratorKey == "Ctrl+A"
            ]
            return matches[0] if len(matches) == 1 else None

        def selected():
            return user.SendMessageW(editor, 0xB0, 0, 0) == 6 << 16 and not select_all()

        menu = app.element([{"identifier": "Edit"}])
        matrix.call("menu", menu.click, lambda: wait_for(select_all))
        label = select_all()
        assert label
        # The inline command and its text child both expose the same Name.
        command = app.element([{"role": "menuItem", "name": label}])
        matrix.call("select-all", command.click, lambda: wait_for(selected))
        assert active(second) == editor
        # The menu bar retains local keyboard focus even after dismissal.
        # Explicitly address the current document for the caret operation.
        document = app.element([{"role": "document"}])
        matrix.call(
            "home",
            lambda: document.press_key("Home"),
            lambda: wait_for(lambda: user.SendMessageW(editor, 0xB0, 0, 0) == 0),
        )
        result = matrix.call("open-menu", menu.open_menu, lambda: wait_for(select_all))
        assert result.observation is not None and label in result.observation.text
        matrix.call("accelerator", lambda: app.press_key("ctrl+a"), lambda: wait_for(selected))
        assert active(second) == editor
        matrix.report["state"] = {"ownedTabs": 2, "active": "Second", "selected": [0, 6], "menuClosed": True}


def com_client(matrix):
    # pywin32 also supports an isolated pip --target in the test checkout.
    tools = Path(".build/parity-tooling/pywin32_system32").resolve()
    if tools.is_dir():
        matrix.stack.enter_context(os.add_dll_directory(str(tools)))
    import win32com.client

    return win32com.client


def dismiss_office_startup(hwnd, pid, token):
    """Close only the test window's activation wizard and its own application notice."""

    def office_dialog(handle):
        cls = ctypes.create_unicode_buffer(128)
        user.GetClassNameW(handle, cls, len(cls))
        return window_pid(handle) == pid and cls.value == "NUIDialog"

    for _ in range(2):
        if not verify_owned(hwnd, pid, token) or user.IsWindowEnabled(wt.HWND(hwnd)):
            return
        popup = user.GetLastActivePopup(hwnd)
        if not popup or popup == hwnd or not office_dialog(popup):
            return
        wizard = popup
        owner = user.GetWindow(popup, 4)
        if owner != hwnd:
            if not owner or caption(popup) not in ("Microsoft Word", "Microsoft Excel") or not office_dialog(owner):
                return
            wizard = owner
        if user.GetWindow(wizard, 4) != hwnd or caption(wizard) not in (
            "Microsoft Office 激活",
            "Microsoft Office 激活向导",
            "Microsoft Office Activation Wizard",
        ):
            return
        if not verify_owned(hwnd, pid, token) or user.GetLastActivePopup(hwnd) != popup:
            return
        assert user.PostMessageW(popup, 0x10, 0, 0)
        wait_for(lambda closed=popup: user.GetLastActivePopup(hwnd) != closed or user.IsWindowEnabled(wt.HWND(hwnd)))


def saved_office_values(path):
    """Read only the test document on disk, independently of the running editor."""
    import zipfile
    from xml.etree import ElementTree

    with zipfile.ZipFile(path) as package:
        def xml(name):
            return ElementTree.fromstring(package.read(name))

        def text(node):
            return "".join(part.text or "" for part in node.findall(".//{*}t"))

        if path.suffix == ".docx":
            return [text(node) for node in xml("word/document.xml").findall(".//{*}body/{*}p")]
        values = {}
        strings = []
        if "xl/sharedStrings.xml" in package.namelist():
            strings = [text(node) for node in xml("xl/sharedStrings.xml").findall("{*}si")]
        for cell in xml("xl/worksheets/sheet1.xml").findall(".//{*}c"):
            value = cell.findtext("{*}v")
            if cell.get("t") == "s":
                value = strings[int(value)]
            elif cell.get("t") == "inlineStr":
                value = text(cell)
            values[cell.get("r")] = value
        return [values.get("A1"), values.get("B1")]


def office(matrix):
    client = com_client(matrix)
    scenario = matrix.report["scenario"]
    name = scenario.removesuffix("-history").removesuffix("-save")
    progid = {
        "word": "Word.Application",
        "excel": "Excel.Application",
        "wps-text": "kwps.Application",
        "wps-cell": "ket.Application",
    }[name]
    sheet = name in ("excel", "wps-cell")
    application = client.DispatchEx(progid)
    documents = application.Workbooks if sheet else application.Documents
    assert documents.Count == 0, "COM server is already serving a document"
    microsoft = name in ("word", "excel")
    matrix.report["applicationVersion"] = str(application.Version)
    application.Visible = True
    document = documents.Add()
    token = matrix.title.replace(" ", "")
    hwnd = pid = None
    initialized = False

    def close_owned():
        import pywintypes

        identified = hwnd and verify_owned(hwnd, pid, token)
        if microsoft and identified and not initialized:
            dismiss_office_startup(hwnd, pid, token)
            if not verify_owned(hwnd, pid, token):
                return
            if not user.IsWindowEnabled(wt.HWND(hwnd)):
                raise RuntimeError("The Office test window has an unrecognized startup modal")
        try:
            document.Close(False)
        except pywintypes.com_error:
            # Expired Word can refuse even Document.Close. Only an
            # untouched, uniquely named disposable window can be closed.
            if not microsoft or initialized or not identified or not verify_owned(hwnd, pid, token):
                raise
            user.PostMessageW(hwnd, 0x10, 0, 0)
            wait_for(lambda: not verify_owned(hwnd, pid, token))
            return
        # WPS may reuse the user's shell even for DispatchEx.
        if microsoft and documents.Count == 0:
            application.Quit()

    matrix.stack.callback(close_owned)
    window = application.ActiveWindow
    window.Caption = token
    hwnd = locate_owned(token)
    pid = window_pid(hwnd)
    if microsoft:
        time.sleep(1.5)
        if not user.IsWindowEnabled(wt.HWND(hwnd)):
            matrix.report["blocked"] = "startup modal"
            raise RuntimeError("Office startup dialog blocked the new test document before editing")
    initialized = True
    if sheet:
        grid = document.Worksheets(1)
        grid.Range("B1").Value = "untouched"
        grid.Range("A1").Select()
    else:
        document.Content.Text = "original"
        document.Range(0, 8).Select()
    if scenario.endswith("-save"):
        path = matrix.folder / (token + (".xlsx" if sheet else ".docx"))
        assert not path.exists()
        document.SaveAs(str(path), 51 if sheet else 12)
        matrix.report["diskBefore"] = saved_office_values(path)
        assert matrix.report["diskBefore"] == ([None, "untouched"] if sheet else ["original"])
        if sheet:
            grid.Range("A1").Select()
        else:
            document.Range(0, 8).Select()
    arrange(hwnd)
    user.SetForegroundWindow(wt.HWND(hwnd))
    wait_for(lambda: desktop()[0] == hwnd)
    time.sleep(0.8)
    assert verify_owned(hwnd, pid, token)
    matrix.report["focusClass"] = children(hwnd).get(desktop()[1])
    # Avoid sentence-initial AutoCorrect. A lowercase initial is opt-in
    # formatting in WPS and also changes under real foreground typing.
    payload = "42测试"
    app = matrix.computer.app(window_title=caption(hwnd))
    app.read(view="image")

    def read():
        if sheet:
            result = [grid.Range("A1").Value, grid.Range("B1").Value]
        else:
            result = document.Content.Text
        matrix.report["state"] = result
        return result

    with matrix.cover(hwnd):
        matrix.call("read", lambda: app.read(view="image"), read=True)
        if sheet:
            matrix.call("edit", lambda: app.press_key("F2"))
            time.sleep(0.35)
            matrix.report["editingClasses"] = sorted(set(children(hwnd).values()))
            matrix.call("cell-text", lambda: app.type_text("test42"))
            matrix.call("commit", lambda: app.press_key("Return"))
            time.sleep(0.65)
            assert read() == ["test42", "untouched"]
        else:
            expected = payload
            matrix.call(
                "text", lambda: app.type_text(payload), lambda: wait_for(lambda: read().rstrip("\r") == expected)
            )
            matrix.report["literalFirstLine"] = read() == payload + "\r"
            matrix.call(
                "return", lambda: app.press_key("Return"), lambda: wait_for(lambda: read() == expected + "\r\r")
            )
            matrix.call(
                "append",
                lambda: app.type_text("附录Text"),
                lambda: wait_for(lambda: read() == expected + "\r附录Text\r"),
            )
        assert verify_owned(hwnd, pid, token)
        if scenario.endswith("-save"):
            from hashlib import sha256
            from zipfile import BadZipFile

            expected_file = ["test42", "untouched"] if sheet else [payload, "附录Text"]

            def persisted():
                try:
                    values = saved_office_values(path)
                except (OSError, BadZipFile):
                    return False
                matrix.report["diskAfter"] = values
                return values == expected_file

            matrix.call("save", lambda: app.press_key("ctrl+s"), lambda: wait_for(persisted))
            matrix.report["fileDigest"] = sha256(path.read_bytes()).hexdigest()
            return
        if not scenario.endswith("-history"):
            return
        before = read()
        # The document owns undo grouping. A text undo can remove more
        # than the last call. Require an earlier prefix or the initial text,
        # followed by an exact redo. The adjacent cell must never change.

        def matches_history(key, observed):
            if key == "ctrl+y":
                return observed == before
            if sheet:
                return observed == [None, "untouched"]
            return observed == "original\r" or (
                observed.endswith("\r") and len(observed) < len(before) and before.startswith(observed[:-1])
            )

        previous = before
        for key in ("ctrl+z", "ctrl+y"):
            matrix.call("unbound-" + key, lambda key=key: app.press_key(key))
            time.sleep(0.35)
            observed = read()
            matrix.report["cases"][-1].update(
                after=observed, effectObserved=observed != previous and matches_history(key, observed)
            )
            assert verify_owned(hwnd, pid, token) and (observed == previous or matches_history(key, observed))
            previous = observed
        assert observed == before
        # An application can preserve the keyboard HWND after deactivation
        # while its shortcut processing needs a live local focus. Check both
        # history transitions before exercising any explicit global control.
        assert all(item["effectObserved"] for item in matrix.report["cases"][-2:]), "directed undo/redo had no effect"

    # Isolate the agent's explicit decision from the covered measurements.
    # Only activate this single disposable document if the guard still owns
    # the foreground. Never type into a newly selected document or dialog.
    def owns_document():
        return documents.Count == 1 and token in application.ActiveWindow.Caption and verify_owned(hwnd, pid, token)

    assert owns_document() and desktop() == matrix.report["baseline"]
    user.SetForegroundWindow(wt.HWND(hwnd))
    wait_for(lambda: desktop()[0] == hwnd)
    history = matrix.report["globalControls"] = []
    for key in ("ctrl+z", "ctrl+y"):
        assert owns_document()
        foreground, focus, *_ = desktop()
        assert foreground == hwnd and focus and children(hwnd).get(focus) == matrix.report["focusClass"]
        assert matrix.report["focusClass"] and desktop()[:2] == [hwnd, focus]
        result = matrix.computer.press_key(key)
        (attempt,) = result.impact["attempts"]
        control = {"key": key, "status": result.status, "route": attempt["route"], "verified": False}
        history.append(control)
        assert attempt["route"] == "global_input" and attempt["actual"]["desktop_changes"]["global_input"] == "yes"
        try:
            wait_for(lambda key=key: matches_history(key, read()))
        finally:
            control.update(expected=before if key == "ctrl+y" else "previous edit", observed=matrix.report.get("state"))
        control["verified"] = True


def explorer_context_menu(matrix, hwnd, folder, ours):
    """Windows 11 Chinese shell. Exercise the visible popup, not its duplicate in the owner tree."""
    import re
    from io import BytesIO

    import comtypes.client
    from computer_use import ClickOption
    from PIL import Image

    uia = comtypes.client.GetModule("UIAutomationCore.dll")
    client = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
    computer = matrix.computer

    def windows():
        return computer.list_windows(app_name="explorer").windows

    def menu_point(name):
        # The same peer may appear under a second, smaller popup.
        # Only a window containing the actual command can supply the pixels.
        roots = []

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def collect(window, _):
            if user.GetWindow(window, 4) == hwnd and user.IsWindowVisible(window):
                roots.append(window)
            return True

        user.EnumWindows(collect, 0)
        condition = client.CreatePropertyCondition(uia.UIA_NamePropertyId, name)
        for root in roots:
            item = client.ElementFromHandle(root).FindFirst(uia.TreeScope_Descendants, condition)
            if not item or item.CurrentIsOffscreen or item.CurrentControlType != uia.UIA_MenuItemControlTypeId:
                continue
            box, frame = item.CurrentBoundingRectangle, wt.RECT()
            assert user.GetWindowRect(wt.HWND(root), ctypes.byref(frame))
            x, y = (box.left + box.right) // 2, (box.top + box.bottom) // 2
            if frame.left <= x < frame.right and frame.top <= y < frame.bottom:
                assert user.GetAncestor(user.WindowFromPoint(wt.POINT(x, y)), 2) == desktop()[0]
                return x - frame.left, y - frame.top
        return None

    def command(name):
        point = wait_for(lambda: menu_point(name))
        for entry in windows():
            if entry.app_id != main.app_id or entry.window_ref in seen:
                continue
            ref = entry.window_ref
            observed = app.read(view="both", window=ref)
            # A suffix match on "新建" would also select "撤消 新建".
            pattern = r"^\s*(\d+) 菜单\S* (?:\([^\n)]*\) )?" + re.escape(name) + r"(?:,|$)"
            match = re.search(pattern, observed.text, re.MULTILINE)
            if match and point[1] < Image.open(BytesIO(observed.screenshot)).height:
                assert ours() is not None
                matrix.report.setdefault("commands", []).append({"window": ref, "name": name, "point": point})
                return app.element(int(match[1]), window=ref), app.point(point, window=ref)
        raise AssertionError(f"popup command not observed: {name}")

    with matrix.cover(hwnd):
        before = windows()
        (main,) = (entry for entry in before if folder.name in (entry.title or ""))
        app = computer.app(main.app_id)
        seen = {entry.window_ref for entry in before}
        initial = set(folder.iterdir())
        app.read(view="image", window=main.window_ref)
        assert ours() is not None
        matrix.call("right", lambda: app.click(ClickOption(button="right"), at=(690, 385), window=main.window_ref))
        entry, point = command("新建")
        seen.update(row.window_ref for row in windows())
        action = matrix.report["scenario"]
        operations = {
            "explorer-menu-expand": lambda: entry.perform_action("ExpandCollapse.Expand"),
            "explorer-menu-open": entry.open_menu,
            "explorer-menu-click": entry.click,
            "explorer-menu-point": lambda: app.click(at=point),
        }
        matrix.call("new", operations[action])
        leaf, location = command("文本文档")
        matrix.call("create", (lambda: app.click(at=location)) if action == "explorer-menu-point" else leaf.click)
        (created,) = wait_for(lambda: set(folder.iterdir()) - initial)
        assert created.is_file() and created.suffix.lower() == ".txt" and set(folder.iterdir()) == initial | {created}
        matrix.report["created"] = created.name


def explorer(matrix):
    shell = com_client(matrix).Dispatch("Shell.Application")
    existing = {int(window.HWND) for window in shell.Windows()}
    token = matrix.title.replace(" ", "")
    folder = matrix.folder / token
    folder.mkdir()
    item = folder / "OriginalFolder"
    neighbor = folder / "NeighborFolder"
    renamed = folder / "RenamedFolder"
    item.mkdir()
    neighbor.mkdir()
    subprocess.Popen([Path(os.environ["WINDIR"]) / "explorer.exe", "/n," + str(folder)])
    hwnd = locate_owned(token)
    assert hwnd not in existing, "Explorer reused a pre-existing window"
    pid = window_pid(hwnd)

    def ours():
        for entry in shell.Windows():
            if int(entry.HWND) == hwnd and window_pid(hwnd) == pid:
                current = Path(entry.Document.Folder.Self.Path)
                if current in (folder, item, renamed):
                    return entry
        return None

    window = wait_for(ours)

    def close_test_window():
        if ours() is not None:
            window.Quit()

    matrix.stack.callback(close_test_window)
    arrange(hwnd)
    assert ours() is not None

    if matrix.report["scenario"].startswith("explorer-menu-"):
        return explorer_context_menu(matrix, hwnd, folder, ours)

    def selection():
        items = window.Document.SelectedItems()
        matrix.report["selection"] = [items.Item(i).Name for i in range(items.Count)]
        return matrix.report["selection"]

    def editor():
        candidates = [
            h
            for h, cls in children(hwnd).items()
            if cls.lower() == "edit" and window_text(h) in (item.name, renamed.name)
        ]
        if len(candidates) == 1:
            return candidates[0]
        return None

    if matrix.report["scenario"] in ("explorer-key", "explorer-key-element"):
        # First observe the list after it loses foreground focus. Selecting
        # through UIA must not prime the keyboard route with a mouse click.
        with matrix.cover(hwnd):
            app = matrix.computer.app(window_title=caption(hwnd))
            matrix.call("read", lambda: app.read(view="tree"), read=True)
            matrix.call(
                "select",
                lambda: app.element(item.name).perform_action("SelectionItem.AddToSelection"),
                lambda: wait_for(lambda: selection() == [item.name]),
            )
            assert editor() is None
            receiver = app.element(item.name) if matrix.report["scenario"] == "explorer-key-element" else app
            matrix.call("rename-key", lambda: receiver.press_key("F2"), lambda: wait_for(editor))
        return

    app = matrix.computer.app(window_title=caption(hwnd))
    app.read(view="image")
    matrix.report["focusClass"] = children(hwnd).get(desktop()[1])

    # Inspect the command flyout independently. WinUI can expose both
    # presentation and overflow peers for the same command.
    import comtypes.client as automation

    uia = automation.GetModule("UIAutomationCore.dll")
    client = automation.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
    root = client.ElementFromHandle(hwnd)
    properties = client.CreatePropertyCondition(uia.UIA_NamePropertyId, "属性\u200b\u200b")

    def flyout():
        nodes = root.FindAll(uia.TreeScope_Descendants, properties)
        return any(not nodes.GetElement(i).CurrentIsOffscreen for i in range(nodes.Length))

    def verify_rename():
        wait_for(lambda: renamed.is_dir() and neighbor.is_dir() and not item.exists())
        matrix.report["state"] = {"renamed": True, "neighbor": True}

    with matrix.cover(hwnd):
        matrix.call("read", lambda: app.read(view="tree"), read=True)
        original = app.element(item.name)
        matrix.call("select", original.click, lambda: wait_for(lambda: selection() == [item.name]))
        more = app.element([{"identifier": "MoreButton"}])
        assert not flyout()
        matrix.call("more", more.click, lambda: wait_for(flyout))
        popup = matrix.call("popup", lambda: app.read(view="tree"), read=True)
        assert "属性" in popup.text
        matrix.call("dismiss", more.click, lambda: wait_for(lambda: not flyout()))
        assert selection() == [item.name]
        # Exercise the command bar independently of the F2 scenario.
        command = app.element("重命名\u200b\u200b")
        matrix.call("edit", command.click, lambda: wait_for(editor))
        receiver = editor()
        matrix.call(
            "name", lambda: app.type_text(renamed.name), lambda: wait_for(lambda: window_text(receiver) == renamed.name)
        )
        assert ours() is not None and editor() == receiver
        matrix.call("commit", lambda: app.press_key("Return"), verify_rename)
        matrix.call("read-renamed", lambda: app.read(view="tree"), read=True)
        from computer_use import ClickOption

        matrix.call(
            "open",
            lambda: app.element(renamed.name).click(ClickOption(count=2)),
            lambda: wait_for(lambda: Path(window.Document.Folder.Self.Path) == renamed),
        )
        matrix.call(
            "back",
            app.element([{"identifier": "backButton"}]).click,
            lambda: wait_for(lambda: Path(window.Document.Folder.Self.Path) == folder),
        )
        assert sorted(f.name for f in folder.iterdir()) == sorted([renamed.name, neighbor.name])


if __name__ == "__main__":
    main(
        {
            "conhost": console_host,
            "conhost-paste": console_host,
            "packaged-catalogue": packaged_catalogue,
            "calculator-point": calculator_point,
            "explorer": explorer,
            "explorer-menu-expand": explorer,
            "explorer-menu-open": explorer,
            "explorer-menu-click": explorer,
            "explorer-menu-point": explorer,
            "explorer-key": explorer,
            "explorer-key-element": explorer,
            "native-menu": native_menu,
            "native-menu-no-map": native_menu,
            "native-menu-element-right": native_menu_element,
            "native-menu-first": native_menu_element,
            "native-menu-front-open": native_menu_element,
            "native-menu-front-click": native_menu_element,
            "reopen-tool": reopen_tool,
            "native-menu-pointer": native_menu,
            "native-menu-drag": native_menu,
            "disabled-editor": disabled_editor,
            "editor-no-screen-conversion": disabled_editor,
            "editor-no-window-map": disabled_editor,
            "notepad": text_editor,
            "notepad-save": text_editor,
            "notepad-menu-content": text_editor,
            "notepad-tabs": notepad_tabs,
            "notepadpp-cold": cold_editor,
            "vscode": text_editor,
            "word": office,
            "excel": office,
            "wps-text": office,
            "wps-cell": office,
            "wps-text-history": office,
            "wps-cell-history": office,
            "wps-text-save": office,
            "wps-cell-save": office,
        }
    )
