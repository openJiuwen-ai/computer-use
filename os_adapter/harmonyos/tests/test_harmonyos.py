# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise public SDK handles, with the process boundary as the only device double."""

import asyncio
import base64
import io
import json
import re
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from computer_use import Computer, ComputerUseError
from computer_use.devices import harmony_phone as harmony
from computer_use.mobile.session import phone_controller
from computer_use.session.images import presented_capture
from computer_use_harmonyos.hdc import Hdc
from PIL import Image


def component(uid, kind, text, children=(), **attrs):
    values = {
        "accessibilityId": str(uid),
        "bounds": "[10,20][110,80]",
        "enabled": "true",
        "focused": "false",
        "hashcode": f"13:{uid}",
        "hostWindowId": "13",
        "text": text,
        "type": kind,
        "uniqueId": str(uid + 1000),
        "visible": "true",
        **attrs,
    }
    return {"attributes": values, "children": list(children)}


class SimulatedDevice:
    def install(self, monkeypatch):
        async def no_terminal(_):
            pass

        monkeypatch.setattr(Hdc, "open_terminal", no_terminal)
        monkeypatch.setattr(Hdc, "run_hdc", self.run)

    def __init__(self):
        self.calls = []
        self.writes = []
        self.active = "example.editor"
        self.running = {"example.editor": "234", "example.reader": "789"}
        self.window = "13"
        self.size = (320, 640)
        self.editor = component(10, "TextInput", "Initial", key="query")
        self.other = component(11, "TextInput", "Other")
        self.button = component(17, "Button", "Save")
        self.form = component(5, "Column", "", [self.editor, self.other, self.button], key="form")
        self.roots = [self.form]
        self.next_app = None
        self.refocus = False
        self.fail = None
        self.lost = None
        self.staged = []

    def reply(self, name, command):
        table = "".join(f"{pid} {pkg}\n" for pkg, pid in self.running.items())
        if name == "connect":
            return "dumpLayout -e uniqueId uiInput"
        if name == "apps":
            return "ID:\n example.editor\n example.reader\n---CUA-PIDS---\n" + table
        if name == "bundle":
            return '{"hapModuleInfos":[{"moduleType":1,"mainElementName":"MainAbility"}]}'
        if name == "foreground":
            return (
                "WindowName DisplayId Pid WinId Type Mode Flag ZOrd Orientation [ x y w h ]\n"
                f"App 0 {self.running[self.active]} {self.window} 1 1 0 4 0 [ 0 0 {self.size[0]} {self.size[1]} ]\n"
                f"Focus window: {self.window}\n---CUA-PIDS---\n" + table
            )
        if name == "activate":
            self.active = command.split("aa start -b ")[1].split()[0]
            return "start ability successfully"
        if name == "layout":
            window = component(1, "Root", "", self.roots, bundleName=self.active)
            return json.dumps({"attributes": {}, "children": [window]})
        if name == "screen":
            output = io.BytesIO()
            Image.new("RGB", self.size).save(output, "PNG")
            return base64.b64encode(output.getvalue()).decode()
        if name in ("removeText", "removeFrame"):
            return ""
        if name == "focus":
            field = self.other if self.refocus else self.editor
            field["attributes"]["focused"] = "true"
        if self.next_app:
            self.active = self.next_app
        self.writes.append((name, command.split("uitest uiInput ")[1].split(" ); printf")[0]))
        return ""

    async def run(self, name, *args, **kwargs):
        self.calls.append((name, *args))
        if name == "stageText":
            self.staged.append(Path(args[-2]).read_bytes())
            return b""
        command = args[-1]
        token = re.search(r"CUA_[0-9a-f]{32}_", command)[0]
        if name == self.fail:
            return f"\n{token}91\n".encode()
        result = self.reply(name, command)
        if name == self.lost:
            return b"connection reset"
        return f"{result}\r\n{token}0\r\n".encode()

    def count(self, name):
        return sum(call[0] == name for call in self.calls)


@pytest.fixture(name="driver")
def driver_fixture(monkeypatch):
    sim = SimulatedDevice()
    sim.install(monkeypatch)
    return sim


@pytest.fixture(name="phone")
def phone_fixture(driver):
    with harmony.connect(uuid4().hex) as computer:
        assert isinstance(computer, Computer)
        yield computer


def test_tree_reads_never_request_preview_and_back_never_takes_a_screenshot(phone, driver):
    events = []

    def record(kind, data):
        events.append((kind, data))

    phone_controller(phone).port.observer = record
    phone.app("editor").read(view="tree")
    phone.read(view="tree")
    assert not events
    assert harmony.go_back(phone).status == "dispatched"
    assert not driver.count("screen")
    assert driver.writes == [("back", "keyEvent Back")]


def test_image_failure_keeps_tree_and_never_retries_with_notifying_commands(phone, driver):
    driver.lost = "screen"
    partial = phone.app("editor").read(view="both")
    assert partial.screenshot is None and "Save" in partial.text
    with pytest.raises(ComputerUseError):
        phone.read(view="image")
    assert driver.count("screen") == 2
    assert all("screenCap" not in call[-1] and "snapshot_display" not in call[-1] for call in driver.calls)


def test_directory_lazy_handles_and_cross_app_transition(phone, driver):
    app = phone.app("reader")
    assert len(driver.calls) == 1
    installed = phone.list_apps()
    assert installed[1].identifier == "example.reader"
    assert driver.count("activate") == 0
    assert "example.reader" in phone.app(installed[1].id).read().text
    driver.next_app = "example.editor"
    result = app.element("Save").click()
    assert result.status == "dispatched" and driver.count("activate") == 1
    assert "example.editor" in phone.read().text
    assert driver.count("apps") == 1


