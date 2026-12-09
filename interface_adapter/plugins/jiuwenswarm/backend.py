"""Use the plugin's prebuilt runtime from both the host and its REPL worker."""

import json
import os
import platform
import sys
from pathlib import Path

VENDOR = Path(__file__).resolve().parent.parent / "vendor"
_TAGS = VENDOR.parent / "wheel-tags.json"


def _runtime_status():
    if not VENDOR.is_dir():
        return ""
    from packaging.tags import parse_tag, sys_tags

    try:
        tags = json.loads(_TAGS.read_text(encoding="utf-8"))
        target_tags = {tag for value in tags for tag in parse_tag(value)}
    except (OSError, TypeError, ValueError):
        return "backend_missing"
    if target_tags.isdisjoint(sys_tags()):
        return "unsupported_platform"
    for name in ("computer_use", "computer_use_mcp"):
        loaded = sys.modules.get(name)
        if loaded is not None and not Path(loaded.__file__).resolve().is_relative_to(VENDOR):
            return "runtime_restart_required"
    return ""


def load_runtime():
    """Expose compatible bundled modules to this interpreter."""
    if VENDOR.is_dir() and not _runtime_status() and str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))


def backend_reason():
    """Probe support without building or starting a driver."""
    if (
        sys.platform not in {"darwin", "win32", "linux"}
        or os.getenv("JIUWENSWARM_RUNTIME_PLATFORM", "").strip().lower() == "harmony"
        or (sys.platform == "darwin" and int((platform.mac_ver()[0] or "0").split(".")[0]) < 14)
    ):
        return "unsupported_platform"
    if reason := _runtime_status():
        return reason
    try:
        from computer_use.paths import installed_backend_unavailable_reason
        from computer_use_mcp.session import ExecutionSession

        return installed_backend_unavailable_reason() if callable(ExecutionSession) else "backend_missing"
    except (ImportError, OSError, ValueError):
        return "backend_missing"


def worker_environment():
    """Keep the same wheel importable when a fresh desktop worker starts."""
    result = {"COMPUTER_USE_DESKTOP": "exclusive"}
    if VENDOR.is_dir():
        paths = [str(VENDOR), os.getenv("PYTHONPATH", "")]
        result["PYTHONPATH"] = os.pathsep.join(filter(None, paths))
        result["WORKSWARM_EXTENSION_RUNTIME_PATH"] = str(VENDOR)
    return result
