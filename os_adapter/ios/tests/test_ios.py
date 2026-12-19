# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import base64
import io
import json
import plistlib
from functools import partial
from pathlib import Path
from uuid import uuid4

import computer_use_ios as ios
import httpx
import pytest
from computer_use import Computer, ComputerUseError
from computer_use_ios import wda
from computer_use_ios.elements import ELEMENT
from PIL import Image


class XCTest:
    def __init__(self):
        self.active = "example.a"
        self.pid = 10
        self.events = []
        self.after_click = None
        self.empty = 0
        self.only_app = 0
        self.state = 3
        self.fail = None
        self.text = "OK"
        self.node = "123"
        self.row = None
        self.wrapper = None
        self.starts = 0
        self.sessions = []
        self.build = None
        self.closes = 0
        self.reject_session = False
        self.rejection_message = "WDA unavailable"
        self.input_version = "1"
        self.reject_input = None
        self.focus_target = None
        self.snapshot_queries = False
        self.orientation = 1
        self.keyboard = False
        self.locked = False
        self.timed_touch = 1
        self.on_enumerate = None

    def __call__(self, request):
        path = request.url.path.removeprefix("/session/s/")
        body = json.loads(request.content) if request.content else {}
        if path == "/session":
            self.starts += 1
            self.sessions.append(body["capabilities"]["alwaysMatch"])
            if self.build:
                self.build(self.sessions[-1])
            if self.reject_session:
                return httpx.Response(
                    500, json={"value": {"error": "session not created", "message": self.rejection_message}}
                )
            return httpx.Response(200, json={"value": {"sessionId": "s", "capabilities": {}}})
        if request.method == "DELETE":
            self.closes += 1
            return httpx.Response(200, json={"value": None})
        if path == "execute/sync":
            path = body["script"].removeprefix("mobile: ")
            body = next(iter(body["args"]), {})
        self.events.append((path, body))
        if self.fail == path:
            raise httpx.ReadTimeout("lost response")
        if self.reject_input and self.reject_input[0] == path:
            return httpx.Response(
                400, json={"value": {"error": "element not visible", "message": self.reject_input[1]}}
            )
        value = None
        if path == "activeAppInfo":
            value = {"bundleId": self.active, "pid": self.pid}
            value.update(cuaOrientation=self.orientation, cuaLocked=self.locked, cuaTouch=self.timed_touch)
            if self.focus_target:
                value["cuaFocus"] = self.focus_target
            if self.snapshot_queries:
                value["cuaSnapshot"] = True
        elif path == "isKeyboardShown":
            value = self.keyboard
        elif path == "element/active":
            return httpx.Response(404, json={"value": {"error": "no such element", "message": "No AX focus"}})
        elif path == "queryAppState":
            value = self.state
        elif path in ("activateApp", "launchApp"):
            self.active = body["bundleId"]
        elif path in ("elements", "element/row/elements", "element/123/elements"):
            if self.on_enumerate:
                self.on_enumerate()
            if self.empty:
                self.empty -= 1
                value = []
            else:
                value = [
                    {
                        ELEMENT: self.node,
                        "type": "XCUIElementTypeButton",
                        "label": self.text,
                        "enabled": True,
                        "displayed": True,
                        "rect": {"x": 0, "y": 0, "width": 5, "height": 8},
                    }
                ]
                if self.only_app:
                    value[0].update({ELEMENT: "root", "type": "XCUIElementTypeApplication", "label": "Example"})
                    self.only_app -= 1
                if body["value"] == "TRUEPREDICATE":
                    value.append({**value[0], ELEMENT: "456", "label": "Hidden", "displayed": False})
                row_query = path == "element/row/elements" and self.snapshot_queries
                if self.row and (path == "elements" or row_query):
                    value.insert(
                        0,
                        {
                            **value[0],
                            ELEMENT: "row",
                            "type": "XCUIElementTypeCell",
                            "attribute/name": self.row,
                            "label": "Task",
                        },
                    )
                if self.wrapper:
                    value.append({**value[0], ELEMENT: "wrapper", "type": self.wrapper})
        elif path == "element/row/attribute/name":
            value = self.row
        elif path.endswith("/attribute/cuaInputVersion"):
            value = self.input_version
        elif path.endswith("/click") and self.after_click:
            self.after_click()
        elif path == "window/rect":
            value = {"width": 10, "height": 20}
        elif path.endswith("/elements"):
            value = []
        elif path == "screenshot":
            buf = io.BytesIO()
            Image.new("RGB", (30, 60)).save(buf, format="PNG")
            value = base64.b64encode(buf.getvalue()).decode()
        elif path.endswith("attribute/value"):
            value = self.text
        return httpx.Response(200, json={"value": value})

    def text_sequence(self, changes, final):
        def advance():
            self.text = next(changes, final)

        self.on_enumerate = advance

    def commands(self, name):
        return [body for path, body in self.events if path == name]


@pytest.fixture(name="driver")
def driver_fixture(monkeypatch, tmp_path):
    native = XCTest()
    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=httpx.MockTransport(native), **kwargs))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("APPIUM_HOME", raising=False)
    return native


@pytest.fixture(name="phone")
def phone_fixture(driver):
    session = ios.connect("TEST-1")
    yield session
    session.close()


