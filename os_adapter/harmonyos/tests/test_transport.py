# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run the actual guard and quoting through /bin/sh. No real device or HDC required."""

import asyncio
import base64
import io
import json
import os
import subprocess
import sys
from uuid import uuid4

import pytest
from computer_use import ComputerUseError
from computer_use.devices import harmony_phone as harmony
from computer_use.session.operations import operation_budget
from computer_use_harmonyos.hdc import Hdc
from PIL import Image

pytestmark = pytest.mark.skipif(os.name != "posix", reason="This test executes device sh scripts locally")

# Emulate only OS primitives, not the script or the SDK. Keep remote file operations in a private fixture.
_HDC = r"""#!/bin/sh
[ "$1" = -t ] && [ "$2" = "$SERIAL" ] || exit 1
cd "$HOST_DEVICE_DIR" || exit 5
if [ "$3" = file ] && [ "$4" = send ]; then
    cp "$5" "./$(basename "$6")"
    exit $?
fi
[ "$3" = shell ] && [ "$#" = 4 ] || exit 2
cmd=$(printf '%s' "$4" | sed 's:/data/local/tmp/cua_:./cua_:g')
# WindowManagerService only sends the table to the original HDC output descriptor.
case "$cmd" in *'$(hidumper '*) export PIPE_HEADER_ONLY=1 ;; esac
exec /bin/sh -c "$cmd"
"""
_UITEST = r"""#!/bin/sh
case "$1" in
help) echo 'uiInput dumpLayout uniqueId';;
dumpLayout)
    while [ "$1" != "-p" ]; do shift; done
    cp current.json "$2"
    if test -f next.json; then mv next.json current.json; fi;;
screenCap) cp native.png "$3";;
start-daemon)
    test "$2 $3" = "singleness --extension-name" && test "$4" = "cua_$5.frame.so" || exit 2
    test -s "$4" && test -x "$4" && test -f "cua_$5.frame" || exit 3
    cp native.png "cua_$5.frame" && echo 1 > "cua_$5.frame.done";;
uiInput)
    echo "$2" >> actions
    if [ "$2" = click ]; then echo "$3 $4" >> points; fi
    if [ "$2" = text ]; then printf '%s' "$3" > actual; fi
    if [ -f response ]; then cat response; else echo 'No Error'; fi;;
esac
"""


def tree(**changes):
    attrs = {
        "accessibilityId": "12",
        "bounds": "[10,20][110,80]",
        "enabled": "true",
        "focused": "true",
        "hostWindowId": "13",
        "text": "edit",
        "type": "TextInput",
        "uniqueId": "114",
        "visible": "true",
        **changes,
    }
    return json.dumps(
        {
            "attributes": {"hostWindowId": "13", "bundleName": "example.editor"},
            "children": [{"attributes": attrs, "children": []}],
        },
        ensure_ascii=False,
    )


@pytest.fixture(name="sandbox")
def sandbox_fixture(tmp_path, monkeypatch):
    serial = uuid4().hex
    monkeypatch.setenv("SERIAL", serial)
    monkeypatch.setenv("HOST_DEVICE_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    for name, body in {
        "hdc": _HDC,
        "uitest": _UITEST,
        "ps": "#!/bin/sh\necho '234 example.editor'\n",
        "hidumper": "#!/bin/sh\necho '---WindowManagerService---'\n[ -n \"$PIPE_HEADER_ONLY\" ] || cat window\n",
        "tr": "#!/bin/sh\nexit 127\n",  # Not available in the HarmonyOS 7 phone image.
        "param": "#!/bin/sh\ncat boot\n",
        "cat": '#!/bin/sh\n[ "$1" != /proc/sys/kernel/random/boot_id ] || exit 1\nexec /bin/cat "$@"\n',
    }.items():
        script = tmp_path / name
        script.write_text(body)
        script.chmod(0o700)
    (tmp_path / "window").write_text("Editor 0 234 13 1 1 0 4 0 [ 0 0 320 640 ]\nFocus window: 13\n")
    (tmp_path / "current.json").write_text(tree())
    (tmp_path / "boot").write_text("10132954 \n")
    return serial, tmp_path


@pytest.fixture(name="remote")
def remote_fixture(sandbox):
    serial, folder = sandbox
    with harmony.connect(serial, hdc=folder / "hdc") as phone:
        yield phone, folder


