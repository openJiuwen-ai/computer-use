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


def cold_editor(matrix):
    """Start the SDK only after the editor has lost its desktop focus."""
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
        exe = next(
            p
            for p in (
                Path(os.environ["LOCALAPPDATA"]) / "Programs/Microsoft VS Code/Code.exe",
                Path(os.environ["ProgramFiles"]) / "Microsoft VS Code/Code.exe",
            )
            if p.is_file()
        )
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
    arrange(hwnd)
    time.sleep(1.8 if code else 0.4)
    assert verify_owned(hwnd, pid, path.stem)
    assert desktop()[0] == hwnd, "owned document did not start in the test foreground"
    observed = children(hwnd)
    matrix.report.update(classes=sorted(set(observed.values())), focusClass=observed.get(desktop()[1]))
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

    with matrix.cover(hwnd):
        image = matrix.call("read", lambda: app.read(view="image"), read=True).screenshot
        if code:
            import io

            from PIL import Image

            width, height = Image.open(io.BytesIO(image)).size
            point = app.point((width * 61 // 100, height * 52 // 100))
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


def office(matrix):
    client = com_client(matrix)
    scenario = matrix.report["scenario"]
    name = scenario.removesuffix("-history")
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
        if not scenario.endswith("-history"):
            return
        before = read()
        # A missing accelerator is not a refusal. Record the document
        # independently of the dispatch receipt, including ignored keys.
        undo = [None, "untouched"] if sheet else payload + "\r\r"
        previous = before
        for key, expected in (("ctrl+z", undo), ("ctrl+y", before)):
            matrix.call("unbound-" + key, lambda key=key: app.press_key(key))
            time.sleep(0.35)
            observed = read()
            assert verify_owned(hwnd, pid, token) and observed in (before, undo)
            matrix.report["cases"][-1].update(
                after=observed, effectObserved=observed != previous and observed == expected
            )
            previous = observed
        assert observed == before

    # Isolate the agent's explicit decision from the covered measurements.
    # Only activate this single disposable document if the guard still owns
    # the foreground. Never type into a newly selected document or dialog.
    def owns_document():
        return documents.Count == 1 and token in application.ActiveWindow.Caption and verify_owned(hwnd, pid, token)

    assert owns_document() and desktop() == matrix.report["baseline"]
    user.SetForegroundWindow(wt.HWND(hwnd))
    wait_for(lambda: desktop()[0] == hwnd)
    history = matrix.report["globalControls"] = []
    for key, expected in (("ctrl+z", undo), ("ctrl+y", before)):
        assert owns_document()
        foreground, focus, *_ = desktop()
        assert foreground == hwnd and focus and children(hwnd).get(focus) == matrix.report["focusClass"]
        assert matrix.report["focusClass"] and desktop()[:2] == [hwnd, focus]
        result = matrix.computer.press_key(key)
        (attempt,) = result.impact["attempts"]
        assert attempt["route"] == "global_input" and attempt["actual"]["desktop_changes"]["global_input"] == "yes"
        wait_for(lambda expected=expected: read() == expected)
        history.append({"key": key, "status": result.status, "route": attempt["route"], "verified": True})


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
    app = matrix.computer.app(window_title=caption(hwnd))
    app.read(view="image")
    matrix.report["focusClass"] = children(hwnd).get(desktop()[1])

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
        # The Explorer command bar exposes Invoke. It does not advertise
        # F2 via AcceleratorKey and can ignore an addressed F2 even when
        # its list selection is correct. Choose the public command directly.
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
            "explorer": explorer,
            "notepad": text_editor,
            "notepad-tabs": notepad_tabs,
            "notepadpp-cold": cold_editor,
            "vscode": text_editor,
            "word": office,
            "excel": office,
            "wps-text": office,
            "wps-cell": office,
            "wps-text-history": office,
            "wps-cell-history": office,
        }
    )
