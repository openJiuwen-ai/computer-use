# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Selection regression on stock Inkscape. Use an isolated interactive Windows desktop.

The global positive controls run only on a new, owned document. A separate
process fully covers the canvas for every SDK action under test. Selection
must change both in the SDK image and on the subsequently uncovered screen.
"""

import ctypes
import ctypes.wintypes as wt
import hashlib
import io
import os
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from background_form_parity import wait_for
from PIL import Image, ImageChops, ImageGrab
from windows_background_click import GuiThread
from windows_background_matrix import bounds, caption, desktop, locate_window, main, stop_process, user, window_pid

SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="800" height="430" viewBox="0 0 800 430">
<rect x="138" y="145" width="140" height="110" fill="#d649a2"/>
<rect x="520" y="145" width="140" height="110" fill="#36aa79"/>
</svg>"""


def boxes(image):
    """Locate the two solid interiors independently in each delivered image."""
    result = []
    w, h = image.size
    roi = (round(w * 0.095), round(h * 0.29), round(w * 0.725), round(h * 0.73))
    for color in ((214, 73, 162), (54, 170, 121)):
        region = image.crop(roi)
        r, g, b = ImageChops.difference(region, Image.new("RGB", region.size, color)).split()
        mask = ImageChops.lighter(r, ImageChops.lighter(g, b)).point(lambda p: 255 if p <= 3 else 0)
        rect = mask.getbbox()
        if rect is None:
            return None
        width, height = rect[2] - rect[0], rect[3] - rect[1]
        if width < 48 or height < 38 or abs(width / height - 140 / 110) > 0.045:
            return None
        if mask.histogram()[-1] < width * height * 0.91:
            return None
        result.append(tuple(value + roi[i % 2] for i, value in enumerate(rect)))
    left, right = result
    if right[0] - left[2] > 94 and abs(right[3] - left[3]) <= 4:
        return result
    return None


def selection(image, rects):
    # Count only the dark selection handles outside the coloured objects.
    # A rubber band spanning the shape or two selected objects is ambiguous.
    counts = []
    for x, y, r, b in rects:
        assert x > 38 and y > 38 and r + 38 < image.width and b + 38 < image.height
        gray = image.convert("L")
        outer = gray.crop((x - 38, y - 38, r + 38, b + 38))
        inner = gray.crop((x - 3, y - 3, r + 3, b + 3))
        counts.append(sum(outer.histogram()[:150]) - sum(inner.histogram()[:150]))
    selected = counts.index(max(counts)) if min(counts) < 64 and max(counts) > 160 else None
    return {"dark": counts, "selected": selected}