@pytest.mark.parametrize(
    "registered,expected",
    [
        (["OtherAbility", "ReadAbility"], "ReadAbility"),
        (["example.reader.ReadAbility"], "example.reader.ReadAbility"),
        (["ReadAbility", "example.reader.ReadAbility"], "example.reader.ReadAbility"),
        (["foreign.ReadAbility"], "example.reader.ReadAbility"),
        ([], "example.reader.ReadAbility"),
    ],
)
def test_launch_uses_the_entry_modules_registered_ability_name(phone, driver, monkeypatch, registered, expected):
    reply = driver.reply
    entry = {
        "moduleType": 1,
        "bundleName": "example.reader",
        "mainElementName": "example.reader.ReadAbility",
        "abilityInfos": [{"name": name} for name in registered],
    }

    def with_bundle(name, command):
        if name == "bundle":
            return json.dumps({"hapModuleInfos": [{"moduleType": 2, "mainElementName": "OtherAbility"}, entry]})
        if name == "activate":
            assert f"aa start -b example.reader -a {expected} " in command
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", with_bundle)
    assert "example.reader" in phone.app("example.reader").read().text
    assert driver.count("activate") == 1


@pytest.mark.parametrize(
    "supported,stage,ability_type,wait",
    [(True, True, 1, True), (False, True, 1, False), (True, False, 1, False), (True, True, 2, False)],
)
def test_only_supported_uiability_starts_wait_for_the_first_frame(
    phone, driver, monkeypatch, supported, stage, ability_type, wait
):
    reply = driver.reply
    phone_controller(phone).port.wait_for_start = supported
    entry = {
        "moduleType": 1,
        "mainElementName": "example.reader.Main",
        "bundleName": "example.reader",
        "isStageBasedModel": stage,
        "abilityInfos": [{"name": "Main", "type": ability_type}],
    }

    def with_entry(name, command):
        if name == "bundle":
            return json.dumps({"hapModuleInfos": [entry]})
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", with_entry)
    assert "example.reader" in phone.app("example.reader").read().text
    (command,) = [args[-1] for method, *args in driver.calls if method == "activate"]
    assert "aa start -b example.reader -a Main " in command
    assert (" -W " in command) == wait


@pytest.mark.parametrize("success", [True, False])
def test_start_reply_keeps_reported_ability_names_separate_from_launch_failures(phone, driver, monkeypatch, success):
    reply = driver.reply

    def report(name, command):
        if name != "activate":
            return reply(name, command)
        if not success:
            return "error: failed to start ability."
        return "StartMode: Cold\nAbilityName: ErrorReporter\nWaitTime: 133\n" + reply(name, command)

    monkeypatch.setattr(driver, "reply", report)
    if success:
        assert "example.reader" in phone.app("example.reader").read().text
    else:
        with pytest.raises(ComputerUseError, match="could not start"):
            phone.app("example.reader").read()
    assert driver.count("activate") == 1


def test_just_exited_window_can_remain_focused_before_an_app_launch(phone, driver, monkeypatch):
    reply = driver.reply

    def during_exit(name, command):
        if name == "foreground" and driver.count(name) <= 2:
            # WMS still reports the exited PID while ps has already removed it.
            return "App 0 999 27 1 1 0 4 0 [ 0 0 320 640 ]\nFocus window: 27\n---CUA-PIDS---\n234 example.editor\n"
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", during_exit)
    assert "example.reader" in phone.app("example.reader").read().text
    assert driver.count("activate") == 1 and not driver.writes


def test_label_directory_resolves_unique_localized_names_and_updates_on_a_miss(phone, driver, monkeypatch):
    original = driver.reply
    labels = {"example.editor": "文稿", "example.reader": "阅读"}

    def with_labels(name, command):
        if name == "apps" and "bm dump -a -l" in command:
            entries = [{"bundleName": name, "label": label} for name, label in labels.items()]
            return json.dumps(entries) + "\n---CUA-PIDS---\n234 example.editor\n"
        return original(name, command)

    monkeypatch.setattr(driver, "reply", with_labels)
    apps = phone.list_apps()
    assert (apps[0].identifier, apps[0].display_name, apps[0].is_running) == ("example.editor", "文稿", True)
    assert "example.editor" in phone.app("文稿").read().text
    assert "example.editor" in phone.app(apps[0].id).read().text
    labels["example.reader"] = "新阅读"
    assert "example.reader" in phone.app("新阅读").read().text
    labels["example.other"] = "文稿"
    phone.list_apps()
    with pytest.raises(ComputerUseError, match="unique"):
        phone.app("文稿").read()
    assert driver.count("activate") == 1


def test_lookup_subtree_ref_and_cursor(phone, driver):
    app = phone.app("example.editor")
    path = [{"identifier": "form"}, {"role": "textField", "identifier": "query"}]
    target = app.element(path)
    first = target.read_text(length=3)
    assert first.text == "Ini"
    driver.editor["attributes"]["text"] = "Changed"
    assert target.read_text(cursor=first.next).text == "tial"
    assert "Changed" in target.read().text and "Other" not in target.read().text
    obs = app.read(full=True)
    ref = int(re.search(r"\[(\d+)\] textField.*Changed", obs.text)[1])
    assert app.element(ref).read_text().text == "Changed"
    with pytest.raises(ComputerUseError):
        phone.app("example.reader").element(ref)
    assert driver.count("activate") == 0
    assert app.element("form").read_text().text == "Changed\nOther\nSave"


