# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pin checkout content and the actual loaded SDK/driver for a local episode."""

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import computer_use
from computer_use.interaction.read.accessibility._native import require_read_engine
from computer_use.paths import MACOS_PARENT_DRIVER, checkout_root, macos_parent_driver_enabled, native_driver
from computer_use.protocol.session import NATIVE_PROTOCOL_VERSION


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_engine_snapshot() -> dict | None:
    """Identify the native read extension actually imported by this episode."""
    engine = sys.modules.get("computer_use.interaction.read.accessibility._ax_read")
    path = getattr(engine, "__file__", None)
    if not path:
        return None
    try:
        checksum = digest(Path(path).read_bytes())
    except OSError:
        checksum = None
    return {"module": path, "sha256": checksum}


def source_snapshot(root: Path) -> dict:
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)

    names = git("ls-files", "--cached", "--others", "--exclude-standard", "-z").decode().split("\0")
    # Ignore user research/downloads; pin every build/runtime/test source, even
    # untracked additions. Full tracked dirty diff is identified separately.
    roots = ("computer_use_engine/", "computer_use_agent/", "interface_adapter/", "os_adapter/", "scripts/", "tests/")
    files = {
        name: digest((root / name).read_bytes()) if (root / name).is_file() else None
        for name in sorted(set(names))
        if name.startswith(roots) or name in ("pyproject.toml", "setup.py", "MANIFEST.in")
    }
    return {
        "head": git("rev-parse", "HEAD").decode().strip(),
        "dirty_diff_sha256": digest(git("diff", "HEAD", "--binary")),
        "source_sha256": digest(json.dumps(files, sort_keys=True).encode()),
        "files": files,
    }


def runtime_snapshot(root: Path) -> dict:
    driver = native_driver()
    path = Path(driver["command"])
    return {
        "source": source_snapshot(root),
        "python": sys.version,
        "executable": sys.executable,
        "platform": platform.platform(),
        "sdk_module": computer_use.__file__,
        "sdk_version": computer_use.__version__,
        "read_engine": read_engine_snapshot(),
        "driver": {
            **driver,
            "sha256": digest(path.read_bytes()) if path.is_file() else None,
            "build_source_verified": False,
        },
        "expected_protocol": NATIVE_PROTOCOL_VERSION,
    }


def source_parent_runtime_snapshot(root: Path) -> dict:
    """Fingerprint the checkout development runtime without starting a driver."""
    root = root.resolve(strict=True)
    if sys.platform != "darwin" or checkout_root() != root or not macos_parent_driver_enabled(root):
        raise RuntimeError("Use COMPUTER_USE_MACOS_DRIVER=parent with the SDK imported from this macOS source checkout")
    require_read_engine()
    runtime = runtime_snapshot(root)
    driver = runtime["driver"]
    if Path(driver["command"]).resolve() != root / MACOS_PARENT_DRIVER or not driver["sha256"]:
        raise RuntimeError("Build the source checkout's parent driver before taking its fingerprint")
    engine = runtime["read_engine"]
    if not engine or not engine["sha256"]:
        raise RuntimeError("The loaded native read engine could not be fingerprinted")
    return runtime


def verify_source_parent_proof(runtime: dict, expected: dict) -> None:
    """Compare the recorded candidate with the checkout and binaries now in use."""
    if not isinstance(expected, dict) or not isinstance(expected.get("source"), dict):
        raise TypeError("The source-parent proof must be a recorded runtime snapshot")
    keys = ("sdk_module", "driver", "read_engine", "expected_protocol")
    fields = ("head", "source_sha256")
    if any(expected.get(key) != runtime[key] for key in keys) or any(
        expected["source"].get(field) != runtime["source"][field] for field in fields
    ):
        raise RuntimeError("The source-parent proof does not match the current checkout and native artifacts")
