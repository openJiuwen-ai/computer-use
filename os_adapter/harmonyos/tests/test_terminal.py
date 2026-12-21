# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the persistent transport and its pre-dispatch handshake against a real local shell."""

import asyncio
import os
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from computer_use import ComputerUseError
from computer_use.diagnostics import local_failure
from computer_use.session.operations import operation_budget
from computer_use_harmonyos.device import Device
from computer_use_harmonyos.foreground import Foreground, Screen
from computer_use_harmonyos.hdc import Hdc

pytestmark = pytest.mark.skipif(os.name != "posix", reason="HDC interactive transport uses a PTY")


@pytest.fixture(name="executable")
def executable_fixture(tmp_path):
    path = tmp_path / "hdc"
    path.write_text(
        """#!/bin/sh
[ "$1 $2 $3" = "-t simulator shell" ] || exit 1
cd "$(dirname "$0")" || exit 2
echo "$#" >> connections
if [ "$#" = 4 ]; then exec /bin/sh -c "$4"; fi
[ -t 0 ] || exit 3
printf 'device $ '
exec /bin/bash --noprofile --norc -s
"""
    )
    path.chmod(0o700)
    return path


def test_connection_probes_the_boot_and_tools_in_the_same_interactive_shell(executable, monkeypatch):
    folder = executable.parent
    monkeypatch.setenv("PATH", str(folder) + os.pathsep + os.environ["PATH"])
    for binary, output in {
        "param": "89123",
        "uitest": "dumpLayout uiInput uniqueId",
        "aa": "usage: aa start [-W]",
        "hidumper": "",
        "uinput": "touch screen click, release a key, input text content",
    }.items():
        tool = folder / binary
        tool.write_text(f"#!/bin/sh\necho '{output}'\n")
        tool.chmod(0o700)

    async def check():
        device = Device("simulator", executable, True, False)
        try:
            await device.start()
            assert device.inspector and device.boot_guard and device.supports_unique_id
            assert device.wait_for_start
            assert device.uinput == {"tap", "key", "text"}
            assert await device.shell("read", "echo alive") == "alive\n"
        finally:
            await device.wait_closed()
        assert (folder / "connections").read_text().splitlines() == ["3"]

    asyncio.run(check())


@asynccontextmanager
async def opened(executable):
    client = Hdc("simulator", executable)
    try:
        await client.open_terminal()
        assert client.terminal
        proc = client.terminal.process
        yield client
    finally:
        await client.close()
    assert proc.returncode is not None


def test_stream_frames_multiline_replies_and_serializes_commands(executable):
    async def check():
        async with opened(executable) as client:
            jobs = [client.shell("read", rf"printf 'abc\n\nfoo # CUA\n{i}'") for i in range(10)]
            assert await asyncio.gather(*jobs) == [f"abc\n\nfoo # CUA\n{i}" for i in range(10)]
            assert await client.shell("binary", r"printf '\000\037\377'", binary=True) == b"\x00\x1f\xff"
            assert await client.shell("binary", r"printf 'a\r\nb\r'", binary=True) == b"a\r\nb\r"
            assert not client.retired

    asyncio.run(check())


def test_unicode_payload_stays_out_of_typed_commands_and_arguments(executable, monkeypatch):
    import base64

    from computer_use_harmonyos.terminal import Terminal

    value = "A\n'$(touch injected)' 中文🦊 \n\n"
    lines = []
    original = Terminal.write_line

    def track(session, script):
        lines.append(script)
        original(session, script)

    monkeypatch.setattr(Terminal, "write_line", track)

    async def check():
        async with opened(executable) as client:
            result = await client.shell(
                "text", 'printf "%s" "${t%.}"', write=True, gate=("echo current", lambda _: None), payload=value
            )
            assert result == value and not (executable.parent / "injected").exists()
            encoded = base64.b64encode(value.encode()).decode()
            assert all(value not in line and (encoded not in line or "echo" not in line) for line in lines)
            assert await client.shell("read", 'echo "$payload$t"') == "\n"

    asyncio.run(check())