def test_compact_tree_distinguishes_focus_scopes_from_the_actual_editor(phone, driver):
    driver.form["attributes"]["focused"] = "true"
    driver.editor["attributes"]["focused"] = "true"
    driver.roots += [
        component(34, "Divider", ""),
        component(35, "SymbolGlyph", "", key="back_icon", clickable="true"),
        component(39, "SymbolGlyph", "", key="decorative_icon"),
    ]
    app = phone.app("editor")
    compact, full = app.read().text, app.read(full=True).text
    assert compact.count("focused") == 1 and "textField focused" in compact
    assert "divider" not in compact and "decorative_icon" not in compact
    assert "back_icon" in compact and "decorative_icon" in full and "divider" in full
    assert full.count("focused") == 2


def test_arkui_search_uses_the_native_focus_owner_and_the_visible_editor_value(phone, driver):
    body = component(23, "SearchField", "value", hint="Find records", key="inner")
    cancel = component(24, "Button", "Clear")
    owner = component(22, "Search", "", [body, cancel], key="search", focused="true")
    driver.roots = [owner]
    app = phone.app("editor")
    search = app.element("search")
    assert search.read_text().text == "value"
    assert app.read(full=True).text.count("searchField") == 1
    assert app.element([{"role": "searchField"}]).read_text().text == "value"
    app.element("Find records").type_text("ok")
    assert [name for name, _ in driver.writes] == ["text"]
    body["attributes"]["text"] = "changed"
    assert search.read_text().text == "changed"
    app.element("Clear").click()
    assert driver.writes[-1] == ("click", "click 60 50")


def test_search_does_not_merge_two_editors_or_treat_sibling_focus_as_its_own(phone, driver):
    fields = [component(1, "SearchField", "One"), component(2, "SearchField", "Two", focused="true")]
    driver.roots = [component(7, "Search", "", fields)]
    app = phone.app("editor")
    assert app.element("One").read_text().text == "One"
    assert app.element("Two").read_text().text == "Two"
    with pytest.raises(ComputerUseError):
        app.element("One").type_text("wrong")
    assert not driver.staged


def test_moving_element_and_recreated_label(phone, driver):
    app = phone.app("example.editor")
    element = app.element("Save")
    driver.button["attributes"].update(text="Submit", bounds="[90,150][190,310]")
    element.click()
    assert driver.writes == [("click", "click 140 230")]
    driver.button["attributes"].update(text="Save", uniqueId="457")
    with pytest.raises(ComputerUseError, match="original"):
        element.click()
    assert len(driver.writes) == 1


def test_editor_focus_insert_and_replace(phone, driver):
    field = phone.app("editor").element("query")
    text = "你好 $x '\" & $(touch nope) / 🔆  "
    field.type_text(text, replace=True)
    field.type_text("suffix")
    assert driver.staged == [text.encode(), b"suffix"]
    assert [name for name, _ in driver.writes] == ["focus", "selectAll", "text", "text"]
    assert "你好" not in str(driver.calls)
    assert driver.count("removeText") == 2
    assert "keyEvent 2072 2017" in str(driver.writes)


def test_focus_redirect_blocks_before_select_or_stage(phone, driver):
    driver.refocus = True
    with pytest.raises(ComputerUseError) as exc:
        phone.app("editor").element("query").type_text("Secret", replace=True)
    assert exc.value.effect == "partial"
    assert driver.writes == [("focus", "click 60 50")] and not driver.staged


@pytest.mark.parametrize("redirect", [False, True])
def test_empty_tree_while_keyboard_opens_rechecks_the_original_field(phone, driver, monkeypatch, redirect):
    field = phone.app("editor").element("query")
    driver.refocus = redirect
    reply = driver.reply
    opening = True

    def open_keyboard(name, command):
        nonlocal opening
        if opening and name == "layout" and driver.count("focus"):
            opening = False
            return '{"attributes":{},"children":[]}'
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", open_keyboard)
    if redirect:
        with pytest.raises(ComputerUseError, match="did not get keyboard focus"):
            field.type_text("replacement", replace=True)
        assert driver.writes == [("focus", "click 60 50")] and not driver.staged
    else:
        field.type_text("replacement", replace=True)
        assert [name for name, _ in driver.writes] == ["focus", "selectAll", "text"]


@pytest.mark.parametrize("recovers", [True, False])
def test_cold_keyboard_takes_two_empty_snapshots_and_still_has_a_bound(phone, driver, monkeypatch, recovers):
    from computer_use_harmonyos import input as input_module

    field = phone.app("editor").element("query")
    original = driver.reply
    missing = 0

    def cold_keyboard(name, command):
        nonlocal missing
        unavailable = not recovers or missing < 2
        if name == "layout" and driver.count("focus") and unavailable:
            missing += 1
            return '{"attributes":{},"children":[]}'
        return original(name, command)

    # Real UITest captured two empty layouts in the first 1.63 s on a cold boot.
    monkeypatch.setattr(input_module, "time", SimpleNamespace(monotonic=lambda: missing * 0.815))
    monkeypatch.setattr(driver, "reply", cold_keyboard)
    if recovers:
        field.type_text("replacement", replace=True)
        assert [name for name, _ in driver.writes] == ["focus", "selectAll", "text"]
    else:
        with pytest.raises(ComputerUseError, match="No components") as exc:
            field.type_text("replacement", replace=True)
        assert exc.value.effect == "partial" and not driver.staged
        assert missing <= 6 and driver.writes == [("focus", "click 60 50")]


