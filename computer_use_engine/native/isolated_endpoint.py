# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Connect a shared-account SDK to its native driver in a different macOS GUI login.

The GUI user's broker and the SDK connector authenticate each other's local user
IDs. Only file descriptors cross this socket. The native protocol continues to
use the SDK's original pipes, including its lifetime writer when present.
"""

import argparse
import asyncio
import ctypes
import errno
import os
import plistlib
import signal
import socket
import stat
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path

from computer_use.protocol.primitives import json_integer

from .macos_app import launch_with_stdio


def _other_uid(account):
    if sys.platform != "darwin":
        raise RuntimeError("Independent macOS desktops require macOS.")
    import pwd

    try:
        uid = pwd.getpwnam(account).pw_uid
    except KeyError as error:
        raise ValueError(f"Unknown local macOS account: {account!r}") from error
    if uid in (0, os.geteuid()):
        raise ValueError("Choose a separate, non-root local account.")
    return uid


def _select_login(users, uid):
    sessions = set()
    for row in users:
        if row.get("kCGSSessionUserIDKey") != uid or row.get("kCGSessionLoginDoneKey") is not True:
            continue
        audit = row.get("kCGSSessionAuditIDKey")
        if row.get("kCGSSessionOnConsoleKey") is False and json_integer(audit) and audit > 0:
            sessions.add(audit)
    return sessions.pop() if len(sessions) == 1 else None


def current_login(uid):
    # The IORegistry root describes live graphical logins. ConsoleUser in the
    # dynamic store can still list B's previous login after logout.
    data = subprocess.check_output(["/usr/sbin/ioreg", "-a", "-l", "-d1"], timeout=3)
    return _select_login(plistlib.loads(data)["IOConsoleUsers"], uid)


async def driver_for(account, deadline):
    """Pin both the transport and the native hello to the same graphical login."""
    uid = _other_uid(account)
    while (session := await asyncio.to_thread(current_login, uid)) is None:
        if time.monotonic() >= deadline:
            raise RuntimeError(f"No independent graphical login is ready for {account!r}.")
        await asyncio.sleep(0.2)
    return {
        "command": sys.executable,
        "args": ["-m", "computer_use.native.isolated_endpoint", "connect", account, str(session),
                 "--ready-by", str(deadline)],
        "isolatedUID": uid,
        "isolatedSession": session,
    }


def _path(uid, session):
    return Path(f"/tmp/jiuwen-cua-b-{uid}/{session}/control.sock")


class _AuditToken(ctypes.Structure):
    _fields_ = [("opaque", ctypes.c_uint32 * 8)]


def _peer_session(peer):
    # <sys/un.h> SOL_LOCAL, LOCAL_PEERTOKEN. libbsm decodes the opaque kernel token.
    token = _AuditToken.from_buffer_copy(peer.getsockopt(0, 6, ctypes.sizeof(_AuditToken)))
    decode = ctypes.CDLL("/usr/lib/libbsm.dylib").audit_token_to_asid
    decode.argtypes, decode.restype = [_AuditToken], ctypes.c_uint32
    return decode(token)


def _peer_uid(peer):
    uid, gid = ctypes.c_uint32(), ctypes.c_uint32()
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.getpeereid(peer.fileno(), ctypes.byref(uid), ctypes.byref(gid)) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return uid.value


def _graphic_session():
    security = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
    session, attributes = ctypes.c_uint32(), ctypes.c_uint32()
    status = security.SessionGetInfo(ctypes.c_uint32(-1), ctypes.byref(session), ctypes.byref(attributes))
    if status or not session.value or not attributes.value & 0x0010:  # sessionHasGraphicAccess
        raise RuntimeError("Start the broker from the agent account's graphical login session.")
    return session.value


def isolated_desktop_environment(session=None):
    return {
        "COMPUTER_USE_ISOLATED_DESKTOP": "1",
        "COMPUTER_USE_ISOLATED_UID": str(os.geteuid()),
        "COMPUTER_USE_ISOLATED_SESSION": str(_graphic_session() if session is None else session),
    }


def _connect(account, session, deadline):
    uid = _other_uid(account)
    path = str(_path(uid, session))
    # Only opening and authenticating the socket can be retried. Once stdio
    # has been passed, that driver's lifetime and delivery belong to the SDK.
    while True:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.settimeout(max(0.001, deadline - time.monotonic()))
            try:
                peer.connect(path)
                if _peer_uid(peer) != uid or _peer_session(peer) != session:
                    raise PermissionError("The independent desktop service belongs to a different account or login.")
            except OSError as error:
                if error.errno not in (errno.ENOENT, errno.ECONNREFUSED, errno.ECONNRESET, errno.ENOTCONN):
                    raise
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"No SDK service ready for {account!r} in GUI login {session}. "
                                       "Check that account's Aqua LaunchAgent.") from error
            else:
                peer.settimeout(None)
                _handoff(peer)
                return
        time.sleep(0.1)


def _handoff(peer):
    files = [0, 1, 2]
    if os.environ.get("COMPUTER_USE_LIFETIME_FD") == "4":
        files.append(4)
    socket.send_fds(peer, [b"J"], files)
    # The broker sends a final status after the native driver exits.
    with peer.makefile("rb") as reply:
        status = reply.readline(4096)
    if status != b"OK\n":
        raise RuntimeError(status.decode(errors="replace").strip() or "The agent desktop broker disconnected.")


def _owned_directory(path, stack):
    path.mkdir(mode=0o711, exist_ok=True)
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    stack.callback(os.close, directory)
    info = os.fstat(directory)
    if info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise PermissionError("The independent desktop endpoint directory is not private to its owner.")
    os.fchmod(directory, 0o711)
    return directory


@contextmanager
def _listener(session):
    import fcntl

    path = _path(os.geteuid(), session)
    with ExitStack() as stack:
        _owned_directory(path.parent.parent, stack)
        directory = _owned_directory(path.parent, stack)
        # Hold the lock through unlink so that a second broker never removes a live listener.
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not os.path.samestat(os.fstat(directory), path.parent.stat(follow_symlinks=False)):
            raise RuntimeError("The SDK service directory changed during startup.")
        if path.exists():
            if not stat.S_ISSOCK(path.lstat().st_mode):
                raise RuntimeError("Unexpected file at the independent desktop socket path.")
            path.unlink()
        stack.callback(path.parent.rmdir)
        listener = stack.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        listener.bind(str(path))
        stack.callback(path.unlink, missing_ok=True)
        # A different UID must be able to connect. Kernel peer credentials authorize each request.
        path.chmod(0o666)
        listener.listen()
        listener.setblocking(False)
        yield listener


async def serve_connection(peer, allowed_uid, bundle, session):
    if _peer_uid(peer) != allowed_uid:
        raise PermissionError("This account is not authorized to use the independent desktop.")
    loop = asyncio.get_running_loop()
    peer.setblocking(False)
    readable = loop.create_future()

    def ready():
        loop.remove_reader(peer.fileno())
        if not readable.done():
            readable.set_result(None)

    loop.add_reader(peer.fileno(), ready)
    try:
        await readable
    finally:
        loop.remove_reader(peer.fileno())
    data, files, flags, _ = socket.recv_fds(peer, 1, 4)
    with ExitStack() as descriptors:
        for descriptor in files:
            descriptors.callback(os.close, descriptor)
        if data != b"J" or flags & socket.MSG_CTRUNC or len(files) not in (3, 4):
            raise ValueError("Invalid independent desktop descriptor handoff.")

        async def run_native():
            launcher, pid = await launch_with_stdio(
                bundle, files,
                environment=isolated_desktop_environment(session),
            )
            descriptors.close()  # The app now holds its own copies.
            try:
                return await launcher.wait()
            finally:
                if launcher.returncode is None:
                    # Allow the native driver to unwind partial input in its original GUI session.
                    with suppress(ProcessLookupError):
                        os.kill(pid, signal.SIGTERM)
                    try:
                        await asyncio.wait_for(launcher.wait(), 1)
                    except TimeoutError:
                        with suppress(ProcessLookupError):
                            os.kill(pid, signal.SIGKILL)
                        await launcher.wait()

        native = asyncio.create_task(run_native())
        disconnected = asyncio.create_task(loop.sock_recv(peer, 1))
        try:
            await asyncio.wait((native, disconnected), return_when=asyncio.FIRST_COMPLETED)
            if native.done():
                return native.result()
            raise ConnectionError("The SDK connector closed.")
        finally:
            disconnected.cancel()
            native.cancel()
            await asyncio.gather(disconnected, native, return_exceptions=True)


async def _handle(peer, uid, bundle, session):
    with peer:
        try:
            result = await serve_connection(peer, uid, bundle, session)
            reply = b"OK\n" if result == 0 else f"Agent desktop driver exited ({result}).\n".encode()
        except (OSError, ValueError, RuntimeError) as error:
            reply = f"{error}\n".encode()
        with suppress(OSError):
            await asyncio.get_running_loop().sock_sendall(peer, reply)


async def _serve(allowed):
    from computer_use.paths import native_driver

    allowed_uid = _other_uid(allowed)
    session = _graphic_session()
    executable = Path(native_driver()["command"])
    if not executable.is_file() or not executable.match("*.app/Contents/MacOS/*"):
        raise FileNotFoundError("Build or install the macOS Jiuwen CUA app bundle in the agent account.")
    task = asyncio.current_task()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, task.cancel)
    with _listener(session) as listener:
        async with asyncio.TaskGroup() as clients:
            while True:
                peer, _ = await asyncio.get_running_loop().sock_accept(listener)
                clients.create_task(_handle(peer, allowed_uid, executable.parents[2], session))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    connect = commands.add_parser("connect")
    connect.add_argument("account")
    connect.add_argument("session", type=int)
    connect.add_argument("--ready-by", type=float, required=True, help=argparse.SUPPRESS)
    commands.add_parser("serve").add_argument("--allow-user", required=True)
    commands.add_parser("launch-agent-plist", help="write a per-user Aqua LaunchAgent plist to stdout").add_argument(
        "--allow-user", required=True
    )
    args = parser.parse_args()
    try:
        if args.operation == "connect":
            _connect(args.account, args.session, args.ready_by)
        elif args.operation == "launch-agent-plist":
            _other_uid(args.allow_user)
            plistlib.dump({
                "Label": "org.openjiuwen.computer-use.isolated-endpoint",
                "ProgramArguments": [
                    sys.executable, "-m", "computer_use.native.isolated_endpoint",
                    "serve", "--allow-user", args.allow_user
                ],
                "LimitLoadToSessionType": "Aqua",
                "RunAtLoad": True,
                "KeepAlive": {"SuccessfulExit": False},
                "ThrottleInterval": 15,
            }, sys.stdout.buffer)
        else:
            with suppress(asyncio.CancelledError):
                asyncio.run(_serve(args.allow_user))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
