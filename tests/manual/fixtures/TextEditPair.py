# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Independent guest witness for macos_document_pair.py. No SDK calls or supplied destination IDs."""

import json
import select
import subprocess
import sys
import time
from contextlib import contextmanager
from itertools import pairwise
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import AppKit as A
import ApplicationServices as X
import Quartz as Q

BUNDLE = "com.apple.TextEdit"
CODES = (29, 18, 19, 20, 21, 23, 22, 26, 28, 25)


def emit(**fields):
    sys.stdout.write(json.dumps(fields) + "\n")
    sys.stdout.flush()


def spin(seconds):
    A.NSRunLoop.currentRunLoop().runUntilDate_(A.NSDate.dateWithTimeIntervalSinceNow_(seconds))


def until(query):
    deadline = time.monotonic() + 9
    while time.monotonic() < deadline:
        if result := query():
            return result
        spin(0.05)
    raise TimeoutError("TextEdit did not expose the two test documents")


def attr(element, name):
    if element is not None:
        error, value = X.AXUIElementCopyAttributeValue(element, "AX" + name, None)
        if not error:
            return value
    return None


def document(window):
    url = urlsplit(str(attr(window, "Document") or ""))
    return Path(unquote(url.path)).resolve() if url.scheme == "file" else None


def document_windows(root, paths):
    """Account for each document without mistaking a background AXDialog for one."""
    result = {}
    for window in attr(root, "Windows") or ():
        path = document(window)
        if path in paths and path not in result:
            result[path] = window
            continue
        if (path is None and attr(window, "Role") == "AXWindow" and attr(window, "Subrole") == "AXDialog"
                and not attr(window, "Modal") and not attr(window, "Sheets")):
            status, _ = X.AXUIElementCopyAttributeValue(window, "AXDocument", None)
            if status == X.kAXErrorNoValue and attr(root, "FocusedWindow") != window:
                continue
        # A missing URL on a regular window can mean an unsaved document.
        # Duplicates, provider failures and unrelated URLs remain unowned.
        return {}
    return result


@contextmanager
def launch(paths):
    workspace = A.NSWorkspace.sharedWorkspace()
    previous = {a.processIdentifier() for a in workspace.runningApplications()}
    config = A.NSWorkspaceOpenConfiguration.configuration()
    config.setCreatesNewApplicationInstance_(True)
    config.setAddsToRecentItems_(False)
    config.setArguments_(["-ApplePersistenceIgnoreState", "YES"])
    result = []
    workspace.openURLs_withApplicationAtURL_configuration_completionHandler_(
        [A.NSURL.fileURLWithPath_(str(p)) for p in reversed(paths)],
        workspace.URLForApplicationWithBundleIdentifier_(BUNDLE), config,
        lambda app, error: result.append((app, error)))
    app, error = until(lambda: result)[0]
    if error or not app or app.bundleIdentifier() != BUNDLE or app.processIdentifier() in previous:
        raise RuntimeError("Expected a new TextEdit process")
    root = X.AXUIElementCreateApplication(app.processIdentifier())

    def current():
        return document_windows(root, paths)

    try:
        windows = until(lambda: found if set(found := current()) == set(paths) else None)
        yield app, root, [windows[p] for p in paths]
    finally:
        # Never terminate a pre-existing process or one which has acquired another document.
        if not app.isTerminated():
            now = current()
            if not now or not set(now).issubset(paths):
                raise RuntimeError("Cannot confirm the fixture still owns the document windows")
            app.forceTerminate()
            until(app.isTerminated)


def editor(window):
    (area,) = [e for child in attr(window, "Children") if attr(child, "Role") == "AXScrollArea"
               for e in attr(child, "Contents") if attr(e, "Role") == "AXTextArea"]
    return area


def read(area):
    selection = X.AXValueGetValue(attr(area, "SelectedTextRange"), X.kAXValueCFRangeType, None)[1]
    return str(attr(area, "Value")), list(selection)


def visible(pid):
    return [r for r in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, 0)
            if r["kCGWindowOwnerPID"] == pid and not r["kCGWindowLayer"]]


def prepare(app, root, windows, paths, original):
    for window, point, size in zip(windows, [(40, 80), (144, 180)], [(960, 640), (640, 350)], strict=True):
        for name, kind, value in (("Size", X.kAXValueCGSizeType, size), ("Position", X.kAXValueCGPointType, point)):
            if X.AXUIElementSetAttributeValue(window, "AX" + name, X.AXValueCreate(kind, value)):
                raise RuntimeError("Cannot place the fixture windows")
    spin(0.25)
    a, b = map(editor, windows)
    X.AXUIElementPerformAction(windows[0], "AXRaise")
    X.AXUIElementSetAttributeValue(a, "AXFocused", True)
    until(lambda: app.isActive() and attr(root, "FocusedUIElement") == a)
    def named_pair():
        rows = visible(app.processIdentifier())
        if all(any(p.stem in r.get("kCGWindowName", "") for r in rows) for p in paths):
            return rows
        return None

    rows = until(named_pair)
    ids = [next(r["kCGWindowNumber"] for r in rows if p.stem in r.get("kCGWindowName", "")) for p in paths]
    top, bottom = [next(r["kCGWindowBounds"] for r in rows if r["kCGWindowNumber"] == i) for i in ids]
    for axis, span in (("X", "Width"), ("Y", "Height")):
        if not top[axis] <= bottom[axis] <= top[axis] + top[span] - bottom[span]:
            raise RuntimeError("B must be fully covered by A")
    if read(a) != ("", [0, 0]) or read(b) != (original, [0, 0]):
        raise RuntimeError("Unexpected initial text or selection")
    return a, b, ids


