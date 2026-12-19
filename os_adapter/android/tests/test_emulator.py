# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Set CUA_ANDROID_TEST_SERIAL to a disposable emulator. Only the synthetic fixture is reset."""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import computer_use_android as android
import pytest
from computer_use import ComputerUseError
from computer_use.mobile.session import phone_controller, run_on_phone
from computer_use_android.build import build_apk
from computer_use_android.device import cache_dir

SERIAL = os.getenv("CUA_ANDROID_TEST_SERIAL")
SECOND_SERIAL = os.getenv("CUA_ANDROID_SECOND_SERIAL")
PACKAGE = "org.openjiuwen.androidfixture"
pytestmark = pytest.mark.skipif(not SERIAL, reason="no dedicated Android test device")


def adb(*args, serial=SERIAL):
    program = shutil.which("adb")
    if not program:
        pytest.fail("adb is required for the dedicated emulator")
    return subprocess.check_output([program, "-s", serial, *args], timeout=40).decode().strip()


def state(serial=SERIAL):
    return json.loads(adb("exec-out", "run-as", PACKAGE, "cat", "files/state", serial=serial))


def wait_for(probe, seconds=4):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        value = probe()
        if value:
            return value
        time.sleep(0.06)
    raise AssertionError("The expected Android UI effect did not arrive")


@pytest.fixture(scope="module", autouse=True)
def fixture_apk():
    assert SERIAL.startswith("emulator-") and adb("shell", "getprop", "ro.kernel.qemu") == "1"
    apk = build_apk(cache_dir(), Path(__file__).resolve().parent / "fixture")
    assert "Success" in adb("install", "-r", "-t", str(apk))
    try:
        yield
    finally:
        adb("uninstall", PACKAGE)


@pytest.fixture(name="forms")
def forms_fixture():
    adb("shell", "am", "force-stop", PACKAGE)
    with android.connect(SERIAL) as phone:
        yield phone, phone.app(PACKAGE)


def test_cold_launch_non_default_launcher_category(forms):
    phone, app = forms
    # MAIN/LAUNCHER without CATEGORY_DEFAULT is an ordinary launchable Android app.
    assert "First" in app.read().text
    assert PACKAGE in phone.read(view="tree").text
    assert state()["saved"] == 0


@pytest.mark.skipif(not SECOND_SERIAL, reason="requires a second disposable emulator")
def test_two_devices_reject_each_others_targets_and_keep_independent_state(forms):
    first, app = forms
    assert SECOND_SERIAL != SERIAL and SECOND_SERIAL.startswith("emulator-")
    assert adb("shell", "getprop", "ro.kernel.qemu", serial=SECOND_SERIAL) == "1"
    apk = build_apk(cache_dir(), Path(__file__).resolve().parent / "fixture")
    assert "Success" in adb("install", "-t", str(apk), serial=SECOND_SERIAL)
    try:
        with android.connect(SECOND_SERIAL) as second:
            other = second.app(PACKAGE)
            app.element("First").type_text("left", replace=True)
            other.element("First").type_text("right", replace=True)
            save = app.element("Save once")
            first.read(view="image")
            for foreign in (save, first.point((50, 50))):
                with pytest.raises(ComputerUseError) as error:
                    second.click(target=foreign)
                assert error.value.code == "stale_target"
                with pytest.raises(ComputerUseError) as error:
                    second.gesture(foreign).perform()
                assert error.value.code == "stale_target" and error.value.effect == "none"
            with pytest.raises(ComputerUseError, match="already in use"):
                android.connect(SERIAL)
            other.element("Save once").click()
            wait_for(lambda: state(SECOND_SERIAL)["saved"] == 1)
            assert state()["saved"] == 0
            assert state()["a"] == "left" and state(SECOND_SERIAL)["a"] == "right"
        save.click()
        wait_for(lambda: state()["saved"] == 1)
        assert state(SECOND_SERIAL)["saved"] == 1
    finally:
        adb("uninstall", PACKAGE, serial=SECOND_SERIAL)


