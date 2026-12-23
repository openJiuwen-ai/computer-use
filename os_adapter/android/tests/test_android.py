# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import base64
import io
from uuid import uuid4

import computer_use_android as android
import pytest
from computer_use import Computer, ComputerUseError
from computer_use.session.operations import operation_budget
from computer_use_android import bridge
from computer_use_android.device import Device
from PIL import Image


def node(ref, label, role="button", parent=None, **details):
    return dict(id=str(ref), text=label, role=role, parent=parent, rect=[10, 20, 30, 40], enabled=True, **details)


class Phone:
    def __init__(self):
        self.active = "demo.a"
        self.windows = {"demo.a": "31", "demo.b": "41"}
        self.size = [320, 640]
        self.calls = []
        self.dispatched = []
        self.nodes = [node(20, "Edit", "textField", identifier="demo.a:id/edit"), node(21, "Save")]
        self.next_app = None
        self.error = None
        self.closed = 0

    def count(self, command):
        return sum(name == command for name, _ in self.calls)

    def exchange(self, command, params):
        self.calls.append((command, params))
        if command == "apps":
            return [
                {"id": key, "identifier": key, "displayName": name, "isRunning": key in self.windows}
                for key, name in [("demo.a", "Editor"), ("demo.b", "Reader")]
            ]
        title = ""
        if params.get("package") and params["package"] != self.active:
            if not params["activate"]:
                raise ComputerUseError(
                    {"code": "observation_incomplete", "effect": "none", "target": self.active, "detail": "switched"}
                )
            self.calls.append(("activate", params))
            self.active = params["package"]
            title = f"Activated {self.active}"
        window = self.windows[self.active]
        if params.get("window") not in (None, window) or list(params.get("size", self.size)) != self.size:
            raise ComputerUseError({"code": "stale_target", "effect": "none", "target": self.active, "detail": "stale"})
        screen = {"package": self.active, "window": window, "size": self.size, "preparation": title}
        if command == "observe":
            result = {"screen": screen}
            if params["view"] != "image":
                result["nodes"] = self.nodes
            if params["view"] != "tree":
                data = io.BytesIO()
                Image.new("RGB", (160, 320)).save(data, "PNG")
                result["png"] = base64.b64encode(data.getvalue()).decode()
            return result
        if command == "text":
            return {"screen": screen, "text": next(item["text"] for item in self.nodes if item["id"] == params["node"])}
        if command == "input":
            if self.error:
                raise self.error
            self.dispatched.append(params)
            if self.next_app:
                self.active = self.next_app
            return {"route": "node", "screen": screen}
        raise AssertionError(command)


@pytest.fixture(name="driver")
def driver_fixture(monkeypatch, tmp_path):
    state = Phone()
    monkeypatch.setattr("computer_use_android.device.cache_dir", lambda: tmp_path)

    async def start(port):
        return None

    async def exchange(port, command, params):
        return state.exchange(command, params)

    async def stop(port):
        state.closed += 1

    monkeypatch.setattr(Device, "_start", start)
    monkeypatch.setattr(Device, "_exchange", exchange)
    monkeypatch.setattr(Device, "_stop", stop)
    return state


@pytest.fixture(name="phone")
def phone_fixture(driver):
    with android.connect("emulator-5592") as value:
        yield value


def test_device_reservation_and_release(driver):
    with android.connect("example.local:5555") as first, android.connect("emulator-5592") as second:
        assert isinstance(first, Computer) and first is not second
        with pytest.raises(ComputerUseError, match="already in use"):
            android.connect("example.local:5555")
    with android.connect("example.local:5555"):
        pass
    assert driver.closed == 3


def test_invalid_serial_never_selects_an_implicit_device():
    for serial in ("", "-d", "x y", "x\n", None):
        with pytest.raises(ComputerUseError):
            android.connect(serial)


def test_transport_selects_exact_serial_and_socket(monkeypatch):
    async def scenario():
        seen = []

        async def serve(reader, writer):
            for _ in range(2):
                size = int(await reader.readexactly(4), 16)
                seen.append(await reader.readexactly(size))
                writer.write(b"OKAY")
                await writer.drain()
            writer.write(b"CUA/1\n")
            await writer.drain()
            writer.close()

        async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            monkeypatch.setenv("ADB_SERVER_SOCKET", f"tcp:127.0.0.1:{port}")
            conn = bridge.Bridge("demo:5555", "adb", None)
            reader, _ = await conn.open_stream("nonce")
            assert await reader.read() == b""
            await conn.close()
        assert seen == [b"host:transport:demo:5555", b"localabstract:nonce"]

    asyncio.run(scenario())