@pytest.mark.parametrize("truncate_ack", [True, False], ids=["ack", "payload"])
def test_short_authorization_line_returns_without_dispatch_or_stalling_the_next_call(
    executable, monkeypatch, truncate_ack
):
    import base64

    from computer_use_harmonyos.terminal import Terminal

    value = "中文🦊"
    suffix = " " + base64.b64encode(value.encode()).decode()
    original = Terminal.write_line

    def truncate(session, script):
        if script.endswith(suffix):
            script = script[:16] if truncate_ack else script[:-4]
        original(session, script)

    monkeypatch.setattr(Terminal, "write_line", truncate)

    async def check():
        async with opened(executable) as client:
            with operation_budget(700), pytest.raises(ComputerUseError) as error:
                await client.shell(
                    "text", "echo wrong >> effects", write=True, gate=("echo current", lambda _: None), payload=value
                )
            assert error.value.effect == "none" and not client.retired
            assert not (executable.parent / "effects").exists()
            assert await client.shell("read", "echo next") == "next\n"

    asyncio.run(check())


@pytest.mark.parametrize("unexpected", [False, True])
def test_failed_verification_cannot_release_a_write_or_consume_the_next_command(executable, unexpected):
    async def check():
        async with opened(executable) as client:

            def verify(value):
                assert value == "current\n"
                if unexpected:
                    raise LookupError("incomplete record")
                raise local_failure("focus moved", "stale_target")

            with operation_budget(700):
                with pytest.raises(LookupError if unexpected else ComputerUseError):
                    await client.shell("click", "echo wrong >> effects", write=True, gate=("echo current", verify))
                assert not (executable.parent / "effects").exists()
                assert await client.shell("read", "echo next") == "next\n"
                await client.shell("click", "echo ok >> effects", write=True, gate=("echo stable", lambda _: None))
            assert (executable.parent / "effects").read_text() == "ok\n"

    asyncio.run(check())


@pytest.mark.parametrize("after_authorization", [False, True])
def test_timeout_before_or_after_go_preserves_dispatch_fact_and_never_replays(executable, after_authorization):
    async def check():
        async with opened(executable) as client:
            probe = "true" if after_authorization else "read -r waiting"
            with operation_budget(125), pytest.raises(ComputerUseError) as exc:
                await client.shell(
                    "click", "echo sent >> effects; read -r waiting", write=True, gate=(probe, lambda _: None)
                )
            assert exc.value.effect == ("possible" if after_authorization else "none")
            assert client.retired
            with pytest.raises(ComputerUseError, match="Reconnect"):
                await client.shell("click", "echo retry >> effects", write=True)
        effects = executable.parent / "effects"
        assert (effects.read_text() if effects.exists() else "") == ("sent\n" if after_authorization else "")

    asyncio.run(check())


def test_cancelled_waiter_keeps_stream_and_active_command_usable(executable):
    async def check():
        async with opened(executable) as client:
            async with client.terminal.lock:
                task = asyncio.create_task(client.shell("click", "echo wrong >> effects", write=True))
                await asyncio.sleep(0)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert not client.retired and not (executable.parent / "effects").exists()
            assert await client.shell("read", "echo next") == "next\n"

    asyncio.run(check())


def test_disconnected_stream_before_authorization_never_falls_through_to_another_transport(executable):
    async def check():
        async with opened(executable) as client:
            proc = client.terminal.process
            proc.kill()
            await proc.wait()
            with pytest.raises(ComputerUseError) as error:
                await client.shell("click", "echo wrong >> effects", write=True, gate=("echo current", lambda _: None))
            assert error.value.effect == "none" and client.retired
            assert not (executable.parent / "effects").exists()

    asyncio.run(check())


@pytest.mark.parametrize("separator", ["\r", "\t", "\n", "\x1b"])
def test_boot_guard_not_skipped_for_noninteractive_scripts(executable, separator):
    async def check():
        device = Device("simulator", executable, True, False)
        async with opened(executable) as client:
            device.session, device.hdc, device.boot_guard = "test", client, "exit 92; "
            assert await device.shell("read", "echo alive") == "alive\n"
            with pytest.raises(ComputerUseError) as exc:
                await device.shell("click", f"echo 'a{separator}b' >> effects", write=True)
            assert exc.value.code == "stale_target" and exc.value.effect == "none" and client.retired
            assert not (executable.parent / "effects").exists()

    asyncio.run(check())


def test_final_foreground_gate_reports_a_known_transfer_as_stale():
    foreground = Foreground(SimpleNamespace(hdc=SimpleNamespace(terminal=True)))
    screen = Screen("example.editor", "234", "13", (0, 0, 320, 640))
    _, verify = foreground.gate(screen, None, False, False)
    verify("Editor 0 234 13 1 1 0 4 0 [ 0 0 320 640 ]\nFocus window: 13\n")
    with pytest.raises(ComputerUseError) as exc:
        verify("Other 0 235 14 1 1 0 4 0 [ 0 0 320 640 ]\nFocus window: 14\n")
    assert exc.value.code == "stale_target" and exc.value.effect == "none"