def test_worker_exit_leaves_no_device_forward():
    def forwards():
        return {s for s in adb("forward", "--list").splitlines() if s.startswith(SERIAL + " ")}

    initial = forwards()
    code = (
        "import os,sys,computer_use_android as android;"
        "phone=android.connect(sys.argv[1]);phone.read(view='tree');os._exit(0)"
    )
    subprocess.run([sys.executable, "-c", code, SERIAL], timeout=55, check=True)
    assert forwards() == initial
    with android.connect(SERIAL) as phone:
        assert phone.read(view="tree").text


def test_edits_and_selection_follow_the_bound_view(forms):
    _, app = forms
    a, b = app.element("First"), app.element("Second")
    a.type_text("abcde", replace=True)
    b.type_text("🐼中文")
    app.element("Select part").click()
    a.type_text("XY")
    a.type_text("!")
    wait_for(lambda: state()["a"] == "aXY!de")
    assert state()["b"] == "🐼中文"
    app.element("Move first").click()
    a.type_text("rotated", replace=True)
    assert state()["a"] == "rotated" and state()["b"] == "🐼中文"


def test_wrong_recipient_and_old_instance_do_not_receive_input(forms):
    _, app = forms
    original = app.element("First")
    with pytest.raises(ComputerUseError) as result:
        app.element("Redirect").type_text("wrong recipient", replace=True)
    assert result.value.effect == "partial"
    assert state()["b"] == state()["redirect"] == ""
    app.type_text("current")
    assert state()["b"] == "current"
    adb("shell", "am", "force-stop", PACKAGE)
    with pytest.raises(ComputerUseError) as stale:
        original.type_text("old")
    assert stale.value.code == "stale_target"
    app.read()
    assert not state()["a"]


def test_dialog_and_app_transition_keep_the_effect(forms):
    phone, app = forms
    save = app.element("Save once")
    save.click()
    app.element("Show dialog").click()
    wait_for(lambda: "Modal active" in phone.read(view="tree").text)
    with pytest.raises(ComputerUseError):
        save.click()
    assert state()["saved"] == 1
    app.element([{"role": "button", "identifier": "android:id/button1"}]).click()
    result = app.element("Open settings").click()
    assert result.status == "dispatched"
    wait_for(lambda: "com.android.settings" in phone.read(view="tree").text)
    app.read()
    assert state()["saved"] == 1 and state()["canceled"] == 0


def test_webview_input_and_click(forms):
    _, app = forms
    app.element("Web form").click()
    app.element("First web", timeout_ms=5000).type_text("上海 café", replace=True)
    app.element("Second web").type_text("second", replace=True)
    app.element("Submit web").click()
    wait_for(lambda: state()["html"] == "上海 café|second")


def test_webview_keyboard_can_scroll_the_original_receiver(forms):
    _, app = forms
    app.element("Edge form").click()
    editor = app.element("Edge input", timeout_ms=5000)
    assert "Offscreen action" not in app.read(full=True).text
    editor.type_text("One entry", replace=True)
    wait_for(lambda: state()["html"] == "One entry")
    assert "One entry" in editor.read_text().text


def test_webview_untargeted_input_follows_inner_editor(forms):
    phone, app = forms
    app.element("Web form").click()
    app.element("Second web", timeout_ms=5000).click()
    app.type_text("world")
    phone.type_text("🐼")
    app.element("First web").click()
    app.type_text("你好")
    app.element("Submit web").click()
    wait_for(lambda: state()["html"] == "你好|world🐼")


def save_point(read):
    save = next(line for line in read.text.splitlines() if "Save once" in line)
    x, y, w, h = map(int, re.search(r"\((\d+), (\d+), (\d+), (\d+)\)$", save).groups())
    return x + w // 2, y + h // 2


def test_real_image_point_scroll_and_drag(forms):
    phone, app = forms
    app.click(at=save_point(app.read(view="both", full=True)))
    assert state()["saved"] == 1
    phone.scroll("down", at=(450, 1900), pages=0.5)
    wait_for(lambda: "First" not in app.read().text)
    # A controlled scroll moves by about half a screen. A fling keeps
    # moving well beyond the requested end, sometimes hiding another 8 rows.
    time.sleep(0.48)
    assert "Line 0'" in app.read().text
    app.read(view="image")
    app.drag((460, 350), (460, 1500))
    wait_for(lambda: "First" in app.read().text)
    assert state()["saved"] == 1 and state()["canceled"] == 0


