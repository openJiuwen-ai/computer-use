# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Opt in only with a dedicated, disposable local HarmonyOS emulator and the unsigned test HAP."""

import asyncio
import base64
import io
import logging
import os
import re
import shutil
import struct
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
from computer_use import ClickOption, ComputerUseError
from computer_use.devices import harmony_phone as harmony
from computer_use.mobile.session import phone_controller
from PIL import Image

BUNDLE = "org.openjiuwen.harmonyfixture"
SERIAL = os.environ.get("CUA_HARMONYOS_TEST_SERIAL")
PEER = os.environ.get("CUA_HARMONYOS_TEST_PEER_SERIAL")
HAP = os.environ.get("CUA_HARMONYOS_TEST_HAP")
pytestmark = pytest.mark.skipif(not (SERIAL and HAP), reason="no dedicated HarmonyOS emulator and fixture")


def hdc(*args, serial=SERIAL):
    program = shutil.which("hdc")
    if not program:
        pytest.fail("hdc is required for the dedicated emulator")
    return subprocess.check_output([program, "-t", serial, *args], timeout=40).decode().strip()


def wait_text(app, expected):
    deadline = time.monotonic() + 5
    while True:
        text = app.read(full=True).text
        if expected in text:
            return text
        assert time.monotonic() < deadline, text
        time.sleep(0.08)


@contextmanager
def installed(serial):
    assert re.fullmatch(r"127\.0\.0\.1:\d+", serial)
    assert hdc("shell", "param get const.product.model", serial=serial) == "emulator"
    assert Path(HAP).is_file()
    assert BUNDLE not in hdc("shell", "bm dump -a", serial=serial)
    assert "install bundle successfully" in hdc("install", HAP, serial=serial).lower()
    try:
        yield
    finally:
        assert "uninstall bundle successfully" in hdc("uninstall", BUNDLE, serial=serial).lower()


@pytest.fixture(scope="module", autouse=True)
def fixture_hap():
    with installed(SERIAL):
        yield


@pytest.fixture(name="form")
def form_fixture():
    hdc("shell", f"aa force-stop {BUNDLE}")
    with harmony.connect(SERIAL) as phone:
        app = phone.app(BUNDLE)
        # Immediately after a landscape run the first layout may still
        # have the outgoing orientation, even though its top labels exist.
        assert "Saved 0" in wait_text(app, "gestureArea")
        yield phone, app


def center(tree, identifier):
    line = next(line for line in tree.splitlines() if repr(identifier) in line)
    x, y, w, h = map(int, re.search(r"\((\d+), (\d+), (\d+), (\d+)\)$", line).groups())
    return x + w // 2, y + h // 2


def test_read_pixels_does_not_trigger_the_foreground_screenshot_listener(form):
    phone, app = form
    initial = app.read(view="both", full=True)
    assert "Shots 0" in initial.text
    with Image.open(io.BytesIO(initial.screenshot)) as image:
        x, y = center(initial.text, "gestureArea")
        color = image.convert("RGB").getpixel((x, y + 60))
        assert all(abs(a - b) <= 3 for a, b in zip(color, (221, 231, 241), strict=True))
    assert phone.read(view="image").screenshot
    time.sleep(0.3)
    assert "Shots 0" in app.read(view="tree").text


def test_directory_observation_pixels_and_effect(form):
    phone, app = form
    entry = next(entry for entry in phone.list_apps() if entry.identifier == BUNDLE)
    assert entry.is_running and entry.display_name == "Agent test form"
    assert "Saved 0" in phone.app(entry.display_name).read().text
    result = app.read(view="both", full=True)
    assert result.screenshot and "Save" in result.text
    point = app.point(center(result.text, "save"))
    app.click(at=point)
    wait_text(app, "Saved 1")
    app.element("Save").click()
    wait_text(app, "Saved 2")