def test_lazy_app_scope_activation_and_readback(phone, driver):
    app = phone.app("Reader")
    assert not driver.calls
    assert "Reader" in str(phone.list_apps())
    assert "demo.b" in app.read().text
    assert "Save" in app.read().text
    driver.next_app = "demo.a"
    saved = app.element("Save").click()
    assert saved.status == "dispatched" and driver.count("input") == 1
    assert driver.count("activate") == 1
    assert "demo.a" in phone.read().text and driver.active == "demo.a"
    app.read()
    assert driver.count("activate") == 2


def test_named_app_reuses_directory_within_one_session(phone, driver):
    app = phone.app("Editor")
    app.read()
    app.element("Save").click()
    app.read()
    assert driver.count("apps") == 1
    assert driver.count("observe") == 4 and driver.count("input") == 1
    assert "Editor" in str(phone.list_apps())
    assert driver.count("apps") == 2


def test_app_image_drag_uses_delivered_coordinates(phone, driver):
    app = phone.app("demo.a")
    app.read(view="image")
    app.drag((70, 91), (70, 20))
    (action,) = driver.dispatched
    assert action["kind"] == "drag" and action["points"] == [[140, 182], [140, 40]]
    assert action["package"] == "demo.a"


def test_screen_check_is_in_the_same_device_call_and_receipt_precedes_readback(phone, driver):
    app = phone.app("demo.a")
    app.read()
    assert [name for name, _ in driver.calls] == ["observe"]
    driver.calls.clear()
    app.element("Save").click()
    assert [name for name, _ in driver.calls] == ["observe", "input", "observe"]
    assert not driver.calls[-1][1]["activate"]


def test_compact_tree_omits_anonymous_layout_ids_but_keeps_lookup(phone, driver):
    driver.nodes = [node(1, "", "group", identifier="demo.a:id/layout"), node(2, "Login", parent="1")]
    app = phone.app("demo.a")
    assert "layout" not in app.read().text
    assert "demo.a:id/layout" in app.read(full=True).text
    app.element([{"identifier": "demo.a:id/layout"}, "Login"]).click()
    assert driver.count("input") == 1


def test_bound_input_and_changeable_values(phone, driver):
    app = phone.app("demo.a")
    field = app.element([{"role": "textField", "identifier": "demo.a:id/edit"}])
    field.type_text("你好, 世界", replace=True)
    sent = [msg for name, msg in driver.calls if name == "input"][-1]
    assert sent["node"] == "20" and sent["window"] == "31" and sent["package"] == "demo.a"
    assert sent["kind"] == "replace" and sent["text"] == "你好, 世界"
    driver.nodes[0]["text"] = "Updated"
    assert "Updated" in field.read().text
    assert field.read_text().text == "Updated"
    field.type_text("!")
    assert driver.count("activate") == 0
    driver.windows["demo.a"] = "87"
    with pytest.raises(ComputerUseError) as exc:
        field.click()
    assert exc.value.code == "stale_target"
    assert len(driver.dispatched) == 2


def test_number_path_and_scope(phone, driver):
    driver.nodes = [node(1, "Today", "group"), node(2, "Save", parent="1"), node(3, "Save")]
    app = phone.app("demo.a")
    tree = app.read(full=True).text
    assert "[1]" in tree and "Today" in tree and "(10, 20, 30, 40)" in tree
    app.element(["Today", "Save"]).click()
    with pytest.raises(ComputerUseError) as exc:
        app.element("Save")
    assert exc.value.code == "ambiguous_target"
    with pytest.raises(ComputerUseError) as exc:
        phone.app("demo.b").element(2).click()
    assert exc.value.code == "stale_target"
    assert driver.count("activate") == 0
    app.element(2).click()
    assert [msg["node"] for name, msg in driver.calls if name == "input"] == ["2", "2"]


def test_image_mapping_and_current_device_coordinates(phone, driver):
    app = phone.app("demo.a")
    assert app.read(view="image").screenshot
    app.click(at=(70, 90))
    phone.read(view="image")
    point = phone.point((70, 90))
    phone.click(target=point)
    phone.click(at=(70, 90))
    inputs = [msg["points"][0] for name, msg in driver.calls if name == "input"]
    assert inputs == [[140, 180], [140, 180], [70, 90]]
    driver.size.reverse()
    with pytest.raises(ComputerUseError) as exc:
        phone.click(target=point)
    assert exc.value.code == "stale_target"
    assert len(driver.dispatched) == 3


