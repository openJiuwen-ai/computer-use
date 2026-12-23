# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The panel is an input device for the ordinary Agent. No standalone provider or desktop access in these tests."""

import asyncio
from argparse import Namespace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from computer_use_agent.cli import live


def test_desktop_and_demo_share_settings_but_demo_is_bounded(monkeypatch):
    monkeypatch.setattr(
        live, "load", lambda _: {"model": "demo", "mcp": {"command": "other"}, "allow_global_input": True}
    )
    args = Namespace(config="config.json", desktop=True)
    assert live.settings_for(args)["allow_global_input"]
    assert live.settings_for(args)["mcp"]
    args.desktop = False
    settings = live.settings_for(args)
    assert settings["continuous_observation"] and not settings["allow_global_input"]
    assert settings["mcp"] is None and not settings["routing"]["enabled"]


def test_provider_error_is_private_and_text_preserves_case(monkeypatch, capsys):
    monkeypatch.setattr(live, "settings_for", lambda _: {"model": "test"})
    launch = AsyncMock(side_effect=RuntimeError("private-key"))
    monkeypatch.setattr(live, "launch", launch)
    assert live.main(["--text", "预览", "--case", "studio"]) == 1
    assert "private-key" not in str(capsys.readouterr())
    assert launch.await_args.args[0].case == "studio"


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
        live.settings_for(Namespace(config=None, desktop=False))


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
