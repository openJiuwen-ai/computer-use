# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Regression coverage for repeated synchronous operations on one foreground device."""

from types import SimpleNamespace
from uuid import uuid4

from computer_use.devices import harmony_phone as harmony
from computer_use.mobile.session import phone_controller, run_on_phone
from computer_use_harmonyos.hdc import Hdc
from test_harmonyos import SimulatedDevice


def test_desktop_sdk_directory_request_needs_no_desktop_windows(monkeypatch):
    sim = SimulatedDevice()
    sim.install(monkeypatch)
    with harmony.connect(uuid4().hex) as phone:
        device = phone_controller(phone).port
        result = run_on_phone(phone, lambda: device.applications(include_ended=True, window_summary=True))
        assert [app["identifier"] for app in result["applications"]] == ["example.editor", "example.reader"]
        assert sim.count("apps") == 1 and sim.count("foreground") == 0


def test_notifications_preserve_uitest_identity_support(monkeypatch):
    sim = SimulatedDevice()
    sim.install(monkeypatch)
    with harmony.connect(uuid4().hex) as phone:
        port = phone_controller(phone).port
        for event in ("ready", "tap", "observed"):
            port.notify(event)
            assert "-e uniqueId" in port.dump_command(SimpleNamespace(window="13"))


def test_no_write_if_dispatch_focus_geometry_or_native_identity_changes():
    import pytest
    from computer_use import ComputerUseError
    from computer_use_harmonyos.arkui import verify_component
    from computer_use_harmonyos.elements import Layout
    from computer_use_harmonyos.foreground import Screen

    screen = Screen("example.editor", "234", "13", (0, 0, 320, 640))
    node = Layout.parse(SimulatedDevice().reply("layout", ""), screen).find([{"name": "query"}])
    data = """
    | ID:  10
    | UniqueID:  1010
    | component type:  TextInput
    | text:  user changed value
    | window id: 13
    | left:  10
    | top:  20
    | right:  110
    | bottom:  80
    | focused:  true
    | enabled:  true
    | visible:  true
    | inspector key:  query
    | bundle name:  example.editor
    """
    verify_component(data, screen, node, False)
    verify_component(data.replace("left:  10", "left:  30"), screen, node, True)
    for old, new, keyboard in [
        ("1010", "1101", False),
        ("left:  10", "left:  30", False),
        ("focused:  true", "focused:  false", True),
        ("query", "other", True),
        ("window id: 13", "window id: 14", True),
        ("example.editor", "example.other", False),
    ]:
        with pytest.raises(ComputerUseError) as error:
            verify_component(data.replace(old, new), screen, node, keyboard)
        assert error.value.effect == "none"


def test_lookup_reuses_the_id_join_only_when_the_live_page_and_native_ids_match():
    import asyncio
    import json
    import re
    import zlib

    from computer_use_harmonyos.arkui import inspect_layout
    from computer_use_harmonyos.foreground import Screen

    screen = Screen("example.editor", "234", "13", (0, 0, 320, 640))

    class Window:
        frame = 7
        uid = 32
        value = "One"
        renders = 0

        async def shell(self, name, script, **options):
            header = (
                f"WinId: 13\nPid: 234\nisPrivacyMode: false\n transactionFlags: [234,{self.frame}]\n"
                f" last vsyncId: {self.frame}\n UINodeCount:2\n"
            ).encode()
            node = {
                "left": 0,
                "top": 0,
                "width": 100,
                "height": 60,
                "visible": True,
                "clickable": True,
                "checked": False,
                "checkable": False,
                "scrollable": False,
            }
            tree = {"root": dict(node, ID=0, Button_13=dict(node, ID=13, compid="save", text=self.value))}
            parts = []
            for option in re.findall(r"-w 13 (-\w+)", script):
                if option == "-inspector":
                    parts.append(header + json.dumps(tree).encode())
                elif option == "-simplify":
                    self.renders += 1
                    data = (
                        "\n ID: 0\n Depth: 0\n InstanceId: 1\n AccessibilityId: 0\n"
                        f" ID: {self.uid}\n Depth: 2\n InstanceId: 1\n AccessibilityId: 13\n"
                    )
                    parts.append(header + zlib.compress(data.encode()))
                elif option == "-focus":
                    parts.append(header + json.dumps({"Button(Node)": {"id": self.uid}}).encode())
            if len(parts) == 1:
                return parts[0]
            return (re.search(r"echo (CUA_\w+)", script)[1].encode() + b"\n").join(parts)

    async def test():
        window = Window()
        initial = await inspect_layout(window, screen)
        window.frame += 1
        path = [{"name": "save"}]
        current = await inspect_layout(window, screen, previous=initial, path=path)
        assert window.renders == 1 and initial.nodes[-1].token == current.nodes[-1].token
        retained = await inspect_layout(window, screen, previous=current, target=current.nodes[-1])
        assert retained is current and window.renders == 1
        window.value = "Two"
        updated = await inspect_layout(window, screen, previous=current, path=path)
        assert updated.nodes[-1].text == "Two"
        window.uid = 99
        window.frame += 1
        replaced = await inspect_layout(window, screen, previous=updated, path=path)
        assert replaced.nodes[-1].token != initial.nodes[-1].token

    asyncio.run(test())