def canvas(matrix):
    binary = Path(os.environ["ProgramFiles"]) / "Inkscape" / "bin" / "inkscape.exe"
    profile = matrix.folder / "profile"
    profile.mkdir()
    env = os.environ.copy()
    for var in (
        "INKSCAPE_PROFILE_DIR",
        "APPDATA",
        "LOCALAPPDATA",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
    ):
        env[var] = str(profile)
    config = subprocess.check_output([binary.with_suffix(".com"), "--user-data-directory"], env=env, timeout=20)
    assert profile.samefile(config.decode().strip())
    token = "CUACanvas" + uuid4().hex[:10]
    path = profile / (token + ".svg")
    path.write_text(SVG, encoding="utf-8")
    app_process = subprocess.Popen([binary, "--app-id-tag=" + token, path], env=env)
    matrix.stack.callback(stop_process, app_process)
    hwnd = wait_for(lambda: locate_window(lambda title: token in title), timeout=65)
    report = matrix.report
    tid = user.GetWindowThreadProcessId(wt.HWND(hwnd), None)
    report.update(pid=app_process.pid, hwnd=hwnd, applicationSHA256=hashlib.sha256(binary.read_bytes()).hexdigest())

    def owned():
        assert app_process.poll() is None and app_process.pid == window_pid(hwnd) and token in caption(hwnd)
        assert tid and user.GetWindowThreadProcessId(wt.HWND(hwnd), None) == tid

    def capture():
        owned()
        gui = GuiThread(size=ctypes.sizeof(GuiThread))
        assert user.GetGUIThreadInfo(tid, ctypes.byref(gui))
        return gui.capture or 0

    def front():
        owned()
        assert desktop()[0] == hwnd

    def screen():
        front()
        image = ImageGrab.grab(bbox=bounds(hwnd)).convert("RGB")
        front()
        return image

    def visible():
        image = screen()
        rects = boxes(image)
        if rects:
            return selection(image, rects)
        return None

    owned()
    user.ShowWindow(wt.HWND(hwnd), 9)
    assert user.SetWindowPos(wt.HWND(hwnd), 0, 245, 124, 1720, 1200, 0x40)
    user.SetForegroundWindow(wt.HWND(hwnd))
    wait_for(lambda: desktop()[0] == hwnd)
    time.sleep(2)
    original = desktop()[2:]
    try:
        front()
        matrix.computer.press_key("5")
        rects = wait_for(lambda: boxes(screen()), timeout=15)
        time.sleep(1)
        assert rects == boxes(screen())
        left, top = bounds(hwnd)[:2]

        def point(x, y):
            p = left + x, top + y
            front()
            assert user.GetAncestor(user.WindowFromPoint(wt.POINT(*p)), 2) == hwnd
            return p

        actions = {
            "click": ("click",),
            "drag": ("drag",),
            "mixed": ("click", "drag", "drag", "click", "held", "held"),
        }[report["scenario"]]
        first = int(actions[0] == "drag")
        # Exercise both actions on the foreground application before hiding it.
        for index in (1 - first, first, 1 - first):
            x, y, r, b = rects[index]
            if index == 1:
                matrix.computer.drag(point(x - 39, y - 35), point(r + 40, b + 34))
            else:
                matrix.computer.click(at=point((x + r) // 2, (y + b) // 2))
            time.sleep(0.64)
            sample = visible()
            report.setdefault("controls", []).append(sample)
            assert sample and sample["selected"] == index and not capture()
    finally:
        if desktop()[0] == hwnd and app_process.poll() is None and window_pid(hwnd) == app_process.pid:
            assert user.SetCursorPos(*original)

    app = matrix.computer.app(window_title=caption(hwnd))

    def observe(index):
        owned()
        data = app.read(view="image").screenshot
        owned()
        with Image.open(io.BytesIO(data)) as image:
            view = image.convert("RGB")
            (matrix.folder / f"frame{index:02d}.{image.format.lower()}").write_bytes(data)
        rects = boxes(view)
        assert rects
        report[f"covered{index}"] = selection(view, rects)
        return rects

    def execute(action, rect):
        x, y, r, b = rect
        if action == "click":
            return app.click(at=((x + r) // 2, (y + b) // 2))
        start, end = (x - 39, y - 35), (r + 40, b + 34)
        if action == "drag":
            return app.drag(start, end)
        gesture = app.begin_drag(start, timeout=15)
        assert capture() == hwnd
        gesture.move_to(end)
        assert capture() == hwnd
        return gesture.release()

    with matrix.cover(hwnd):
        current = observe(1)
        assert report["covered1"]["selected"] == 1 - first
        for i, action in enumerate(actions):
            goal = (first + i) % 2
            assert not capture()
            matrix.call(action, lambda action=action, rect=current[goal]: execute(action, rect))
            time.sleep(0.7)
            current = observe(i + 2)
            result = report[f"covered{i + 2}"]
            result.update(goal=goal, capture=capture())
            if result["selected"] != goal or result["capture"]:
                break
    # Stop foreground typing before revealing the original window. Never
    # reissue an action after an ambiguous dispatch or a failed comparison.
    owned()
    guard = report["baseline"][0]
    assert desktop()[0] == guard and matrix.title in caption(guard)
    user.ShowWindow(wt.HWND(guard), 0)
    user.SetForegroundWindow(wt.HWND(hwnd))
    wait_for(lambda: desktop()[0] == hwnd)
    time.sleep(0.5)
    report["revealed"] = visible()
    assert path.read_text(encoding="utf-8") == SVG
    assert not result["capture"] and not capture()
    assert result["selected"] == report["revealed"]["selected"] == goal
    assert len(report["cases"]) == len(actions)
    # A successful release must leave the first ordinary click usable.
    x, y, r, b = rects[1 - goal]
    target = point((x + r) // 2, (y + b) // 2)
    try:
        matrix.computer.click(at=target)
        time.sleep(0.65)
        report["nextUser"] = visible()
        assert report["nextUser"]["selected"] == 1 - goal and not capture()
    finally:
        if desktop()[0] == hwnd and tuple(desktop()[2:]) == target:
            assert user.SetCursorPos(*original)


if __name__ == "__main__":
    main({"click": canvas, "drag": canvas, "mixed": canvas})
