# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Own an isolated Chrome process or attach only to a caller-selected local page."""

from __future__ import annotations

import asyncio
import errno
import os
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def _installation_paths(*, edge: bool):
    if sys.platform == "darwin":
        name = "Microsoft Edge" if edge else "Google Chrome"
        bundle = Path(f"{name}.app") / "Contents" / "MacOS" / name
        yield Path("/Applications") / bundle
        yield Path.home() / "Applications" / bundle
    elif sys.platform == "win32":
        # 32-bit Python on 64-bit Windows sees the native applications under ProgramW6432.
        suffix = "Microsoft/Edge/Application/msedge.exe" if edge else "Google/Chrome/Application/chrome.exe"
        for variable in ("PROGRAMW6432", "PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            root = os.environ.get(variable)
            if root and Path(root).is_absolute():
                yield Path(root) / suffix


def _installed(*, edge: bool) -> str | None:
    for candidate in _installation_paths(edge=edge):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    names = ("microsoft-edge-stable", "microsoft-edge", "msedge") if edge else (
        "google-chrome", "chromium", "chromium-browser"
    )
    for name in names:
        match = shutil.which(name)
        if match:
            # A PATH symlink outside a macOS app bundle can break its renderer launch.
            return os.path.realpath(match) if sys.platform == "darwin" else match
    return None


def chrome_binary(executable: str | None) -> str:
    """Prefer existing Chrome installations. An explicit selection never switches products."""
    if executable and executable != "msedge":
        return str(Path(executable).expanduser().resolve(strict=True))
    if executable == "msedge":
        binary = _installed(edge=True)
    else:
        binary = _installed(edge=False) or _installed(edge=True)
    if binary is None:
        product = "Microsoft Edge" if executable else "Chrome, Chromium or Microsoft Edge"
        raise FileNotFoundError(f"Could not find {product}. Install the browser or pass its executable path.")
    return binary


def check_endpoint(endpoint: str, target_id: str | None) -> None:
    """An address alone does not identify either the owner or the intended tab."""
    if not target_id:
        raise ValueError("Attach requires a local CDP endpoint and an explicit target_id.")
    check_local_endpoint(endpoint)


def check_local_endpoint(endpoint: str) -> None:
    """Validate the transport separately from document or task ownership."""
    parts = urlsplit(endpoint)
    local = parts.scheme in {"ws", "http"} and parts.hostname in {"localhost", "127.0.0.1", "::1"}
    if not local or not parts.port:
        raise ValueError("Attach requires a local CDP endpoint and an explicit target_id.")
    if parts.username is not None or parts.query or parts.fragment:
        raise ValueError("Attach requires a local CDP endpoint and an explicit target_id.")


class ManagedChrome:
    """The new profile's DevToolsActivePort owns port selection, never a shared default."""

    def __init__(self):
        self.process: asyncio.subprocess.Process | None = None
        self._profile: tempfile.TemporaryDirectory | None = None

    async def start(self, executable: str | None, headless: bool) -> str:
        binary = chrome_binary(executable)
        self._profile = tempfile.TemporaryDirectory(prefix="computer-use-chrome-")
        args = [
            binary,
            f"--user-data-dir={self._profile.name}",
            "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=0",
            "--no-default-browser-check",
            "--no-first-run",
            "--disable-background-networking",
        ]
        if headless:
            # Keep the isolated desktop layout. Never resize an attached user tab.
            args.extend(("--headless=new", "--window-size=1360,1000"))
        self.process = await asyncio.create_subprocess_exec(
            *args,
            "about:blank",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        port_file = Path(self._profile.name) / "DevToolsActivePort"
        async with asyncio.timeout(20):
            while self.process.returncode is None:
                if port_file.is_file():
                    lines = port_file.read_text(encoding="ascii").splitlines()
                    if len(lines) == 2 and lines[0].isdigit() and lines[1].startswith("/devtools/browser/"):
                        return f"ws://127.0.0.1:{lines[0]}{lines[1]}"
                await asyncio.sleep(0.05)
        raise RuntimeError("Managed Chrome exited before its debugging endpoint was ready.")

    async def close(self) -> None:
        """Terminate only the process we launched; never search by profile or name."""
        proc = self.process
        if proc is not None and proc.returncode is None:
            try:
                proc.terminate()
                await asyncio.wait_for(proc.wait(), 3)
            except TimeoutError:
                proc.kill()
                await asyncio.wait_for(proc.wait(), 3)
            except ProcessLookupError:
                await proc.wait()
        if self._profile is not None:
            # Chrome helpers may finish writing Default just after the main process exits.
            for retry in range(3):
                try:
                    await asyncio.to_thread(self._profile.cleanup)
                    break
                except OSError as exc:
                    if exc.errno != errno.ENOTEMPTY or retry == 2:
                        raise
                    await asyncio.sleep(0.05 * (retry + 1))
