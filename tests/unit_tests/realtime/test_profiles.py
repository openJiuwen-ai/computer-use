# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the provider boundary without a real account, microphone or network."""

import asyncio
import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.cli import live, realtime, realtime_ui
from computer_use_agent.cli.models import ModelCatalog, SelectionError
from computer_use_agent.cli.realtime_config import ProfileError, load_profile, profile_from_settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dash-secret")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "workspace")
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "rt-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "ordinary-secret")
    monkeypatch.setenv("MODEL_NAME", "ordinary-model")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://invalid.example.org")
    path = tmp_path / ".computer-use" / "agent" / "realtime.json"
    path.parent.mkdir(parents=True)
    return path


def bind_socket(monkeypatch):
    ws = AsyncMock()
    incoming = asyncio.Queue()
    incoming.put_nowait(json.dumps({"type": "session.created"}))

    async def respond(message):
        event = json.loads(message)["type"]
        if event == "session.update":
            incoming.put_nowait(json.dumps({"type": "session.updated"}))
        elif event == "response.create":
            incoming.put_nowait(json.dumps({"type": "response.output_text.delta", "delta": "done"}))
            incoming.put_nowait(
                json.dumps({"type": "response.done", "response": {"status": "completed", "output": []}})
            )

    ws.recv.side_effect = incoming.get
    ws.send.side_effect = respond
    connect = AsyncMock(return_value=ws)
    monkeypatch.setattr("websockets.asyncio.client.connect", connect)
    return connect, ws


@pytest.mark.parametrize("provider", ["openai", "dashscope"])
def test_panel_realtime_uses_the_selected_endpoint_and_credential(settings, monkeypatch, provider):
    connect, _ = bind_socket(monkeypatch)
    entry = {"provider": provider, "model": "voice/beta", "api_base": "wss://gateway.example/ws", "api_key": "mine"}
    profile = profile_from_settings(entry)
    assert "mine" not in repr(profile)

    async def handshake():
        async with profile.session():
            pass

    asyncio.run(handshake())
    assert connect.await_args.args == ("wss://gateway.example/ws?model=voice%2Fbeta",)
    assert connect.await_args.kwargs["additional_headers"] == {"Authorization": "Bearer mine"}


def test_local_realtime_does_not_inherit_a_cloud_key(settings, monkeypatch):
    connect, _ = bind_socket(monkeypatch)
    profile = profile_from_settings({"provider": "openai", "api_base": "ws://127.0.0.1:9000/v1/realtime"})

    async def handshake():
        async with profile.session():
            pass

    asyncio.run(handshake())
    assert not connect.await_args.kwargs["additional_headers"]
    with pytest.raises(ProfileError):
        profile_from_settings({"provider": "openai", "api_base": "wss://other.example/realtime"}).session()


def test_dashscope_panel_workspace_address_and_region(settings):
    entry = {"provider": "dashscope", "workspace_id": "team-2", "region": "ap-southeast-1", "api_key": "mine"}
    assert (
        profile_from_settings(entry)
        .session()
        .url.startswith("wss://team-2.ap-southeast-1.maas.aliyuncs.com/api-ws/v1/realtime?model=")
    )


def test_default_compatibility_and_override_precedence(settings, monkeypatch):
    args = realtime.parse_args(["--task", "hi"])
    assert args.model == "qwen3.8-omni-flash-realtime"
    assert args.profile.provider == "dashscope"
    settings.write_text('{"model":"profile-model","region":"ap-southeast-1"}')
    args = realtime.parse_args(["--task", "hi"])
    assert args.model == "profile-model" and args.region == "ap-southeast-1"
    other = settings.with_name("alternate.json")
    other.write_text('{"provider":"openai","model":"other-model"}')
    monkeypatch.setenv("JIUWEN_CUA_REALTIME_CONFIG", str(other))
    assert realtime.parse_args(["--task", "hi"]).model == "other-model"
    args = realtime.parse_args(["--task", "hi", "--realtime-config", str(settings), "--model", "cli-model"])
    assert args.model == "cli-model" and args.region == "ap-southeast-1"
    # Switching providers explicitly cannot inherit an incompatible model or region.
    args = realtime.parse_args(["--task", "hi", "--provider", "dashscope"])
    assert args.model == "qwen3.8-omni-flash-realtime" and args.region == "cn-beijing"