def test_empty_tree_preserves_image_and_coordinates(phone, driver):
    driver.nodes.clear()
    frame = phone.read(view="both")
    assert frame.screenshot and "unavailable" in frame.text
    phone.click(at=(4, 5))
    assert driver.count("input") == 1


def test_android_keys_and_gestures(phone, driver):
    android.go_back(phone)
    android.show_home_screen(phone)
    android.swipe(phone, "left")
    phone.scroll("down", at=(100, 450))
    phone.drag((10, 50), (80, 100))
    phone.press_key("Return")
    phone.type_text("münchen")
    assert [m["kind"] for k, m in driver.calls if k == "input"] == [
        "back",
        "home",
        "swipe",
        "scroll",
        "drag",
        "key",
        "insert",
    ]


def test_policy_is_local_to_global_input(driver):
    with android.connect("emulator-5554", allow_global_input=False) as phone:
        with pytest.raises(ComputerUseError):
            android.go_back(phone)
        with pytest.raises(ComputerUseError):
            phone.click(at=(12, 14))
        phone.app("demo.a").element("Save").click()
        assert driver.count("input") == 1


def test_lost_response_retires_without_replay(phone, driver):
    action = phone.app("demo.a").element("Save")
    driver.error = ConnectionResetError("lost")
    with pytest.raises(ComputerUseError) as exc:
        action.click()
    assert exc.value.code == "execution_unknown" and exc.value.effect == "possible"
    assert driver.count("input") == 1 and driver.closed == 1
    with pytest.raises(ComputerUseError):
        action.click()
    assert driver.count("input") == 1
    with android.connect("emulator-5592"):
        pass


def test_rejected_input_retains_partial_effect(phone, driver):
    target = phone.app("demo.a").element("Edit")
    driver.error = ComputerUseError(
        {"code": "input_unavailable", "effect": "partial", "detail": "focus changed", "target": uuid4().hex}
    )
    with pytest.raises(ComputerUseError) as exc:
        target.type_text("private")
    assert exc.value.effect == "partial" and driver.count("input") == 1
    assert "Save" in phone.read().text


def test_adb_progress_covers_individual_commands_without_arguments(monkeypatch):
    events = []
    monkeypatch.setattr(bridge, "diagnostic", events.append)
    connection = bridge.Bridge("emulator-5592", "adb", None)

    class Child:
        returncode = 0

        @staticmethod
        async def communicate():
            return b"ok", None

    async def spawn(*args):
        return Child()

    monkeypatch.setattr(connection, "_spawn", spawn)
    assert asyncio.run(connection.run_adb("shell", "private-socket")) == "ok"
    Child.returncode = 1
    with pytest.raises(ComputerUseError):
        asyncio.run(connection.run_adb("install", "private-apk"))
    assert [e["kind"] for e in events] == ["command_start", "command_end"] * 2
    assert events[0]["traceId"] == events[1]["traceId"] != events[2]["traceId"] == events[3]["traceId"]
    assert events[1]["status"] == "ok" and events[3]["status"] == "error"
    assert "private" not in str(events)


def test_large_screen_can_finish_on_slow_adb_without_extending_input_or_caller_deadlines(monkeypatch):
    from computer_use_android import device

    events = []
    monkeypatch.setattr(device, "diagnostic", events.append)

    async def exchange(self, command, params):
        return {}

    monkeypatch.setattr(Device, "_exchange", exchange)

    async def exercise():
        port = Device("example:5555", "adb", None, True)
        port.session = "test"
        await port.request("observe", view="both")
        await port.request("input", kind="key")
        with operation_budget(3000):
            await port.request("observe", view="image")

    asyncio.run(exercise())
    image, key, limited = [e["timeoutMs"] for e in events if e["kind"] == "command_start"]
    # A 2.4 MiB screenshot at 80 KiB/s takes over 30 seconds on a remote server.
    assert 31_000 < image < 45_000
    assert key <= 25_000 and 0 < limited <= 3000


