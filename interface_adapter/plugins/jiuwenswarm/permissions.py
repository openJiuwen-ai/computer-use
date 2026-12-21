# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Only the settings page probes the interactive desktop, using the worker's driver."""

import json
import logging
import subprocess
import sys
from zipfile import BadZipFile

from .backend import ROOT, _bind_driver, _runtime_path
from .sdk import sdk_module

_LOG = logging.getLogger(__name__)


def desktop_status():
    """Return an optional settings hint. A missing permission does not disable unrelated operations."""
    if sys.platform not in ("darwin", "win32"):
        return None
    try:
        paths = sdk_module("computer_use.paths")
        runtime = _runtime_path(ROOT)
        executable = _bind_driver(runtime, paths)[0] if runtime else paths.native_driver()["command"]
        result = subprocess.run(
            [str(executable), "--check-permissions"],
            capture_output=True,
            check=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        status = json.loads(result.stdout)
        if sys.platform == "win32":
            return None if status["ready"] else "desktop_unavailable"
        if not status["accessibility"] or not status["input"]:
            return "accessibility"
        if not status["screenCapture"]:
            return "screen_capture"
    except (
        BadZipFile,
        ImportError,
        LookupError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        subprocess.SubprocessError,
    ):
        _LOG.warning("Could not check desktop permissions", exc_info=True)
        return "backend_invalid"
    return None
