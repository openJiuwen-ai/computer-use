# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Assemble a relocatable signed desktop app from a macOS SDK wheel and standalone CPython."""

import argparse
import logging
import os
import plistlib
import re
import runpy
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from desktop_runtime import install_packages
from desktop_ui import build_ui
from desktop_voice import bundle_sensevoice

PRODUCT = "openJiuwen CUA"
SWIFT_RELEASE = ("-O", "-whole-module-optimization")
ROOT = Path(__file__).resolve().parents[1]


def run(*args, **opts):
    subprocess.run(args, check=True, **opts)


def runtime(home, python, wheel, arch):
    """Copy a clean python-build-standalone runtime. Don't copy a developer's site packages."""
    target = home / "python"
    source = python.resolve().parents[1]
    binary = target / "bin/python3.12"
    binary.parent.mkdir(parents=True)
    shutil.copy2(python.resolve(), binary)
    run("lipo", "-verify_arch", arch, binary)
    shutil.copytree(
        source / "lib",
        target / "lib",
        symlinks=True,
        ignore=shutil.ignore_patterns("site-packages", "__pycache__", "test", "idlelib", "ensurepip", "*.a"),
    )
    site = target / "lib/python3.12/site-packages"
    install_packages(binary, site, wheel, arch=arch)
    driver = site / "computer_use/_resources/os_adapter/macos/.build/Jiuwen CUA.app"
    run("lipo", "-verify_arch", arch, driver / "Contents/MacOS/computer-use-driver")
    run("codesign", "--verify", "--strict", "--deep", driver)
    return site / "computer_use_agent/cli"


def build_glass(home, arch):
    node = Path(shutil.which("node")).resolve()
    headers = node.parents[1] / "include/node"
    module = home / "ui/dist/glass.node"
    run(
        "xcrun",
        "clang",
        "-target",
        f"{arch}-apple-macosx14.0",
        "-O2",
        "-DNDEBUG",
        "-fobjc-arc",
        "-I",
        headers,
        "-bundle",
        "-undefined",
        "dynamic_lookup",
        "-framework",
        "AppKit",
        ROOT / "scripts/desktop_glass.m",
        "-o",
        module,
    )
    run("lipo", "-verify_arch", arch, module)


def frontend(home, cli, archive, work, arch):
    build_ui(home, cli, archive, work, "darwin-x64" if arch == "x86_64" else "darwin-arm64")
    build_glass(home, arch)
    run("ditto", "-x", "-k", "--noqtn", archive, home)
    run("lipo", "-verify_arch", arch, home / "Electron.app/Contents/MacOS/Electron")
    panel_build = runpy.run_path(str(cli / "panel_build.py"))
    panel = work / panel_build["PANEL_BUNDLE_NAME"]
    sources = {path.name: path.read_bytes() for path in (cli / "panel").glob("*.swift")}
    flags = [*SWIFT_RELEASE, "-swift-version", "5", "-parse-as-library", "-target", f"{arch}-apple-macosx13.0"]
    panel_build["_build"](panel, flags, sources, (cli / "panel/JiuwenCUA.png").read_bytes())
    installed = panel.rename(home / panel.name)
    shutil.copy2(installed / "Contents/Resources/JiuwenCUA.icns", home)
    return installed


def launcher(app, arch, version):
    contents = app / "Contents"
    executable = contents / "MacOS/JiuwenDesktop"
    executable.parent.mkdir()
    run(
        "xcrun",
        "swiftc",
        *SWIFT_RELEASE,
        "-target",
        f"{arch}-apple-macosx13.0",
        ROOT / "scripts/desktop_launcher.swift",
        "-o",
        executable,
    )
    info = {
        "CFBundleIdentifier": "com.openjiuwen.cua.desktop",
        "CFBundleName": PRODUCT,
        "CFBundleDisplayName": PRODUCT,
        "CFBundleExecutable": executable.name,
        "CFBundleIconFile": "JiuwenCUA.icns",
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": version,
        "CFBundleShortVersionString": re.sub(r"b[0-9]+$", "", version),
        "CFBundleGetInfoString": re.sub(r"b(?=[0-9]+$)", " Beta ", version),
        "LSMinimumSystemVersion": "14.0",
        "LSUIElement": True,
        "NSMicrophoneUsageDescription": "Use the microphone for local dictation.",
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))


def sign_app(app, work, identity, panel):
    home = app / "Contents/Resources"
    jit = work / "jit.plist"
    jit.write_bytes(plistlib.dumps({"com.apple.security.cs.allow-jit": True}))
    audio = work / "audio.plist"
    audio.write_bytes(plistlib.dumps({"com.apple.security.device.audio-input": True}))

    def sign(path, entitlements=None):
        flags = ["--entitlements", entitlements] if entitlements else []
        run("codesign", "--force", "--sign", identity, "--timestamp", "--options", "runtime", *flags, path)

    # Sign from the inside out. Keep the signed, separately assembled SDK driver intact.
    electron = home / "Electron.app"
    frameworks = electron / "Contents/Frameworks"
    libraries = []
    for path in home.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix in (".dylib", ".so", ".node") or path.name in ("chrome_crashpad_handler", "ShipIt"):
            libraries.append(path)
    libraries.append(home / "python/bin/python3.12")
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(sign, libraries))
    for framework in frameworks.glob("*.framework"):
        sign(framework)
    for helper in frameworks.glob("*.app"):
        sign(helper, jit)
    sign(electron, jit)
    sign(panel, audio)
    # macOS attributes the nested panel's microphone request to the enclosing desktop app.
    sign(app, audio)
    run("codesign", "--verify", "--deep", "--strict", app)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("python", "wheel", "electron", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--arch", choices=("arm64", "x86_64"), required=True)
    parser.add_argument(
        "--sensevoice-dir",
        type=Path,
        help="Local SenseVoice Small folder. Otherwise use the build cache (CUA_SENSEVOICE_CACHE_DIR) or download.",
    )
    args = parser.parse_args()
    identity = os.environ["CUA_MACOS_SIGN_IDENTITY"]
    if identity in ("", "-"):
        parser.error("Set CUA_MACOS_SIGN_IDENTITY to a Developer ID Application identity.")
    version = args.wheel.name.split("-")[1].split("+")[0]
    args.output.mkdir(parents=True, exist_ok=True)
    label = re.sub(r"b(?=[0-9]+$)", "-beta.", version)
    image = args.output.resolve() / f"openJiuwen-CUA-{label}-macOS-{args.arch}.dmg"
    if image.exists():
        parser.error(f"Will not overwrite {image}")
    with tempfile.TemporaryDirectory(dir=args.output.resolve()) as temp:
        work = Path(temp)
        volume = work / "volume"
        app = volume / (PRODUCT + ".app")
        home = app / "Contents/Resources"
        home.mkdir(parents=True)
        cli = runtime(home, args.python, args.wheel.resolve(), args.arch)
        bundle_sensevoice(cli, args.sensevoice_dir, home / "python/bin/python3.12")
        panel = frontend(home, cli, args.electron, work, args.arch)
        launcher(app, args.arch, version)
        sign_app(app, work, identity, panel)
        (volume / "Applications").symlink_to("/Applications")
        candidate = work / image.name
        run("hdiutil", "create", "-fs", "HFS+", "-format", "UDZO", "-volname", PRODUCT, "-srcfolder", volume, candidate)
        run("codesign", "--sign", identity, "--timestamp", candidate)
        run("hdiutil", "verify", candidate)
        candidate.rename(image)


if __name__ == "__main__":
    main()
