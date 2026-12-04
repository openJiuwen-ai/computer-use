# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import os
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from computer_use.native import isolated_endpoint as endpoint
from computer_use.native import macos_app


@pytest.mark.skipif(sys.platform == "win32", reason="Unix socket service")
def test_old_broker_cannot_hold_or_remove_the_next_login_socket(monkeypatch):
    with TemporaryDirectory(dir="/tmp") as directory:
        root = Path(directory)
        monkeypatch.setattr(endpoint, "_path", lambda uid, session: root / str(session) / "control.sock")
        with endpoint._listener(41):
            with pytest.raises(BlockingIOError), endpoint._listener(41):
                pass
            with endpoint._listener(57):
                assert (root / "41/control.sock").is_socket()
                assert (root / "57/control.sock").is_socket()
            assert (root / "41/control.sock").is_socket()
        assert list(root.iterdir()) == []


def test_login_selection_uses_off_console_completed_audit_session():
    def row(uid, audit, on_console=False, done=True):
        return {"kCGSSessionUserIDKey": uid, "kCGSSessionAuditIDKey": audit, "kCGSSessionIDKey": 3,
                "kCGSSessionOnConsoleKey": on_console, "kCGSessionLoginDoneKey": done}

    users = [row(501, 20, True), row(502, 30, done=False), row(502, 41)]
    assert endpoint._select_login(users, 502) == 41
    assert endpoint._select_login(users, 501) is None
    assert endpoint._select_login(users + [row(502, 57)], 502) is None


@pytest.mark.skipif(sys.platform != "darwin", reason="Darwin kernel peer audit token")
def test_old_audit_session_is_rejected_before_any_descriptors_are_sent(monkeypatch):
    with TemporaryDirectory(dir="/tmp") as directory:
        path = Path(directory) / "service"
        monkeypatch.setattr(endpoint, "_other_uid", lambda account: os.geteuid())
        monkeypatch.setattr(endpoint, "_path", lambda uid, session: path)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(path))
            listener.listen()
            # The UID matches this real peer. Its audit session cannot be zero.
            with pytest.raises(PermissionError, match="different account or login"):
                endpoint._connect("B", 0, time.monotonic() + 2)
            peer, _ = listener.accept()
            with peer:
                assert socket.recv_fds(peer, 1, 4)[:2] == (b"", [])


def test_broker_exits_before_fd_handoff_retries_with_a_new_peer(monkeypatch):
    import errno

    first, second = (MagicMock(spec=socket.socket) for _ in range(2))
    for peer in (first, second):
        peer.__enter__.return_value = peer
    second.makefile.return_value.__enter__.return_value.readline.return_value = b"OK\n"
    monkeypatch.setattr(endpoint, "_other_uid", lambda account: 502)
    monkeypatch.setattr(socket, "socket", Mock(side_effect=[first, second]))
    monkeypatch.setattr(endpoint, "_peer_uid", lambda peer: 502)
    monkeypatch.setattr(endpoint, "_peer_session", Mock(side_effect=[OSError(errno.ENOTCONN, "retired"), 57]))
    send = Mock()
    monkeypatch.setattr(socket, "send_fds", send, raising=False)
    endpoint._connect("B", 57, time.monotonic() + 2)
    assert send.call_count == 1 and send.call_args.args[0] is second


@pytest.mark.skipif(sys.platform != "darwin", reason="operator requests a signed macOS app in a graphical login")
def test_passive_check_and_explicit_capture_consent_launch_distinct_signed_app_commands(tmp_path, monkeypatch):
    bundle = tmp_path / "Jiuwen CUA.app"
    calls = []
    private = endpoint.isolated_desktop_environment(81)
    for key, value in private.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("CUA_TEST_INHERIT", "visible")

    def launch(command, **options):
        inherited = options.get("env", os.environ)
        assert not private.keys() & inherited.keys()
        assert inherited["CUA_TEST_INHERIT"] == "visible"
        calls.append(command)
        output = Path(command[command.index("--stdout") + 1])
        output.write_bytes(b'{"screenCapture":false}')
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(endpoint, "_graphic_session", lambda: 98)
    monkeypatch.setattr(macos_app.subprocess, "run", launch)
    assert macos_app.read_permissions(bundle, timeout=1) == {"screenCapture": False}
    assert macos_app.read_permissions(bundle, timeout=1, request_screen_capture=True) == {"screenCapture": False}
    passive, explicit = calls
    assert passive[passive.index("--args"):] == ["--args", "--check-permissions"]
    assert "--env" not in passive
    assert explicit[:5] == ["/usr/bin/open", "-n", "-g", "-a", str(bundle.resolve())]
    assert explicit[explicit.index("--env"):] == [
        "--env", "COMPUTER_USE_ISOLATED_DESKTOP=1", "--env", f"COMPUTER_USE_ISOLATED_UID={os.geteuid()}",
        "--env", "COMPUTER_USE_ISOLATED_SESSION=98", "--args", "--request-agent-screen-capture",
    ]

    def invalid_session(command, **options):
        Path(command[command.index("--stdout") + 1]).write_bytes(b'{"error":"dedicated desktop unavailable"}')
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(macos_app.subprocess, "run", invalid_session)
    with pytest.raises(RuntimeError, match="dedicated desktop unavailable"):
        macos_app.read_permissions(bundle, timeout=1, request_screen_capture=True)