@pytest.mark.parametrize("transition", [False, True])
def test_empty_editor_tree_after_focus_reports_the_new_foreground_without_retry(phone, driver, monkeypatch, transition):
    field = phone.app("editor").element("query")
    original = driver.reply

    def behind_another_app(name, command):
        nonlocal transition
        if transition and name == "foreground" and driver.active == "example.reader":
            transition = False
            return "Focus window: 28\n---CUA-PIDS---\n789 example.reader\n"
        if name == "layout" and driver.active == "example.reader":
            return '{"attributes":{},"children":[]}'
        return original(name, command)

    monkeypatch.setattr(driver, "reply", behind_another_app)
    driver.next_app = "example.reader"
    with pytest.raises(ComputerUseError, match="example.reader") as exc:
        field.type_text("should never arrive", replace=True)
    assert exc.value.effect == "partial"
    assert driver.writes == [("focus", "click 60 50")] and not driver.staged
    assert driver.count("activate") == 0


def test_final_guard_after_selection_preserves_progress(phone, driver):
    driver.fail = "text"
    field = phone.app("editor").element("query")
    with pytest.raises(ComputerUseError) as exc:
        field.type_text("Secret", replace=True)
    assert exc.value.effect == "partial"
    assert exc.value.impact["attempts"][0]["preparation"] == ("focus", "selectAll")
    assert driver.count("text") == driver.count("removeText") == 1
    assert "Secret" not in str(exc.value)
    assert field.read_text().text == "Initial"


def test_no_implicit_return_to_an_ended_process(phone, driver):
    saved = phone.app("editor").element("Save")
    driver.active = "example.reader"
    driver.running["example.editor"] = "867"
    with pytest.raises(ComputerUseError, match="ended"):
        saved.click()
    assert driver.count("activate") == 0 and not driver.writes


def test_malformed_or_missing_tree_keeps_pixels_and_physical_input(phone, driver):
    driver.lost = "layout"
    read = phone.read(view="both")
    assert read.screenshot and "unavailable" in read.text
    phone.click(at=(110, 220))
    assert driver.writes == [("click", "click 110 220")]


def test_camera_failure_preserves_tree(phone, driver):
    driver.lost = "screen"
    observation = phone.app("editor").read(view="both")
    assert observation.screenshot is None and "Save" in observation.text and "unavailable" in observation.text


def test_image_points_and_rotation(phone, driver):
    app = phone.app("editor")
    app.read(view="image")
    app.drag((70, 91), (70, 20))
    assert driver.writes[-1][1].startswith("drag 70 91 70 20")
    phone.read(view="image")
    point = phone.point((100, 80))
    driver.size = (640, 320)
    with pytest.raises(ComputerUseError, match="geometry"):
        phone.click(target=point)
    assert len(driver.writes) == 1


def test_rotation_during_preparation_must_not_dispatch_the_old_image_point(phone, driver, monkeypatch):
    app = phone.app("editor")
    app.read(view="image")
    point = app.point((31, 87))
    reply = driver.reply

    def rotate_after_first_check(name, command):
        response = reply(name, command)
        if name == "foreground":
            driver.size = (640, 320)
        return response

    monkeypatch.setattr(driver, "reply", rotate_after_first_check)
    with pytest.raises(ComputerUseError, match="geometry"):
        app.click(at=point)
    assert not driver.writes
    # An element still follows the same native component in its new position.
    driver.button["attributes"]["bounds"] = "[420,7][520,43]"
    app.element("Save").click()
    assert driver.writes == [("click", "click 470 25")]


def test_device_scope_and_shortcuts(phone, driver):
    harmony.go_back(phone)
    harmony.show_home_screen(phone)
    harmony.swipe(phone, "down")
    phone.scroll("down", at=(160, 480), pages=0.5)
    phone.press_key("Return")
    assert driver.writes[:2] == [("back", "keyEvent Back"), ("home", "keyEvent Home")]
    assert driver.writes[2][1].startswith("swipe 160 160 160 480 ")
    assert driver.writes[3][1].startswith("swipe 160 480 160 160 ")
    assert driver.writes[4][1] == "keyEvent 2054"


def test_disabled_global_input_does_not_disable_directed_input(driver):
    with harmony.connect(uuid4().hex, allow_global_input=False) as instance:
        with pytest.raises(ComputerUseError):
            harmony.go_back(instance)
        with pytest.raises(ComputerUseError):
            instance.gesture((70, 91)).move_to((70, 20)).perform()
        assert not driver.writes
        app = instance.app("editor")
        app.element("Save").click()
        app.read(view="image")
        assert app.gesture((70, 91)).move_to((70, 20)).perform().status == "dispatched"
    assert [name for name, _ in driver.writes] == ["click", "swipe"]


def test_exclusive_device_and_failed_start_release(driver):
    serial = uuid4().hex
    driver.lost = "connect"
    with pytest.raises(ComputerUseError):
        harmony.connect(serial)
    driver.lost = None
    with harmony.connect(serial):
        with pytest.raises(ComputerUseError, match="in use"):
            harmony.connect(serial)
        with harmony.connect(uuid4().hex):
            pass
    with harmony.connect(serial):
        pass


def test_unknown_write_never_replays_and_releases_reservation(phone, driver):
    driver.lost = "click"
    with pytest.raises(ComputerUseError) as exc:
        phone.app("editor").element("Save").click()
    assert exc.value.effect == "possible" and driver.count("click") == 1
    with harmony.connect(phone_controller(phone).port.serial) as second:
        assert "Save" in second.read(view="tree").text