def test_list_apps_keeps_mobile_identity_without_desktop_window_counts(phone, monkeypatch):
    from computer_use_ios import device

    def installed_apps(udid):
        return {"example.a": {"CFBundleDisplayName": "Example"}}, {"example.a"}

    monkeypatch.setattr(device, "_simulator_apps", installed_apps)
    (app,) = phone.list_apps()
    assert app.display_name == "Example" and app.identifier == "example.a" and app.is_running
    assert app.visible_window_count is None and app.window_titles == ()


def test_legacy_device_buttons_through_computer_pipeline(driver, phone):
    driver.timed_touch = 0
    assert isinstance(phone, Computer)
    assert ios.show_home_screen(phone).status == "dispatched"
    assert ios.swipe(phone, "left").status == "dispatched"
    assert driver.commands("pressButton") == [{"name": "home"}]
    assert driver.commands("swipe") == [{"direction": "left"}]


def test_readback_during_transition_retries_only_observation(driver, phone):
    driver.after_click = partial(setattr, driver, "empty", 1)
    result = phone.app("example.a").element("OK").click()
    assert result.observation_status == "available"
    assert "OK" in result.observation.text
    assert len(driver.commands("element/123/click")) == 1


def test_explicit_read_waits_for_transient_empty_tree(driver, phone):
    driver.empty = 1
    assert "OK" in phone.app("example.a").read().text
    assert len(driver.commands("elements")) == 2


def test_first_read_and_readback_wait_through_multiple_empty_frames(driver, phone):
    app = phone.app("example.a")
    driver.empty = 2
    assert "OK" in app.read().text
    driver.after_click = partial(setattr, driver, "empty", 2)
    result = app.element(1).click()
    assert result.observation_status == "available"
    assert "OK" in result.observation.text
    assert len(driver.commands("element/123/click")) == 1


def test_app_only_frame_after_navigation_is_not_the_next_page(driver, phone):
    driver.snapshot_queries = True
    driver.after_click = partial(setattr, driver, "only_app", 2)
    result = phone.app("example.a").element("OK").click()
    assert "button 'OK'" in result.observation.text
    assert len(driver.commands("element/123/click")) == 1
    assert len([c for c in driver.commands("elements") if c["value"] == "cua:after"]) == 1


def test_persistent_app_only_page_is_still_readable(driver, phone):
    driver.only_app = 10
    assert "application 'Example'" in phone.app("example.a").read().text
    assert len(driver.commands("elements")) == 1


def test_app_only_frame_after_launch_retries_without_launching_again(driver, phone):
    driver.state = 1
    driver.only_app = 1
    assert "button 'OK'" in phone.app("example.b").read().text
    assert len(driver.commands("launchApp")) == 1
    assert len(driver.commands("elements")) == 2


def test_persistent_app_only_readback_keeps_the_root_after_bounded_wait(driver, phone):
    driver.after_click = partial(setattr, driver, "only_app", 10)
    result = phone.app("example.a").element("OK").click()
    assert "application 'Example'" in result.observation.text
    assert len(driver.commands("element/123/click")) == 1
    assert driver.only_app == 6


def test_empty_frame_does_not_reactivate_after_foreground_change(driver, phone):
    driver.empty = 3
    driver.on_enumerate = partial(setattr, driver, "active", "example.b")
    with pytest.raises(ComputerUseError, match="Foreground"):
        phone.app("example.a").read()
    assert not driver.commands("activateApp")
    assert len(driver.commands("elements")) == 1


def test_wait_for_transition_is_limited_to_first_read_back(driver, phone):
    driver.snapshot_queries = True
    app = phone.app("example.a")
    app.read()
    driver.after_click = partial(setattr, driver, "empty", 1)
    assert app.element(1).click().observation_status == "available"
    assert [args["value"] for args in driver.commands("elements")] == ["cua:compact", "cua:after", "cua:compact"]


def test_switch_during_presentation_never_publishes_a_foreign_tree(driver, phone):
    driver.snapshot_queries = True
    app = phone.app("example.a")
    original = app.element("OK")
    driver.on_enumerate = partial(setattr, driver, "active", "example.b")
    result = original.click()
    assert result.status == "dispatched" and result.observation_status == "unavailable"
    assert not driver.commands("activateApp")
    assert len(driver.commands("element/123/click")) == 1


def test_scoped_read_does_not_lose_the_containing_record(driver, phone):
    driver.row = "entry-1"
    driver.snapshot_queries = True
    app = phone.app("example.a")
    app.read()
    child = app.element(2)
    assert "[2] button" in child.read().text
    driver.row = "entry-2"
    with pytest.raises(ComputerUseError, match="reused"):
        app.element(2).click()


def test_current_keyboard_input_is_bound_to_this_foreground_only(driver, phone):
    driver.focus_target = "cua-focus-10"
    app = phone.app("example.a")
    app.type_text("Chef's notes")
    assert driver.commands("element/cua-focus-10/value") == [{"text": "Chef's notes"}]
    driver.focus_target = "cua-focus-11"
    driver.pid = 11
    driver.reject_input = ("element/cua-focus-11/value", "CUA_INPUT_REJECTED No keyboard.")
    with pytest.raises(ComputerUseError, match="No keyboard") as caught:
        phone.press_key("Return")
    assert caught.value.effect == "none"
    assert driver.commands("element/cua-focus-11/value") == [{"text": "\n"}]
    driver.reject_input = ("element/123/value", "CUA_INPUT_REJECTED Wrong target.")
    with pytest.raises(ComputerUseError, match="Wrong target"):
        app.element("OK").type_text("BOUND")
    assert driver.commands("element/123/value") == [{"text": "BOUND"}]
    assert not driver.commands("element/active") and not driver.commands("keys")


