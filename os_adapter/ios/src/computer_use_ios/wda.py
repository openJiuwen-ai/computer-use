# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Prepare an isolated WDA project and reuse successful local simulator builds."""

import fcntl
import hashlib
import os
import plistlib
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from computer_use.diagnostics import diagnostic

NATIVE = Path(__file__).with_name("native")


def _source(options):
    agent = options.get("appium:agentPath")
    if agent:
        return Path(agent).parent
    bootstrap = options.get("appium:bootstrapPath")
    if bootstrap:
        return Path(bootstrap)
    derived = options.get("appium:derivedDataPath")
    if derived:
        # Xcode records the original project even for a prebuilt simulator runner.
        info = Path(derived) / "info.plist"
        if info.is_file():
            workspace = plistlib.loads(info.read_bytes()).get("WorkspacePath")
            if workspace and Path(workspace).name == "WebDriverAgent.xcodeproj" and Path(workspace).exists():
                return Path(workspace).parent
    modules = Path(os.environ.get("APPIUM_HOME", Path.home() / ".appium")) / "node_modules"
    for parent in (modules / "appium-xcuitest-driver" / "node_modules", modules):
        if (parent / "appium-webdriveragent" / "WebDriverAgent.xcodeproj").is_dir():
            return parent / "appium-webdriveragent"
    return None


def _fingerprint(root, names=(".",)):
    digest = hashlib.sha256()
    for name in names:
        entry = root / name
        for file in sorted(entry.rglob("*")) if entry.is_dir() else (entry,):
            if file.is_file() and "xcuserdata" not in file.parts:
                digest.update(str(file.relative_to(root)).encode())
                digest.update(hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def _toolchain():
    return subprocess.check_output(["/usr/bin/xcodebuild", "-version"], timeout=5, stderr=subprocess.DEVNULL).decode()


def _simulator_key(udid, options):
    # Never distribute a signed build, a custom build configuration, or a
    # runner for an unknown destination to a different phone.
    custom = ("updatedWDABundleId", "xcodeConfigFile", "xcodeOrgId", "xcodeSigningId")
    if any(options.get("appium:" + name) for name in custom) or Path(udid).name != udid:
        return None
    info = Path.home() / "Library/Developer/CoreSimulator/Devices" / udid.upper() / "device.plist"
    if not info.is_file():
        return None
    try:
        runtime = plistlib.loads(info.read_bytes()).get("runtime")
        if runtime:
            return (runtime, os.uname().machine, _toolchain())
    except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException):
        pass
    return None


def _complete(products):
    build = products / "Debug-iphonesimulator"
    runner = build / "WebDriverAgentRunner-Runner.app"
    return (
        (runner / "WebDriverAgentRunner-Runner").is_file()
        and (runner / "PlugIns/WebDriverAgentRunner.xctest/WebDriverAgentRunner").is_file()
        and (build / "WebDriverAgentLib.framework/WebDriverAgentLib").is_file()
        and any(products.glob("WebDriverAgentRunner_iphonesimulator*.xctestrun"))
    )


@dataclass
class Runner:
    options: dict
    shared: Path | None = None

    def rebuild_after_rejection(self, detail):
        if not self.shared or not self.options["appium:usePrebuiltWDA"]:
            return False
        if not any(name in detail.lower() for name in ("webdriveragent", "wda", "xcodebuild")):
            return False
        self.options["appium:usePrebuiltWDA"] = False
        return True

    def publish(self):
        if self.shared and not self.options["appium:usePrebuiltWDA"]:
            self._transfer(publish=True)

    def restore(self):
        self._transfer(publish=False)

    def _transfer(self, *, publish):
        """Copy only Build/Products. Never share a project, DerivedData or a running agent."""
        if not self.shared:
            return
        products = Path(self.options["appium:derivedDataPath"]) / "Build/Products"
        shared = self.shared / "Products"
        stamp = self.shared / "sha256"
        try:
            self.shared.mkdir(parents=True, exist_ok=True)
            # Only serialize short local copies, never two simulator launches.
            with (self.shared / "lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                if publish:
                    if not _complete(products):
                        return
                    _copy_products(products, shared)
                    stamp.write_text(_fingerprint(shared))
                elif stamp.is_file() and _complete(shared) and stamp.read_text() == _fingerprint(shared):
                    _copy_products(shared, products)
                    self.options["appium:usePrebuiltWDA"] = True
        except OSError as error:
            # A missing/damaged speedup must not disable the normal Appium build.
            diagnostic({"kind": "ios_wda_cache_failed", "detail": str(error)})


def _copy_products(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        staged = Path(work) / "Products"
        shutil.copytree(source, staged, symlinks=True)
        if target.exists():
            target.rename(Path(work) / "old")
        staged.rename(target)


def _stage(source, udid, simulator):
    sources = (
        "package.json",
        "Configurations",
        "PrivateHeaders",
        "WebDriverAgent.xcodeproj",
        "WebDriverAgentLib",
        "WebDriverAgentRunner",
        "Scripts",
    )
    key = (str(source.resolve()), _fingerprint(source, sources), _fingerprint(NATIVE), simulator)
    digest = hashlib.sha256(repr(key).encode()).hexdigest()[:20]
    cache = Path.home() / "Library" / "Caches" / "computer-use" / "ios" / "wda" / digest
    device = cache / hashlib.sha256(udid.casefold().encode()).hexdigest()[:20]
    project = device / "WebDriverAgent"
    # Device.reserve serializes builds for this device. Appium can safely edit
    # signing settings in this copy without changing the original installation.
    if not project.exists():
        device.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=device) as work:
            staging = Path(work) / "project"
            shutil.copytree(source, staging, ignore=shutil.ignore_patterns("node_modules", ".git", "DerivedData"))
            lib = staging / "WebDriverAgentLib"
            for header in NATIVE.glob("*.h"):
                shutil.copyfile(header, lib / header.name)
            subprocess.run(
                ["/usr/bin/patch", "-f", "-F0", "-p1", "-i", NATIVE / "receiver.patch"],
                cwd=lib,
                check=True,
                capture_output=True,
            )
            staging.rename(project)
    options = {
        "appium:bootstrapPath": str(project),
        "appium:agentPath": str(project / "WebDriverAgent.xcodeproj"),
        "appium:derivedDataPath": str(device / "DerivedData"),
        "appium:usePrebuiltWDA": False,
    }
    if not simulator:
        return Runner(options)
    # Simple build uses 'test', which rebuilds even with usePrebuiltWDA.
    options.update({"appium:useSimpleBuildTest": False, "appium:prebuildWDA": False})
    runner = Runner(options, cache / "simulator")
    runner.restore()
    return runner


def prepare_runner(options, udid, server_url):
    # Remote and preinstalled runners are managed by their host. Targeted
    # operations check the actual running agent, including on reused sessions.
    if urlsplit(str(server_url)).hostname not in ("127.0.0.1", "localhost", "::1"):
        return Runner({})
    if options.get("appium:usePreinstalledWDA") or options.get("appium:useXctestrunFile"):
        return Runner({})
    try:
        source = _source(options)
        if source and not (source / "WebDriverAgentLib" / "CUAReceiver.h").is_file():
            return _stage(source, udid, _simulator_key(udid, options))
    except (OSError, plistlib.InvalidFileException, subprocess.CalledProcessError) as error:
        diagnostic({"kind": "ios_wda_prepare_failed", "detail": str(error)})
    return Runner({})
