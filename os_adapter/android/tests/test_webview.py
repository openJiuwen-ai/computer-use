# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Regression against the public V3 WebView fixtures, on an isolated development emulator only.

Use fresh fixture installs and the Pixel 6 portrait profile (1080x2400, 420 dpi).
No benchmark task, initialization state or evaluator is used. The tests change the search field.
"""

import os
import shutil
import subprocess
import time
import uuid

import computer_use_android as android
import pytest

SERIAL = os.getenv("CUA_ANDROID_WEBVIEW_SERIAL")
PACKAGE = "com.killt.openfood"
pytestmark = pytest.mark.skipif(not SERIAL, reason="requires a dedicated WebView test emulator")


@pytest.fixture(name="adb_shell")
def adb_shell_fixture():
    assert SERIAL.startswith("emulator-")
    program = shutil.which("adb")
    if not program:
        pytest.fail("adb is required for the dedicated emulator")
    adb = [program, "-s", SERIAL, "shell"]
    assert subprocess.check_output(adb + ["getprop", "ro.kernel.qemu"], timeout=20).strip() == b"1"
    return adb


@pytest.fixture(name="food")
def food_fixture(adb_shell):
    subprocess.run(adb_shell + ["am", "force-stop", PACKAGE], check=True, timeout=20)
    with android.connect(SERIAL) as phone:
        yield phone.app(PACKAGE)


def test_webview_does_not_publish_rows_pinned_beyond_viewport(food):
    first = food.read(full=True)
    # Off-screen records are initially clamped just beyond the WebView's bottom.
    assert "View menu" not in first.text
    assert "Search Restaurant, cuisine, district" in food.read(full=True).text


def test_webview_editor_temporarily_leaves_tree_during_keyboard_resize(food):
    field = food.element([{"role": "textField"}], timeout_ms=5000)
    time.sleep(0.65)
    value = "test-" + uuid.uuid4().hex[:8]
    field.type_text(value, replace=True)
    # A search rerenders the results and can replace the DOM input. Read the new UI,
    # never repoint the previous element to the new field with the same hint.
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and value not in food.read().text:
        time.sleep(0.08)
    assert value in food.read().text
    current = food.element([{"role": "textField"}])
    assert current.read_text().text == value


def test_cold_webview_can_initialize_after_the_activity_is_visible(adb_shell):
    package = "com.killt.opennavigation"
    subprocess.run(adb_shell + ["am", "force-stop", package], check=True, timeout=20)
    with android.connect(SERIAL) as phone:
        result = phone.app(package).read()
        assert "Search OpenNavigation" in result.text
