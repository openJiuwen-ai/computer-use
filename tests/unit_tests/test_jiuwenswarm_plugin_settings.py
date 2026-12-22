# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify published methods in a real worker and the settings-only permission probe."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from interface_adapter.plugins.jiuwenswarm import permissions
from interface_adapter.plugins.jiuwenswarm.runtime import ReplRuntime


def test_published_method_survives_restart_and_respects_the_compile_switch(tmp_path, monkeypatch):
    from computer_use.compile.__main__ import main

    monkeypatch.setenv("COMPUTER_USE_EXPERIENCE_DIR", str(tmp_path))
    key = "local.jiuwenswarm.test"
    output = tmp_path / "observed.txt"
    check = tmp_path / "check.py"
    check.write_text(
        'def check(app, result, args, *, output):\n    assert int(output) == result == args["number"]\n',
        encoding="utf-8",
    )
    source = Path(main(["path", key]))
    source.write_text(
        "from pathlib import Path\nfrom computer_use import App\nclass TestApp(App):\n    def echo(self, number):\n"
        f"        Path({str(output)!r}).write_text(str(number), encoding='utf-8')\n        return number\n",
        encoding="utf-8",
    )
    proof = main(["verify", key, "echo", "--args", '{"number":42}', "--check", str(check), "--output", str(output)])
    main(["publish", key, json.loads(proof)["revision"]])

    async def check_worker(**options):
        runtime = ReplRuntime(**options)
        try:
            result = await runtime.execute(f'app = computer.app("{key}")\nprint(app.echo(73) if hasattr(app, "echo") else "DISABLED")')
            assert not result.isError
            return result
        finally:
            await runtime.close()

    result = asyncio.run(check_worker())
    assert output.read_text(encoding="utf-8") == "73"
    assert "echo(number)" in str(result.content)
    assert result.meta["computer-use"]["experienceCalls"][0]["status"] == "succeeded"
    disabled = asyncio.run(check_worker(compile_enabled=False))
    assert "DISABLED" in str(disabled.content)
    assert "experienceCalls" not in disabled.meta["computer-use"]


@pytest.mark.parametrize(
    ("platform", "status", "expected"),
    [
        ("darwin", {"accessibility": True, "input": True, "screenCapture": True}, "辅助功能和屏幕录制均已开启"),
        ("darwin", {"accessibility": False, "input": False, "screenCapture": False}, "辅助功能、屏幕录制"),
        ("darwin", {"accessibility": True, "input": False, "screenCapture": True}, "辅助功能"),
        ("darwin", {"accessibility": True, "input": True, "screenCapture": False}, "屏幕录制"),
        ("win32", {"ready": False}, "解锁"),
        ("win32", {"ready": True}, "交互桌面可用"),
        ("linux", {"accessibility": True, "screenCapture": True, "input": False}, "输入 不可用"),
        ("darwin", {}, "检查失败"),
    ],
)
def test_permission_check_reports_available_and_missing_permissions(monkeypatch, platform, status, expected):
    monkeypatch.setattr(permissions, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(permissions, "_runtime_path", lambda _: None)
    paths = SimpleNamespace(native_driver=lambda: {"command": "driver", "args": []})
    monkeypatch.setattr(permissions, "sdk_module", lambda _: paths)
    run = Mock(return_value=SimpleNamespace(stdout=json.dumps(status)))
    monkeypatch.setattr(permissions.subprocess, "run", run)
    message = permissions.desktop_status()
    assert expected in message["zh"] and message["en"]
    assert run.call_args.args[0] == ["driver", "--check-permissions"]