def test_unpatched_runner_has_no_blind_keyboard_fallback(driver, phone):
    with pytest.raises(ComputerUseError, match="No AX focus"):
        phone.app("example.a").type_text("lost")
    assert not driver.commands("keys")
    assert not any(path.endswith("/value") for path, _ in driver.events)


def test_recycled_cell_and_its_nested_control_do_not_rebind(driver, phone):
    driver.row = "entry-1"
    app = phone.app("example.a")
    app.read()
    row, child = app.element(1), app.element(2)
    driver.text = "New label"
    child.click()
    driver.row = "entry-2"
    for old in (row, child):
        with pytest.raises(ComputerUseError, match="reused"):
            old.click()
    changed = app.read()
    assert "[1] cell" not in changed.text and "[2] button" not in changed.text
    app.element("New label").click()
    assert len(driver.commands("element/123/click")) == 2


def test_foreground_once_and_no_restore_after_navigation(driver, phone):
    app = phone.app("example.b")
    assert not driver.events
    assert "OK" in app.read().text
    driver.after_click = partial(setattr, driver, "active", "example.c")
    result = app.element(1).click()
    assert result.status == "dispatched"
    assert result.observation_status == "unavailable"
    assert "example.c" in phone.read(view="tree").text
    assert driver.commands("activateApp") == [{"bundleId": "example.b"}]


def test_swiftui_button_and_its_same_frame_wrapper_are_one_choice(driver, phone):
    driver.wrapper = "XCUIElementTypeOther"
    app = phone.app("example.a")
    app.element("OK").click()
    assert driver.commands("element/123/click") == [{}]
    driver.wrapper = "XCUIElementTypeButton"
    with pytest.raises(ComputerUseError, match="Multiple"):
        app.element("OK")


def test_device_cannot_be_redirected_by_capabilities(driver):
    with pytest.raises(ComputerUseError):
        ios.connect("TEST-1", capabilities={"appium:options": {"udid": "TEST-2"}})
    assert not driver.starts


def test_bad_selector_has_no_activation_side_effect(driver, phone):
    with pytest.raises(ComputerUseError):
        phone.app("example.b").element([])
    assert not driver.commands("activateApp")


def test_no_global_input(driver):
    phone = ios.connect("TEST-2", allow_global_input=False)
    try:
        with pytest.raises(ComputerUseError):
            ios.show_home_screen(phone)
        assert not driver.commands("pressButton")
        with pytest.raises(ComputerUseError):
            phone.gesture((3, 7)).hold(0.1).perform()
        assert not driver.commands("actions")
        app = phone.app("example.a")
        assert app.element("OK").click().status == "dispatched"
        assert app.gesture(app.element("OK")).hold(0.1).perform().status == "dispatched"
        assert len(driver.commands("actions")) == 1
    finally:
        phone.close()


def test_same_device_exclusive_and_released(driver, phone):
    with pytest.raises(ComputerUseError, match="already in use"):
        ios.connect("test-1")
    assert driver.starts == 1
    phone.close()
    ios.connect("TEST-1").close()
    assert driver.closes == 2


def test_failed_start_releases_reservation(driver):
    driver.reject_session = True
    with pytest.raises(ComputerUseError, match="WDA unavailable"):
        ios.connect("TEST-3")
    driver.reject_session = False
    ios.connect("TEST-3").close()
    assert driver.starts == 2


def test_write_impact_records_foreground_change_and_partial_replace(driver, phone):
    app = phone.app("example.a")
    field = app.element("OK")
    driver.active = "example.b"
    result = field.click()
    assert result.impact.attempts[0].preparation == ("activateApp",)
    assert result.impact.attempts[0].dispatch == "dispatched"
    driver.fail = "element/123/value"
    with pytest.raises(ComputerUseError) as caught:
        field.type_text("different", replace=True)
    assert caught.value.effect == "partial"
    assert len(driver.commands("element/123/clear")) == 1
    assert len(driver.commands(driver.fail)) == 1


def test_preparation_stays_visible_when_read_fails(driver, phone):
    driver.fail = "elements"
    with pytest.raises(ComputerUseError) as caught:
        phone.app("example.b").read()
    assert caught.value.effect == "possible"
    assert "activateApp" in caught.value.detail


def test_visibility_is_snapshot_data_not_a_predicate_reapplied_on_every_input(driver, phone):
    app = phone.app("example.a")
    assert "Hidden" not in app.read(full=True).text
    assert driver.commands("elements")[0]["value"] == "TRUEPREDICATE"
    app.element(1).click()
    assert driver.commands("element/123/click") == [{}]


def test_snapshot_filters_are_data_and_keep_list_record_identity(driver, phone):
    driver.snapshot_queries = True
    driver.row = "entry-1"
    driver.text = 'Mother\'s "a\\b" %@\n中文'
    app = phone.app("example.a")
    path = [{"role": "button", "name": driver.text}]
    ref = app.element(path)
    app.read()
    app.read(full=True)
    args = [c["value"] for c in driver.commands("elements")]
    assert args[0].startswith("cua:")
    assert json.loads(args[0][4:]) == path[0]
    assert args[1:] == ["cua:compact", "cua:full"]
    driver.text = "Changed"
    assert ref.read_text().text == "Changed"
    driver.row = "entry-2"
    with pytest.raises(ComputerUseError, match="reused"):
        ref.click()
    assert not driver.commands("element/123/click")