@pytest.mark.skipif(sys.platform != "darwin", reason="Darwin kernel peer credentials and descriptor transport")
def test_gui_broker_hands_only_authenticated_peer_pipes_to_driver(monkeypatch):
    async def run():
        with ExitStack() as stack:
            sender, accepted = socket.socketpair()
            stack.callback(sender.close)
            stack.callback(accepted.close)
            native_output, forwarded = os.pipe()
            stack.callback(os.close, native_output)
            stack.callback(os.close, forwarded)
            stream = os.open(os.devnull, os.O_RDWR)
            stack.callback(os.close, stream)
            launch = AsyncMock()
            launcher = AsyncMock()
            launcher.wait.return_value = 0

            async def launch_native(bundle, files, *, environment):
                assert environment["COMPUTER_USE_ISOLATED_UID"] == str(os.geteuid())
                assert environment["COMPUTER_USE_ISOLATED_SESSION"] == "98"
                assert environment["COMPUTER_USE_ISOLATED_DESKTOP"] == "1"
                os.write(files[1], b"B reply")
                return launcher, 123

            launch.side_effect = launch_native
            monkeypatch.setattr(endpoint, "launch_with_stdio", launch)
            with pytest.raises(PermissionError):
                await endpoint.serve_connection(accepted, os.geteuid() + 1, "Driver.app", 98)
            launch.assert_not_called()
            socket.send_fds(sender, [b"J"], [stream, forwarded, stream])
            assert await endpoint.serve_connection(accepted, os.geteuid(), "Driver.app", 98) == 0
            assert os.read(native_output, 7) == b"B reply"
            launch.assert_awaited_once()

    asyncio.run(run())


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS account resolution")
def test_cannot_bind_shared_account_as_agent_desktop():
    import pwd

    with pytest.raises(ValueError):
        asyncio.run(endpoint.driver_for(pwd.getpwuid(os.geteuid()).pw_name, time.monotonic() + 2))


@pytest.mark.skipif(sys.platform != "darwin", reason="Darwin kernel peer credentials")
def test_connector_loss_cancels_launch_before_native_takes_descriptors(monkeypatch):
    async def run():
        with ExitStack() as stack:
            sender, accepted = socket.socketpair()
            stack.callback(sender.close)
            stack.callback(accepted.close)
            started = asyncio.Event()
            cancelled = asyncio.Event()

            async def launch_native(*args, **kwargs):
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    cancelled.set()

            monkeypatch.setattr(endpoint, "launch_with_stdio", launch_native)
            socket.send_fds(sender, [b"J"], [0, 1, 2])
            task = asyncio.create_task(endpoint.serve_connection(accepted, os.geteuid(), "Driver.app", 98))
            await started.wait()
            sender.close()
            with pytest.raises(ConnectionError):
                await asyncio.wait_for(task, 0.5)
            assert cancelled.is_set()

    asyncio.run(run())


@pytest.mark.skipif(sys.platform != "darwin", reason="requires Darwin peer PID and SCM_RIGHTS")
def test_connector_to_driver_roundtrip_and_eof_without_using_the_desktop(monkeypatch):
    from computer_use.native import macos_app

    # Replace only the final OS app launch. Both broker hops transfer real Darwin FDs,
    # and the child receives the same environment flags as a Launch Services bundle.
    receiver = """
import os, socket, sys
args = sys.argv[1:]
assert "COMPUTER_USE_ISOLATED_DESKTOP=1" in args
assert "COMPUTER_USE_ISOLATED_UID=" + str(os.geteuid()) in args
assert "COMPUTER_USE_ISOLATED_SESSION=98" in args
with socket.socket(socket.AF_UNIX) as s:
    s.connect(args[args.index("--connect-stdio") + 1])
    _, fds, _, _ = socket.recv_fds(s, 1, 4)
assert os.read(fds[0], 1024) == b"hello B"
assert os.read(fds[0], 1) == b""
os.write(fds[1], b"from B")
"""
    shim = """
import os, sys, time
from pathlib import Path
from computer_use.native import isolated_endpoint as ep
ep._other_uid = lambda account: os.geteuid()
ep._path = lambda uid, session: Path(sys.argv[1])
ep._connect("fixture", ep._graphic_session(), time.monotonic() + 3)
"""
    monkeypatch.setattr(macos_app, "_launch", lambda bundle: [sys.executable, "-c", receiver])

    async def run(path):
        with endpoint._listener(98) as listener:
            connector = await asyncio.create_subprocess_exec(
                sys.executable, "-c", shim, str(path),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            peer, _ = await asyncio.get_running_loop().sock_accept(listener)
            async with asyncio.TaskGroup() as group:
                group.create_task(endpoint._handle(peer, os.geteuid(), "Driver.app", 98))
                reply = group.create_task(connector.communicate(b"hello B"))
            output, diagnostic = reply.result()
            assert (connector.returncode, output, diagnostic) == (0, b"from B", b"")

    with TemporaryDirectory(dir="/tmp") as directory:
        path = Path(directory) / "broker" / "control.sock"
        monkeypatch.setattr(endpoint, "_path", lambda uid, session: path)
        asyncio.run(asyncio.wait_for(run(path), 5))
