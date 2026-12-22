# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Desktop delegation cleanup owned by the plugin runtime."""

import asyncio
import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from interface_adapter.plugins.jiuwenswarm.runtime import ReplRuntime, desktop_lane


def test_shutdown_reuses_one_cleanup_task():
    async def check():
        session = SimpleNamespace(close=AsyncMock(return_value={}))
        runtime = ReplRuntime(session=session)
        task = runtime.start_close()
        assert task is runtime.start_close()
        await runtime.close()
        session.close.assert_awaited_once()
        assert runtime.cleanup_error is None
        assert desktop_lane().blocker is None

    asyncio.run(check())


def test_cleanup_failure_is_reported_without_permanently_disabling_other_conversations():
    async def check():
        session = SimpleNamespace(close=AsyncMock(side_effect=OSError("unconfirmed session cleanup")))
        runtime = ReplRuntime(session=session)
        with pytest.raises(RuntimeError, match="unconfirmed session cleanup"):
            await runtime.close()
        assert runtime.cleanup_error == "unconfirmed session cleanup"
        assert desktop_lane().blocker is None

    asyncio.run(check())


def test_plugin_starts_the_sdk_worker_without_a_legacy_banner(monkeypatch):
    from interface_adapter.plugins.jiuwenswarm import runtime as plugin

    monkeypatch.setattr(plugin, "_runtime_path", lambda root: None)

    async def check():
        runtime = ReplRuntime()
        try:
            result = await runtime.execute("print(6 * 7)")
            assert not result.isError and "42" in result.content[0].text
        finally:
            await runtime.close()

    asyncio.run(check())


def test_frozen_launcher_runs_the_packaged_worker(tmp_path):
    from computer_use_mcp.session import ExecutionSession

    script = tmp_path / "installed plugin worker.py"
    script.write_text(
        'import os, runpy\nos.environ["JWS_ENTRY"] = "bundled"\n'
        'runpy.run_module("computer_use_mcp.runtime", run_name="__main__", alter_sys=True)\n',
        encoding="utf-8",
    )

    async def check():
        session = ExecutionSession(worker_script=str(script), worker_env={"JWS_VALUE": "42"})
        try:
            result = await session.execute('import os; print(os.environ["JWS_ENTRY"], os.environ["JWS_VALUE"])')
            assert "bundled 42" in str(result["content"])
        finally:
            await session.close()

    asyncio.run(check())


def test_packaged_macos_driver_uses_host_permissions_only_for_bound_worker(monkeypatch, tmp_path):
    from computer_use import paths

    monkeypatch.setattr(paths.sys, "platform", "darwin")
    monkeypatch.setattr(paths, "_packaged_driver", None)
    driver = paths.native_driver(root=tmp_path)
    executable = Path(driver["command"])
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"signed")
    paths.bind_packaged_driver(executable, hashlib.sha256(b"signed").hexdigest())
    assert paths.native_driver()["args"] == ["--parent-stdio"]
    assert paths.native_driver(root=tmp_path) == driver
    executable.write_bytes(b"other")
    with pytest.raises(RuntimeError, match="changed"):
        paths.native_driver()
    with pytest.raises(RuntimeError):
        paths.bind_packaged_driver(driver["command"], "different")


def test_activity_uses_one_native_uuid_per_turn_and_preserves_the_worker():
    from uuid import UUID

    async def check():
        session = SimpleNamespace(
            execute=AsyncMock(return_value={"content": []}),
            end_activity_scope=AsyncMock(return_value={}),
        )
        runtime = ReplRuntime(session=session)
        for _ in range(2):
            await runtime.execute("app.read()")
            await runtime.execute("field.click()")
            await runtime.finish_turn()
        scopes = [call.kwargs["activity_scope"] for call in session.execute.await_args_list]
        first, second = (call.args[0] for call in session.end_activity_scope.await_args_list)
        assert str(UUID(first)) == first and str(UUID(second)) == second and first != second
        assert scopes == [first, first, second, second]

    asyncio.run(check())


def test_late_worker_exit_releases_desktop_after_close_timeout():
    from computer_use_mcp import session as engine

    async def check():
        old = engine.ExecutionSession()
        old._exited = exited = asyncio.get_running_loop().create_future()
        runtime = ReplRuntime(session=old)
        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setattr(engine, "CLEANUP_TIMEOUT_SECONDS", 0.05)
            with pytest.raises(RuntimeError, match="pending"):
                await runtime.close()
        lane = desktop_lane()
        with pytest.raises(RuntimeError, match="pending"):
            async with lane.acquire():
                pytest.fail("the old worker is still exiting")
        exited.set_result(None)
        await asyncio.sleep(0.01)
        async with lane.acquire():
            assert runtime.closing

    asyncio.run(check())


def test_parent_launch_inherits_the_worker_lifetime_pipe_only_for_its_bundle(tmp_path, monkeypatch):
    from computer_use import paths
    from computer_use.native import macos_app

    driver = tmp_path / "Driver.app/Contents/MacOS/driver"
    driver.parent.mkdir(parents=True)
    driver.write_bytes(b"app")
    monkeypatch.setattr(paths.sys, "platform", "darwin")
    monkeypatch.setattr(paths, "_packaged_driver", None)
    spawn = AsyncMock()
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    paths.bind_packaged_driver(driver, "digest")
    assert paths.parent_stdio_command(tmp_path / "Other.app") is None
    asyncio.run(macos_app.start_app(driver.parents[2], lifetime_fd=4))
    assert spawn.await_args.args == (str(driver), "--parent-stdio")
    assert spawn.await_args.kwargs["pass_fds"] == (4,)


def test_worker_resolves_its_sdk_without_adding_a_directory_to_python_path(tmp_path):
    import runpy
    import shutil
    import sys

    from interface_adapter.plugins.jiuwenswarm import worker

    for name in ("computer_use", "computer_use_mcp"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "__init__.py").write_text("source = 'package'", encoding="utf-8")
    shutil.copyfile(worker.__file__, tmp_path / "worker.py")
    before = list(sys.path)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "platform", "linux")
        patch.setattr(sys, "path", before.copy())
        patch.setattr(sys, "dont_write_bytecode", True)
        patch.setattr(sys, "modules", sys.modules.copy())
        patch.setattr(runpy, "run_module", lambda *args, **kwargs: None)
        runpy.run_path(str(tmp_path / "worker.py"), run_name="__main__")
        assert sys.path == before
        assert sys.modules["computer_use"].source == sys.modules["computer_use_mcp"].source == "package"