def test_scoped_tree_uses_the_returned_root_without_a_second_full_tree(driver, phone):
    driver.snapshot_queries = True
    driver.row = "entry-1"
    app = phone.app("example.a")
    item = app.element("Task")
    driver.events.clear()
    assert "Task" in item.read().text
    assert len(driver.commands("element/row/elements")) == 1
    assert driver.commands("element/row/elements")[0]["value"] == "cua:full"
    assert not driver.commands("elements")


def test_element_read_includes_leaf(driver, phone):
    button = phone.app("example.a").element("OK")
    assert "OK" in button.read().text


def test_no_replay_on_lost_write_and_lease_released_after_retirement(driver, phone):
    button = phone.app("example.a").element("OK")
    driver.fail = "element/123/click"
    with pytest.raises(ComputerUseError) as caught:
        button.click()
    assert caught.value.effect == "possible"
    assert len(driver.commands(driver.fail)) == 1
    assert driver.closes == 1
    with pytest.raises(ComputerUseError):
        button.click()
    ios.connect("TEST-1").close()


def test_every_appium_request_reports_progress_to_the_mcp_watchdog(driver, phone, monkeypatch):
    events = []
    monkeypatch.setattr("computer_use.diagnostics._handler", events.append)
    phone.app("example.a").read()
    commands = [e for e in events if e["kind"] in ("command_start", "command_end")]
    assert len(commands) == 2 * len(driver.events)
    for start, end in zip(commands[::2], commands[1::2], strict=True):
        assert start["kind"] == "command_start"
        assert end["status"] == "ok"
        assert start["traceId"] == end["traceId"]


def test_ended_instance_is_not_relaunched_for_a_retained_element(driver, phone):
    app = phone.app("example.a")
    item = app.element("OK")
    driver.state, driver.active = 1, "example.b"
    with pytest.raises(ComputerUseError, match="exited"):
        item.click()
    assert not driver.commands("launchApp")
    driver.pid += 1
    assert "OK" in app.read().text
    with pytest.raises(ComputerUseError, match="exited"):
        item.click()
    assert driver.commands("launchApp") == [{"bundleId": "example.a"}]
    assert not driver.commands("element/123/click")


def test_partial_screen_pixels_and_explicit_device_points(driver, phone):
    driver.fail = "elements"
    app = phone.app("example.a")
    assert app.read(view="both").screenshot is not None
    point = app.point((15, 30))
    phone.click(target=point)
    phone.read(view="image")
    phone.click(target=phone.point((9, 24)))
    phone.click(at=(8, 15))
    assert driver.commands("tap") == [{"x": 5, "y": 10}, {"x": 3, "y": 8}, {"x": 8, "y": 15}]


def test_reference_does_not_follow_repeated_name_and_cursor_is_consistent(driver, phone):
    app = phone.app("example.a")
    app.read()
    driver.node = "777"
    app.read()
    first = app.element(1)
    part = first.read_text(length=1)
    driver.text = "changed"
    assert first.read_text(cursor=part.next).text == "K"
    first.click()
    assert driver.commands("element/123/click") == [{}]
    assert not driver.commands("element/777/click")


def test_missing_receiver_support_is_local_to_targeted_input(driver, phone):
    driver.input_version = None
    item = phone.app("example.a").element("OK")
    for action in (item.click, lambda: item.type_text("NEW", replace=True)):
        with pytest.raises(ComputerUseError, match="WebDriverAgent") as caught:
            action()
        assert caught.value.effect == "none"
    assert not driver.commands("element/123/click") and not driver.commands("element/123/clear")
    assert item.read_text().text == "OK"
    phone.click(at=(3, 4))
    assert driver.commands("tap") == [{"x": 3, "y": 4}]


def test_receiver_rejection_never_replays_or_retires_the_session(driver, phone):
    item = phone.app("example.a").element("OK")
    driver.reject_input = ("element/123/click", "CUA_INPUT_REJECTED Another control receives the tap.")
    with pytest.raises(ComputerUseError) as caught:
        item.click()
    assert (caught.value.code, caught.value.effect) == ("input_unavailable", "none")
    assert len(driver.commands("element/123/click")) == 1
    driver.reject_input = ("element/123/clear", "CUA_INPUT_PARTIAL Focus moved.")
    with pytest.raises(ComputerUseError) as caught:
        item.type_text("NEW", replace=True)
    assert (caught.value.code, caught.value.effect) == ("input_unavailable", "partial")
    assert len(driver.commands("element/123/clear")) == 1
    assert not driver.commands("element/123/value")
    driver.reject_input = None
    assert item.click().status == "dispatched"
    assert len(driver.commands("element/123/attribute/cuaInputVersion")) == 1


