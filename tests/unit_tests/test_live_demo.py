# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The panel is an input device for the ordinary Agent. No standalone provider or desktop access in these tests."""

import asyncio
from argparse import Namespace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from computer_use_agent.cli import live

pytestmark = pytest.mark.usefixtures("isolated_realtime")


@pytest.mark.parametrize("argv", [[], ["--text", "打开腾讯会议"]])
@pytest.mark.parametrize("allowed", [True, False])
def test_panel_and_text_keep_configured_desktop_permissions(monkeypatch, argv, allowed):
    configured = {
        "model": "demo",
        "mcp": {"command": "custom"},
        "routing": {"enabled": True},
        "allow_global_input": allowed,
        "check_desktop": True,
    }
    monkeypatch.delenv("QWEN_BASE_URL", raising=False)
    monkeypatch.setattr(live, "load", lambda _: configured.copy())
    launch = AsyncMock(return_value=None)
    monkeypatch.setattr(live, "launch", launch)
    assert live.main(argv) == 0
    args, settings = launch.await_args.args
    assert args.config is None and args.text == (argv[-1] if argv else None) and not args.realtime
    assert settings == {**configured, "continuous_observation": True}


@pytest.mark.parametrize("flags", [["--desktop"], ["--window", "App", "Title"], ["--case", "cars"], ["--case=studio"]])
def test_unsupported_modes_exit_before_accessing_desktop(monkeypatch, flags):
    settings = Mock(side_effect=AssertionError("must reject before reading settings"))
    monkeypatch.setattr(live, "settings_for", settings)
    with pytest.raises(SystemExit) as error:
        live.main([*flags, "--text", "打开腾讯会议"])
    assert error.value.code == 2
    settings.assert_not_called()


def test_provider_error_is_private(monkeypatch, capsys):
    monkeypatch.setattr(live, "settings_for", lambda _: {"model": "test"})
    launch = AsyncMock(side_effect=RuntimeError("private-key"))
    monkeypatch.setattr(live, "launch", launch)
    assert live.main(["--text", "预览"]) == 1
    assert "private-key" not in str(capsys.readouterr())
    assert launch.await_args.args[0].text == "预览"


def test_panel_only_accepts_complete_commands():
    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(b'null\n{"type":"text","text":" first "}\n{"type":"stop"}\n{"type":"text","text":"last"}')
        reader.feed_eof()
        session = Mock()
        async for command in live._commands(reader):
            await live._normal_command(session, command)
        assert [c.args[0] for c in session.submit.call_args_list] == ["first", None]

    asyncio.run(run())


def test_eof_joins_active_task_and_discards_pending():
    async def run():
        started = asyncio.Event()

        async def stream(inputs):
            started.set()
            await asyncio.Future()
            yield

        session = live.Session(SimpleNamespace(stream=stream), Mock())
        session.submit("old")
        await started.wait()
        session.submit("discard")
        await session.close()
        assert session.worker.done() and not session.pending and session.closed

    asyncio.run(run())


@pytest.mark.parametrize("url", ["https://example.org/v1", "http://user@localhost/v1", "http://127.0.0.1/a"])
def test_never_forward_legacy_loopback_key_to_remote(monkeypatch, url):
    monkeypatch.setenv("QWEN_BASE_URL", url)
    monkeypatch.setenv("QWEN_API_KEY", "mock")
    with pytest.raises(ValueError):
        live.settings_for(Namespace(config=None))


def test_panel_reports_recovery_instead_of_provider_error():
    async def exercise():
        async def stream(_):
            session.event("desktop_recovery", {"reason": "repeated_cycle"})
            yield SimpleNamespace(type="answer", payload={"result_type": "error", "output": "private"})

        publish = Mock()
        session = live.Session(SimpleNamespace(stream=stream), publish)
        session.submit("open")
        await session.worker
        result, busy = publish.call_args.args
        assert not busy and "重复" in result and "private" not in result

    asyncio.run(exercise())


def test_live_cli_preserves_answer_and_error_channels(monkeypatch, capsys):
    monkeypatch.setattr(live, "settings_for", lambda _: {})
    monkeypatch.setattr(live, "launch", AsyncMock(side_effect=["进度 100%\n完成", ModuleNotFoundError("secret")]))
    assert live.main(["--text", "测试"]) == 0
    assert capsys.readouterr() == ("进度 100%\n完成\n", "")
    assert live.main(["--text", "测试"]) == 1
    out, err = capsys.readouterr()
    assert not out and "uv sync --extra agent" in err and "secret" not in err


def test_panel_missing_dependencies_recommends_live(monkeypatch, capsys):
    monkeypatch.setattr(live, "settings_for", lambda _: {})
    monkeypatch.setattr(live, "launch", AsyncMock(side_effect=ModuleNotFoundError("secret")))
    assert live.main([]) == 1
    out, err = capsys.readouterr()
    assert not out and "uv sync --extra live" in err and "secret" not in err