def test_launch_returns_content_in_window_coordinates(forms):
    _, app = forms
    first = app.read(full=True)
    row = next(line for line in first.text.splitlines() if "'First'" in line)
    time.sleep(0.40)
    later = next(line for line in app.read(full=True).text.splitlines() if "'First'" in line)
    assert row == later


def test_launch_transition_does_not_publish_translated_pixels(forms):
    _, app = forms
    setting = "transition_animation_scale"
    before = adb("shell", "settings", "get", "global", setting)
    try:
        adb("shell", "settings", "put", "global", setting, "2.5")
        for _ in range(2):
            adb("shell", "am", "force-stop", PACKAGE)
            first = app.read(view="both", full=True)
            point = save_point(first)
            tap = app.gesture(point)
            time.sleep(0.85)
            later = app.read(view="both", full=True)
            assert point == save_point(later)
            tap.perform()
            assert state()["saved"] == 1
    finally:
        if before == "null":
            adb("shell", "settings", "delete", "global", setting)
        else:
            adb("shell", "settings", "put", "global", setting, before)


def test_independent_contact_timing_and_balanced_lifts(forms):
    _, app = forms
    app.element("Touch lab").click()
    app.read(view="image")
    g = app.gesture((220, 400)).hold(0.12).move_to((840, 400), duration=0.18).move_to((840, 740), duration=0.2)
    g.finger(1).hold(0.06).down((290, 680)).move_to((560, 610), duration=0.18).up()
    result = g.hold(0.12).perform()
    info = state()
    assert info["peak"] == 2 and info["downs"] == info["ups"] == 2 and info["active"] == 0
    assert info["turn"] and (info["lastX"], info["lastY"]) == (840, 740)
    assert 575 <= info["duration"] <= 740 and 135 <= info["together"] <= 240
    assert 560 <= info["wall"] <= 745 and 120 <= info["overlap"] <= 245
    assert "Lifted 2" in result.observation.text


def test_preflight_whole_path_and_repeated_taps(forms):
    phone, app = forms
    app.element("Touch lab").click()
    with pytest.raises(ComputerUseError) as failure:
        phone.gesture((510, 400)).hold(0.12).move_to((9100, 420)).perform()
    assert failure.value.effect == "none" and state()["downs"] == 0
    app.gesture(app.element("Touch pad")).up().hold(0.08).down(app.element("Touch pad")).hold(0.65).perform()
    info = state()
    assert info["downs"] == info["ups"] == 2 and info["peak"] == 1 and info["active"] == 0
    assert 600 <= info["duration"] <= 780


def test_child_scroll_respects_short_viewport_and_stops(forms):
    _, app = forms
    app.element("Touch lab").click()
    action = app.element("Item 2").scroll("down", pages=0.5)
    y = state()["offset"]
    assert 210 < y < 350 and "Item 7" in action.observation.text
    time.sleep(0.32)
    assert abs(state()["offset"] - y) < 4


@pytest.fixture(name="scroll_lab", params=["normal", "stalled"])
def scroll_lab_fixture(request, tmp_path):
    apk = None
    if request.param == "stalled":
        # A busy device may miss the last few MOVE samples. Inject a stall
        # per stroke in a private copy of the test instrumentation.
        native = shutil.copytree(Path(android.__file__).with_name("native"), tmp_path / "native")
        driver = native / "Driver.java"
        code = driver.read_text()
        signature = "void awaitTouch(int delay) throws Exception {"
        assert code.count(signature) == 1
        driver.write_text(
            code.replace(
                signature,
                f"""private int waits;
    {signature}
        if (delay <= 0) waits = 0;
        else if (++waits == 6) SystemClock.sleep(69);""",
            )
        )
        apk = build_apk(cache_dir(), native)
    adb("shell", "am", "force-stop", PACKAGE)
    with android.connect(SERIAL, apk=apk) as phone:
        yield phone.app(PACKAGE)