@pytest.fixture(name="simulator_runner")
def simulator_runner_fixture(driver, tmp_path, monkeypatch):
    source = tmp_path / "wda"
    native = tmp_path / "native"
    native.mkdir()
    (native / "CUAReceiver.h").write_text("checks")
    (native / "CUASnapshot.h").write_text("snapshot")
    (native / "receiver.patch").write_text("--- a/entry.m\n+++ b/entry.m\n@@ -1 +1 @@\n-plain\n+checked\n")
    monkeypatch.setattr(wda, "NATIVE", native)
    monkeypatch.setattr(wda, "_toolchain", lambda: "Xcode 27.2")
    lib = source / "WebDriverAgentLib"
    lib.mkdir(parents=True)
    (lib / "entry.m").write_text("plain\n")
    (source / "package.json").write_text("{}")
    (source / "WebDriverAgent.xcodeproj").mkdir()
    simulators = [str(uuid4()).upper() for _ in range(2)]
    for udid in simulators:
        device = tmp_path / "Library/Developer/CoreSimulator/Devices" / udid
        device.mkdir(parents=True)
        (device / "device.plist").write_bytes(plistlib.dumps({"runtime": "iOS-26-5"}))

    def build(caps):
        derived = Path(caps["appium:derivedDataPath"])
        if caps["appium:usePrebuiltWDA"]:
            return
        products = derived / "Build/Products"
        folder = products / "Debug-iphonesimulator"
        app = folder / "WebDriverAgentRunner-Runner.app"
        for binary in (
            app / "WebDriverAgentRunner-Runner",
            app / "PlugIns/WebDriverAgentRunner.xctest/WebDriverAgentRunner",
            folder / "WebDriverAgentLib.framework/WebDriverAgentLib",
        ):
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_bytes(b"simulator")
        (products / "WebDriverAgentRunner_iphonesimulator27.2-arm64.xctestrun").write_text("run")

    driver.build = build
    opts = {"appium:bootstrapPath": str(source), "appium:useSimpleBuildTest": True}
    return simulators, opts


def test_reconnect_and_another_simulator_use_isolated_verified_builds(driver, simulator_runner):
    (first, second), options = simulator_runner
    ios.connect(first, capabilities=options).close()
    with ios.connect(first, capabilities=options), ios.connect(second, capabilities=options):
        cold, warm, other = driver.sessions
        assert not cold["appium:usePrebuiltWDA"]
        for caps in (warm, other):
            assert caps["appium:usePrebuiltWDA"] and not caps["appium:useSimpleBuildTest"]
            assert not caps.get("appium:prebuildWDA")
            assert (Path(caps["appium:bootstrapPath"]) / "WebDriverAgentLib/CUASnapshot.h").read_text() == "snapshot"
        assert warm["appium:bootstrapPath"] != other["appium:bootstrapPath"]
        assert warm["appium:derivedDataPath"] != other["appium:derivedDataPath"]
        binary = "Build/Products/Debug-iphonesimulator/WebDriverAgentLib.framework/WebDriverAgentLib"
        (Path(warm["appium:derivedDataPath"]) / binary).write_bytes(b"edited")
        assert (Path(other["appium:derivedDataPath"]) / binary).read_bytes() == b"simulator"
    ios.connect(first, capabilities=options).close()
    assert (Path(driver.sessions[-1]["appium:derivedDataPath"]) / binary).read_bytes() == b"simulator"


def test_only_successful_compatible_simulator_builds_are_reused(driver, simulator_runner):
    (first, second), options = simulator_runner
    driver.reject_session = True
    with pytest.raises(ComputerUseError):
        ios.connect(first, capabilities=options)
    driver.reject_session = False
    ios.connect(second, capabilities=options).close()
    assert not driver.sessions[-1]["appium:usePrebuiltWDA"]
    ios.connect(first, capabilities=options).close()
    assert driver.sessions[-1]["appium:usePrebuiltWDA"]
    ios.connect("physical", capabilities=options).close()
    assert not driver.sessions[-1]["appium:usePrebuiltWDA"]
    source = Path(options["appium:bootstrapPath"]) / "WebDriverAgentLib/new.m"
    source.write_text("changed")
    ios.connect(first, capabilities=options).close()
    assert not driver.sessions[-1]["appium:usePrebuiltWDA"]
    (wda.NATIVE / "CUASnapshot.h").write_text("new")
    ios.connect(first, capabilities=options).close()
    assert not driver.sessions[-1]["appium:usePrebuiltWDA"]


def test_invalid_product_or_toolchain_change_forces_a_fresh_build(driver, simulator_runner, monkeypatch):
    (first, second), options = simulator_runner
    ios.connect(first, capabilities=options).close()
    shared = Path(driver.sessions[0]["appium:derivedDataPath"]).parents[1] / "simulator"
    next(shared.glob("Products/*.xctestrun")).write_bytes(b"truncated")
    ios.connect(second, capabilities=options).close()
    assert not driver.sessions[-1]["appium:usePrebuiltWDA"]
    ios.connect(first, capabilities=options).close()
    assert driver.sessions[-1]["appium:usePrebuiltWDA"]
    monkeypatch.setattr(wda, "_toolchain", lambda: "another Xcode")
    ios.connect(second, capabilities=options).close()
    assert not driver.sessions[-1]["appium:usePrebuiltWDA"]


def test_externally_managed_and_custom_builds_are_not_shared(simulator_runner):
    (first, _), options = simulator_runner
    local = "http://127.0.0.1:4723"
    assert not wda.prepare_runner(options, first, "http://remote:4723").options
    for option in ("appium:usePreinstalledWDA", "appium:useXctestrunFile"):
        assert not wda.prepare_runner({**options, option: True}, first, local).options
    custom = wda.prepare_runner({**options, "appium:xcodeConfigFile": "special.xcconfig"}, first, local)
    assert not custom.shared and not custom.options["appium:usePrebuiltWDA"]


