# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Running packaged apps should publish the Start menu name, not only the process name."""

import sys

import pytest
from computer_use import Computer

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows running application names")


def test_running_notepad_publishes_its_start_menu_name():
    """Notepad's window omitted the package ID, so list_apps kept the process name Notepad."""
    computer = Computer()
    try:
        computer.app("Notepad").read()
        apps = list(computer.list_apps())
        notepad = [app for app in apps if app.identifier and app.identifier.startswith("Microsoft.WindowsNotepad_")]
        assert len(notepad) == 1
        note = notepad[0]
        assert note.display_name != "Notepad"
        assert "Notepad" in note.aliases
        assert computer.list_windows(app_name="Notepad").windows
        assert computer.list_windows(app_name=note.display_name).windows
        assert computer.app("Notepad").read().text
        assert computer.app(note.display_name).read().text
    finally:
        computer.close()