def test_planned_gesture_is_local_and_dispatched_once_with_independent_fingers(phone, driver):
    gesture = phone.gesture((10, 110))
    gesture.move_to((20, 130), duration=0.08).hold(0.12)
    gesture.finger(1).hold(0.03).down((150, 80)).move_to((160, 40), duration=0.07).up()
    assert not driver.calls
    result = gesture.perform()
    assert result.status == "dispatched"
    (request,) = driver.dispatched
    assert request["kind"] == "gesture"
    a, b = request["tracks"]
    assert [(x["kind"], x["at"]) for x in a] == [("down", 0), ("move", 80), ("hold", 200), ("up", 200)]
    assert [(x["kind"], x["at"]) for x in b] == [("down", 30), ("move", 100), ("up", 100)]
    assert b[1]["point"] == [160, 40]
    with pytest.raises(ComputerUseError):
        gesture.perform()
    with pytest.raises(ComputerUseError):
        gesture.down((0, 0))
    assert len(driver.dispatched) == 1


def test_app_gesture_binds_delivered_pixels_and_element_in_original_window(phone, driver):
    app = phone.app("Editor")
    app.read(view="image")
    gesture = app.gesture(app.element("Save")).hold(0.6).move_to((70, 91), duration=0.36)
    assert not driver.dispatched
    app.read(view="image")
    result = gesture.perform()
    (request,) = driver.dispatched
    assert request["package"] == "demo.a" and request["window"] == "31"
    assert request["tracks"][0][0]["point"] == "21"
    assert request["tracks"][0][2]["point"] == [140, 182]
    assert "Save" in result.observation.text


def test_gesture_scoped_input_cannot_escape_or_substitute_another_session(phone, driver):
    with android.connect("emulator-5594", allow_global_input=False) as other:
        with pytest.raises(ComputerUseError, match="lobal input"):
            other.gesture((10, 20)).perform()
        with pytest.raises(ComputerUseError, match="session"):
            phone.gesture(other.app("Editor").element("Save")).perform()
        with pytest.raises(ComputerUseError):
            phone.app("Reader").gesture(phone.app("Editor").element("Save")).perform()
        assert not driver.dispatched
        other.app("Editor").gesture(other.app("Editor").element("Save")).hold(0.1).perform()
        assert len(driver.dispatched) == 1


def test_gesture_retains_geometry_and_refuses_mixed_captures_before_input(phone, driver):
    app = phone.app("Editor")
    app.read(view="image")
    first = app.gesture((60, 100))
    stale = app.gesture((60, 100)).move_to((90, 130))
    app.read(view="image")
    with pytest.raises(ComputerUseError):
        first.move_to((80, 80)).perform()
    width, height = driver.size
    driver.size = height, width
    with pytest.raises(ComputerUseError, match="stale"):
        stale.perform()
    assert not driver.dispatched


@pytest.mark.parametrize("value", [True, -1, None, 0, float("nan"), float("inf")])
def test_gesture_invalid_durations_are_rejected_before_dispatch(phone, driver, value):
    with pytest.raises(ComputerUseError):
        phone.gesture((1, 2)).move_to((3, 4), duration=value).perform()
    assert not driver.calls


def test_gesture_unbalanced_transitions_do_not_send_input(phone, driver):
    for invalid in (
        lambda: phone.gesture().perform(),
        lambda: phone.gesture().up(),
        lambda: phone.gesture().move_to((5, 5)),
        lambda: phone.gesture((0, 3)).down((1, 0)),
        lambda: phone.gesture().finger(True),
        lambda: phone.gesture().finger(-1),
        lambda: phone.gesture().hold(0.2).perform(),
    ):
        with pytest.raises(ComputerUseError):
            invalid()
    assert not driver.calls


def test_inactive_finger_delay_does_not_extend_a_different_contact(phone, driver):
    g = phone.gesture((10, 20)).hold(0.12)
    g.finger(1).hold(2)
    g.finger(2).down((40, 15)).up().hold(1)
    g.perform()
    first, second = driver.dispatched[0]["tracks"]
    assert first[-1]["at"] == 120
    assert second[-1]["at"] == 40


def test_lost_gesture_response_is_not_replayed_by_any_finger(phone, driver):
    g = phone.gesture((80, 90))
    other = g.finger(2).down((110, 144)).hold(0.14)
    driver.error = ConnectionResetError("lost")
    with pytest.raises(ComputerUseError) as exc:
        other.perform()
    assert exc.value.effect == "possible" and driver.count("input") == 1
    with pytest.raises(ComputerUseError):
        g.perform()
    assert driver.count("input") == 1


def test_overlong_plan_is_rejected_before_preparation(phone, driver):
    with pytest.raises(ComputerUseError) as caught:
        phone.gesture((8, 11)).hold(25).perform()
    assert caught.value.effect == "none"
    assert not driver.calls