@pytest.mark.parametrize("message", ["WDA unavailable", "xcodebuild exited with code 65"])
def test_rejected_prebuilt_runner_can_build_once_before_session_creation(driver, simulator_runner, message):
    driver.rejection_message = message
    (first, second), options = simulator_runner
    ios.connect(first, capabilities=options).close()
    build = driver.build

    def reject_prebuilt(caps):
        driver.reject_session = caps["appium:usePrebuiltWDA"]
        build(caps)

    driver.build = reject_prebuilt
    ios.connect(second, capabilities=options).close()
    assert [s["appium:usePrebuiltWDA"] for s in driver.sessions] == [False, True, False]
    assert driver.closes == 2


def test_unknown_session_outcome_cannot_start_a_second_agent(driver, simulator_runner):
    (first, second), options = simulator_runner
    ios.connect(first, capabilities=options).close()

    def lose_session_response(_):
        raise httpx.ReadTimeout("unknown session outcome")

    driver.build = lose_session_response
    with pytest.raises(ComputerUseError, match="unknown session outcome"):
        ios.connect(second, capabilities=options)
    assert [s["appium:usePrebuiltWDA"] for s in driver.sessions] == [False, True]


def test_app_gesture_inverts_scale_and_sends_one_touch_sequence(driver, phone):
    app = phone.app("example.a")
    app.read(view="image")
    g = app.gesture((3, 12)).move_to((15, 30), duration=0.18).hold(0.12)
    assert not driver.commands("actions")
    result = g.perform()
    assert result.status == "dispatched"
    (request,) = driver.commands("actions")
    (finger,) = request["actions"]
    assert finger["parameters"] == {"pointerType": "touch"}
    steps = finger["actions"]
    assert (steps[0]["x"], steps[0]["y"]) == (1, 4)
    assert (steps[2]["x"], steps[2]["y"]) == (5, 10)
    assert steps[2]["duration"] == 180
    assert steps[3]["duration"] == 120
    assert steps[-1]["type"] == "pointerUp"


def test_ios_multiple_fingers_released_together(phone, driver):
    plan = phone.gesture()
    plan.finger(0).down((3, 8))
    plan.finger(1).down((6, 8)).move_to((8, 12), duration=0.32)
    plan.perform()
    (request,) = driver.commands("actions")
    assert len(request["actions"]) == 2
    for finger in request["actions"]:
        assert finger["actions"][-1]["type"] == "pointerUp"
        assert sum(s.get("duration", 0) for s in finger["actions"]) == 320


def test_ios_scroll_on_element_uses_its_rect_and_releases_at_rest(phone, driver):
    phone.app("example.a").element("OK").scroll("down", pages=0.25)
    (request,) = driver.commands("actions")
    actions = request["actions"][0]["actions"]
    moves = [a for a in actions if a["type"] == "pointerMove"]
    assert all(0 < p["x"] < 5 and 0 < p["y"] < 8 for p in moves)
    assert moves[0]["y"] - moves[-1]["y"] == 2
    assert moves[-1]["y"] == moves[-2]["y"] and moves[-1]["duration"] >= 100


def test_ios_gesture_repeated_touch_independent_down_times_and_position(phone, driver):
    app = phone.app("example.a")
    app.read(view="image")
    g = app.gesture(app.element("OK")).up().hold(0.04).down((9, 15)).hold(0.8).move_to((12, 24))
    g.finger(1).hold(0.08).down((12, 36)).up()
    g.perform()
    (request,) = driver.commands("actions")
    contacts = [source["actions"] for source in request["actions"]]
    assert len(contacts) == 3
    assert contacts[0][0]["x"] == 2 and contacts[0][0]["y"] == 4
    assert [c[0]["duration"] for c in contacts] == [0, 80, 80]
    assert all(c[-1]["type"] == "pointerUp" for c in contacts)


@pytest.mark.parametrize("state", ["keyboard", "orientation", "process"])
def test_layout_change_invalidates_only_pixels(phone, driver, state):
    app = phone.app("example.a")
    element = app.element("OK")
    app.read(view="image")
    if state == "keyboard":
        driver.keyboard = True
    elif state == "orientation":
        driver.orientation = 3
    else:
        driver.pid += 1
    with pytest.raises(ComputerUseError) as caught:
        app.gesture((6, 15)).hold(0.2).perform()
    assert caught.value.code == "stale_target"
    assert not driver.commands("actions")
    if state != "process":
        element.click()
    app.read(view="image")
    app.gesture((6, 15)).perform()
    assert len(driver.commands("actions")) == 1


def test_lock_preempts_activation_and_direct_touch(phone, driver):
    driver.locked = True
    for call in (lambda: phone.app("example.b").read(), lambda: phone.gesture((2, 3)).perform()):
        with pytest.raises(ComputerUseError) as caught:
            call()
        assert caught.value.effect == "none"
    assert not driver.commands("actions") and not driver.commands("activateApp")


def test_xctest_no_phantom_tap_on_delayed_overlapping_touch(phone, driver):
    g = phone.gesture((3, 8)).hold(0.5)
    g.finger(1).hold(0.15).down((5, 11)).hold(0.2).up()
    with pytest.raises(ComputerUseError) as caught:
        g.perform()
    assert caught.value.code == "unsupported_operation"
    assert not driver.commands("actions")