def test_cli_uses_selected_provider_and_native_text(settings, monkeypatch, capsys):
    settings.write_text('{"provider":"openai","model":"gpt-realtime"}')
    monkeypatch.delenv("DASHSCOPE_API_KEY")
    connect, ws = bind_socket(monkeypatch)
    assert realtime.cli(["--task", "hello", "--model", "gpt-realtime-test"]) == 0
    assert capsys.readouterr().out == "done\n"
    assert connect.await_args.args[0] == "wss://api.openai.com/v1/realtime?model=gpt-realtime-test"
    assert connect.await_args.kwargs["additional_headers"]["Authorization"] == "Bearer rt-secret"
    sent = [json.loads(call.args[0]) for call in ws.send.await_args_list]
    assert not any("audio_buffer" in item["type"] for item in sent)
    assert sent[1]["item"]["content"][0]["text"] == "hello"


@pytest.mark.parametrize(
    "invalid",
    [
        "{",
        "[]",
        '{"provider":"not-real"}',
        '{"model":null}',
        '{"provider":"openai","region":"cn-beijing"}',
        '{"api_key":"private"}',
    ],
)
def test_invalid_realtime_file_neither_falls_back_nor_exposes_secrets(settings, monkeypatch, invalid):
    settings.write_text(invalid)
    connect, _ = bind_socket(monkeypatch)
    events = []

    async def commands():
        yield frame(action="start", id="a", kind="text", text="do not send")

    asyncio.run(live.serve(commands(), lambda data: events.append(json.loads(data))))
    assert not events[0]["configured"] and events[0]["configError"]
    assert "private" not in str(events) and "secret" not in str(events)
    connect.assert_not_called()


def frame(**message):
    return json.dumps(message).encode() + b"\n"


@pytest.mark.usefixtures("panel_protocol")
def test_new_session_keeps_profile_and_waits_for_next_input_to_connect(settings, monkeypatch):
    settings.write_text('{"provider":"openai","model":"chosen-model"}')
    _, first = bind_socket(monkeypatch)
    connect, second = bind_socket(monkeypatch)
    connect.side_effect = [first, second]
    events = []

    async def done(job):
        async with asyncio.timeout(2):
            while events[-1].get("id") != job or events[-1]["type"] not in {"done", "error"}:
                await asyncio.sleep(0)
        assert events[-1]["type"] == "done"

    async def commands():
        assert events[0]["restricted"] is False
        yield frame(action="start", id="a", kind="text", text="previous")
        await done("a")
        first.close.assert_awaited_once()
        settings.write_text('{"provider":"dashscope"}')
        yield frame(action="new_session", request="fresh")
        assert events[-1]["type"] == "session" and events[-1]["request"] == "fresh"
        token = events[-1]["generation"]
        assert connect.await_count == 1
        yield frame(action="start", id="late", kind="text", text="stale")
        yield frame(action="start", id="c", kind="text", text="next", generation=token)
        await done("c")

    asyncio.run(live.serve(commands(), lambda data: events.append(json.loads(data))))
    assert connect.await_count == 2 and connect.await_args.args[0].endswith("?model=chosen-model")
    second.close.assert_awaited_once()
    wire = "".join(call.args[0] for call in second.send.await_args_list)
    assert "next" in wire and "previous" not in wire and "stale" not in wire