def test_mcp_delivered_point_and_text_in_separate_agent_calls():
    pytest.importorskip("mcp")
    from computer_use_agent.config import AgentConfig
    from computer_use_agent.connection import McpConnection

    hdc("shell", f"aa force-stop {BUNDLE}")

    async def exercise():
        client = McpConnection(AgentConfig().mcp_config())

        async def call(code):
            response = await client.call("computer_use", {"title": "HarmonyOS form", "code": code})
            assert not response.isError, response.content
            text = "\n".join(block.text for block in response.content if block.type == "text")
            images = [base64.b64decode(block.data) for block in response.content if block.type == "image"]
            return text, images

        try:
            text, (png,) = await call(
                "from computer_use.devices import harmony_phone as harmony\n"
                f"phone=harmony.connect({SERIAL!r},hdc={shutil.which('hdc')!r})\n"
                f"form=phone.app({BUNDLE!r})\n"
                'form.read(view="both", full=True)'
            )
            assert "Saved 0" in text
            width, height = struct.unpack(">II", png[16:24])
            device_w, device_h = map(int, re.search(r"(\d+)x(\d+) device pixels", text).groups())
            x, y = center(text, "save")
            point = round(x * width / device_w), round(y * height / device_h)
            await call(f"p=form.point({point!r})\nform.click(at=p)")
            # A touch plan can use both an element and a delivered image
            # pixel. Construct it across MCP turns without holding a finger.
            x, y = center(text, "gestureArea")
            end = round((x + 145) * width / device_w), round(y * height / device_h)
            await call(f'g=form.gesture(form.element("gestureArea"))\ng.move_to({end!r},duration=.24)')
            before, _ = await call('form.read(view="tree")')
            assert "No motion" in before
            after, _ = await call("g.hold(.12).perform()")
            assert "Rightward" in after and "Touches 1 Active 0" in after
            await call('first=form.element("first")\nfirst.type_text("鸿蒙 MCP 123", replace=True)')
            text, _ = await call('print(first.read_text().text, form.element("second").read_text().text)\nform.read()')
            assert "Saved 1" in text and "鸿蒙 MCP 123 Beta" in text
            await call("phone.close()")
        finally:
            await client.close()

    asyncio.run(exercise())


@pytest.mark.skipif(not PEER, reason="no second dedicated emulator")
def test_simultaneous_devices_with_the_same_app_keep_independent_targets(form):
    phone, app = form
    assert PEER != SERIAL
    with installed(PEER), harmony.connect(PEER) as peer:
        other = peer.app(BUNDLE)
        wait_text(other, "Saved 0")
        save = app.element("Save")
        frame = phone.read(view="both", full=True)
        point = phone.point(center(frame.text, "save"))
        peer.read(view="image")
        for target in (point, save.target):
            with pytest.raises(ComputerUseError):
                peer.click(target=target)
            with pytest.raises(ComputerUseError) as expired:
                peer.gesture(target).perform()
            assert expired.value.effect == "none"
        phone.click(target=point)
        wait_text(app, "Saved 1")
        assert "Saved 0" in other.read().text
        other.element("Move").click()
        other.element("Same label").click()
        wait_text(other, "Original item")
        assert "Waiting" in app.read().text


def test_replace_unicode_insert_and_clear_the_original_field(form):
    _, app = form
    first = app.element([{"identifier": "first"}])
    first.type_text("Hello 中文 $'\" 🐾", replace=True)
    assert app.element("firstValue").read_text().text == "First value Hello 中文 $'\" 🐾"
    first.press_key("End")
    first.type_text("!")
    assert first.read_text().text == "Hello 中文 $'\" 🐾!"
    assert app.element("second").read_text().text == "Beta"
    first.type_text("", replace=True)
    assert first.read_text().text == ""
    assert app.element("second").read_text().text == "Beta"


def test_redirected_focus_has_no_text_effect(form):
    _, app = form
    with pytest.raises(ComputerUseError) as caught:
        app.element("redirect").type_text("WRONG", replace=True)
    assert caught.value.effect == "partial"
    assert "WRONG" not in app.read(full=True).text
    assert app.element("second").read_text().text == "Beta"