def test_guard_checks_only_the_relevant_fields_and_keeps_data_literal(remote):
    phone, folder = remote
    field = phone.app("example.editor").element("edit")
    (folder / "next.json").write_text(tree(text='quoted "focused":"false" 💠', bounds="[0,0][200,50]"))
    message = "中文 $x '\"  & $(touch leaked) ; \\ 😃  "
    field.type_text(message)
    assert (folder / "actual").read_text() == message
    assert not (folder / "leaked").exists()
    assert not list(folder.glob("cua_*"))
    field.click()
    assert (folder / "actions").read_text().splitlines() == ["text", "click"]


def test_boot_change_when_linux_boot_id_is_restricted(remote):
    phone, folder = remote
    field = phone.app("example.editor").element("edit")
    (folder / "boot").write_text("11147873 \n")
    with pytest.raises(ComputerUseError, match="restarted") as caught:
        field.click()
    assert caught.value.effect == "none"
    assert not (folder / "actions").exists()


def test_input_replies_distinguish_success_from_an_unknown_zero_exit_message(remote):
    phone, folder = remote
    assert harmony.go_back(phone).status == "dispatched"
    (folder / "response").write_text("Invalid parameters.\n")
    with pytest.raises(ComputerUseError) as exc:
        harmony.show_home_screen(phone)
    assert exc.value.effect == "possible"
    assert len((folder / "actions").read_text().splitlines()) == 2


def test_window_focus_check_has_direct_access_to_system_table(remote):
    phone, folder = remote
    phone.click(at=(25, 72))
    assert (folder / "points").read_text() == "25 72\n"


@pytest.mark.parametrize("change", [{"focused": "false"}, {"uniqueId": "116"}, {"hostWindowId": "21"}])
def test_guard_rejects_change_at_dispatch(remote, change):
    phone, folder = remote
    field = phone.app("example.editor").element("edit")
    (folder / "next.json").write_text(tree(**change))
    with pytest.raises(ComputerUseError, match="receiver") as error:
        field.type_text("must not arrive")
    assert error.value.effect == "none"
    assert not (folder / "actions").exists()
    assert not list(folder.glob("cua_*"))


def test_remeasure_visible_movement_only_before_dispatch(remote):
    phone, folder = remote
    field = phone.app("example.editor").element("edit")
    (folder / "next.json").write_text(tree(bounds="[0,0][100,112]"))
    field.click()
    assert (folder / "points").read_text().splitlines() == ["50 56"]


def test_new_component_at_same_coordinates_cannot_receive_the_click(remote):
    phone, folder = remote
    field = phone.app("example.editor").element("edit")
    (folder / "next.json").write_text(tree(uniqueId="117"))
    with pytest.raises(ComputerUseError):
        field.click()
    assert not (folder / "actions").exists()


@pytest.mark.parametrize("old,new", [("", "other"), ("a b", "ab"), ('表单 "一"', '表单 "二"')])
def test_reused_native_id_with_different_component_key_blocks_before_input(remote, old, new):
    phone, folder = remote
    (folder / "current.json").write_text(tree(key=old))
    target = phone.app("example.editor").element("edit")
    (folder / "next.json").write_text(tree(key=new))
    with pytest.raises(ComputerUseError):
        target.click()
    assert not (folder / "actions").exists()


def test_literal_native_key_can_be_used_without_evaluating_or_splitting_it(remote):
    phone, folder = remote
    (folder / "current.json").write_text(tree(key="""分组 ' " $(touch unexpected)"""))
    phone.app("example.editor").element("edit").click()
    assert (folder / "points").read_text() == "60 50\n"
    assert not (folder / "unexpected").exists()


def test_app_receiver_redirected_during_text_transfer(remote):
    phone, folder = remote
    (folder / "next.json").write_text(tree(focused="false"))
    with pytest.raises(ComputerUseError):
        phone.app("example.editor").type_text("must not arrive")
    assert not (folder / "actions").exists()


def test_missing_binary_releases_lease(tmp_path):
    serial = uuid4().hex
    for _ in range(2):
        with pytest.raises(ComputerUseError, match="Install HDC"):
            harmony.connect(serial, hdc=tmp_path / "missing-hdc")


