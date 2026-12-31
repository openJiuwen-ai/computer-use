# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""No browser, real HKCU keys, existing host registrations or daily profiles required."""
import asyncio
import io
import json
import os
import select
import socket
import struct
import subprocess
import sys
import tempfile
import time
from contextlib import nullcontext
from multiprocessing import Pipe
from pathlib import Path

import pytest
from computer_use_browser import extension
from computer_use_browser.access import BrowserAccess, _profile
from computer_use_browser.extension import install, native, windows

_HOME = "https://www.example.org/"
_PRODUCTS = ("chrome", "msedge")


@pytest.mark.parametrize("product", _PRODUCTS)
@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_native_paths_and_payloads(platform, product, monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    if platform == "darwin":
        directory = "Google/Chrome" if product == "chrome" else "Microsoft Edge"
        expected = tmp_path / "Library/Application Support" / directory
    else:
        expected = tmp_path / ".config" / ("google-chrome" if product == "chrome" else "microsoft-edge")
    assert _profile(product) == expected
    install.register(expected, product)
    install.register(expected, product)
    name = native.NAME if product == "chrome" else native.NAME + ".msedge"
    manifest = expected / "NativeMessagingHosts" / (name + ".json")
    host = json.loads(manifest.read_text())
    assert host["allowed_origins"] == [native.ORIGIN]
    assert Path(host["path"]).exists()
    target = tmp_path / "installed" / product
    install._assets(target, product)
    assert f'const hostName = "{name}";' in (target / "worker.js").read_text(encoding="utf-8")
    install.register(expected, product, True)
    assert not manifest.exists() and not Path(host["path"]).exists()


@pytest.mark.parametrize("product", _PRODUCTS)
@pytest.mark.parametrize("online", (True, False))
def test_grant_online_and_offline_keep_requested_product(product, online, monkeypatch):
    monkeypatch.setattr(extension, "connected", lambda channel: channel == product and online)
    access = BrowserAccess.for_site(_HOME, require_existing=True, channel=product)
    assert access.existing and access.browser == product
    assert access.extension == (product if online else None)
    with pytest.raises(ValueError):
        BrowserAccess(pages=(_HOME,), browser=product, interactive=True, site_domain="example.org",
                      extension="chrome" if product == "msedge" else "msedge")


class _Registry:
    HKEY_CURRENT_USER = "HKCU"
    KEY_SET_VALUE = REG_SZ = 1

    def __init__(self):
        self.values = {}

    def QueryValue(self, hive, key):
        assert hive == "HKCU"
        if key not in self.values:
            raise FileNotFoundError
        return self.values[key]

    def SetValue(self, hive, key, kind, value):
        assert hive == "HKCU" and kind == self.REG_SZ
        self.values[key] = value

    def OpenKey(self, hive, key, _, mask):
        assert hive == "HKCU" and mask == self.KEY_SET_VALUE
        return nullcontext(key)

    def DeleteValue(self, key, name):
        assert not name
        del self.values[key]


@pytest.mark.parametrize(("product", "prefix"), [("chrome", r"Google\Chrome"), ("msedge", r"Microsoft\Edge")])
def test_windows_current_user_launcher_guard_and_unregister(product, prefix, tmp_path):
    registry = _Registry()
    launcher = tmp_path / f"computer-use-{product}-host.exe"
    launcher.touch()
    install._register_windows(tmp_path, product, launcher, False, registry)
    key, = registry.values
    assert key.startswith(rf"Software\{prefix}\NativeMessagingHosts\com.")
    host = Path(registry.values[key])
    assert json.loads(host.read_text())["path"] == str(launcher)
    registry.values[key] = "not-this-manifest"
    with pytest.raises(ValueError):
        install._register_windows(tmp_path, product, launcher, True, registry)
    registry.values[key] = str(host)
    install._register_windows(tmp_path, product, launcher, True, registry)
    assert not registry.values and not host.exists()


def test_windows_relay_cannot_swap_channel_or_late_reply():
    with pytest.raises(ValueError):
        windows._pipe("../../other", bytes(48))
    name, key = windows._pipe("chrome", bytes(range(48)))
    assert name != windows._pipe("msedge", bytes(range(48)))[0]
    assert len(key) == 32
    uplink, sdk = Pipe()
    with uplink, sdk:
        relay = windows._Relay(io.BytesIO())
        relay.peer, relay.task = uplink, "new"
        source = io.BytesIO(b"".join(native.encode({"task": task, "payload": {"id": task}}, 128)
                                      for task in ("old", "new")))
        with pytest.raises(struct.error):
            relay.replies(source)
        assert json.loads(asyncio.run(windows.PipeBridge(sdk).recv())) == {"id": "new"}
        assert not sdk.poll(0)
        asyncio.run(windows.PipeBridge(sdk).send('{"method":"Bridge.open"}'))
        assert json.loads(uplink.recv_bytes()) == {"method": "Bridge.open"}


@pytest.mark.skipif(os.name != "posix", reason="Unix hosts")
def test_posix_chrome_and_edge_can_run_together(monkeypatch):
    with tempfile.TemporaryDirectory(dir="/tmp") as name:
        monkeypatch.setenv("HOME", name)
        hosts = {}
        try:
            for channel in _PRODUCTS:
                root = Path(name) / channel
                install.register(root, channel)
                launcher, = (root / "NativeMessagingHosts").glob("*.command")
                hosts[channel] = subprocess.Popen([str(launcher), native.ORIGIN], stdin=subprocess.PIPE,
                                                  stdout=subprocess.PIPE)
            until = time.monotonic() + 5
            while time.monotonic() < until and not all(map(extension.connected, _PRODUCTS)):
                time.sleep(0.05)
            assert all(map(extension.connected, _PRODUCTS))
            identities = set()
            for channel, host in hosts.items():
                with socket.socket(socket.AF_UNIX) as peer:
                    peer.settimeout(3)
                    peer.connect(str(native.path(channel)))
                    peer.sendall(native.encode({"method": "Bridge.open", "test": channel}, 1024))
                    assert select.select([host.stdout], [], [], 3)[0]
                    envelope = native.read_message(host.stdout, 1024)
                    assert envelope["payload"]["test"] == channel
                    identities.add(envelope["task"])
                    host.stdin.write(native.encode({"task": envelope["task"], "payload": {"ok": True}}, 1024))
                    host.stdin.flush()
                    with peer.makefile("rb") as reader:
                        assert native.read_message(reader, 1024) == {"ok": True}
            assert len(identities) == 2
        finally:
            for host in hosts.values():
                host.stdin.close()
                host.wait(timeout=3)
                host.stdout.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Requires native Windows pipe support")
def test_windows_auth_handshake_and_frame(monkeypatch):
    """Exercise the real Windows transport without replacing a live user's HKCU registration."""
    import secrets
    from concurrent.futures import ThreadPoolExecutor
    from multiprocessing.connection import Listener

    name, key = windows._pipe("msedge", secrets.token_bytes(48))
    monkeypatch.setattr(windows, "_lookup", lambda channel: (name, key))

    async def smoke():
        with Listener(name, family="AF_PIPE", authkey=key) as server, ThreadPoolExecutor(1) as thread:
            accepted = thread.submit(server.accept)
            client = await asyncio.to_thread(windows.PipeBridge.open, "msedge")
            try:
                with accepted.result(timeout=3) as peer:
                    await client.send('{"method":"Bridge.open"}')
                    assert json.loads(peer.recv_bytes())["method"] == "Bridge.open"
                    peer.send_bytes(b'{"approved":true}')
                    assert json.loads(await client.recv())["approved"] is True
            finally:
                await client.close()

    asyncio.run(asyncio.wait_for(smoke(), timeout=5))


def test_explicit_edge_launch_does_not_redirect_to_chrome(monkeypatch):
    from computer_use_browser import chrome

    monkeypatch.setattr(chrome, "_installation_paths", lambda **kwargs: ())
    monkeypatch.setattr(sys, "platform", "linux")
    paths = {"google-chrome": "/opt/chrome"}
    monkeypatch.setattr(chrome.shutil, "which", paths.get)
    with pytest.raises(FileNotFoundError, match="Edge"):
        chrome.chrome_binary("msedge")
    paths["microsoft-edge-stable"] = "/opt/msedge"
    assert chrome.chrome_binary(None) == paths["google-chrome"]
    assert chrome.chrome_binary("msedge") == paths["microsoft-edge-stable"]