def inside_pair(app, root, windows, paths, areas):
    window = attr(root, "FocusedWindow")
    if window not in windows:
        return False
    index = windows.index(window)
    return (document(window) == paths[index] and attr(root, "FocusedUIElement") == areas[index]
            and app.isActive() and not app.isTerminated() and bool(attr(root, "Frontmost")))



def watch(app, root, windows, paths, a, b, ids, active):
    def state():
        return (bool(app.isActive()), attr(root, "FocusedWindow") == windows[0], attr(root, "FocusedUIElement") == a,
                [r["kCGWindowNumber"] for r in visible(app.processIdentifier())][:2] == ids)

    until(lambda: all(state()))
    emit(app=str(app.localizedName()), pid=app.processIdentifier(), title=paths[1].stem, peer=paths[0].stem)
    if sys.stdin.readline() != "arm\n" or not all(state()):
        raise RuntimeError("Lost A before the trial")
    generation = A.NSPasteboard.generalPasteboard().changeCount

    def pointer():
        return tuple(Q.CGEventGetLocation(Q.CGEventCreate(None)))

    initial_board, initial_pointer = generation(), pointer()
    board_changed = pointer_moved = False
    source = Q.CGEventSourceCreate(Q.kCGEventSourceStatePrivate)
    rng = Random(37)
    started = next_digit = time.monotonic()
    sent, times, samples, lost = "", [], [], 0
    changes = {"app": 0, "keyWindow": 0, "focus": 0, "order": 0}
    ready = False
    finish = None
    while finish is None or time.monotonic() < finish:
        if finish is None and select.select([sys.stdin], [], [], 0)[0]:
            if sys.stdin.readline() != "finish\n":
                return
            # Include the next few digits even after the SDK call has returned.
            finish = time.monotonic() + 0.35
        now = time.monotonic()
        if now - started > 35:
            raise TimeoutError("No completion signal")
        samples.append(now)
        current = state()
        lost += not all(current)
        for key, stable in zip(changes, current, strict=True):
            changes[key] += not stable
        board_changed |= generation() != initial_board
        pointer_moved |= pointer() != initial_pointer
        if active and now >= next_digit:
            # A transition to B is part of the tested failure. Never follow
            # focus to a third window, an unrelated editor or another app.
            if not inside_pair(app, root, windows, paths, (a, b)):
                raise RuntimeError("User witness left the disposable pair")
            digit = rng.randrange(10)
            pair = [Q.CGEventCreateKeyboardEvent(source, CODES[digit], down) for down in (True, False)]
            for event in pair:
                Q.CGEventSetFlags(event, 0)
            times.append(time.monotonic())
            for event in pair:
                Q.CGEventPost(Q.kCGHIDEventTap, event)
            sent += str(digit)
            next_digit = times[-1] + 0.077
        if not ready and (len(sent) >= 5 if active else now - started >= 0.42) and read(a)[0] == sent:
            emit(ready=True)
            ready = True
        spin(0.018)
    spin(0.25)
    if any(document(w) != p for w, p in zip(windows, paths, strict=True)):
        raise RuntimeError("A fixture document changed identity")
    user, user_range = read(a)
    target, target_range = read(b)
    gap = max(t - s for s, t in pairwise(samples))
    emit(sent=sent, digitStarts=times, lost=lost, samples=len(samples), maxGapMs=round(1000 * gap, 2),
         changes=changes, returned=all(state()), pointerMoved=pointer_moved, clipboardChanged=board_changed,
         user=user, userSelection=user_range, target=target, targetSelection=target_range,
         diskA=paths[0].read_bytes().decode(), diskB=paths[1].read_bytes().decode())


if __name__ == "__main__":
    mode, base = sys.argv[1:]
    if (mode not in ("active", "idle") or "VirtualMac" not in subprocess.check_output(["sysctl", "-n", "hw.model"], text=True)
            or not X.AXIsProcessTrusted()):
        raise RuntimeError("Use a disposable VirtualMac with Accessibility access")
    with TemporaryDirectory(prefix="w2-") as folder:
        files = [Path(folder).resolve() / f"{label}-{uuid4().hex}.txt" for label in ("A", "B")]
        files[0].write_bytes(b"")
        files[1].write_text(base)
        with launch(files) as (owner, application, pair_windows):
            watch(owner, application, pair_windows, files, *prepare(owner, application, pair_windows, files, base),
                  active=mode == "active")