@pytest.mark.usefixtures("panel_protocol")
def test_panel_uses_validated_selection_through_task_and_mode_switch(settings, monkeypatch):
    settings.write_text('{"provider":"openai","model":"chosen-model"}')
    events = []
    connect, ws = bind_socket(monkeypatch)

    @asynccontextmanager
    async def normal(send):
        from types import SimpleNamespace

        yield SimpleNamespace(busy=False)

    async def commands():
        yield frame(action="switch_mode", mode="realtime", request="switch")
        assert events[-1]["mode"] == "realtime" and "chosen-model" in events[-1]["profile"]
        assert "操作桌面" in events[-1]["text"] and not events[-1]["restricted"]
        connect.assert_not_called()
        settings.write_text('{"provider":"dashscope"}')
        yield frame(
            action="start",
            generation=events[-1]["generation"],
            kind="text",
            id="r",
            text="hello",
            provider="dashscope",
            model="untrusted",
        )
        async with asyncio.timeout(2):
            while events[-1]["type"] not in {"done", "error"}:
                await asyncio.sleep(0)

    asyncio.run(live.serve(commands(), lambda data: events.append(json.loads(data)), normal=normal))
    assert events[-1]["type"] == "done"
    assert "secret" not in str(events)
    assert connect.await_count == 1 and connect.await_args.args[0].endswith("?model=chosen-model")
    ws.close.assert_awaited_once()


def test_missing_key_does_not_use_ordinary_key(settings, monkeypatch):
    settings.write_text('{"provider":"openai"}')
    monkeypatch.delenv("OPENAI_REALTIME_API_KEY")
    connect, _ = bind_socket(monkeypatch)
    events = []

    async def commands():
        if False:
            yield

    asyncio.run(live.serve(commands(), lambda data: events.append(json.loads(data))))
    assert not events[0]["configured"] and "OPENAI_REALTIME_API_KEY" in events[0]["configError"]
    assert "secret" not in str(events)
    connect.assert_not_called()


def test_missing_explicit_file_is_not_a_default_profile(settings, monkeypatch, capsys):
    connect, _ = bind_socket(monkeypatch)
    with pytest.raises(SystemExit) as error:
        realtime.cli(["--task", "hi", "--realtime-config", str(settings)])
    assert error.value.code == 2
    assert "实时模型配置" in capsys.readouterr().err
    connect.assert_not_called()


def test_realtime_panel_only_resolves_its_own_file(settings, monkeypatch):
    other = settings.with_name("private.json")
    other.write_text('{"provider":"openai"}')
    settings.write_text('{"provider":"dashscope"}')
    messages = []

    @asynccontextmanager
    async def channel(*, realtime):
        assert realtime

        async def commands():
            if False:
                yield

        yield commands(), lambda data: messages.append(json.loads(data))

    monkeypatch.setattr(live, "_panel_channel", channel)
    connect, _ = bind_socket(monkeypatch)
    assert live.main(["--realtime", "--realtime-config", str(other)]) == 0
    assert messages == [
        {
            "type": "config",
            "profile": "OpenAI · gpt-realtime",
            "canActEarly": False,
            "configured": True,
            "restricted": False,
            "globalInput": False,
            "configError": "",
        }
    ]
    connect.assert_not_called()


def test_realtime_errors_do_not_echo_transport_or_credentials(settings, monkeypatch, capsys):
    settings.write_text('{"provider":"openai"}')
    connect, _ = bind_socket(monkeypatch)
    connect.side_effect = OSError("rt-secret ordinary-secret dash-secret raw audio")
    assert realtime.cli(["--task", "hello"]) == 1
    error = capsys.readouterr().err
    assert "secret" not in error and "raw audio" not in error
    connect.assert_awaited_once()


def test_shared_yaml_uses_selected_realtime_model(settings, monkeypatch):
    shared = settings.with_name("config.yaml")
    shared.write_text("models:\n  voice:\n    protocol: realtime\n    provider: openai\n    model: yaml-voice\n")
    connect, _ = bind_socket(monkeypatch)
    args = realtime.parse_args(["--config", str(shared), "--model-id", "voice", "--task", "hi"])
    assert (args.profile.provider, args.model) == ("openai", "yaml-voice")
    connect.assert_not_called()


def test_invalid_shared_yaml_never_uses_legacy_or_echoes_yaml_excerpt(settings, monkeypatch, capsys):
    settings.write_text('{"provider":"openai"}')
    shared = settings.with_name("broken.yaml")
    shared.write_text("protocol: realtime\nmodel: unsafe: private-value\n")
    monkeypatch.setenv("JIUWEN_CUA_REALTIME_CONFIG", str(settings))
    connect, _ = bind_socket(monkeypatch)
    with pytest.raises(SystemExit) as error:
        realtime.parse_args(["--config", str(shared), "--task", "hi"])
    assert error.value.code == 2
    detail = capsys.readouterr().err
    assert "YAML" in detail and "private-value" not in detail
    connect.assert_not_called()


