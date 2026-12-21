# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Opt in with CUA_IOS_TEST_UDID set to a dedicated booted iPhone simulator."""

import os
import plistlib
import subprocess
import uuid
from pathlib import Path

import computer_use_ios as ios
import pytest
from computer_use import ClickOption, ComputerUseError
from computer_use.mobile.session import phone_controller, run_on_phone

UDID = os.environ.get("CUA_IOS_TEST_UDID")
pytestmark = pytest.mark.skipif(not UDID, reason="requires an iPhone simulator and local Appium")


@pytest.fixture(name="phone", scope="module")
def phone_fixture():
    with ios.connect(UDID) as device:
        yield device


@pytest.fixture(name="receiver")
def receiver_fixture(phone, tmp_path):
    bundle = "org.example.cua.receiver.x" + uuid.uuid4().hex
    app = tmp_path / "Receiver.app"
    app.mkdir()
    info = {
        "CFBundleIdentifier": bundle,
        "CFBundleExecutable": "Receiver",
        "CFBundleName": "Receiver",
        "CFBundleVersion": "1",
        "CFBundlePackageType": "APPL",
        "UILaunchScreen": {},
    }
    (app / "Info.plist").write_bytes(plistlib.dumps(info))
    subprocess.run(
        [
            "/usr/bin/xcrun",
            "--sdk",
            "iphonesimulator",
            "swiftc",
            "-parse-as-library",
            "-target",
            f"{os.uname().machine}-apple-ios17.0-simulator",
            Path(__file__).with_name("Receiver.swift"),
            "-o",
            app / "Receiver",
        ],
        check=True,
    )
    subprocess.run(["/usr/bin/xcrun", "simctl", "install", UDID, app], check=True)
    try:
        yield phone.app(bundle)
    finally:
        subprocess.run(["/usr/bin/xcrun", "simctl", "uninstall", UDID, bundle], check=True)


def button(app, name):
    return app.element([{"role": "button", "name": name}])


def field(app, name):
    return app.element([{"role": "textField", "identifier": name}])


def blocked(action):
    with pytest.raises(ComputerUseError) as caught:
        action()
    assert caught.value.code == "input_unavailable"
    assert caught.value.effect == "none"


def test_element_tap_checks_receiver_but_coordinate_tap_uses_current_screen(phone, receiver):
    result = receiver.element([{"identifier": "result"}])
    original = button(receiver, "Original")
    original.click()
    assert result.read_text().text == "original tapped"
    button(receiver, "Show").click()
    blocked(original.click)
    blocked(button(receiver, "Original").click)
    blocked(lambda: original.click(ClickOption(count=2)))
    blocked(lambda: phone.click(target=original))
    assert result.read_text().text == "shown"
    phone.click(at=(180, 137))
    assert result.read_text().text == "cover tapped"
    original.click()
    assert result.read_text().text == "original tapped"


def test_covered_field_never_writes_to_new_receiver(receiver):
    back = field(receiver, "Back")
    other = field(receiver, "Other")
    other.click()
    button(receiver, "Show").click()
    top = field(receiver, "Top")
    blocked(lambda: back.type_text("Extra"))
    blocked(lambda: back.press_key("BackSpace"))
    blocked(lambda: back.type_text("NEW", replace=True))
    blocked(lambda: back.type_text("", replace=True))
    assert (back.read_text().text, top.read_text().text, other.read_text().text) == ("BASE", "EXTRA", "OTHER")
    top.type_text("替换", replace=True)
    assert top.read_text().text == "替换"


def test_focus_redirect_after_tap_does_not_clear_or_type(receiver):
    redirect = field(receiver, "Redirect")
    other = field(receiver, "Other")
    for replace in (False, True):
        with pytest.raises(ComputerUseError) as caught:
            redirect.type_text("WRONG", replace=replace)
        assert caught.value.code == "input_unavailable"
        assert caught.value.effect == "partial"
        assert (redirect.read_text().text, other.read_text().text) == ("STAY", "OTHER")


@pytest.mark.parametrize("replace", [True, False])
def test_delayed_focus_after_tap_does_not_edit_intermediate_receiver(receiver, replace):
    other = field(receiver, "Other")
    other.click()
    delayed = field(receiver, "Delayed")
    delayed.type_text("end", replace=replace)
    assert delayed.read_text().text == ("end" if replace else "BEFOREend")
    assert other.read_text().text == "OTHER"


def test_busy_presentation_after_tap_does_not_lose_or_repeat_the_input(receiver):
    result = button(receiver, "Open form").click()
    assert result.status == "dispatched"
    assert result.observation_status == "available"
    assert "opened 1" in result.observation.text
    assert receiver.element([{"identifier": "result"}]).read_text().text == "opened 1"