@pytest.mark.skipif(sys.platform != "darwin", reason="HDC on macOS")
def test_minimal_agent_environment_restores_only_hdc_user_temp_directory(tmp_path, monkeypatch):
    expected = subprocess.check_output(["/usr/bin/getconf", "DARWIN_USER_TEMP_DIR"]).strip()
    binary = tmp_path / "hdc"
    binary.write_text('#!/bin/sh\nprintf "%s" "$TMPDIR"\n')
    binary.chmod(0o700)
    monkeypatch.delenv("TMPDIR", raising=False)
    assert asyncio.run(Hdc("test", binary).run_hdc("connect", "shell", "test")) == expected
    assert "TMPDIR" not in os.environ
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    assert asyncio.run(Hdc("test", binary).run_hdc("connect", "shell", "test")) == os.fsencode(tmp_path)


def test_timeout_terminates_the_inflight_process_and_quarantines_an_uncertain_write(tmp_path):
    binary = tmp_path / "hdc"
    binary.write_text("#!/bin/sh\nexec sleep 30\n")
    binary.chmod(0o700)
    client = Hdc("test", binary)

    async def check():
        with operation_budget(150):
            with pytest.raises(ComputerUseError) as exc:
                await client.shell("click", "echo", write=True)
            assert exc.value.effect == "possible"
        assert client.retired
        with pytest.raises(ComputerUseError, match="Reconnect"):
            await client.shell("click", "echo", write=True)

    asyncio.run(check())


def test_agent_connection_maps_delivered_mcp_image_pixels(sandbox):
    pytest.importorskip("mcp")
    from dataclasses import replace

    from computer_use_agent.config import AgentConfig
    from computer_use_agent.connection import McpConnection

    serial, folder = sandbox
    (folder / "window").write_text("Editor 0 234 13 1 1 0 4 0 [ 0 0 1440 2880 ]\nFocus window: 13\n")
    Image.new("RGB", (1440, 2880), "green").save(folder / "native.png")
    # BSD base64 takes -i, while device base64 accepts a positional filename.
    binary = folder / "base64"
    binary.write_text('#!/bin/sh\nif [ "$1" = -d ]; then exec /usr/bin/base64 -d; fi\n/usr/bin/base64 < "$1"\n')
    binary.chmod(0o700)
    environment = {key: os.environ[key] for key in ("PATH", "SERIAL", "HOST_DEVICE_DIR")}

    async def exercise():
        client = McpConnection(replace(AgentConfig().mcp_config(), env=environment))

        async def call(code):
            result = await client.call("computer_use", {"title": "Check HarmonyOS delivery", "code": code})
            assert not result.isError, result.content
            return result.content

        try:
            for index, code in enumerate(
                (
                    (
                        "from computer_use.devices import harmony_phone as harmony\n"
                        f"phone=harmony.connect({serial!r},hdc={str(folder / 'hdc')!r})\n"
                        'app=phone.app("example.editor")\napp.read(view="both")'
                    ),
                    # The 1069 × 2048 canvas contains a 1005 × 2010 image plus rulers.
                    "app.click(at=(335,670))",
                    'phone.read(view="image")',
                    "phone.click(target=phone.point((670,1340)))",
                    "phone.close()",
                )
            ):
                blocks = await call(code)
                if index == 0:
                    text = "\n".join(block.text for block in blocks if block.type == "text")
                    assert "1440x2880 device pixels" in text and "displayed image pixels" in text
                if index in (0, 2):
                    (image,) = (block for block in blocks if block.type == "image")
                    with Image.open(io.BytesIO(base64.b64decode(image.data))) as png:
                        assert png.size == (1069, 2048)
                        assert png.getpixel((1004, 2009))[:3] == (0, 128, 0)
        finally:
            await client.close()

    asyncio.run(exercise())
    assert (folder / "points").read_text().splitlines() == ["480 960", "960 1920"]
    assert not list(folder.glob("cua_*"))


def test_older_dump_with_only_a_window_scoped_hashcode_still_supports_tap(remote):
    phone, folder = remote
    (folder / "current.json").write_text(tree(accessibilityId="", uniqueId="", hashcode="13:92"))
    phone.app("example.editor").element("edit").click()
    assert (folder / "points").read_text().splitlines() == ["60 50"]


def test_reused_native_number_with_changed_role_cannot_receive_final_input(remote):
    phone, folder = remote
    target = phone.app("example.editor").element("edit")
    (folder / "next.json").write_text(tree(type="Button"))
    with pytest.raises(ComputerUseError):
        target.type_text("wrong")
    assert not (folder / "actions").exists()