@pytest.mark.parametrize(
    ("argument", "data"),
    [
        ("path", '{"interaction_mode":"manual"}'),
        ("unified", "protocol: realtime\nmodel: voice\ninteraction_mode: continuous"),
        ("unified", "models:\n  voice:\n    protocol: realtime\n    model: voice\n    interaction_mode: incremental"),
    ],
)
def test_legacy_modes_require_explicit_migration(tmp_path, argument, data):
    path = tmp_path / ("config.yaml" if argument == "unified" else "realtime.json")
    path.write_text(data, encoding="utf-8")
    with pytest.raises(ProfileError, match="删除.*interaction_mode.*提前执行"):
        load_profile(**{argument: path})


@pytest.mark.parametrize("mode", ["manual", "continuous", "incremental"])
def test_removed_interaction_option_does_not_enable_execution(mode):
    with pytest.raises(SystemExit):
        realtime.parse_args(["--task", "text", "--mode", "execute", "--interaction-mode", mode])
    args = realtime.parse_args(["--audio", "-"])
    assert args.profile.supports_incremental
    assert args.mode == "observe" and not args.allow_global_input
    assert "interaction_mode" not in vars(args) and "interaction_mode" not in vars(args.profile)


@pytest.mark.parametrize(("provider", "early"), [("dashscope", True), ("openai", False)])
def test_panel_reports_adapter_capability_without_a_mode(settings, provider, early):
    stream = realtime_ui.Stream.prepare(None, None, entry={"provider": provider})
    assert not stream.config_error
    assert stream.configuration["canActEarly"] is early
    assert "interactionMode" not in stream.configuration


def test_panel_rejects_legacy_profile_before_authorizing_tasks(tmp_path):
    path = tmp_path / "voice.json"
    path.write_text('{"interaction_mode":"private-value"}', encoding="utf-8")
    stream = realtime_ui.Stream.prepare(None, path)
    assert stream.profile is None and not stream.configuration["canActEarly"]
    assert "interaction_mode" in stream.config_error and "提前执行" in stream.config_error
    assert "private-value" not in stream.config_error


def test_default_and_explicit_cli_and_panel_limits(tmp_path):
    args = ["--task", "核对清单", "--mode", "execute"]
    assert realtime.parse_args(args).max_calls is None
    path = tmp_path / "profile.yaml"
    path.write_text("protocol: realtime\nmodel: voice\nmax_calls: 12\n")
    using_profile = [*args, "--config", str(path)]
    assert realtime.parse_args(using_profile).max_calls == 12
    assert realtime.parse_args([*using_profile, "--max-calls", "51"]).max_calls == 51
    request = {"kind": "voice", "execute": True, "max_calls": 999}
    assert realtime_ui.options(request, profile=load_profile(unified=path)).max_calls == 12
    with pytest.raises(SystemExit):
        realtime.parse_args([*using_profile, "--max-calls", "0"])


def test_limits_belong_to_the_selected_realtime_model():
    catalog = ModelCatalog.parse(
        {
            "models": {
                "one": {"protocol": "realtime", "model": "one", "max_calls": 2},
                "two": {"protocol": "realtime", "model": "two"},
                "text": {"model": "normal"},
            },
            "max_iterations": 31,
        }
    )
    assert profile_from_settings(catalog.realtime("one")).max_calls == 2
    assert profile_from_settings(catalog.realtime("two")).max_calls is None
    assert catalog.ordinary("text") == {"model": "normal", "max_iterations": 31}
    with pytest.raises(SelectionError):
        ModelCatalog.parse({"models": {"text": {"model": "normal", "max_calls": 5}}})


@pytest.mark.parametrize("value", [0, -1, 0.5, True, False, "10", None])
def test_realtime_config_requires_a_positive_integer_if_present(value):
    with pytest.raises(ProfileError, match="max_calls"):
        profile_from_settings({"max_calls": value})