def test_inspector_does_not_publish_an_old_navigation_page_missing_from_the_native_tree():
    from computer_use_harmonyos.arkui import _walk
    from computer_use_harmonyos.elements import Layout
    from computer_use_harmonyos.foreground import Screen

    screen = Screen("example.editor", "234", "13", (0, 0, 320, 640))
    traits = {
        "left": 0,
        "top": 0,
        "width": 320,
        "height": 100,
        "visible": True,
        "clickable": True,
        "checked": False,
        "checkable": False,
        "scrollable": False,
    }
    page = {
        **traits,
        "ID": 0,
        "Column_7": {**traits, "ID": 7, "Button_8": {**traits, "ID": 8, "text": "Next"}},
        "Column_9": {**traits, "ID": 9, "Button_10": {**traits, "ID": 10, "text": "Next"}},
    }
    for ids, expected in [({0: "0", 9: "25", 10: "31"}, "31"), ({0: "0", 7: "22", 8: "23"}, "23")]:
        layout = Layout(list(_walk("root", page, screen, ids, {})))
        assert layout.find([{"name": "Next"}]).attrs["uniqueId"] == expected
        assert len(layout.nodes) == 3


def test_interactive_screenshot_transfers_native_png_without_device_base64(monkeypatch):
    import asyncio
    import base64
    import io

    from computer_use_harmonyos.device import Device
    from PIL import Image

    image = io.BytesIO()
    Image.new("RGB", (320, 640)).save(image, "PNG")
    png = image.getvalue()
    device = Device("test", "hdc", True, False)
    device.hdc.terminal = object()
    calls = []

    async def capture(name, script, **args):
        calls.append((script, args))
        return png if args.get("binary") else base64.b64encode(png).decode()

    monkeypatch.setattr(device, "shell", capture)
    assert base64.b64decode(asyncio.run(device.screenshot())) == png
    assert len(calls) == 1 and "cat " in calls[0][0] and calls[0][1]["binary"]
    assert calls[0][1]["standalone"] and "--extension-name" in calls[0][0]


def test_frame_errors_and_preview_do_not_invoke_the_system_screenshot(monkeypatch):
    import asyncio

    import pytest
    from computer_use import ComputerUseError
    from computer_use_harmonyos.device import Device

    device = Device("test", "hdc", True, False)
    device.hdc.terminal = object()
    responses = iter([b"display:201", b"unavailable\n", b"\x89PNG\r\n\x1a\npartial"])
    calls = []

    async def capture(name, script, **opts):
        calls.append(script)
        return "legacy" if "screenCap" in script else next(responses)

    monkeypatch.setattr(device, "shell", capture)
    monkeypatch.setenv("CUA_HARMONYOS_CAPTURE", "screenCap")
    for expected in ("201", "UITest", "Incomplete"):
        with pytest.raises(ComputerUseError, match=expected):
            asyncio.run(device.frames.read())
    assert len(calls) == 3 and len(set(calls)) == 3
    assert all("screenCap" not in call and "snapshot_display" not in call for call in calls)
    assert asyncio.run(device.screenshot()) == "legacy"


def test_interrupted_frame_cleans_only_its_own_files_and_preserves_cancellation(monkeypatch):
    import asyncio
    import re

    import pytest
    from computer_use_harmonyos.device import Device

    device = Device("test", "hdc", True, False)
    device.session = "open"
    commands = []

    async def shell(name, script, **kwargs):
        commands.append((script, kwargs))
        if name == "screen":
            raise asyncio.CancelledError

    monkeypatch.setattr(device.hdc, "shell", shell)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(device.frames.read())
    assert len(commands) == 2
    path = re.search(r"/data/local/tmp/cua_[0-9a-f]{32}\.frame", commands[0][0])[0]
    cleanup, opts = commands[1]
    assert opts["cleanup"]
    assert set(cleanup.split()) == {"rm", "-f", path, path + ".so", path + ".done"}