def test_keyboard_scopes_and_direct_element_target(form):
    phone, app = form
    first = app.element("first")
    first.focus()
    app.press_key("End")
    app.type_text(" test-123")
    assert first.read_text().text == "Alpha test-123"
    phone.press_key("End")
    phone.type_text("中文")
    assert first.read_text().text == "Alpha test-123中文"
    assert app.element("second").read_text().text == "Beta"
    phone.click(target=app.element("Save").target)
    wait_text(app, "Saved 1")


def test_search_by_hint_and_identifier_follow_the_same_native_field(form):
    phone, app = form
    search = app.element("Find records")
    search.type_text("demo42", replace=True)
    assert search.read_text().text == "demo42"
    assert app.element("search").read_text().text == "demo42"
    harmony.go_back(phone)
    wait_text(app, "Query value demo42")
    assert app.element("second").read_text().text == "Beta"


def test_moved_component_uses_latest_geometry_then_replacement_expires(form):
    _, app = form
    original = app.element("Same label")
    app.element("Move").click()
    original.click()
    wait_text(app, "Original item")
    app.element("Replace").click()
    with pytest.raises(ComputerUseError) as error:
        original.click()
    assert error.value.code == "stale_target"
    assert "New item" not in app.read().text
    app.element("Same label").click()
    wait_text(app, "New item")


def test_home_preserves_app_and_exit_expires_old_element(form):
    phone, app = form
    original = app.element("Save")
    original.click()
    harmony.show_home_screen(phone)
    time.sleep(0.5)
    assert BUNDLE not in phone.read(view="tree").text.splitlines()[0]
    wait_text(app, "Saved 1")
    hdc("shell", f"aa force-stop {BUNDLE}")
    time.sleep(0.4)
    with pytest.raises(ComputerUseError, match="ended"):
        original.click()
    wait_text(app, "Saved 0")


def test_leaving_the_app_keeps_the_receipt_and_does_not_reopen_it(form):
    phone, app = form
    action = app.element("Exit form").click()
    assert action.status == "dispatched" and action.observation_status == "unavailable"
    assert BUNDLE not in phone.read().text.splitlines()[0]


def test_rotation_rejects_a_retained_portrait_point(form):
    _, app = form
    portrait = app.read(view="both", full=True)
    width, height = struct.unpack(">II", portrait.screenshot[16:24])
    assert width < height
    point = app.point(center(portrait.text, "save"))
    app.element("Rotate").click()
    rotated = app.read(view="both", full=True)
    width, height = struct.unpack(">II", rotated.screenshot[16:24])
    assert width > height
    with pytest.raises(ComputerUseError) as caught:
        app.click(at=point)
    assert caught.value.effect == "none"
    assert "Saved 1" not in app.read().text


def test_scroll_drag_double_tap(form):
    _, app = form
    target = app.element("gestureArea")
    target.click(ClickOption(count=2))
    wait_text(app, "Double tapped")
    view = app.read(view="both", full=True)
    x, y = center(view.text, "gestureArea")
    app.drag((x - 90, y), (x + 90, y))
    record = wait_text(app, "Rightward")
    # Hold before moving to engage a drag and stop at the endpoint.
    assert 940 <= int(re.search(r"Contact (\d+)", record)[1]) <= 1340
    app.read(view="image")
    app.scroll("down", at=(x, y + 45), pages=0.1)
    wait_text(app, "Upward")


@pytest.mark.parametrize("case", ["screen", "list"])
def test_tap_only_the_visible_part_of_an_edge_button_or_scrolled_row(form, case):
    _, app = form
    app.element("Bounds").click()
    wait_text(app, "Picked Waiting")
    if case == "screen":
        assert "Picked edge" in app.element("Edge").click().observation.text
    else:
        first = app.element("Row 1")
        assert "Picked item 8" in app.element("Row 8").click().observation.text
        app.element("Shift").click()
        assert "Picked item 1" in first.click().observation.text