@pytest.fixture(name="wifi")
def wifi_fixture(sandbox, monkeypatch):
    # An unrelated USB phone and a stale TCP entry must not satisfy a Wi-Fi request.
    _, folder = sandbox
    key = "192.0.2.8:34567"
    monkeypatch.setenv("SERIAL", key)
    script = folder / "hdc"
    prefix = r"""
cd "$HOST_DEVICE_DIR" || exit 5
case "$1" in
    list)
        if test -e no_list; then exit 1; fi
        echo "other USB Connected"
        echo "192.0.2.8:3456 TCP Connected"
        if test -e ready; then echo "$SERIAL TCP Connected"; else echo "$SERIAL TCP Offline"; fi
        exit 0;;
    tconn)
        echo "$@" >> requests
        if [ "$2" = "$SERIAL" ] && ! test -e denied; then touch ready; fi
        echo "Connect OK"
        exit 0;;
esac
if [ "$1" = -t ] && [ "$2" = "wired" ]; then
    export SERIAL=wired
    export FAKE_BOOT="$USB_BOOT"
    touch wired_request
elif ! test -e ready; then
    echo '[Fail]Not match target founded, check connect-key'
    exit 0
fi
"""
    script.write_text(_HDC.replace("#!/bin/sh\n", "#!/bin/sh\n" + prefix))
    return key, folder


def test_wifi_connects_once_and_uses_only_the_selected_network_phone(wifi, capsys):
    from computer_use_harmonyos.__main__ import main

    key, folder = wifi
    with harmony.connect(key) as phone:
        phone.app("example.editor").element("edit").click()
    assert (folder / "actions").read_text().splitlines() == ["click"]
    assert main(["--wifi", key]) == 0
    assert json.loads(capsys.readouterr().out) == {"status": "ok", "transport": "tcp"}
    assert (folder / "requests").read_text().splitlines() == [f"tconn {key}"]
    # A fresh connection may restore a lost transport. Never replay a prior action.
    (folder / "ready").unlink()
    assert main(["--wifi", key]) == 0
    assert len((folder / "requests").read_text().splitlines()) == 2
    assert (folder / "actions").read_text().splitlines() == ["click"]


def test_wifi_needs_a_real_target_reply_even_when_tconn_exits_zero(wifi, capsys):
    from computer_use_harmonyos.__main__ import main

    key, folder = wifi
    (folder / "denied").touch()
    assert main(["--wifi", key]) == 1
    assert json.loads(capsys.readouterr().out)["connection"] == "input_unavailable"
    assert not (folder / "actions").exists()


@pytest.fixture(name="dual_transport")
def dual_transport_fixture(wifi, monkeypatch):
    key, folder = wifi
    (folder / "cat").write_text(
        '#!/bin/sh\n'
        'if [ "$1" = /proc/sys/kernel/random/boot_id ]; then echo "$FAKE_BOOT"; else exec /bin/cat "$@"; fi\n'
    )
    (folder / "param").write_text(
        '#!/bin/sh\ncase "$2" in persist.hdc.port) cat port;; persist.hdc.mode) cat mode;; esac\n'
    )
    (folder / "mode").write_text("tcp\n")
    (folder / "port").write_text("34567\n")
    (folder / "ip").write_text('#!/bin/sh\necho "    inet 192.0.2.8/24 brd 192.0.2.255 scope global wlan0"\n')
    (folder / "ip").chmod(0o700)
    boot = str(uuid4())
    monkeypatch.setenv("USB_BOOT", boot)
    monkeypatch.setenv("FAKE_BOOT", boot)
    return key, folder


def test_usb_and_wifi_share_the_exclusive_lease_only_for_the_same_device_boot(dual_transport, monkeypatch):
    key, _ = dual_transport
    with harmony.connect("wired"):
        with pytest.raises(ComputerUseError, match="in use"):
            harmony.connect(key)
        monkeypatch.setenv("FAKE_BOOT", str(uuid4()))
        with harmony.connect(key):
            pass
    monkeypatch.setenv("FAKE_BOOT", os.environ["USB_BOOT"])
    with harmony.connect(key):
        pass