def test_close_waits_for_cancelled_preview_cleanup_before_releasing_device(monkeypatch):
    import asyncio

    from computer_use_harmonyos.device import Device

    async def exercise():
        device = Device("test", "hdc", True, False)
        device.session = "open"
        started = asyncio.Event()
        cleaned = []

        async def shell(name, *args, **kwargs):
            if name == "screen":
                started.set()
                await asyncio.Future()
            if name == "removeFrame":
                await asyncio.sleep(0)
                cleaned.append(device.session)

        monkeypatch.setattr(device.hdc, "shell", shell)
        preview = asyncio.create_task(device.frames.read())

        def cancel_preview(kind, data):
            if kind == "closed":
                preview.cancel()

        device.observer = cancel_preview
        await started.wait()
        device.close()
        await device.wait_closed()
        assert cleaned == ["open"] and preview.cancelled()
        assert device.session is None

    asyncio.run(exercise())


def test_fast_native_tap_and_single_key_require_the_matching_receipt():
    import asyncio

    import pytest
    from computer_use import ComputerUseError
    from computer_use_harmonyos.input import Input

    async def test():
        device = SimpleNamespace(session="test", uinput={"tap", "key"}, notify=lambda *a: None, hdc=Hdc("test", "hdc"))
        calls = []

        async def guarded(*args):
            calls.append(args[5])
            return {
                "uinput -T -c 40 55 1": "click coordinate: (40, 55)\nclick interval time: 1ms\n",
                "uinput -K -d 2055 -u 2055": "you raised the key 2055",
                "uitest uiInput keyEvent 2072 2017": "No Error",
            }.get(args[5], "you raised the key 9999")

        inp = Input(SimpleNamespace(device=device))
        inp.send_guarded = guarded
        await inp.send_input(None, "click 40 55", "click", tap=(40, 55))
        await inp.send_input(None, "keyEvent 2055", "clear", keyboard=True)
        await inp.send_input(None, "keyEvent 2072 2017", "selectAll", keyboard=True)
        with pytest.raises(ComputerUseError) as error:
            await inp.send_input(None, "keyEvent 2054", "key", keyboard=True)
        assert error.value.effect == "possible" and device.hdc.retired
        assert len(calls) == 4 and inp.steps == ["click", "clear", "selectAll"]

    asyncio.run(test())


def test_outgoing_full_page_remains_in_motion_until_the_index_settles():
    import asyncio

    from computer_use_harmonyos.arkui import _visible_nodes
    from computer_use_harmonyos.elements import Layout, _node
    from computer_use_harmonyos.foreground import Screen

    screen = Screen("example.reader", "234", "13", (0, 0, 360, 640))
    pager = _node((1,), (60, 120, 300, 310), {"type": "Swiper", "accessibilityId": "17", "scrollable": True}, "")
    live = _node((1, 0), pager.rect, {"type": "Text", "text": "Page B"}, "")
    old = _node((1, 1), (0, 120, 60, 310), {"type": "Text", "text": "Page A", "nativeBounds": (-180, 120, 60, 310)}, "")

    class Window:
        end = 4

        async def shell(self, name, script):
            return f"""ID: 17
component type: Swiper
window id: 13
bundle name: example.reader
inspector key:
visible: true
enabled: true
left: 60
top: 120
right: 300
bottom: 310
begin index: 3
end index: {self.end}
clip: 1
"""

    device = Window()
    nodes = [pager, live, old]
    moving = Layout(asyncio.run(_visible_nodes(device, screen, nodes)))
    # ArkUI exposes exactly the same visible page before and after snapping.
    # Only the local reported index range proves that rendering isn't done.
    assert moving.motion_state([(160, 185)]) is None
    assert moving.motion_state([(160, 490)]) is not None
    device.end = 3
    stable = Layout(asyncio.run(_visible_nodes(device, screen, nodes)))
    assert stable.motion_state([(160, 185)]) is not None
    assert [n.text for n in stable.nodes] == [n.text for n in moving.nodes]