def test_same_trajectory_with_or_without_a_stationary_lift(scroll_lab):
    app = scroll_lab
    app.element("Touch lab").click()
    distances = []
    for stop in (False, True):
        app.read(view="image")
        initial = state()["offset"]
        g = app.gesture((450, 1450)).move_to((450, 1230), duration=0.11)
        if stop:
            g.hold(0.14)
        result = g.perform()
        position = state()["offset"]
        assert "Item " in result.observation.text
        time.sleep(0.45)
        assert abs(state()["offset"] - position) < 4
        distances.append(position - initial)
    fling, controlled = distances
    assert 145 <= controlled <= 250 and fling > controlled + 100
    # Even with a stall the last MOVE before a hold must not cause
    # Android's resampler to keep a predicted endpoint past the vertex.
    app.read(view="image")
    app.gesture((220, 400)).move_to((440, 400), duration=0.11).hold(0.14).perform()
    data = state()
    assert (data["lastX"], data["lastY"]) == (440, 400)


def test_wheel_scroll_from_value_field_uses_its_container_and_returns_final_selection(forms):
    _, app = forms
    app.element("Touch lab").click()
    field = app.element([{"role": "textField"}])
    result = field.scroll("down", pages=0.33)
    assert state()["selection"] == 26 and state()["offset"] == 0
    assert "textField clickable '26'" in result.observation.text
    time.sleep(0.65)
    assert state()["selection"] == 26
    result = field.scroll("up", pages=0.33)
    assert state()["selection"] == 25 and "textField clickable '25'" in result.observation.text