def test_wifi_usb_handoff_verifies_boot_without_reading_the_ui(dual_transport, monkeypatch, capsys):
    from computer_use_harmonyos.__main__ import main

    key, folder = dual_transport
    assert main(["--wifi", "wired"]) == 0
    assert json.loads(capsys.readouterr().out) == {"status": "ok", "transport": "tcp", "endpoint": key}
    assert (folder / "wired_request").exists()
    assert (folder / "requests").read_text().splitlines() == [f"tconn {key}"]
    monkeypatch.setenv("FAKE_BOOT", str(uuid4()))
    assert main(["--wifi", "wired"]) == 1
    assert json.loads(capsys.readouterr().out)["connection"] == "stale_target"
    assert not (folder / "actions").exists()


@pytest.mark.parametrize("port", ["", "0", "65536", "34567 -remove"])
def test_wifi_usb_handoff_never_guesses_a_port(dual_transport, port, capsys):
    from computer_use_harmonyos.__main__ import main

    _, folder = dual_transport
    (folder / "port").write_text(port)
    assert main(["--wifi", "wired"]) == 1
    assert json.loads(capsys.readouterr().out)["connection"] == "input_unavailable"
    assert not (folder / "requests").exists()


def test_wifi_usb_handoff_ignores_a_retained_port_when_wireless_debugging_is_off(dual_transport, capsys):
    from computer_use_harmonyos.__main__ import main

    _, folder = dual_transport
    (folder / "mode").write_text("usb\n")
    assert main(["--wifi", "wired"]) == 1
    assert json.loads(capsys.readouterr().out)["connection"] == "input_unavailable"
    assert not (folder / "requests").exists()


def test_wifi_can_still_use_a_connected_target_when_listing_fails(wifi):
    key, folder = wifi
    (folder / "no_list").touch()
    (folder / "ready").touch()
    with harmony.connect(key):
        pass


@pytest.fixture(name="advance_transport_time")
def advance_transport_time_fixture(monkeypatch):
    # Jump the event loop's clock while the operation is suspended, including
    # one turn for the timeout callback and one for cancellation delivery.
    async def advance(seconds):
        loop = asyncio.get_running_loop()
        now = loop.time()
        monkeypatch.setattr(loop, "time", lambda: now + seconds)
        for _ in range(3):
            await asyncio.sleep(0)

    return advance


def test_network_video_upload_and_cleanup_can_finish_over_a_relay(monkeypatch, advance_transport_time, tmp_path):
    from unittest.mock import AsyncMock

    from computer_use_harmonyos import mirror
    from computer_use_harmonyos.device import Device
    from computer_use_harmonyos.mirror import VideoMirror

    pytest.importorskip("grpc")
    pytest.importorskip("google.protobuf")
    transfers = []
    releases = []

    class Process:
        returncode = 0

        def __init__(self, command):
            self.command = command

        async def communicate(self):
            if "file" in self.command:
                transfers.append(self.command)
                await advance_transport_time(24)
            else:
                await advance_transport_time(3)
                if "rm" in self.command:
                    releases.append(self.command)
            return b"OK", b""

    async def spawn(*args, **options):
        return Process(args)

    async def check():
        device = Device("192.0.2.8:34567", "hdc", False, False)
        lib = tmp_path / "library"
        lib.write_bytes(b"test")
        monkeypatch.setattr(mirror, "LIBRARY_SHA256", mirror.hashlib.sha256(b"test").hexdigest())
        device.shell = AsyncMock(side_effect=["", asyncio.CancelledError()])
        device.hdc.remove_temporary = AsyncMock()
        device.hdc.shell = AsyncMock(return_value="")
        stream = VideoMirror(device, lib, "ffmpeg")
        try:
            with pytest.raises(asyncio.CancelledError):
                await stream.read()
        finally:
            await stream.close()
        assert len(releases) == 1
        assert len(transfers) == 1 and "-z" in transfers[0]
        device.hdc.remove_temporary.assert_awaited_once()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    asyncio.run(check())


def test_network_video_honors_the_callers_shorter_deadline(monkeypatch, advance_transport_time):
    from computer_use_harmonyos.device import Device
    from computer_use_harmonyos.mirror import VideoMirror

    async def check():
        stream = VideoMirror(Device("192.0.2.8:34567", "hdc", False, False), None, None)

        async def start():
            await advance_transport_time(2)

        async def frame():
            return b"too late"

        monkeypatch.setattr(stream, "_open", start)
        monkeypatch.setattr(stream, "_next", frame)
        with operation_budget(1000), pytest.raises(TimeoutError):
            await stream.read()

    asyncio.run(check())
