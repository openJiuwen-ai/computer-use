# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Prepare a versioned Electron application outside read-only Python installations."""

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .panel_build import PANEL_BUNDLE_NAME, panel_executable

_SOURCE = Path(__file__).with_name("desktop")


class DesktopBuildError(RuntimeError):
    """Actionable local build failures without dumping environment or npm output."""


def _application(root):
    module = root / "node_modules" / "electron"
    path = module / "path.txt"
    if not path.is_file() or not (root / "dist/main.js").is_file():
        return None
    binary = module / "dist" / path.read_text(encoding="utf-8").strip()
    return binary if binary.is_file() else None


def _electron_version(module):
    package = module / "package.json"
    if not package.is_file():
        return None
    try:
        return json.loads(package.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None


def _reuse_electron(stage, cache):
    """Keep a previously installed Electron runtime when only the panel sources changed."""
    target = stage / "node_modules" / "electron"
    version = _electron_version(target)
    if not version or ((target / "path.txt").is_file() and (target / "dist").is_dir()):
        return
    for previous in cache.iterdir():
        source = previous / "node_modules" / "electron"
        if previous == stage or not previous.is_dir() or _application(previous) is None:
            continue
        if _electron_version(source) != version:
            continue
        if not (source / "dist").is_dir() or not (source / "path.txt").is_file():
            continue
        shutil.copytree(source / "dist", target / "dist", dirs_exist_ok=True)
        shutil.copy2(source / "path.txt", target / "path.txt")
        return


def _prepare():
    files = {p.name: p.read_bytes() for p in _SOURCE.iterdir() if p.suffix in {".ts", ".css", ".html", ".json"}}
    if not {"package-lock.json", "main.ts", "index.html"} <= files.keys():
        raise DesktopBuildError("缺少 Electron 悬浮窗资源，请重新安装。")
    digest = hashlib.sha256(f"{sys.platform}-{platform.machine()}".encode())
    for name, data in sorted(files.items()):
        digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    cache = Path.home() / ".computer-use" / "desktop"
    root = cache / digest.hexdigest()
    binary = _application(root)
    if binary:
        return root, binary
    npm = shutil.which("npm")
    node = shutil.which("node")
    if not npm or not node:
        raise DesktopBuildError("首次准备悬浮窗需要 Node.js 22.12+ 和 npm，请安装后重试。")
    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as folder:
        stage = Path(folder) / "app"
        stage.mkdir()
        for name, data in files.items():
            (stage / name).write_bytes(data)
        for cmd in (
            [npm, "ci", "--include=dev", "--ignore-scripts", "--no-audit", "--no-fund", "--prefer-offline"],
            [node, "node_modules/electron/install.js"],
            [node, "node_modules/typescript/bin/tsc"],
        ):
            try:
                if cmd[1:] == ["node_modules/electron/install.js"]:
                    _reuse_electron(stage, cache)
                subprocess.run(cmd, cwd=stage, capture_output=True, check=True, timeout=300)
            except (OSError, subprocess.SubprocessError) as error:
                raise DesktopBuildError("悬浮窗构建失败，请检查 Node.js、npm 和 Electron 下载源。") from error
        if not _application(stage):
            raise DesktopBuildError("Electron 悬浮窗构建不完整。")
        try:
            stage.rename(root)
        except OSError:
            if not _application(root):
                raise
    return root, _application(root)


def desktop_command(*, dev=False, realtime=False):
    # Never try to repair an incomplete installer by downloading a compiler or Electron.
    packaged = os.environ.get("JIUWEN_CUA_DESKTOP_ROOT")
    native = None
    if packaged:
        home = Path(packaged)
        root = home / "ui"
        binary = home / "electron/electron.exe"
        assets = ("dist/main.js", "index.html", "dropdown.html", "package.json", "panel.css")
        required = [root / name for name in assets]
        if sys.platform == "darwin":
            binary = home / "Electron.app/Contents/MacOS/Electron"
            native = home / PANEL_BUNDLE_NAME
            required.append(native / "Contents/MacOS/JiuwenCUA")
        if not home.is_absolute() or not all(path.is_file() for path in [binary, *required]):
            raise DesktopBuildError("桌面助手安装不完整，请重新安装。")
    else:
        root, binary = _prepare()
    command = [os.fspath(binary), os.fspath(root)]
    if dev:
        command.append("--dev")
    if realtime:
        command.append("--realtime")
    if sys.platform == "darwin":
        native_path = os.fspath(native or panel_executable().parents[2])
        command.extend(["--native", native_path, "--voice-python", sys.executable])
    elif sys.platform == "win32":
        command.extend(["--native", sys.executable])
    return command