def test_keyboard_transition_invalidates_pixels_only(forms):
    _, app = forms
    before = adb("shell", "settings", "get", "secure", "show_ime_with_hard_keyboard")
    try:
        adb("shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "1")
        app.read(view="image")
        old = app.gesture((520, 530))
        editor = app.element("First")
        editor.click()
        wait_for(lambda: "mInputShown=true" in adb("shell", "dumpsys", "input_method"))
        with pytest.raises(ComputerUseError) as error:
            old.perform()
        assert error.value.code == "stale_target" and error.value.effect == "none"
        editor.type_text("Apple", replace=True)
        assert state()["a"] == "Apple" and state()["saved"] == 0
    finally:
        if before == "null":
            adb("shell", "settings", "delete", "secure", "show_ime_with_hard_keyboard")
        else:
            adb("shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", before)


def test_density_change_invalidates_pixels_in_same_window(forms):
    _, app = forms
    densities = re.findall(r"density: (\d+)", adb("shell", "wm", "density"))
    size = adb("shell", "wm", "size")
    save = app.element("Save once")
    old = save_point(app.read(view="both", full=True))
    gesture = app.gesture(old)
    try:
        adb("shell", "wm", "density", str(int(densities[-1]) + 32))
        wait_for(lambda: save_point(app.read(full=True)) != old)
        assert adb("shell", "wm", "size") == size
        with pytest.raises(ComputerUseError) as error:
            gesture.perform()
        assert error.value.code == "stale_target" and error.value.effect == "none"
        assert state()["saved"] == 0
        app.gesture(save).perform()
        wait_for(lambda: state()["saved"] == 1)
    finally:
        adb("shell", "wm", "density", densities[-1] if len(densities) > 1 else "reset")


def test_partial_window_report_is_not_a_conflicting_viewport(forms, monkeypatch):
    from computer_use_android.images import Images

    _, app = forms
    original = Images.logical
    viewport = "1 1 10 10"

    def reduced(self, binding, points):
        constraints, mapped = original(self, binding, points)
        prefix, separator, _ = constraints["captureGeometry"].rpartition("/app")
        assert separator
        constraints["captureGeometry"] = prefix + separator + viewport
        return constraints, mapped

    monkeypatch.setattr(Images, "logical", reduced)
    point = save_point(app.read(view="both", full=True))
    with pytest.raises(ComputerUseError) as caught:
        app.gesture(point).perform()
    assert caught.value.code == "stale_target" and caught.value.effect == "none"
    assert state()["saved"] == 0
    # A visible root may have no corresponding entry in getWindows() yet.
    # The display, orientation, IME and window identity still agree.
    viewport = ""
    app.gesture(point).perform()
    wait_for(lambda: state()["saved"] == 1)


def test_record_identity_applies_to_descendants_and_allows_changed_label(forms):
    _, app = forms
    app.element("Touch lab").click()
    action = app.element("Row action")
    action.click()
    assert action.read_text().text == "Renamed"
    assert state()["saved"] == 1
    app.element("Reuse holder").click()
    with pytest.raises(ComputerUseError) as caught:
        app.gesture(action).perform()
    assert caught.value.code == "stale_target" and caught.value.effect == "none"
    assert state()["saved"] == 1
    app.gesture(app.element("Renamed")).perform()
    assert state()["saved"] == 2


def test_later_press_does_not_act_on_a_recycled_item(forms):
    _, app = forms
    app.element("Touch lab").click()
    change, row = app.element("Reuse holder"), app.element("Row action")
    with pytest.raises(ComputerUseError) as error:
        app.gesture(change).up().hold(0.40).down(row).perform()
    assert error.value.code == "stale_target" and error.value.effect == "partial"
    assert state()["saved"] == 0
    # A fresh reference to the new record is valid, and changing one's
    # own button label between two presses is allowed.
    fresh = app.element("Row action")
    app.gesture(fresh).up().hold(0.30).down(fresh).perform()
    wait_for(lambda: state()["saved"] == 2)


def test_later_press_follows_a_moved_editor(forms):
    _, app = forms
    first = app.element("First")
    app.gesture(app.element("Move first")).up().hold(0.40).down(first).perform()
    app.type_text("here")
    wait_for(lambda: state()["a"] == "here")
    assert state()["b"] == ""


def awake():
    # The remainder of dumpsys includes historical acquisition/release records.
    active = adb("shell", "dumpsys", "power").split("Wake Locks:", 1)[1].split("\n\n", 1)[0]
    return "ComputerUse:Foreground" in active


def test_screen_light_is_scoped_to_agent_and_respects_explicit_sleep(forms):
    from computer_use.session.operations import application_activity_scope

    phone, app = forms
    port = phone_controller(phone).port
    token = application_activity_scope.set("testing")
    try:
        app.read()
        assert awake()
        run_on_phone(phone, lambda: port.end_activity_scope("someone else"))
        assert awake()
        run_on_phone(phone, lambda: port.end_activity_scope("testing"))
        assert not awake()
        app.read()
        assert awake()
        android.show_home_screen(phone)
        adb("shell", "input", "keyevent", "KEYCODE_SLEEP")
        wait_for(lambda: "mWakefulness=Asleep" in adb("shell", "dumpsys", "power"))
        with pytest.raises(ComputerUseError) as error:
            app.read()
        assert error.value.effect == "none"
        assert "mWakefulness=Asleep" in adb("shell", "dumpsys", "power")
    finally:
        application_activity_scope.reset(token)
        adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
        adb("shell", "wm", "dismiss-keyguard")


def test_disconnect_during_long_press_sends_cancel_and_releases_power():
    adb("shell", "am", "force-stop", PACKAGE)
    worker = """
import sys
import computer_use_android as android
from computer_use.session.operations import application_activity_scope
application_activity_scope.set("worker")
with android.connect(sys.argv[1]) as p:
    p.app(sys.argv[2]).element("Touch lab").click()
    print("ready", flush=True)
    p.gesture((300, 400)).hold(6).perform()
"""
    proc = subprocess.Popen([sys.executable, "-c", worker, SERIAL, PACKAGE], stdout=subprocess.PIPE)
    try:
        assert proc.stdout.readline() == b"ready\n"
        wait_for(lambda: state()["active"] == 1)
    finally:
        proc.terminate()
        proc.wait(5)
    wait_for(lambda: state()["canceled"] == 1, 2)
    assert state()["active"] == 0 and state()["ups"] == 0
    wait_for(lambda: not awake())


def test_point_scroll_respects_embedded_list_extent(forms):
    phone, app = forms
    app.element("Touch lab").click()
    phone.scroll("down", at=(450, 1450), pages=0.35)
    app.read()
    assert 130 < state()["offset"] < 255
