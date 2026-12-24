# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Clicking an item in an open Win32 drop-down picks it the way a person does: committed and closed."""

import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "os_adapter/windows/.build/computer-use-driver.exe"
FIXTURE = Path(__file__).with_name("windows_fixtures") / "combo_commit.cs"
CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="Win32 ComboBox"),
    pytest.mark.skipif(not DRIVER.is_file() or not CSC.is_file(), reason="Windows driver or csc is unavailable"),
]


def state(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def ref(text, pattern):
    for line in text.splitlines():
        match = re.match(r"\s*(\d+) (.*)", line)
        if match and re.search(pattern, match[2].split(", Value:")[0]):
            return int(match[1])
    raise AssertionError(f"no {pattern!r} in:\n{text}")


def wait_state(path, accept, timeout=5.0):
    deadline = time.monotonic() + timeout
    current = state(path)
    while not (current and accept(current)) and time.monotonic() < deadline:
        time.sleep(0.1)
        current = state(path)
    return current


@pytest.fixture
def fixture(tmp_path):
    exe = tmp_path / "combo_commit.exe"
    subprocess.run(
        [str(CSC), "/nologo", "/target:winexe", f"/out:{exe}", "/r:System.Windows.Forms.dll", str(FIXTURE)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    processes = []

    def start(*mode):
        path = tmp_path / "state.json"
        processes.append(subprocess.Popen([str(exe), str(path), f"CUA drop-down {uuid.uuid4().hex[:8]}", *mode]))
        assert wait_state(path, lambda current: True, timeout=20), "fixture did not start"
        return path

    yield start
    for process in processes:
        process.kill()
        process.wait(timeout=10)


def pick(path, combo, item, opened, *, explicit_select=False):
    from computer_use import Computer

    with Computer() as computer:
        app = computer.app("combo_commit")
        app.element(ref(app.read(view="tree").text, combo)).click()
        assert wait_state(path, opened)
        element = app.element(ref(app.read(view="tree").text, item))
        if explicit_select:
            element.perform_action("SelectionItem.Select")
        else:
            element.click()


def test_clicking_open_drop_down_item_commits_and_closes_the_list(fixture):
    path = fixture()
    pick(path, r"Save as type", r"All Files \(\*\.\*\)", lambda current: current["dropped"])
    final = wait_state(path, lambda current: current["commits"] and not current["dropped"])
    assert final["selected"] == "All Files (*.*)"
    assert final["commits"] and not final["dropped"]


def test_picking_save_dialog_type_keeps_the_dialog_open(fixture):
    path = fixture("dialog")
    pick(path, r"collapsed\) (保存类型|Save as type):", r"No Extension", lambda current: current["dropped"])
    final = wait_state(path, lambda current: not current["dropped"])
    assert final == {"open": True, "saved": False, "selected": 2, "dropped": False}


def test_selecting_open_drop_down_item_explicitly_commits_and_closes_the_list(fixture):
    path = fixture("dialog")
    pick(
        path,
        r"collapsed\) (保存类型|Save as type):",
        r"No Extension",
        lambda current: current["dropped"],
        explicit_select=True,
    )
    final = wait_state(path, lambda current: not current["dropped"], timeout=2.0)
    assert final == {"open": True, "saved": False, "selected": 2, "dropped": False}