def test_continuous_animation_does_not_block_readback_or_the_next_action(receiver):
    result = button(receiver, "Animate").click()
    assert result.status == "dispatched"
    assert result.observation_status == "available"
    assert "animating" in result.observation.text
    button(receiver, "Original").click()
    assert receiver.element([{"identifier": "result"}]).read_text().text == "original tapped"


def test_picker_hit_checks_the_actual_column_and_rejects_an_unrelated_button(phone, receiver):
    result = receiver.element([{"identifier": "result"}])
    button(receiver, "Open picker").click()
    wheel = receiver.element([{"role": "pickerWheel"}])
    wheel.click()
    assert result.read_text().text == "wheel tapped"
    button(receiver, "Cover wheel").click()
    assert result.read_text().text == "wheel covered"
    blocked(wheel.click)
    assert result.read_text().text == "wheel covered"
    # The same point remains a valid explicit touch. The callback verifies
    # who would have received it had the wheel click been sent.
    phone.click(at=(180, 323))
    assert result.read_text().text == "wrong tap"


def test_unbound_typing_uses_the_current_recipient_in_this_process_only(phone, receiver):
    receiver.read()
    blocked(lambda: receiver.type_text("WRONG"))
    first = field(receiver, "Other")
    second = field(receiver, "Back")
    first.click()
    receiver.type_text("1")
    second.click()
    # Simulate the app having changed between foreground lookup and dispatch.
    port = phone_controller(phone).port
    blocked(
        lambda: run_on_phone(phone, lambda: port.request("element/cua-focus-0/value", {"text": "WRONG"}, write=True))
    )
    phone.type_text("2")
    assert (first.read_text().text, second.read_text().text) == ("OTHER1", "BASE2")


def test_query_by_old_value_preserves_binding_across_clear_and_new_labels(receiver):
    original = receiver.element([{"role": "textField", "name": "OTHER"}])
    original.type_text('Amy\'s 50% "test" 中文', replace=True)
    assert original.read_text().text == 'Amy\'s 50% "test" 中文'
    changed = receiver.element([{"role": "textField", "name": 'Amy\'s 50% "test" 中文'}])
    changed.type_text("Retained", replace=True)
    assert original.read_text().text == "Retained"
    assert "Retained" in original.read().text
    title = receiver.element([{"role": "button", "name": "Original"}, {"role": "staticText", "name": "Original"}])
    title.click()
    assert receiver.element([{"identifier": "result"}]).read_text().text == "original tapped"


def contact_report(app):
    import re

    value = app.element([{"identifier": "trace"}]).read_text().text
    result = re.fullmatch(r"D(\d+) U(\d+) P(\d+) T(\d+) M(\d+) S(\d+) G(\d+)", value)
    assert result, value
    return tuple(map(int, result.groups()))


def test_multi_contact_shared_clock_and_independent_lifts(phone, receiver):
    button(receiver, "Touch lab").click()
    g = phone.gesture((90, 220)).hold(0.12).move_to((304, 220), duration=0.18).move_to((304, 460), duration=0.20)
    g.finger(1).down((110, 440)).hold(0.06).move_to((209, 380), duration=0.18).up()
    assert g.hold(0.12).perform().status == "dispatched"
    downs, ups, peak, turn, duration, overlap, _ = contact_report(receiver)
    assert (downs, ups, peak, turn) == (2, 2, 2, 1)
    assert 525 <= duration <= 720 and 170 <= overlap <= 325


def test_element_and_image_multiple_presses_are_separate_contacts(receiver):
    button(receiver, "Touch lab").click()
    pad = receiver.element([{"identifier": "pad"}])
    receiver.read(view="image")
    result = receiver.gesture(pad).up().hold(0.50).down((420, 810)).hold(0.64).perform()
    assert result.status == "dispatched"
    downs, ups, peak, _, duration, _, gap = contact_report(receiver)
    assert (downs, ups, peak) == (2, 2, 1)
    assert 560 <= duration <= 745
    assert 390 <= gap <= 610


def test_limited_scroll_in_a_small_list(receiver):
    button(receiver, "Touch lab").click()
    listview = receiver.element([{"identifier": "list"}])
    result = listview.scroll("down", pages=0.5)
    assert "Item 7" in result.observation.text and "Item 0'" not in result.observation.text


def test_staggered_overlapping_fingers_do_not_inject_the_extra_tap(phone, receiver):
    button(receiver, "Touch lab").click()
    g = phone.gesture((90, 220)).hold(0.4)
    g.finger(1).hold(0.1).down((110, 440)).hold(0.15).up()
    with pytest.raises(ComputerUseError) as caught:
        g.perform()
    assert caught.value.code == "unsupported_operation"
    assert receiver.element([{"identifier": "trace"}]).read_text().text == "waiting"


