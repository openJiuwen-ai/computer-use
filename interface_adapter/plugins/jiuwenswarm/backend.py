"""Select and verify the shared SDK and this platform's native runtime."""

import json
import logging
import os
import platform
import subprocess
import sys
from functools import cache
from pathlib import Path
from zipfile import BadZipFile

from packaging.tags import Tag, sys_tags

from .layers import install

ROOT = Path(__file__).resolve().parent.parent
_LOG = logging.getLogger(__name__)


class UnsupportedRuntime(ValueError):
    """The package has no runtime compatible with this interpreter."""


def _cache_root():
    # Keep running workers independent of the host's extension upgrade/uninstall.
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "OpenJiuwen" / "CU"
    return Path.home() / ".computer-use" / "jiuwenswarm"


@cache
def _read_index(path, stamp):
    return json.loads(path.read_bytes())


def _runtime_index(root: Path) -> dict:
    path = root / "runtimes.json"
    info = path.stat()
    return _read_index(path, (info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size))


@cache
def _compatible_tags():
    return tuple(map(str, sys_tags()))


def _backend(runtimes):
    for tag in _compatible_tags():
        payload = runtimes["backends"].get(tag)
        if payload:
            return payload
    raise UnsupportedRuntime("No matching prebuilt Computer Use runtime")


def _runtime_path(root: Path) -> Path | None:
    if not (root / "runtimes.json").is_file():
        if (root / "jiuwenswarm/build_plugin.py").is_file():
            return None  # A source checkout can use the developer's SDK.
        raise ValueError("Plugin runtime index is missing")
    runtimes = _runtime_index(root)
    return install(root, [runtimes["sdk"], _backend(runtimes)], _cache_root(), folder="vendor")


def _runtime_status() -> tuple[Path | None, str]:
    try:
        runtime = _runtime_path(ROOT)
    except UnsupportedRuntime:
        return None, "unsupported_platform"
    except (AttributeError, BadZipFile, KeyError, OSError, TypeError, ValueError) as error:
        _LOG.warning("Could not load the bundled Computer Use runtime (%s)", type(error).__name__)
        return None, "backend_invalid"
    return runtime, ""


@cache
def _desktop_abi(interpreter: str) -> str:
    # The desktop interpreter supplies PyGObject and can differ from JiuwenSwarm's Python.
    abi = (
        subprocess.check_output(
            [
                interpreter,
                "-I",
                "-c",
                (
                    "import gi, sys, sysconfig; gi.require_version('Atspi', '2.0'); "
                    "print(sys.implementation.cache_tag + ('t' if sysconfig.get_config_var('Py_GIL_DISABLED') else ''))"
                ),
            ],
            stderr=subprocess.DEVNULL,
            timeout=4,
            text=True,
        )
        .strip()
        .replace("cpython-", "cp")
    )
    return abi


def _linux_driver(root: Path, interpreter: str) -> Path:
    abi = _desktop_abi(interpreter)
    host_platform = f"manylinux_2_28_{platform.machine()}"
    layers = _runtime_index(root)["linux"].get(str(Tag(abi, abi, host_platform)))
    if not layers:
        raise UnsupportedRuntime(f"No bundled Linux driver for {abi}/{host_platform}")
    return install(root, layers, _cache_root(), folder="desktop")


def _bind_driver(runtime, paths):
    layer = _backend(_runtime_index(ROOT))
    assets = runtime / "computer_use/_resources"
    executable = Path(paths.native_driver(root=assets)["command"])
    digest = layer["files"][executable.relative_to(runtime).as_posix()]
    paths.bind_packaged_driver(executable, digest)
    return executable, digest


def backend_reason():
    """Probe support without building or starting a driver."""
    harmony = os.getenv("JIUWENSWARM_RUNTIME_PLATFORM", "").strip().lower() == "harmony"
    if sys.platform not in {"darwin", "win32", "linux"} or harmony:
        return "unsupported_platform"
    if sys.platform == "darwin" and int((platform.mac_ver()[0] or "0").split(".")[0]) < 14:
        return "unsupported_platform"
    try:
        runtime, reason = _runtime_status()
        if reason:
            return reason
        from .sdk import sdk_module

        paths = sdk_module("computer_use.paths")
        session = sdk_module("computer_use_mcp.session")

        if runtime is not None and sys.platform in {"darwin", "win32"}:
            _bind_driver(runtime, paths)
        reason = paths.installed_backend_unavailable_reason()
        if reason or not callable(session.ExecutionSession):
            return reason or "backend_missing"
        if sys.platform == "linux" and runtime is not None:
            _linux_driver(ROOT, paths.linux_python())
        return None
    except UnsupportedRuntime:
        return "unsupported_platform"
    except (
        AttributeError,
        BadZipFile,
        ImportError,
        KeyError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        subprocess.SubprocessError,
    ) as error:
        _LOG.warning("Computer Use backend verification failed (%s)", type(error).__name__)
        return "backend_invalid"


def worker_environment(runtime=None, *, compile_enabled=True):
    """Keep the assembled SDK importable when a fresh desktop worker starts."""
    result = {"COMPUTER_USE_EXPERIENCE_DISABLED": "0" if compile_enabled else "1"}
    runtime = runtime or _runtime_path(ROOT)
    if runtime is not None:
        result["WORKSWARM_EXTENSION_RUNTIME_PATH"] = str(runtime)
        if sys.platform == "linux":
            from .sdk import sdk_module

            interpreter = sdk_module("computer_use.paths").linux_python()
            result["COMPUTER_USE_PYTHON"] = interpreter
            result["COMPUTER_USE_LINUX_RUNTIME"] = str(_linux_driver(ROOT, interpreter))
        elif sys.platform in {"darwin", "win32"}:
            from .sdk import sdk_module

            command, digest = _bind_driver(runtime, sdk_module("computer_use.paths"))
            result.update(CUA_WORKER_DRIVER=str(command), CUA_WORKER_DRIVER_SHA256=digest)
    return result