def test_identical_labels_require_path_or_ref(phone, driver):
    driver.roots.append(component(42, "Button", "Save"))
    app = phone.app("editor")
    with pytest.raises(ComputerUseError, match="Several"):
        app.element("Save", timeout_ms=0)
    app.element(["form", "Save"]).click()
    assert driver.count("click") == 1


def test_unsupported_does_not_prepare(phone, driver):
    app = phone.app("reader")
    with pytest.raises(ComputerUseError):
        app.read(window=2)
    with pytest.raises(ComputerUseError):
        app.press_key("ctrl+alt+shift+q")
    assert driver.count("activate") == 0


@pytest.mark.parametrize("serial", ["", "-t other", "x;ls", "-h", "a\nb", None])
def test_target_is_explicit_and_never_interpolated(serial):
    with pytest.raises(ComputerUseError):
        harmony.connect(serial)


def test_scene_without_focus_does_not_hide_device_screenshot_or_navigation(phone, driver, monkeypatch):
    reply = driver.reply

    def no_focus(name, command):
        if name == "foreground":
            return "Focus window: -1\n---CUA-PIDS---\n"
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", no_focus)
    image = phone.read(view="both")
    assert image.screenshot and "unavailable" in image.text
    harmony.go_back(phone)
    phone.click(at=(50, 50))
    with pytest.raises(ComputerUseError):
        phone.app("example.editor").read(view="image")
    assert [name for name, _ in driver.writes] == ["back", "click"]


def test_coordinates_and_element_targets_cannot_cross_sessions(phone, driver):
    app = phone.app("editor")
    first = app.element("Save").target
    app.read(view="image")
    point = app.point((31, 20))
    with harmony.connect(uuid4().hex) as other:
        for target in (point, first):
            with pytest.raises(ComputerUseError):
                other.click(target=target)
    assert not driver.writes


def test_already_focused_is_verified_without_claiming_a_dispatch(phone, driver):
    driver.editor["attributes"]["focused"] = "true"
    result = phone.app("editor").element("query").focus()
    assert result.status == "verified"
    assert result.impact.attempts[0].dispatch == "notDispatched"
    assert not driver.writes


def test_text_transfer_failure_does_not_select_the_existing_value(phone, driver, monkeypatch):
    driver.editor["attributes"]["focused"] = "true"
    run = driver.run

    async def fail_staging(name, *args, **options):
        if name == "stageText":
            raise ComputerUseError(
                {"code": "execution_failed", "effect": "none", "target": "device", "detail": "no space"}
            )
        return await run(name, *args, **options)

    monkeypatch.setattr(Hdc, "run_hdc", staticmethod(fail_staging))
    with pytest.raises(ComputerUseError, match="no space") as exc:
        phone.app("editor").element("query").type_text("replacement", replace=True)
    assert exc.value.effect == "none"
    assert not driver.writes and driver.count("removeText") == 1


def test_readback_timeout_keeps_dispatched_receipt(phone, driver, monkeypatch):
    reply = driver.reply

    def lose_readback(name, command):
        if name == "foreground" and driver.writes:
            raise TimeoutError
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", lose_readback)
    result = phone.app("editor").element("Save").click()
    assert result.status == "dispatched" and result.observation_status == "unavailable"
    assert result.observation_error.session_usable and driver.count("click") == 1


@pytest.mark.parametrize("empty", ["first_readback", "every_readback", "write"])
def test_zero_byte_hdc_reply_only_repeats_a_read_once(phone, driver, monkeypatch, empty):
    original = driver.run
    lost = []

    async def without_reply(name, *args, **kwargs):
        result = await original(name, *args, **kwargs)
        if empty == "write":
            drop = name == "click"
        else:
            readback = name == "layout" and driver.writes
            drop = readback and (not lost or empty == "every_readback")
        if drop:
            lost.append(name)
            return b""
        return result

    monkeypatch.setattr(Hdc, "run_hdc", staticmethod(without_reply))
    button = phone.app("editor").element("Save")
    if empty == "write":
        with pytest.raises(ComputerUseError) as error:
            button.click()
        assert error.value.effect == "possible" and lost == ["click"]
    else:
        result = button.click()
        assert result.status == "dispatched"
        assert result.observation_status == ("available" if empty == "first_readback" else "unavailable")
        assert len(lost) == (1 if empty == "first_readback" else 2)
    assert driver.count("click") == 1


def test_application_preparation_remains_visible_on_missing_target(phone, driver):
    with pytest.raises(ComputerUseError, match="Requested foreground") as exc:
        phone.app("reader").element("missing", timeout_ms=0)
    assert exc.value.effect == "partial"
    assert driver.count("activate") == 1 and not driver.writes


def test_activation_does_not_count_as_a_dispatched_click(phone, driver):
    saved = phone.app("editor").element("Save")
    driver.active = "example.reader"
    driver.fail = "click"
    with pytest.raises(ComputerUseError) as exc:
        saved.click()
    attempt = exc.value.impact["attempts"][0]
    assert attempt["preparation_only"] and attempt["dispatch"] == "notDispatched"
    assert exc.value.effect == "partial" and not driver.writes