def test_external_runner_can_still_perform_ordinary_touches(phone, driver):
    driver.timed_touch = None
    with pytest.raises(ComputerUseError) as caught:
        phone.gesture((3, 8)).up().hold(0.4).down((5, 10)).perform()
    assert caught.value.effect == "none" and not driver.commands("actions")
    phone.gesture((3, 8)).move_to((4, 12)).perform()
    assert len(driver.commands("actions")) == 1


def test_motion_observation_tracks_local_content_and_reuses_final_view(phone, driver):
    driver.snapshot_queries = True
    app = phone.app("example.a")
    item = app.element("OK")
    changes = iter(["OK", "moving", "moving again"])
    driver.text_sequence(changes, "at rest")
    result = item.scroll("down", pages=0.25)
    assert "at rest" in result.observation.text
    assert not any(args["value"] == "cua:after" for args in driver.commands("elements"))
    assert len(driver.commands("actions")) == 1


@pytest.mark.parametrize("kind", ["scroll", "point", "gesture"])
def test_touch_preparation_reads_only_retained_targets_and_scroll_regions(driver, phone, kind):
    driver.snapshot_queries = True
    app = phone.app("example.a")
    item = app.element("OK")
    driver.events.clear()
    if kind == "gesture":
        result = app.gesture(item).hold(0.15).perform()
    elif kind == "point":
        phone.scroll("down", at=(3, 6), pages=0.25)
        result = None
    else:
        result = item.scroll("down", pages=0.25)
    queries = [args["value"] for args in driver.commands("elements")]
    assert queries[0].startswith("cua:{")
    selection = json.loads(queries[0][4:])
    assert selection["touchTargets"] == ([] if kind == "point" else [driver.node])
    if kind == "gesture":
        assert not selection.get("touchAreas")
    else:
        assert {"XCUIElementTypePicker", "XCUIElementTypePickerWheel", "XCUIElementTypeTable"} <= set(
            selection["touchAreas"]
        )
    if result:
        assert "'OK'" in result.observation.text
        assert queries[-1] in ("cua:compact", "cua:after")


def test_motion_samples_stay_local_until_a_complete_observation_is_required(driver, phone):
    driver.snapshot_queries = True
    app = phone.app("example.a")
    start, end = (2, 6), (3, 2)
    phone.gesture(start).move_to(end).perform()
    app.element("OK")
    reads = [cmd["value"] for cmd in driver.commands("elements")]
    assert len(reads) >= 3
    for query in reads[:-1]:
        assert query.startswith("cua:{")
        left, top, right, bottom = json.loads(query[4:])["motionRect"]
        assert all(left <= x < right and top <= y < bottom for x, y in (start, end))
    driver.events.clear()
    result = app.element("OK").scroll("down", pages=0.25)
    queries = [cmd["value"] for cmd in driver.commands("elements")]
    assert "motionRect" in queries[2] and queries[-1] == "cua:compact"
    assert "'OK'" in result.observation.text


def test_a_lone_motion_sample_is_not_delivered_as_an_app_observation(driver, phone, monkeypatch):
    from computer_use_ios import touch

    async def one_sample(watch, sample, signature, **kwargs):
        return await sample(), False

    monkeypatch.setattr(touch, "steady", one_sample)
    driver.snapshot_queries = True
    result = phone.app("example.a").element("OK").scroll("down", pages=0.25)
    assert "Motion may still" in result.observation.text
    queries = [cmd["value"] for cmd in driver.commands("elements")]
    assert "motionRect" in queries[-2] and queries[-1] == "cua:after"


def test_fling_samples_moving_wheel_locally_before_paying_for_one_slow_page(driver, phone, monkeypatch):
    import time
    from types import SimpleNamespace

    from computer_use.mobile import observation

    driver.snapshot_queries = True
    app = phone.app("example.a")
    app.read(view="image")
    clock = time.monotonic()
    monkeypatch.setattr(observation, "time", SimpleNamespace(monotonic=lambda: clock))
    positions = iter(["05 minutes", "30 minutes", "35 minutes"])

    def sample():
        nonlocal clock
        # Measured costs on a populated Calendar screen. The value is
        # captured at the beginning of each WDA read, not at delivery.
        query = driver.commands("elements")[-1]["value"]
        driver.text = next(positions, "40 minutes")
        clock += 0.22 if "motionRect" in query else 0.95

    driver.on_enumerate = sample
    result = app.gesture((3, 12)).move_to((3, 3), duration=0.1).perform()
    assert "40 minutes" in result.observation.text and "Motion may still" not in result.observation.text
    queries = [cmd["value"] for cmd in driver.commands("elements")]
    assert queries.count("cua:compact") == 1 and queries[-1] == "cua:compact"
    assert len(driver.commands("actions")) == 1


@pytest.mark.parametrize("stop", [False, True])
def test_visual_motion_probe_is_local_to_the_first_inertial_read(driver, phone, stop):
    driver.snapshot_queries = True
    g = phone.gesture((3, 7)).move_to((3, 2), duration=0.1)
    if stop:
        g.hold(0.12)
    g.perform()
    assert not driver.commands("elements")
    phone.read(view="tree")
    queries = [json.loads(q["value"][4:]) for q in driver.commands("elements") if "motionRect" in q["value"]]
    assert queries
    if not stop:
        assert 0 < queries[0]["motionWaitMs"] <= 2000 and queries[0]["displaySize"] == [10, 20]
    start = 0 if stop else 1
    assert not any("motionWaitMs" in query for query in queries[start:])
    assert not driver.commands("screenshot")