def test_eight_foreground_taps_preserve_every_observation(form, monkeypatch):
    """Same call shape as eight calculator keys. Count real effects, not command exit codes."""
    from computer_use import diagnostics

    _, app = form
    events = []
    monkeypatch.setattr(diagnostics, "_handler", events.append)
    durations = []
    started = time.perf_counter_ns()
    for number in range(1, 9):
        before = time.perf_counter_ns()
        result = app.element("Save").click()
        durations.append(round((time.perf_counter_ns() - before) / 1e6, 1))
        assert result.status == "dispatched" and result.observation_status == "available"
        assert f"Saved {number}" in result.observation.text
    assert "Saved 8" in app.read().text
    elapsed = (time.perf_counter_ns() - started) / 1e6
    logging.getLogger(__name__).info(
        "Lookup + tap + readback (ms) %s. Total including final read %.1f ms", durations, elapsed
    )
    assert sum(event["kind"] == "harmonyos_tap" for event in events) == 8
    methods = [event["method"] for event in events if event["kind"] == "command_end"]
    assert "harmonyos.layout" not in methods, "stable ArkUI form ran cold UITest dumps for each tap"


def test_typing_checks_the_real_value_and_never_sends_partial_unicode(form, monkeypatch):
    from computer_use import diagnostics

    _, app = form
    events = []
    monkeypatch.setattr(diagnostics, "_handler", events.append)
    editor = app.element("first")
    for value in ("简单 English 🐾 $' ", "short-123", "a+b 🚀", "中文😀" * 65):
        events.clear()
        receipt = editor.type_text(value, replace=True)
        assert receipt.status == "dispatched"
        commands = [e["method"].removeprefix("harmonyos.") for e in events if e["kind"] == "command_end"]
        if "focus" in commands:
            start = commands.index("focus") + 1
            end = commands.index("selectAll")
            between = commands[start:end]
            assert "inspect" not in between and "layout" not in between
        assert editor.read_text().text == value
        assert app.element("second").read_text().text == "Beta"
        assert sum(e.get("method") == "harmonyos.text" for e in events if e["kind"] == "command_end") == 1
        prepared = receipt.impact.attempts[0].preparation
        assert ("clipboard" in prepared) == (not value.isascii())
        assert any(e.get("method") == "harmonyos.stageText" for e in events) == (len(value.encode()) > 512)


def test_unavailable_clipboard_helper_uses_verified_uitest_once(form, monkeypatch):
    phone, app = form
    device = phone_controller(phone).port
    shell = device.shell
    seen = []

    async def restricted(name, script, **kwargs):
        seen.append(name)
        if name == "clipboard":
            script = script.replace(
                'testhelper set-pastedata "${t%.}"', "(echo 'Error: Operation is not supported.'; exit 1)"
            )
        return await shell(name, script, **kwargs)

    monkeypatch.setattr(device, "shell", restricted)
    field = app.element("first")
    field.type_text("甲乙🐾", replace=True)
    assert field.read_text().text == "甲乙🐾" and app.element("second").read_text().text == "Beta"
    assert seen.count("clipboard") == seen.count("selectAll") == seen.count("text") == 1


def test_no_extra_layout_when_arkui_reports_are_unavailable(form, monkeypatch):
    phone, app = form
    device = phone_controller(phone).port
    shell = device.shell
    seen = []

    async def restricted(name, script, **kwargs):
        seen.append(name)
        if name in ("inspect", "inspectDetails"):
            return b"Permission denied"
        return await shell(name, script, **kwargs)

    monkeypatch.setattr(device, "shell", restricted)
    result = app.element("Save").click()
    assert result.observation_status == "available" and "Saved 1" in result.observation.text
    assert seen.count("layout") <= 3  # Lookup, fresh click target, readback
    assert seen.count("click") == 1


