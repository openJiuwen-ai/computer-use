# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Build the macOS microphone and foreground adapter on demand, independently of the desktop driver."""

import errno
import hashlib
import os
import platform
import plistlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

_SOURCES = Path(__file__).with_name("panel")
_BUNDLE_ID = "com.openjiuwen.cua.panel"
# macOS may use the app's filename when naming the microphone permission requester.
_PRODUCT = "openJiuwen CUA"
PANEL_BUNDLE_NAME = _PRODUCT + ".app"
_EXECUTABLE = Path("Contents/MacOS/JiuwenCUA")
_INFO = plistlib.dumps(
    {
        "CFBundleIdentifier": _BUNDLE_ID,
        "CFBundleName": _PRODUCT,
        "CFBundleDisplayName": _PRODUCT,
        "CFBundleExecutable": _EXECUTABLE.name,
        "CFBundleIconFile": "JiuwenCUA.icns",
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
        "CFBundleShortVersionString": "1.0",
        "LSMinimumSystemVersion": "13.0",
        "LSUIElement": True,
        "NSMicrophoneUsageDescription": "普通模式使用麦克风在本机听写。实时模式录音时将原始语音发送给模型。",
    }
)


def _run(command, description):
    env = {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
    for key in ("TMPDIR", "DEVELOPER_DIR"):
        if key in os.environ:
            env[key] = os.environ[key]
    try:
        subprocess.run(command, env=env, check=True, capture_output=True, text=True)
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", None) or str(error)
        raise RuntimeError(f"{description}。{detail.strip()}") from error


def _build(bundle: Path, flags: list[str], sources: dict[str, bytes], logo: bytes):
    binary = bundle / _EXECUTABLE
    binary.parent.mkdir(parents=True)
    (bundle / "Contents/Info.plist").write_bytes(_INFO)
    # Retain the icon and bundle identity for macOS permission settings.
    resources = bundle / "Contents/Resources"
    resources.mkdir()
    png = resources / "JiuwenCUA.png"
    png.write_bytes(logo)
    with Image.open(png) as image:
        image.save(resources / "JiuwenCUA.icns")
    # Build the exact bytes used for the cache key, even if the checkout changes mid-build.
    inputs = []
    for name, data in sources.items():
        path = bundle.parent / name
        path.write_bytes(data)
        inputs.append(path)
    _run(["/usr/bin/xcrun", "swiftc", *flags, *inputs, "-o", binary], "悬浮窗编译失败，请检查 Xcode 命令行工具")
    _run(["/usr/bin/codesign", "--force", "--sign", "-", bundle], "悬浮窗签名失败")
    _run(["/usr/bin/codesign", "--verify", "--strict", bundle], "悬浮窗签名校验失败")


def panel_executable() -> Path:
    """Return a ready-to-launch, locally signed app executable for this installation."""
    if sys.platform != "darwin" or int(platform.mac_ver()[0].split(".")[0]) < 13:
        raise RuntimeError("实时悬浮窗需要 macOS 13 或更高版本。")
    sources = {path.name: path.read_bytes() for path in sorted(_SOURCES.glob("*.swift"))}
    if not sources:
        raise FileNotFoundError("安装包缺少悬浮窗 Swift 源文件，请重新安装。")
    flags = ["-swift-version", "5", "-parse-as-library", "-target", f"{platform.machine()}-apple-macosx13.0"]
    logo = (_SOURCES / "JiuwenCUA.png").read_bytes()
    digest = hashlib.sha256(_INFO + plistlib.dumps(flags))
    digest.update(hashlib.sha256(logo).digest())
    for name, data in sources.items():
        digest.update(name.encode("utf-8") + b"\0" + hashlib.sha256(data).digest())
    cache = Path.home() / "Library/Caches" / _BUNDLE_ID / digest.hexdigest()
    bundle = cache / PANEL_BUNDLE_NAME
    binary = bundle / _EXECUTABLE
    if binary.is_file() and os.access(binary, os.X_OK):
        return binary

    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as staging:
        pending = Path(staging) / bundle.name
        _build(pending, flags, sources, logo)
        try:
            pending.rename(bundle)
        except OSError as error:
            # Another process may have published the same signed build while we compiled.
            if error.errno not in (errno.EEXIST, errno.ENOTEMPTY) or not os.access(binary, os.X_OK):
                raise
    return binary