def test_hdc_unmatched_target_is_not_a_successful_process_or_uncertain_write(monkeypatch):
    async def unmatched(*_, **kwargs):
        # HDC 3.2.0f exits zero when it cannot match a connection key.
        return b"[Fail]Not match target founded, check connect-key please\r\n"

    monkeypatch.setattr(Hdc, "run_hdc", unmatched)
    for write in (False, True):
        client = Hdc("unplugged", "hdc")
        with pytest.raises(ComputerUseError, match="hdc list targets") as caught:
            asyncio.run(client.shell("probe", "echo", write=write))
        assert caught.value.effect == "none"
        assert caught.value.code == "input_unavailable"
        assert client.retired


def test_read_only_probe_reports_counts_without_names_content_or_device_key(driver, capsys):
    from computer_use_harmonyos.__main__ import main

    serial = uuid4().hex
    assert main([serial]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == {"status": "ok", "applications": 2, "element_refs": 5, "screen_pixels": [320, 640]}
    driver.lost = "layout"
    assert main([serial]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "status": "partial",
        "applications": 2,
        "element_refs": 0,
        "screen_pixels": [320, 640],
    }
    driver.lost = "connect"
    assert main([serial]) == 1
    assert json.loads(capsys.readouterr().out) == {"status": "error", "connection": "execution_failed"}
    assert not driver.writes and driver.count("activate") == 0


def test_scroll_on_wrapper_uses_its_own_scrollable_column(phone, driver):
    column = component(69, "Column", "values", scrollable="true", bounds="[90,120][230,520]")
    driver.roots = [component(68, "Column", "container", [column], bounds="[90,120][230,520]")]
    app = phone.app("editor")
    app.element("container").scroll("down")
    name, command = driver.writes[-1]
    assert name == "swipe"
    x0, y0, x1, y1 = map(int, command.split()[1:5])
    assert 90 < x0 == x1 < 230 and 120 < y1 < y0 < 520


def test_harmony_gesture_keeps_delivered_pixels_and_returns_one_receipt(phone, driver):
    app = phone.app("editor")
    app.read(view="image")
    result = app.gesture((70, 91)).move_to((70, 20), duration=0.3).perform()
    assert result.status == "dispatched"
    assert len(driver.writes) == 1
    assert driver.writes[0][1].startswith("swipe 70 91 70 20 ")


def test_scrolling_a_child_uses_parent_viewport_but_does_not_change_lanes(phone, driver):
    item = component(87, "Text", "row", bounds="[104,160][161,210]")
    inner = component(86, "List", "inner", [item], scrollable="true", bounds="[90,125][172,500]")
    driver.roots = [component(85, "Scroll", "outer", [inner], scrollable="true", bounds="[10,70][305,600]")]
    phone.app("editor").element("row").scroll("up", pages=0.2)
    x, y, end_x, end_y = map(int, driver.writes[-1][1].split()[1:5])
    assert 90 < x == end_x < 172 and 125 < y < end_y < 500 and end_y - y == 75


def test_inferred_scroll_never_chooses_system_edge_or_another_column(phone, driver):
    driver.roots = [component(85, "Column", "outer", bounds="[0,0][80,100]")]
    phone.app("editor").element("outer").scroll("down")
    x, y, end_x, end_y = map(int, driver.writes[-1][1].split()[1:5])
    assert 0 < x == end_x < 80 and 0 < end_y < y < 100


def test_known_uitest_coordinate_rejection_does_not_end_the_session(monkeypatch):
    async def reply(hdc, name, *args, **kwargs):
        marker = re.search(r"CUA_[0-9a-f]{32}_", args[-1])[0]
        return f"Please confirm that the coordinate values are correct. \n\nUSAGE : \nhelp\n{marker}1\n".encode()

    monkeypatch.setattr(Hdc, "run_hdc", reply)
    hdc = Hdc("sim", "hdc")
    with pytest.raises(ComputerUseError) as rejected:
        asyncio.run(hdc.shell("swipe", "uitest uiInput swipe 4 8 4 0 400", write=True))
    assert rejected.value.effect == "none"
    assert not hdc.retired
    with pytest.raises(ComputerUseError) as unknown:
        asyncio.run(hdc.shell("type", "uitest uiInput text", write=True))
    assert unknown.value.effect == "possible" and hdc.retired


def test_slot_identity_tracks_a_visible_choice_not_its_recycled_position(phone, driver):
    rows = [
        component(
            200 + i,
            "Text",
            str(i),
            clickable="true" if i != 2 else "false",
            bounds=f"[120,{40 + i * 40}][210,{80 + i * 40}]",
        )
        for i in range(5)
    ]
    parent = component(190, "Column", "choices", rows, scrollable="true", bounds="[120,80][210,200]")
    driver.roots = [parent, driver.button]
    app = phone.app("editor")
    original = app.element("3")
    button = app.element("Save")
    assert "clickable '4'" not in app.read().text
    for i, row in enumerate(rows):
        row["attributes"]["text"] = str(i + 1)
    driver.button["attributes"]["text"] = "Saved"
    with pytest.raises(ComputerUseError) as caught:
        original.click()
    assert caught.value.code == "stale_target" and caught.value.effect == "none"
    assert not driver.writes
    button.click()
    assert driver.writes[-1][1].startswith("click 60 50")
    parent["attributes"]["bounds"] = "[120,40][210,240]"
    app.element("5").click()
    assert driver.writes[-1][1].startswith("click 165 220")


def test_scroll_readback_waits_for_local_motion_only(phone, driver, monkeypatch):
    item = component(77, "Text", "row", bounds="[125,150][210,190]")
    panel = component(78, "List", "values", [item], scrollable="true", bounds="[120,120][215,400]")
    clock = component(79, "Text", "clock", bounds="[220,10][310,65]")
    driver.roots = [panel, clock]
    reads = []
    reply = driver.reply

    def moving(name, command):
        if name == "layout" and driver.writes:
            reads.append(len(reads))
            clock["attributes"]["text"] = f"tick{len(reads)}"
            item["attributes"]["text"] = f"step{min(3, len(reads))}"
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", moving)
    action = phone.app("editor").element("values").scroll("down")
    assert "step3" in action.observation.text
    assert 4 <= len(reads) < 11
    assert len(driver.writes) == 1


@pytest.mark.parametrize("late_snap", [False, True])
def test_fling_tracks_the_row_after_selection_stops_changing(phone, driver, monkeypatch, late_snap):
    from computer_use.mobile import observation

    row = component(77, "Text", "selected", bounds="[125,150][210,190]")
    driver.roots = [component(78, "List", "rows", [row], scrollable="true", bounds="[120,120][215,400]")]
    reply = driver.reply
    samples = []
    monkeypatch.setattr(observation, "time", SimpleNamespace(monotonic=lambda: len(samples) * 0.12))

    def snap(name, command):
        if name == "layout" and driver.writes:
            samples.append(name)
            y = 150 + min(18, len(samples))
            # Deceleration can leave the same rounded integer coordinates
            # for several frames before the final snap to a different row.
            if late_snap and len(samples) >= 22:
                y = 174
                row["attributes"]["text"] = "next"
            row["attributes"]["bounds"] = f"[125,{y}][210,{y + 40}]"
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", snap)
    app = phone.app("editor")
    app.read(view="image")
    action = app.gesture((162, 310)).move_to((162, 170), duration=0.15).perform()
    latest = phone_controller(phone).port.latest[1]
    if late_snap:
        assert "next" in action.observation.text
    else:
        assert latest.find([{"name": "selected"}]).rect == (125, 168, 210, 208)
    assert "in progress" not in action.observation.text and len(driver.writes) == 1


def test_scrolling_at_a_point_uses_the_local_viewport_without_moving_the_start(driver, phone):
    scroll = component(78, "List", "values", scrollable="true", bounds="[120,120][215,400]")
    driver.roots = [scroll]
    phone.scroll("down", at=(152, 330), pages=0.5)
    assert driver.writes[-1][1].startswith("swipe 152 330 152 190 ")


def test_ime_changes_capture_geometry_without_rebinding_an_editor(phone, driver, monkeypatch):
    read = driver.reply
    keyboard = False

    def windows(name, command):
        report = read(name, command)
        if name == "foreground":
            z = 102 if keyboard else -1
            report = f"Keyboard 0 444 25 2105 102 0 {z} 0 [ 0 0 320 640 ]\n" + report
        return report

    monkeypatch.setattr(driver, "reply", windows)
    app = phone.app("editor")
    editor = app.element("query")
    app.read(view="image")
    before = app.point((28, 32))
    keyboard = True
    with pytest.raises(ComputerUseError) as caught:
        app.gesture(before).perform()
    assert caught.value.code == "stale_target" and not driver.writes
    editor.click()
    assert len(driver.writes) == 1
    app.read(view="image")
    app.click(at=(35, 40))
    assert len(driver.writes) == 2


def test_visible_keyguard_stops_activation_and_unbound_input(phone, driver, monkeypatch):
    read = driver.reply

    def windows(name, command):
        report = read(name, command)
        if name == "foreground":
            report = "Lock 0 444 25 2110 1 0 2000 0 [ 0 0 320 640 ]\n" + report
        return report

    monkeypatch.setattr(driver, "reply", windows)
    for op in (lambda: phone.app("reader").read(), lambda: phone.click(at=(35, 40))):
        with pytest.raises(ComputerUseError) as caught:
            op()
        assert caught.value.code == "input_unavailable"
    assert not driver.writes and driver.count("activate") == 0


def test_motion_between_slots_does_not_expose_off_lane_options(phone, driver):
    # Animating text cells can have gaps, overlaps and hidden siblings.
    edges = [(10, 40), (40, 80), (80, 122), (110, 152), (154, 198), (198, 240), (240, 280)]
    rows = [
        component(
            200 + i, "Text", f"item{i}", clickable="true" if i != 3 else "false", bounds=f"[120,{top}][210,{bottom}]"
        )
        for i, (top, bottom) in enumerate(edges)
    ]
    driver.roots = [component(190, "Column", "lane", rows, scrollable="true", bounds="[120,80][210,200]")]
    app = phone.app("editor")
    body = app.read(view="tree").text
    assert "item0" not in body and "item6" not in body
    old = app.element("item2")
    rows[2]["attributes"]["text"] = "other"
    with pytest.raises(ComputerUseError) as error:
        old.click()
    assert error.value.code == "stale_target" and not driver.writes


def test_global_scroll_settles_before_next_tap_without_explicit_observe(phone, driver, monkeypatch):
    row = component(201, "Text", "first", bounds="[110,190][200,230]")
    driver.roots = [component(200, "List", "lane", [row], scrollable="true", bounds="[100,110][230,480]")]
    reads = []
    reply = driver.reply

    def changing(name, command):
        if name == "layout" and len(driver.writes) == 1:
            reads.append(True)
            row["attributes"]["text"] = f"current {min(3, len(reads))}"
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", changing)
    phone.scroll("down", at=(160, 220), pages=0.1)
    phone.click(at=(160, 220))
    assert 4 <= len(reads) < 11
    assert [name for name, _ in driver.writes] == ["swipe", "click"]


@pytest.mark.parametrize("empty_pad", [False, True])
def test_short_choice_lane_returns_settled_content_and_expires_old_option(phone, driver, monkeypatch, empty_pad):
    rows = [
        component(301, "Text", "Previous", clickable="true", bounds="[120,80][210,120]"),
        component(302, "Text", "Current", clickable="false", bounds="[120,120][210,180]"),
    ]
    if empty_pad:
        rows.append(component(303, "Text", "", clickable="true", bounds="[120,180][210,220]"))
    driver.roots = [component(300, "Column", "lane", rows, scrollable="true", bounds="[120,40][210,260]")]
    phase = []
    reply = driver.reply

    def animating(name, command):
        if name == "layout" and driver.writes:
            phase.append(True)
            if len(phase) == 2:
                rows[0]["attributes"].update(text="Another")
                rows[1]["attributes"].update(text="Previous")
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", animating)
    target = phone.app("editor").element("Previous")
    result = target.click()
    assert "Another" in result.observation.text
    with pytest.raises(ComputerUseError) as caught:
        target.click()
    assert caught.value.code == "stale_target" and len(driver.writes) == 1


@pytest.mark.parametrize("intent", ["click", "focus"])
def test_keyboard_arrives_after_editor_already_looks_stationary(phone, driver, monkeypatch, intent):
    app = phone.app("editor")
    editor = app.element("query")
    app.read(view="image")
    old = app.point((24, 110))
    reply = driver.reply
    reads = []

    def delayed(name, command):
        if name == intent:
            driver.editor["attributes"]["focused"] = "true"
        response = reply(name, command)
        if name == "foreground" and driver.writes:
            reads.append(True)
            if len(reads) >= 5:
                response = "IME 0 444 25 2105 102 0 99 0 [ 0 350 320 290 ]\n" + response
        return response

    monkeypatch.setattr(driver, "reply", delayed)
    getattr(editor, intent)()
    with pytest.raises(ComputerUseError) as error:
        app.click(at=old)
    assert error.value.code == "stale_target" and error.value.effect == "none"
    assert [kind for kind, _ in driver.writes] == [intent]


@pytest.mark.parametrize("global_input", [True, False])
def test_delayed_keyboard_commit_is_observed_without_replaying_input(phone, driver, monkeypatch, global_input):
    driver.editor["attributes"]["focused"] = "true"
    app = phone.app("editor")
    editor = app.element("query")
    reply = driver.reply
    samples = []

    def delayed(name, command):
        if name == "layout" and driver.writes:
            samples.append(name)
            if len(samples) == 2:
                driver.editor["attributes"]["text"] = "Initial中文"
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", delayed)
    if global_input:
        phone.type_text("中文")
        assert editor.read_text().text == "Initial中文"
    else:
        assert "Initial中文" in editor.type_text("中文").observation.text
    assert [kind for kind, _ in driver.writes] == ["text"]


def test_frame_rotation_can_precede_the_window_manager_report(phone, driver, monkeypatch):
    app = phone.app("editor")
    app.read(view="image")
    old = app.point((35, 90))
    reply = driver.reply

    def physical_frame(name, command):
        if name != "screen":
            return reply(name, command)
        with monkeypatch.context() as current:
            current.setattr(driver, "size", (640, 320))
            return reply(name, command)

    monkeypatch.setattr(driver, "reply", physical_frame)
    capture = presented_capture(app.read(view="image").screenshot)
    assert Image.open(io.BytesIO(capture)).size == (640, 320)
    with pytest.raises(ComputerUseError) as caught:
        app.click(at=old)
    assert caught.value.code == "stale_target" and caught.value.effect == "none"
    assert not driver.writes


def test_rotated_during_capture_delivers_matching_tree_and_image(phone, driver, monkeypatch):
    app = phone.app("editor")
    reply = driver.reply

    def rotated(name, command):
        result = reply(name, command)
        if name == "screen" and driver.count("screen") == 1:
            driver.size = (640, 320)
            driver.button["attributes"]["bounds"] = "[420,7][520,43]"
        return result

    monkeypatch.setattr(driver, "reply", rotated)
    fresh = app.read(view="both", full=True)
    assert fresh.screenshot and Image.open(io.BytesIO(presented_capture(fresh.screenshot))).size == driver.size
    assert "(420, 7, 100, 36)" in fresh.text
    assert driver.count("screen") == 2 and driver.count("activate") == 0 and not driver.writes
    app.click(at=(470, 25))
    assert driver.writes == [("click", "click 470 25")]


def test_transient_no_focus_while_reading_the_new_foreground(phone, driver, monkeypatch):
    reply = driver.reply

    def switching(name, command):
        if name == "foreground" and driver.count("foreground") == 1:
            return "Focus window: -1\n---CUA-PIDS---\n"
        return reply(name, command)

    monkeypatch.setattr(driver, "reply", switching)
    assert "Save" in phone.read(view="tree").text
    assert driver.count("activate") == 0 and not driver.writes


def test_guard_single_dump_for_all_legacy_gesture_targets(phone, driver):
    app = phone.app("editor")
    driver.other["attributes"]["bounds"] = "[10,150][110,210]"
    app.gesture(app.element("Save")).move_to(app.element("Other")).perform()
    (script,) = [args[-1] for name, *args in driver.calls if name == "swipe"]
    assert script.count("trap 'rm -f ") == script.count("uitest dumpLayout") == 1
    assert '"accessibilityId":"11"' in script and '"accessibilityId":"17"' in script
