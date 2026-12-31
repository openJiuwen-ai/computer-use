# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Register a user-owned native bridge. The browser owns extension installation and site grants."""
import argparse
import json
import os
import shlex
import shutil
import site
import sys
import sysconfig
from pathlib import Path

from ..access import _profile
from . import native

_PRODUCTS = {"chrome": "Chrome", "msedge": "Edge"}
_NAMES = {"chrome": native.NAME, "msedge": native.NAME + ".msedge", "testing": native.NAME + ".testing"}
_PREFIX = "#!/bin/sh\n# Managed by Jiuwen CUA\n"


def _definition(channel, launcher):
    return {
        "name": _NAMES[channel], "description": "Jiuwen CUA local bridge", "type": "stdio",
        "path": str(launcher), "allowed_origins": [native.ORIGIN],
    }


def _check_manifest(host, definition):
    if host.is_symlink() or (host.exists() and json.loads(host.read_text(encoding="utf-8")) != definition):
        raise ValueError("Another host already owns this name.")


def register(root, channel, remove=False):
    """POSIX host installation. Keep the original Chrome manifest and socket addresses."""
    directory = root / "NativeMessagingHosts"
    name = _NAMES[channel]
    host = directory / (name + ".json")
    component = directory / (name + ".py")
    launcher = directory / (name + ".command")
    definition = _definition(channel, launcher)
    _check_manifest(host, definition)
    if component.is_symlink() or (component.exists() and not host.exists()):
        raise ValueError("Unrecognized bridge component.")
    if launcher.is_symlink() or (launcher.exists() and not launcher.read_text().startswith(_PREFIX)):
        raise ValueError("Unrecognized launcher.")
    if remove:
        host.unlink(missing_ok=True)
        launcher.unlink(missing_ok=True)
        component.unlink(missing_ok=True)
        return
    directory.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(native.__file__, component)
    component.chmod(0o600)
    command = shlex.join([str(Path(sys.executable).resolve()), "-I", "-S", str(component), channel])
    launcher.write_text(_PREFIX + 'exec ' + command + ' "$@"\n')
    launcher.chmod(0o700)
    host.write_text(json.dumps(definition, indent=2) + "\n")
    host.chmod(0o600)


def _register_windows(directory, channel, launcher, remove, registry):
    product = {"msedge": r"Microsoft\Edge", "chrome": r"Google\Chrome"}[channel]
    subkey = rf"Software\{product}\NativeMessagingHosts\{_NAMES[channel]}"
    hive = registry.HKEY_CURRENT_USER
    host = directory / (_NAMES[channel] + ".json")
    definition = _definition(channel, launcher)
    _check_manifest(host, definition)
    try:
        old = registry.QueryValue(hive, subkey)
    except FileNotFoundError:
        old = None
    if old and old != str(host):
        raise ValueError("A different program owns this registration.")
    if remove:
        if old:
            # Do not delete additional values or subkeys created by the user.
            with registry.OpenKey(hive, subkey, 0, registry.KEY_SET_VALUE) as key:
                registry.DeleteValue(key, "")
        host.unlink(missing_ok=True)
        return
    if not launcher.is_file():
        raise FileNotFoundError("Install the SDK with pip to create the Windows native host executables.")
    directory.mkdir(parents=True, exist_ok=True)
    host.write_text(json.dumps(definition, indent=2) + "\n", encoding="utf-8")
    registry.SetValue(hive, subkey, registry.REG_SZ, str(host))


def _assets(target, channel):
    assets = Path(__file__).with_name("assets")
    manifest = target / "manifest.json"
    if target.is_symlink() or manifest.is_symlink():
        raise ValueError("Choose a clean extension directory.")
    if target.exists() and not manifest.is_file():
        raise ValueError("Choose a clean extension directory.")
    if target.exists():
        old = json.loads(manifest.read_text(encoding="utf-8"))
        if old.get("key") != json.loads((assets / "manifest.json").read_text(encoding="utf-8")).get("key"):
            raise ValueError("Another extension owns this directory.")
    target.mkdir(parents=True, exist_ok=True)
    for entry in assets.iterdir():
        if entry.suffix not in (".js", ".html", ".css", ".json"):
            continue
        output = target / entry.name
        if output.is_symlink():
            raise ValueError("Extension files cannot be symlinks")
        if entry.name == "worker.js":
            source = entry.read_text(encoding="utf-8")
            old = f'const hostName = "{native.NAME}";'
            if source.count(old) != 1:
                raise ValueError("Unexpected extension entry point.")
            output.write_text(source.replace(old, f'const hostName = "{_NAMES[channel]}";'), encoding="utf-8")
        else:
            shutil.copyfile(entry, output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=tuple(_PRODUCTS), default="chrome")
    parser.add_argument("--test-profile", type=Path)
    parser.add_argument("--remove", action="store_true",
                        help="Unregister the bridge. Remove the extension in the browser.")
    args = parser.parse_args()
    if sys.platform not in ("darwin", "win32", "linux"):
        parser.error("Supported systems are macOS, Windows and Linux.")
    if args.test_profile and (args.browser != "chrome" or sys.platform == "win32"):
        parser.error("A separate test registration requires Chrome for Testing on macOS or Linux.")
    os.umask(0o077)
    channel = "testing" if args.test_profile else args.browser
    target = Path.home() / ".computer-use" / ("Jiuwen-CUA-" + _PRODUCTS[args.browser])
    if args.test_profile:
        target = args.test_profile.resolve() / "Jiuwen-CUA-Testing"
    if sys.platform == "win32":
        import winreg

        scheme = sysconfig.get_default_scheme()
        if site.ENABLE_USER_SITE and Path(__file__).resolve().is_relative_to(
            Path(site.getusersitepackages()).resolve()
        ):
            scheme = sysconfig.get_preferred_scheme("user")
        launcher = Path(sysconfig.get_path("scripts", scheme=scheme)) / f"computer-use-{channel}-host.exe"
        _register_windows(target.parent / "NativeMessagingHosts", channel, launcher, args.remove, winreg)
    else:
        root = args.test_profile.resolve() if args.test_profile else _profile(channel)
        register(root, channel, args.remove)
    if not args.remove:
        _assets(target, channel)
        sys.stdout.write(str(target) + "\n")


if __name__ == "__main__":
    main()