def test_incomplete_dispatch_report_falls_back_before_touching_the_screen(form, monkeypatch):
    phone, app = form
    device = phone_controller(phone).port
    shell = device.shell
    taps = []

    def record_tap(kind, data):
        if kind == "tap":
            taps.append(data)

    device.observer = record_tap

    async def restricted(name, script, **kwargs):
        gate = kwargs.get("gate")
        if gate and "-accessibility" in gate[0]:
            probe, check = gate
            kwargs["gate"] = ("true; " + probe.split("; ", 1)[-1], check)
        return await shell(name, script, **kwargs)

    monkeypatch.setattr(device, "shell", restricted)
    result = app.element("Save").click()
    assert "Saved 1" in result.observation.text
    assert "Saved 1" in app.read().text and len(taps) == 1


def test_touch_path_hold_and_finger_lift(form):
    _, app = form
    view = app.read(view="both", full=True)
    x, y = center(view.text, "gestureArea")
    result = (
        app.gesture((x - 120, y))
        .hold(0.25)
        .move_to((x + 120, y), duration=0.20)
        .move_to((x + 120, y - 90), duration=0.14)
        .hold(0.12)
        .perform()
    )
    assert result.status == "dispatched"
    record = wait_text(app, "Touches 1")
    assert "Active 0" in record and "Turn yes" in record
    ms = int(re.search(r"Contact (\d+)", record)[1])
    assert 630 <= ms <= 900


def test_same_travel_different_release_and_late_snap(form):
    _, app = form
    app.element("Bounds").click()
    app.element("Wheel").click()
    wait_text(app, "Minute 9")

    def slide(stop):
        view = app.read(view="both", full=True)
        line = next(line for line in view.text.splitlines() if "'dial'" in line)
        left, top, width, height = map(int, re.search(r"\((\d+), (\d+), (\d+), (\d+)\)$", line).groups())
        x, y = left + 3 * width // 4, top + height // 2
        delta = round(height * 0.115)
        g = app.gesture((x, y + delta)).move_to((x, y - delta), duration=0.30 if stop else 0.15)
        if stop:
            g.hold(0.12)
        return g.perform().observation

    def minute(view):
        return int(re.search(r"'Minute (\d+)'", view.text)[1])

    assert minute(slide(True)) == 10
    time.sleep(0.55)
    assert minute(app.read()) == 10
    started = time.monotonic()
    result = slide(False)
    # Read independently beyond the observed 3.5 s snap, even if the
    # operation returned early during a lull in the integer coordinates.
    time.sleep(max(0.55, started + 5.5 - time.monotonic()))
    assert minute(app.read()) == minute(result) > 11
    assert "in progress" not in result.text


def test_two_finger_paths_share_one_contact_interval(form):
    _, app = form
    view = app.read(view="both", full=True)
    x, y = center(view.text, "gestureArea")
    g = app.gesture((x - 90, y)).move_to((x - 190, y + 60), duration=0.2).move_to((x - 220, y - 60), duration=0.16)
    g.finger(1).down((x + 90, y)).move_to((x + 140, y - 60), duration=0.15).move_to((x + 220, y + 60), duration=0.21)
    assert g.perform().status == "dispatched"
    record = wait_text(app, "Touches 2")
    assert "Active 0" in record
    ms = int(re.search(r"Contact (\d+)", record)[1])
    assert 260 <= ms <= 550


def test_old_frame_cannot_tap_after_the_soft_keyboard_opens(form):
    _, app = form
    field = app.element("Second")
    view = app.read(view="both", full=True)
    target = app.point(center(view.text, "save"))
    field.click()
    with pytest.raises(ComputerUseError) as caught:
        app.gesture(target).perform()
    assert caught.value.code == "stale_target" and caught.value.effect == "none"
    field.type_text("测试", replace=True)
    assert "测试" in field.read_text().text
    assert "Saved 0" in app.read().text


