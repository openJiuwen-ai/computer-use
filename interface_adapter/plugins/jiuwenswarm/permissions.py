# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read desktop access through the same driver as the conversation worker."""

import json
import logging
import subprocess
import sys
from zipfile import BadZipFile

from .backend import ROOT, _bind_driver, _linux_driver, _runtime_path
from .sdk import sdk_module

_LOG = logging.getLogger(__name__)


def _command():
    paths = sdk_module("computer_use.paths")
    runtime = _runtime_path(ROOT)
    if runtime is None:
        driver = paths.native_driver()
        return [driver["command"], *driver["args"]]
    if sys.platform == "linux":
        python = paths.linux_python()
        return [python, "-I", "-B", str(_linux_driver(ROOT, python))]
    return [str(_bind_driver(runtime, paths)[0])]


def _describe(status):
    if sys.platform == "win32":
        if status["ready"]:
            return {"zh": "当前交互桌面可用。", "en": "The interactive desktop is available."}
        return {
            "zh": "请登录并解锁 Windows 桌面，完成系统确认后重新检查。",
            "en": "Sign in, unlock the desktop and finish any Windows security prompts.",
        }
    if sys.platform == "linux":
        channels = (
            ("accessibility", "无障碍", "Accessibility"),
            ("screenCapture", "截屏", "Capture"),
            ("input", "输入", "Input"),
        )
        return {
            "zh": " · ".join(f"{zh} {'可用' if status[k] else '不可用'}" for k, zh, _ in channels),
            "en": " · ".join(f"{en} {'available' if status[k] else 'unavailable'}" for k, _, en in channels),
        }
    missing = []
    if not status["accessibility"] or not status["input"]:
        missing.append(("辅助功能", "Accessibility"))
    if not status["screenCapture"]:
        missing.append(("屏幕录制", "Screen Recording"))
    if not missing:
        return {"zh": "辅助功能和屏幕录制均已开启。", "en": "Accessibility and Screen Recording are enabled."}
    zh, en = zip(*missing)
    return {
        "zh": f"请在「系统设置 → 隐私与安全性」中为启动 JiuwenSwarm 的应用开启{'、'.join(zh)}。",
        "en": f"Enable {' and '.join(en)} for the app running JiuwenSwarm in Privacy & Security.",
    }


def desktop_status():
    """Only invoked by the settings button. Never request access or gate an action."""
    try:
        result = subprocess.run(
            [*_command(), "--check-permissions"],
            capture_output=True,
            check=True,
            timeout=8 if sys.platform == "linux" else 5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return _describe(json.loads(result.stdout))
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
        return {"zh": "权限检查失败，请重试。", "en": "Could not check desktop permissions. Try again."}