@pytest.mark.parametrize(("remaining", "probe"), [(180, None), (1000, 500)])
def test_inertial_probe_leaves_time_for_accessibility_and_the_final_read(driver, phone, monkeypatch, remaining, probe):
    from types import SimpleNamespace

    from computer_use_ios import touch

    driver.snapshot_queries = True
    phone.gesture((3, 7)).move_to((3, 2), duration=0.1).perform()
    monkeypatch.setattr(touch, "current_operation_budget", lambda: SimpleNamespace(remaining=lambda: remaining))
    phone.read(view="tree")
    first = next(cmd["value"] for cmd in driver.commands("elements") if "motionRect" in cmd["value"])
    assert json.loads(first[4:]).get("motionWaitMs") == probe


def test_accessibility_wheel_larger_than_the_native_control_uses_its_visible_height():
    from computer_use_ios.touch import _scroll_area

    control = {
        ELEMENT: "picker",
        "type": "XCUIElementTypePicker",
        "rect": {"x": 0, "y": 215, "width": 360, "height": 216},
    }
    wheel = {
        ELEMENT: "wheel",
        "type": "XCUIElementTypePickerWheel",
        "rect": {"x": 9, "y": 177, "width": 342, "height": 292},
    }
    assert _scroll_area("wheel", [wheel, control], (0, 0, 402, 874))[0] == (9, 215, 351, 431)


def test_unrelated_offscreen_wheel_does_not_block_a_visible_scroll_lane():
    from computer_use_ios.touch import _scroll_area

    def element(key, kind, x, y, w, h):
        return {ELEMENT: key, "type": "XCUIElementType" + kind, "rect": {"x": x, "y": y, "width": w, "height": h}}

    items = [
        element("row", "Button", 21, 140, 60, 30),
        element("list", "Table", 10, 100, 310, 400),
        element("wheel", "PickerWheel", 20, 910, 310, 100),
    ]
    assert _scroll_area("row", items, (0, 0, 402, 874)) == ((10, 100, 320, 500), (51, 155))


@pytest.mark.parametrize("operation", ["name", "value"])
def test_lookup_and_text_follow_the_previous_global_fling(phone, driver, operation):
    app = phone.app("example.a")
    old = app.element("OK")
    phone.gesture((2, 6)).move_to((2, 2), duration=0.1).perform()
    changes = iter(["first", "second"])
    driver.text_sequence(changes, "stable")
    if operation == "name":
        old = app.element("stable", timeout_ms=0)
    assert old.read_text().text == "stable"


def test_focus_change_during_motion_invalidates_the_original_record(phone, driver):
    driver.row = "record1"
    app = phone.app("example.a")
    old = app.element("OK")
    phone.gesture((1, 7)).move_to((1, 1), duration=0.1).perform()
    driver.on_enumerate = partial(setattr, driver, "row", "record2")
    with pytest.raises(ComputerUseError) as error:
        old.click()
    assert error.value.code == "stale_target" and not driver.commands("element/123/click")


def test_directional_swipe_uses_the_phone_clock_and_marks_motion(phone, driver):
    assert ios.swipe(phone, "left").status == "dispatched"
    (sequence,) = driver.commands("actions")
    steps = sequence["actions"][0]["actions"]
    points = [(s["x"], s["y"]) for s in steps if s["type"] == "pointerMove"]
    assert points[0][0] > points[-1][0] and points[0][1] == points[-1][1]
    changes = iter(["first", "second"])
    driver.text_sequence(changes, "stable")
    assert "stable" in phone.read(view="tree").text


def test_delayed_ios_contact_keeps_receiver_and_pixel_geometry(driver, phone):
    app = phone.app("example.a")
    app.read(view="image")
    button = app.element("OK")
    app.gesture(button).up().hold(0.3).down(button).hold(0.15).move_to((9, 15)).perform()
    (request,) = driver.commands("actions")
    first, later = request["actions"]
    assert "cuaTargets" not in first
    assert later["cuaTargets"] == {"0": {"node": driver.node}, "2": {"node": driver.node}}
    assert later["cuaKeyboard"] is False


def test_adjacent_different_image_targets_are_not_one_double_tap(driver, phone):
    app = phone.app("example.a")
    app.read(view="image")
    app.gesture((3, 6)).up().down((9, 15)).perform()
    (request,) = driver.commands("actions")
    first, later = request["actions"]
    assert later["cuaKeyboard"] is False
    assert first["id"].split(":")[3] != later["id"].split(":")[3]


def test_new_cell_settles_before_publishing_its_child_reference(driver, phone):
    driver.snapshot_queries = True
    app = phone.app("example.a")
    samples = []

    def load_rows():
        driver.row = "entry-A"
        driver.node = "appearing"

        def present():
            samples.append(driver.node)
            if len(samples) >= 3:
                driver.node = "ready"

        driver.on_enumerate = present

    driver.after_click = load_rows
    result = app.element("OK").click()
    ref = int(next(s.split("]")[0][1:] for s in result.observation.text.splitlines() if "button 'OK'" in s))
    driver.node = "ready"
    app.gesture(app.element(ref)).perform()
    assert len(driver.commands("element/123/click")) == 1
    assert len(driver.commands("actions")) == 1
    assert 3 <= len(samples) < 20