@pytest.mark.parametrize("fingers", [1, 2])
def test_separated_contacts_keep_their_gap_and_finish_lifted(form, fingers):
    _, app = form
    x, y = center(app.read(view="both", full=True).text, "gestureArea")
    g = app.gesture()
    for finger in range(fingers):
        point = (x - 80 + 160 * finger, y)
        g.finger(finger).down(point).hold(0.1).up().hold(0.26).down(point).hold(0.12)
    assert g.perform().status == "dispatched"
    record = wait_text(app, "Groups 2")
    assert f"Touches {fingers} Active 0" in record
    assert 170 <= int(re.search(r"Gap (\d+)", record)[1]) <= 410


def test_later_press_follows_the_same_moved_component(form):
    _, app = form
    original = app.element("Same label")
    app.gesture(app.element("Move")).up().hold(0.5).down(original).perform()
    wait_text(app, "Original item")


def test_later_press_rejects_a_replaced_component(form):
    _, app = form
    original = app.element("Same label")
    with pytest.raises(ComputerUseError) as error:
        app.gesture(app.element("Replace")).up().hold(0.5).down(original).perform()
    assert error.value.effect == "partial"
    assert "New item" not in app.read().text
    app.element("Same label").click()
    wait_text(app, "New item")


def test_later_press_does_not_use_pre_keyboard_pixels(form):
    _, app = form
    editor = app.element("Second")
    view = app.read(view="both", full=True)
    point = app.point(center(view.text, "save"))
    with pytest.raises(ComputerUseError) as error:
        app.gesture(editor).up().hold(1.1).down(point).perform()
    assert error.value.effect == "partial"
    assert "Saved 0" in app.read().text


def test_later_contact_never_uses_pre_rotation_layout(form):
    _, app = form
    rotate = app.element("Rotate")
    saving = app.element("Save")
    with pytest.raises(ComputerUseError) as caught:
        app.gesture(rotate).up().hold(1.1).down(saving).perform()
    assert caught.value.effect == "partial"
    now = app.read(view="both", full=True)
    width, height = struct.unpack(">II", now.screenshot[16:24])
    assert width > height and "Saved 0" in now.text


def test_long_program_reaches_the_end_then_cleans_up(form):
    _, app = form
    x, y = center(app.read(view="both", full=True).text, "gestureArea")
    g = app.gesture((x - 120, y)).move_to((x + 120, y), duration=0.8).move_to((x + 120, y - 90), duration=1.2)
    assert g.hold(0.15).perform().status == "dispatched"
    trace = wait_text(app, "Touches 1 Active 0 Turn yes")
    assert 2000 <= int(re.search(r"Contact (\d+)", trace)[1]) <= 2420


def test_interrupted_contact_is_lifted_without_replaying_the_program(monkeypatch):
    hdc("shell", f"aa force-stop {BUNDLE}")
    with harmony.connect(SERIAL) as phone:
        app = phone.app(BUNDLE)
        wait_text(app, "gestureArea")
        area = app.element("gestureArea")
        hdc_port = phone_controller(phone).port.hdc
        original = hdc_port.run_hdc

        async def lose_answer(name, *args, **kwargs):
            if name == "gesture":
                limit = hdc_port.time_limit
                monkeypatch.setattr(hdc_port, "time_limit", lambda *a, **kw: 0.72)
                try:
                    return await original(name, *args, **kwargs)
                finally:
                    monkeypatch.setattr(hdc_port, "time_limit", limit)
            return await original(name, *args, **kwargs)

        monkeypatch.setattr(hdc_port, "run_hdc", lose_answer)
        with pytest.raises(ComputerUseError) as err:
            app.gesture(area).hold(4).perform()
        assert err.value.effect == "possible" and hdc_port.retired
    with harmony.connect(SERIAL) as observer:
        app = observer.app(BUNDLE)
        record = wait_text(app, "Touches 1 Active 0")
        assert "Groups 1" in record
        assert int(re.search(r"Contact (\d+)", record)[1]) < 1800
