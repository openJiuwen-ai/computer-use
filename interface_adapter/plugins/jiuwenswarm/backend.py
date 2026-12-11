"""Select and expose the shared SDK and this platform's native runtime."""

import hashlib
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
from functools import cache
from importlib.abc import MetaPathFinder
from importlib.machinery import PathFinder
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from packaging.tags import Tag, sys_tags

ROOT = Path(__file__).resolve().parent.parent
_LOG = logging.getLogger(__name__)
_RUNTIME_PACKAGES = frozenset({"computer_use", "computer_use_mcp"})


class UnsupportedRuntime(ValueError):
    """The package has no runtime compatible with this interpreter."""


class _RuntimeFinder(MetaPathFinder):
    """Prefer the bundled SDK for its top-level packages only."""

    def __init__(self, runtime: Path):
        self.runtime = runtime

    def find_spec(self, fullname, path=None, target=None):
        if fullname in _RUNTIME_PACKAGES:
            return PathFinder.find_spec(fullname, [str(self.runtime)], target)
        return None


def _unpack_runtime(root: Path, layers: list[dict], *, folder: str = "vendor") -> Path:
    for layer in layers:
        archive, digest = layer["archive"], layer["sha256"]
        if not re.fullmatch(r"(?:sdk|backends/[\w.-]+|linux/\d+)\.zip", archive):
            raise ValueError("Invalid plugin runtime archive path")
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid plugin runtime checksum")
    identity = "".join(layer["sha256"] for layer in layers)
    directory = root / ".runtimes"
    destination = directory / hashlib.sha256(identity.encode()).hexdigest()[:20]
    runtime = destination / folder
    if runtime.is_dir():
        return runtime
    directory.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=directory, ignore_cleanup_errors=True) as temporary:
        staging = Path(temporary) / "runtime"
        for layer in layers:
            name = layer["archive"]
            with (root / name).open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != layer["sha256"]:
                    raise ValueError(f"Plugin runtime checksum mismatch: {name}")
                source.seek(0)
                with ZipFile(source) as archive:
                    archive.extractall(staging / folder)
        # The frozen launcher recognizes an extension runtime by its adjacent manifest.
        shutil.copyfile(root / "manifest.json", staging / "manifest.json")
        try:
            staging.rename(destination)
        except OSError:
            if not runtime.is_dir():
                raise
    return runtime


@cache
def _runtime_index(root: Path) -> dict:
    return json.loads((root / "runtimes.json").read_text(encoding="utf-8"))


@cache
def _runtime_path(root: Path) -> Path | None:
    if not (root / "runtimes.json").is_file():
        if (root / "sdk.zip").is_file():
            raise ValueError("Plugin runtime index is missing")
        return None  # The development extension can use an installed SDK.
    runtimes = _runtime_index(root)
    backends = runtimes["backends"]
    for tag in sys_tags():
        payload = backends.get(str(tag))
        if payload is not None:
            return _unpack_runtime(root, [runtimes["sdk"], payload])
    raise UnsupportedRuntime("No matching prebuilt Computer Use runtime")


def _runtime_status() -> tuple[Path | None, str]:
    try:
        runtime = _runtime_path(ROOT)
        if runtime is not None:
            for name in _RUNTIME_PACKAGES.intersection(sys.modules):
                file = getattr(sys.modules[name], "__file__", None)
                if file is None or not Path(file).resolve().is_relative_to(runtime):
                    return None, "runtime_restart_required"
    except UnsupportedRuntime:
        return None, "unsupported_platform"
    except (AttributeError, BadZipFile, KeyError, OSError, TypeError, ValueError):
        _LOG.warning("Could not load the bundled Computer Use runtime", exc_info=True)
        return None, "backend_missing"
    return runtime, ""


def _expose_runtime(runtime: Path | None):
    if runtime is None:
        return
    for finder in sys.meta_path:
        if isinstance(finder, _RuntimeFinder) and finder.runtime == runtime:
            return
    # Resolve bundled SDK packages before the default finders without altering sys.path.
    sys.meta_path[:0] = [_RuntimeFinder(runtime)]


def load_runtime():
    """Expose the selected wheel to the host process."""
    runtime, reason = _runtime_status()
    if not reason:
        _expose_runtime(runtime)


@cache
def _linux_driver(root: Path, interpreter: str) -> Path:
    # The desktop interpreter supplies PyGObject and can differ from JiuwenSwarm's Python.
    abi = subprocess.check_output(
        [
            interpreter, "-I", "-c",
            (
                "import gi, sys, sysconfig; gi.require_version('Atspi', '2.0'); "
                "print(sys.implementation.cache_tag + ('t' if sysconfig.get_config_var('Py_GIL_DISABLED') else ''))"
            ),
        ],
        stderr=subprocess.DEVNULL,
        timeout=4,
        text=True,
    ).strip().replace("cpython-", "cp")
    host_platform = f"manylinux_2_28_{platform.machine()}"
    layers = _runtime_index(root)["linux"].get(str(Tag(abi, abi, host_platform)))
    if not layers:
        raise UnsupportedRuntime(f"No bundled Linux driver for {abi}/{host_platform}")
    return _unpack_runtime(root, layers, folder="desktop")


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
        _expose_runtime(runtime)
        from computer_use.paths import installed_backend_unavailable_reason, linux_python
        from computer_use_mcp.session import ExecutionSession

        reason = installed_backend_unavailable_reason()
        if reason or not callable(ExecutionSession):
            return reason or "backend_missing"
        if sys.platform == "linux" and runtime is not None:
            _linux_driver(ROOT, linux_python())
        return None
    except UnsupportedRuntime:
        return "unsupported_platform"
    except (BadZipFile, ImportError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
        return "backend_missing"


def worker_environment():
    """Keep the assembled SDK importable when a fresh desktop worker starts."""
    result = {"COMPUTER_USE_DESKTOP": "exclusive"}
    runtime = _runtime_path(ROOT)
    if runtime is not None:
        paths = [str(runtime), os.getenv("PYTHONPATH", "")]
        result["PYTHONPATH"] = os.pathsep.join(filter(None, paths))
        result["WORKSWARM_EXTENSION_RUNTIME_PATH"] = str(runtime)
        if sys.platform == "linux":
            from computer_use.paths import linux_python

            interpreter = linux_python()
            result["COMPUTER_USE_PYTHON"] = interpreter
            result["COMPUTER_USE_LINUX_RUNTIME"] = str(_linux_driver(ROOT, interpreter))
    return result