def test_keyboard_layout_invalidates_image_but_preserves_editor(receiver):
    editor = field(receiver, "Other")
    receiver.read(view="image")
    editor.click()
    with pytest.raises(ComputerUseError) as caught:
        receiver.gesture((180, 240)).perform()
    assert caught.value.code == "stale_target"
    editor.type_text("中文", replace=True)
    assert editor.read_text().text == "中文"


def test_picker_measured_release_is_one_row_and_matches_later_read(receiver):
    button(receiver, "Open picker").click()
    wheel = receiver.element([{"role": "pickerWheel"}])
    result = wheel.scroll("down", pages=0.19)
    assert "Green" in result.observation.text
    assert "Green" in wheel.read_text().text


def test_time_wheel_does_not_return_an_intermediate_value_before_late_snap(phone, receiver):
    import re
    import time

    button(receiver, "Time lab").click()
    tree = receiver.read(full=True).text
    rows = [line for line in tree.splitlines() if "pickerWheel " in line]
    minute = next(line for line in rows if re.search(r"'0?5\D", line))
    x, y, w, h = map(int, re.search(r"\((\d+), (\d+), (\d+), (\d+)\)$", minute).groups())
    x, y = x + w // 2, y + h // 2
    phone.gesture((x, y)).move_to((x, y - 38), duration=0.1).perform()
    first = receiver.read(view="tree").text
    time.sleep(1.3)
    final = receiver.read(view="tree").text

    def selection(text):
        value = re.search(r"'Minute (\d+)'", text)
        return int(value[1]), [line.split("pickerWheel ")[1] for line in text.splitlines() if "pickerWheel " in line]

    assert selection(final)[0] != 5
    assert selection(first) == selection(final)


def test_inertial_swipe_reaches_more_than_one_viewport_then_stops(phone, receiver):
    button(receiver, "Touch lab").click()
    phone.gesture((156, 742)).move_to((156, 610), duration=0.095).perform()
    first = receiver.read().text
    assert "Item 7'" not in first
    assert "Item 0'" not in first
    assert "Item " in first
    assert first == receiver.read().text


def test_back_to_back_taps_are_fast_and_disjoint(receiver):
    button(receiver, "Touch lab").click()
    pad = receiver.element([{"identifier": "pad"}])
    receiver.gesture(pad).up().down(pad).hold(0.22).perform()
    downs, ups, peak, _, duration, _, gap = contact_report(receiver)
    assert (downs, ups, peak) == (2, 2, 1)
    assert 150 <= duration <= 310 and gap < 100


def test_adjacent_taps_on_different_pixels_are_both_delivered(receiver):
    button(receiver, "Touch lab").click()
    receiver.read(view="image")
    receiver.gesture((420, 810)).up().down((690, 900)).hold(0.20).perform()
    downs, ups, peak, _, duration, _, _ = contact_report(receiver)
    assert (downs, ups, peak) == (2, 2, 1)
    assert 130 <= duration <= 300


def test_screen_point_scroll_stays_in_embedded_list(phone, receiver):
    button(receiver, "Touch lab").click()
    phone.scroll("down", at=(150, 755), pages=0.4)
    tree = receiver.read().text
    assert "Item 6'" in tree and "Item 0'" not in tree


def test_old_gesture_cannot_select_another_record_in_the_same_cell(receiver):
    button(receiver, "List lab").click()
    old = button(receiver, "Pick this row")
    g = receiver.gesture(old)
    button(receiver, "Rebind").click()
    with pytest.raises(ComputerUseError) as caught:
        g.perform()
    assert caught.value.code == "stale_target" and caught.value.effect == "none"
    assert "Chose record-b" not in receiver.read().text
    receiver.gesture(button(receiver, "Pick this row")).perform()
    assert "Chose record-b" in receiver.read().text


def test_later_press_does_not_act_on_a_recycled_item(receiver):
    button(receiver, "List lab").click()
    change, row = button(receiver, "Rebind"), button(receiver, "Pick this row")
    with pytest.raises(ComputerUseError) as error:
        receiver.gesture(change).up().hold(0.45).down(row).perform()
    assert error.value.effect == "partial"
    assert "Ready for B" in receiver.read().text
    receiver.gesture(button(receiver, "Pick this row")).perform()
    assert "Chose record-b" in receiver.read().text


def test_later_press_follows_the_same_moved_row(receiver):
    button(receiver, "List lab").click()
    move, row = button(receiver, "Shift row"), button(receiver, "Pick this row")
    receiver.gesture(move).up().hold(0.45).down(row).perform()
    assert "Chose record-a" in receiver.read().text


def test_later_press_does_not_use_pre_keyboard_pixels(receiver):
    editor = field(receiver, "Other")
    receiver.read(view="image")
    with pytest.raises(ComputerUseError) as error:
        receiver.gesture(editor).up().hold(0.7).down((180, 240)).perform()
    assert error.value.effect == "partial"
    editor.type_text("abc", replace=True)
    assert editor.read_text().text == "abc"
