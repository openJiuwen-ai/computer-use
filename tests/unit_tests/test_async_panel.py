# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline tests for the Live panel's AsyncAgent boundary. No desktop or model calls."""

import asyncio
import json
import sys
import zipfile
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from computer_use_agent import async_agent
from computer_use_agent.async_agent.common import PROVIDERS
from computer_use_agent.cli import config, live
from computer_use_agent.cli.async_session import AsyncModels, AsyncSession
from computer_use_agent.cli.model_store import ModelStore
from computer_use_agent.cli.models import ModelCatalog, SelectionError

pytestmark = pytest.mark.usefixtures("isolated_realtime")


@pytest.fixture(autouse=True)
def no_ambient_keys(monkeypatch):
    for name in ("DEEPSEEK_API_KEY", "API_KEY", "OPENAI_API_KEY", "MODEL_NAME", "OPENAI_MODEL", "QWEN_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    vault = {}
    backend = SimpleNamespace(
        get_password=lambda service, user: vault.get((service, user)),
        set_password=lambda service, user, key: vault.__setitem__((service, user), key),
        delete_password=lambda service, user: vault.pop((service, user)),
    )
    monkeypatch.setitem(sys.modules, "keyring", backend)


def connection(provider="deepseek", **fields):
    spec = PROVIDERS[provider]
    return {
        "action": "save_model",
        "protocol": "chat_completions",
        "modelId": "",
        "model": spec.model,
        "baseUrl": spec.endpoint.removesuffix("/chat/completions"),
        "apiKey": "secret",
        **fields,
    }


def test_only_clean_desktop_launch_defaults_to_async(monkeypatch):
    launch = AsyncMock(return_value=None)
    monkeypatch.setattr(live, "launch", launch)
    assert live.main([]) == 0
    assert launch.await_args.args[0].async_agent
    assert live.main(["--legacy"]) == 0
    assert not launch.await_args.args[0].async_agent
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"allow_global_input": false}')
    assert live.main([]) == 0
    args = launch.await_args.args[0]
    assert not args.async_agent and not args.store.common["allow_global_input"]
    with pytest.raises(SystemExit):
        live.main(["--async-agent", "--realtime"])


def test_shared_model_keeps_first_launch_mode_and_respects_explicit_selection(monkeypatch):
    launch = AsyncMock(return_value=None)
    monkeypatch.setattr(live, "launch", launch)
    key = AsyncModels().save(connection())
    assert live.main([]) == 0
    assert launch.await_args.args[0].async_agent
    for flags in (["--legacy"], ["--model-id", key]):
        assert live.main(flags) == 0
        args = launch.await_args.args[0]
        assert not args.async_agent and args.store.catalog.default == key
    full = ModelStore(config.config_path(), ModelCatalog.parse(config.read()))
    full.save(connection(modelId=key, protocol="responses"))
    assert live.main([]) == 0
    assert launch.await_args.args[0].async_agent
    assert AsyncModels().catalog.protocol(key) == "responses"


def test_local_dictation_path_survives_model_edits_without_changing_the_default_panel(monkeypatch):
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    asr = {"model_dir": "speech"}
    path.write_text(json.dumps({"asr": asr}), encoding="utf-8")
    launch = AsyncMock(return_value=None)
    monkeypatch.setattr(live, "launch", launch)
    assert live.main([]) == 0
    assert launch.await_args.args[0].async_agent
    key = AsyncModels().save(connection())
    full = ModelStore(path, ModelCatalog.parse(config.read()))
    full.set_default(key)
    assert json.loads(path.read_text(encoding="utf-8"))["asr"] == asr
    assert "asr" not in config.load()
    assert live.main([]) == 0
    assert launch.await_args.args[0].async_agent


def test_desktop_uses_chat_client_fields_and_excludes_implicit_responses():
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = {
        "alt": {"model": "other", "model_client_config": {"api_mode": "responses"}},
        "lab": {"model": "lab", "model_client_config": {"api_base": "https://example.org/v1", "api_key": "lab-key"}},
    }
    path.write_text(json.dumps({"models": entries, "allow_global_input": False}))
    desktop = AsyncModels()
    assert list(desktop.catalog.entries) == ["lab"]
    value = desktop.catalog.ordinary("lab")
    assert "allow_global_input" not in value

    async def check():
        async with desktop.open(Mock(), value=value) as session:
            assert session.agent._provider.endpoint == "https://example.org/v1/chat/completions"
            assert session.agent._api_key == "lab-key"

    asyncio.run(check())


@pytest.mark.parametrize("auth_mode, expected", [("none", ""), ("api_key", "fixture")])
def test_desktop_probe_uses_the_same_authentication_as_the_desktop_session(monkeypatch, auth_mode, expected):
    from computer_use_agent.cli import model_probe

    monkeypatch.setattr(model_probe, "sample", lambda *_: [("红", "red"), ("蓝", "blue")])
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    client = {"auth_mode": auth_mode, "custom_headers": {"X-Route": "full-only"}}
    entry = {"model": "lab", "api_base": "https://example.org/v1", "api_key": "fixture", "model_client_config": client}
    path.write_text(json.dumps({"models": {"lab": entry}}))
    monkeypatch.setitem(sys.modules, "openjiuwen.core.common.utils.header_utils", None)
    desktop = AsyncModels()
    requests = []
    sent = []

    async def send(self, request):
        requests.append(request)
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"红蓝"},"finish_reason":"stop"}]}\n\n')

    async def run():
        async with desktop.open(Mock(), value=desktop.catalog.ordinary("lab")) as session:
            assert session.agent._api_key == expected
        event = connection(modelId="lab", apiKey="", baseUrl=entry["api_base"], model="lab", action="test_model")
        await live._model_action(desktop, event, "lab", None, sent.append)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    asyncio.run(run())
    assert sent[-1]["success"]
    (request,) = requests
    assert "X-Route" not in request.headers
    assert request.headers.get("authorization") == (f"Bearer {expected}" if expected else None)


@pytest.mark.parametrize("first_run", [False, True])
def test_desktop_realtime_edit_keeps_the_active_session_and_credentials(monkeypatch, first_run):
    from computer_use_agent.cli import model_probe

    store = AsyncModels()
    selected = "" if first_run else store.save(connection())
    active = SimpleNamespace(busy=False, scope_hint="后台操作", conversation="existing")
    opened, sent = [], []
    probe = AsyncMock(return_value="连接成功，实时服务已确认会话配置。")
    monkeypatch.setattr(model_probe, "_realtime", probe)

    @asynccontextmanager
    async def ordinary(*args, **kwargs):
        opened.append(active)
        yield active

    monkeypatch.setattr(live, "_ordinary", ordinary)
    fields = {
        "protocol": "realtime",
        "provider": "openai",
        "baseUrl": "",
        "model": "gpt-realtime",
        "apiKey": "voice-secret",
    }

    def command(**event):
        return json.dumps(event).encode() + b"\n"

    async def lines():
        assert sent[-1]["executionMode"] == "foreground" and sent[-1]["globalInput"]
        yield command(action="switch_execution", request="bg", executionMode="background")
        assert sent[-1]["success"] and sent[-1]["executionMode"] == "background"
        yield command(**fields, action="test_model", request="test")
        assert sent[-1]["success"] and probe.await_args.args[0]["api_key"] == "voice-secret"
        yield command(**fields, action="save_model", request="save")
        result = sent[-1]
        assert result["type"] == "model_result" and result["success"] and result["modelId"] == selected
        assert result["executionMode"] == "background" and not result["globalInput"]
        assert [item["id"] for item in result["models"][:-1]] == ([selected] if selected else [])
        profile = result["models"][-1]
        assert profile["editable"] and profile["hasKey"] and profile["baseUrl"] == "wss://api.openai.com/v1/realtime"
        key = profile["id"]
        yield command(**dict(fields, apiKey=""), action="save_model", request="edit", modelId=key, label="语音")
        assert sent[-1]["success"] and sent[-1]["models"][-1]["label"] == "语音"
        yield command(action="switch_model", request="switch", modelId=key)
        switched = sent[-1]
        assert switched["success"] and switched["mode"] == "realtime" and switched["modelId"] == key
        assert switched["executionMode"] == "background" and not switched["globalInput"]
        yield command(
            action="switch_execution", request="front", executionMode="foreground", generation=switched["generation"]
        )
        assert sent[-1]["success"] and sent[-1]["executionMode"] == "foreground" and sent[-1]["globalInput"]
        yield command(
            **dict(fields, apiKey="", model="updated"),
            action="save_model",
            request="active",
            modelId=key,
            generation=switched["generation"],
        )
        assert sent[-1]["type"] == "mode" and sent[-1]["success"] and sent[-1]["modelId"] == key
        assert sent[-1]["executionMode"] == "foreground" and sent[-1]["globalInput"]
        yield command(
            action="switch_execution", request="bg", executionMode="background", generation=sent[-1]["generation"]
        )
        assert sent[-1]["success"] and not sent[-1]["globalInput"]
        if selected:
            yield command(action="switch_model", request="back", modelId=selected, generation=sent[-1]["generation"])
            assert sent[-1]["success"] and sent[-1]["mode"] == "normal" and sent[-1]["executionMode"] == "background"
        assert "voice-secret" not in str(sent)

    asyncio.run(live.serve(lines(), lambda data: sent.append(json.loads(data)), store=store, normal=store.open))
    assert opened == ([] if first_run else [active, active])
    restored = AsyncModels()
    profile = restored.panel(selected)["models"][-1]
    assert profile["model"] == "updated"
    full = ModelCatalog.parse(config.read())
    assert full.realtime(profile["id"])["api_key"] == "voice-secret"
    assert "voice-secret" not in config.config_path().read_text(encoding="utf-8")
    if first_run:
        assert restored.catalog.default == profile["id"]
        launch = AsyncMock(return_value=None)
        monkeypatch.setattr(live, "launch", launch)
        assert live.main([]) == 0
        assert launch.await_args.args[0].async_agent
    else:
        assert restored.catalog.default == full.default == selected
        assert restored.catalog.ordinary(selected)["api_key"] == "secret"
        with pytest.raises(SelectionError):
            restored.save(dict(fields, modelId=selected))


def realtime_connection():
    return {"protocol": "realtime", "provider": "openai", "baseUrl": "", "model": "gpt-realtime", "apiKey": "rt-key"}


def test_realtime_profiles_can_be_managed_before_first_selection():
    store = AsyncModels()
    voice = realtime_connection()
    first = store.save(voice)
    second = store.save(dict(voice, model="voice-2"))
    store.set_default(second)
    assert AsyncModels().catalog.default == second
    store.delete(second, "")
    assert AsyncModels().catalog.default == first


@pytest.mark.parametrize("execution", ["foreground", "background"])
def test_desktop_realtime_default_takes_effect_on_next_launch(monkeypatch, execution):
    store = AsyncModels()
    chat = store.save(connection())
    voice = store.save(realtime_connection())
    assert store.catalog.default == chat
    sent = []
    event = {"action": "default_model", "modelId": voice, "request": "default"}
    asyncio.run(live._model_action(store, event, chat, None, sent.append, execution=execution))
    result = sent.pop()
    assert result["success"] and result["modelId"] == chat and result["defaultModel"] == voice
    assert result["executionMode"] == execution and result["globalInput"] == (execution == "foreground")
    assert config.read()["default_model"] == voice

    @asynccontextmanager
    async def channel(**options):
        assert options["async_agent"] and options["realtime"]
        reader = asyncio.StreamReader()
        reader.feed_eof()
        yield reader, lambda data: sent.append(json.loads(data))

    monkeypatch.setattr(live, "_panel_channel", channel)
    assert live.main(["--async-agent"]) == 0
    initial = sent[0]
    assert initial["type"] == "config" and initial["configured"]
    assert initial["modelId"] == initial["defaultModel"] == voice
    assert initial["executionMode"] == "foreground" and initial["globalInput"]
    assert config.load()["model"] == connection()["model"]
    AsyncModels().set_default(chat)
    assert AsyncModels().catalog.default == chat


def test_desktop_keeps_realtime_as_default_when_adding_an_ordinary_model():
    store = AsyncModels()
    voice = store.save(realtime_connection())
    chat = store.save(connection())
    assert AsyncModels().catalog.default == voice
    store.delete(voice, chat)
    assert AsyncModels().catalog.default == chat


def test_desktop_realtime_turns_follow_the_selected_execution_mode(monkeypatch):
    from computer_use_agent.cli import realtime

    store = AsyncModels()
    sent, scopes = [], []
    started, finish = asyncio.Event(), asyncio.Event()

    async def run_turn(args, metrics, **kwargs):
        scopes.append((args.allow_global_input, args.input_mode, args.audio))
        started.set()
        await finish.wait()
        metrics.outcome = "answered"
        return "done"

    monkeypatch.setattr(realtime, "run_turn", run_turn)
    generation = None

    def command(action, **fields):
        return json.dumps(dict(action=action, generation=generation, **fields)).encode() + b"\n"

    async def lines():
        nonlocal generation
        assert sent[-1]["executionMode"] == "foreground"
        yield command(
            "save_model", request="profile", protocol="realtime", provider="openai", model="voice", apiKey="rt-key"
        )
        assert sent[-1]["executionMode"] == "foreground"
        (profile,) = sent[-1]["models"]
        yield command("switch_model", request="rt", modelId=profile["id"])
        assert sent[-1]["success"] and sent[-1]["mode"] == "realtime" and sent[-1]["globalInput"]
        generation = sent[-1]["generation"]
        yield command("start", id="voice", kind="voice", frontApp="Editor")
        await asyncio.wait_for(started.wait(), 2)
        yield command("switch_execution", request="busy", executionMode="background")
        assert not sent[-1]["success"] and sent[-1]["executionMode"] == "foreground"
        yield command("finish", id="voice")
        finish.set()
        await asyncio.sleep(0)
        assert sent[-1]["type"] == "done"

        for target in ("background", "foreground"):
            yield command("switch_execution", request=target, executionMode=target)
            assert sent[-1]["success"] and sent[-1]["executionMode"] == target
            assert sent[-1]["globalInput"] == (target == "foreground")
            yield command("start", id=target, kind="text", text="test", frontApp="Editor", globalInput=True)
            await asyncio.sleep(0)
            assert sent[-1]["type"] == "done" and sent[-1]["id"] == target

    asyncio.run(live.serve(lines(), lambda data: sent.append(json.loads(data)), store=store, normal=store.open))
    assert scopes == [(True, "foreground", "-"), (False, "background", None), (True, "foreground", None)]


def test_first_launch_rejects_unknown_models_and_never_echoes_keys(monkeypatch):
    agent = Mock(
        accepting=False, run=AsyncMock(return_value={"status": "reported", "answer": "完成"}), aclose=AsyncMock()
    )
    create = Mock(return_value=agent)
    monkeypatch.setitem(vars(async_agent), "AsyncAgent", create)
    sent = []

    async def commands():
        assert sent[-1]["asyncAgent"] and not sent[-1]["configured"]
        assert sent[-1]["manageModels"] and not sent[-1]["chatOnly"] and not sent[-1]["models"]
        assert sent[-1]["executionMode"] == "foreground" and sent[-1]["globalInput"]
        for invalid in ({"modelId": "another"}, {"apiKey": "invalid secret"}, {"protocol": "realtime"}):
            yield connection(request="a", **invalid)
            assert not sent[-1]["success"]
            create.assert_not_called()
        yield connection("bailian", request="b", label="办公")
        assert sent[-1]["configured"] and sent[-1]["success"] and sent[-1]["globalInput"]
        assert sent[-1]["modelId"] == sent[-1]["defaultModel"]
        assert sent[-1]["models"][0]["label"] == "办公"
        generation = sent[-1]["generation"]
        yield {"type": "text", "text": "stale", "generation": "old"}
        yield {"type": "text", "text": "hello", "generation": generation}
        await asyncio.sleep(0)
        assert sent[-1]["text"] == "完成"
        agent.run.assert_awaited_once_with("hello")
        yield {"action": "new_session", "request": "c", "generation": generation}
        assert sent[-1]["success"] and sent[-1]["generation"] != generation

    async def lines():
        async for event in commands():
            yield json.dumps(event).encode() + b"\n"

    @asynccontextmanager
    async def channel(**_):
        yield lines(), lambda data: sent.append(json.loads(data))

    monkeypatch.setattr(live, "_panel_channel", channel)
    monkeypatch.setattr(live, "settings_for", Mock(side_effect=AssertionError("must not load legacy settings")))
    with monkeypatch.context() as detached:
        detached.setattr(sys, "stdout", None)
        detached.setattr(sys, "stderr", None)
        assert live.main(["--async-agent"]) == 0
    assert create.call_count == agent.aclose.await_count == 2
    restored = AsyncModels()
    assert restored.catalog.default == next(event["modelId"] for event in sent if event.get("request") == "b")
    assert restored.panel(restored.catalog.default)["models"][0]["label"] == "办公"
    assert config.load()["api_key"] == "secret"
    assert "secret" not in config.config_path().read_text(encoding="utf-8")
    for call in create.call_args_list:
        assert call.kwargs["provider"] == "bailian" and call.kwargs["api_key"] == "secret"
        assert call.kwargs["scope"] == "desktop" and call.kwargs["observation"] == "hybrid"
    assert "secret" not in str(sent)


def test_supplements_dictation_stop_and_followup_share_one_agent(monkeypatch):
    from computer_use_agent.turn_updates import turn_updates

    async def run():
        started = asyncio.Event()
        read_speech = asyncio.Event()
        received = asyncio.Event()
        stopped = asyncio.Event()
        events = []
        agent = Mock(accepting=False, aclose=AsyncMock(), stop=stopped.set)
        create = Mock(return_value=agent)
        monkeypatch.setitem(vars(async_agent), "AsyncAgent", create)

        async def turn(goal):
            if goal == "问进度":
                return {"status": "reported", "answer": "已停止输入"}
            assert goal == "开始"
            agent.accepting = True
            started.set()
            await read_speech.wait()
            updates = turn_updates.get()
            agent.snapshot = updates.take()
            received.set()
            await stopped.wait()
            agent.accepting = False
            return {"status": "stopped"}

        agent.run = AsyncMock(side_effect=turn)
        session = AsyncSession(events.append, "deepseek", "secret")
        session.submit("开始")
        await started.wait()
        session.submit("补充文字")
        phrase = {"id": "2", "type": "speech", "capture": "x", "utterance": "1"}
        await session.receive(dict(phrase, event="update", seq=1, version=1, text="未确认"))
        for _ in range(2):
            await session.receive(dict(phrase, event="final", seq=2, version=2, text="语音补充"))
        read_speech.set()
        await asyncio.wait_for(received.wait(), 2)
        agent.send.assert_called_once_with("补充文字")
        assert agent.snapshot.count("语音补充") == 1 and "未确认" not in agent.snapshot
        callback = create.call_args.kwargs["on_event"]
        callback("observation_error", code="missing_ax", actor="observer")
        callback("submitted", request="type 秘密")
        assert events[-1]["missingAX"]
        assert events[-1]["phase"] == "acting" and "秘密" not in str(events)
        session.submit(None)
        await session.worker
        assert events[-1]["id"] == "3" and events[-1]["outcome"] == "stopped"
        session.submit("问进度")
        await session.worker
        assert events[-1]["text"] == "已停止输入" and events[-1]["outcome"] == "answered"
        assert not events[-1]["missingAX"]
        await session.close()
        agent.aclose.assert_awaited_once()
        create.assert_called_once()

    asyncio.run(run())


def test_stop_before_reader_yields_never_starts_a_turn(monkeypatch):
    async def run():
        agent = Mock(accepting=False, aclose=AsyncMock(), run=AsyncMock())
        monkeypatch.setitem(vars(async_agent), "AsyncAgent", Mock(return_value=agent))
        events = []
        session = AsyncSession(events.append, "deepseek", "secret")
        session.submit("开始")
        session.submit(None)
        await session.worker
        agent.run.assert_not_awaited()
        assert events[-1]["outcome"] == "stopped"
        await session.close()

    asyncio.run(run())


def test_provider_env_does_not_use_generic_authorization(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    monkeypatch.setenv("API_KEY", "private")
    assert not AsyncModels().catalog
    monkeypatch.setenv("DASHSCOPE_API_KEY", "other-private")
    models = AsyncModels()
    assert models.catalog.default == "bailian" and "deepseek" not in models.catalog.entries
    assert models.catalog.ordinary("bailian")["api_key"] == "other-private"
    assert "private" not in repr(models.catalog) and "private" not in repr(models.panel("bailian"))


def test_managed_list_retains_env_references_and_respects_a_deleted_preset(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "private")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "another")
    store = AsyncModels()
    store.save(connection(modelId="deepseek", label="工作", apiKey=""))
    store.delete("bailian", "deepseek")
    settings = config.read()
    assert settings["models"]["deepseek"]["api_key_env"] == "DEEPSEEK_API_KEY"
    assert "private" not in str(settings) and "another" not in str(settings)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "changed")
    restored = AsyncModels()
    assert list(restored.catalog.entries) == ["deepseek"]
    assert restored.catalog.ordinary("deepseek")["api_key"] == "changed"
    assert restored.panel("deepseek")["models"][0]["label"] == "工作"
    assert config.load()["api_key"] == "changed"


def test_output_limit_is_a_model_error_even_after_an_observation():
    from computer_use_agent.async_agent.common import ModelTruncated
    from computer_use_agent.cli.async_session import _failure_message

    for stage in ("model", "observe"):
        category, text = _failure_message(ModelTruncated("private"), stage)
        assert category == "provider" and "输出上限" in text and "private" not in text
    assert _failure_message(RuntimeError("capture"), "observe")[0] == "device"


def test_provider_http_error_shows_code_without_body(monkeypatch):
    async def run():
        failure = RuntimeError("HTTP 401 private")
        agent = Mock(accepting=False, aclose=AsyncMock(), run=AsyncMock(side_effect=failure))
        monkeypatch.setitem(vars(async_agent), "AsyncAgent", Mock(return_value=agent))
        events = []
        session = AsyncSession(events.append, "deepseek", "secret")
        session.submit("开始")
        await session.worker
        assert "401" in events[-1]["text"] and "private" not in str(events)
        await session.close()

    asyncio.run(run())


@pytest.mark.parametrize(
    ("category", "label"),
    [("internal", "内部错误"), ("permission", "权限"), ("device", "桌面不可用"), ("network", "网络")],
)
def test_unhandled_error_keeps_failure_stage_but_no_secrets(tmp_path, monkeypatch, category, label):
    import httpx
    from computer_use import ComputerUseError

    from computer_use_agent.cli import desktop_activity

    monkeypatch.setattr(desktop_activity, "activity_root", lambda: tmp_path)
    events = []
    panel = AsyncSession(events.append, "deepseek", "")

    async def fail(_goal):
        panel.event("submitted", call=5, frame=38, command={"op": "type", "text": "private"})
        if category == "internal":
            raise AttributeError("private")
        if category == "network":
            raise httpx.ConnectError("private")
        code = "permission_required" if category == "permission" else "desktop_unavailable"
        raise ComputerUseError({"code": code, "effect": "unknown", "target": "Computer", "detail": "private"})

    async def run():
        panel.agent = Mock(run=fail, aclose=AsyncMock())
        panel.submit("private")
        await panel.worker
        await panel.close()

    asyncio.run(run())
    assert label in events[-1]["text"]
    log = (panel.activity.folder / "1.json").read_text(encoding="utf-8")
    assert "private" not in log + str(events)
    failure = json.loads(log)["failure"]
    assert failure["category"] == category
    assert failure["frames"][-1].endswith(" fail")
    assert (failure["stage"], failure["op"], failure["call"], failure["frame"]) == ("execute", "type", 5, 38)


def test_diagnostics_are_opt_in_per_conversation_and_export_only_completed_turns(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    models = AsyncModels()
    sent = []
    root = tmp_path / ".computer-use" / "diagnostics" / "async-agent"

    async def commands():
        assert not root.exists()
        assert sent[-1]["executionMode"] == "foreground"
        yield connection(request="setup", apiKey="test-only")
        assert sent[-1]["success"] and sent[-1]["configured"]
        yield {
            "action": "new_session",
            "generation": sent[-1]["generation"],
            "request": "on",
            "diagnostics": True,
            "logDir": "/ignored",
        }
        assert sent[-1]["success"] and sent[-1]["diagnostics"]
        generation = sent[-1]["generation"]
        yield {"action": "export_diagnostics", "generation": "stale"}
        assert sent[-1]["request"] == "on"
        yield {"action": "export_diagnostics", "generation": generation}
        assert sent[-1]["type"] == "diagnostics" and not sent[-1].get("file")
        # Use actual session paths but no desktop or network calls.
        folder = opened[-1].agent.log_path
        assert folder.parent == root
        for part in ("1", "2", "3"):
            (folder / part).mkdir(parents=True)
        (folder / "1/session.json.gz").write_bytes(b"first")
        (folder / "2/session.json.gz").write_bytes(b"second")
        (folder / "3/session.json.gz.partial").write_bytes(b"private")
        (folder / "private.txt").write_bytes(b"not a turn")
        yield {"action": "export_diagnostics", "generation": generation}
        with zipfile.ZipFile(sent[-1]["file"]) as bundle:
            assert sorted(bundle.namelist()) == ["1/session.json.gz", "2/session.json.gz"]
            assert bundle.read("2/session.json.gz") == b"second"
        yield {"action": "new_session", "generation": generation, "request": "off"}
        assert sent[-1]["success"] and not sent[-1]["diagnostics"]
        assert opened[-1].agent.log_path is None
        yield {"action": "export_diagnostics", "generation": sent[-1]["generation"]}
        assert not sent[-1].get("file")

    async def lines():
        async for event in commands():
            yield json.dumps(event).encode() + b"\n"

    opened = []

    @asynccontextmanager
    async def start(*args, **kwargs):
        async with models.open(*args, **kwargs) as session:
            opened.append(session)
            yield session

    asyncio.run(live.serve(lines(), lambda data: sent.append(json.loads(data)), store=models, normal=start))
    assert opened[0].agent.log_path is None
    assert "test-only" not in str(sent)


def test_custom_model_setup_validates_and_replaces_the_whole_connection(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "preset-key")
    store = AsyncModels()
    custom = connection(baseUrl="https://example.org/v1", model="lab/vlm", apiKey="user-key")
    key = store.save(custom)
    with pytest.raises(SelectionError):
        store.save(dict(custom, modelId=key, baseUrl="invalid"))
    status = store.panel(key)
    assert any(m["model"] == "lab/vlm" and m["baseUrl"] == custom["baseUrl"] for m in status["models"])
    assert "user-key" not in json.dumps(status) and "api_key_ref" not in json.dumps(status)

    async def check():
        async with store.open(Mock(), value=store.catalog.ordinary(key)) as session:
            assert session.agent._provider.endpoint == "https://example.org/v1/chat/completions"
            assert session.agent._api_key == "user-key"
        store.save(connection(modelId=key, baseUrl="http://localhost:8080/v1", model="new", apiKey="", clearKey=True))
        async with store.open(Mock(), value=store.catalog.ordinary(key)) as session:
            assert session.agent._provider.model == "new"
            assert not session.agent._api_key
        async with store.open(Mock(), value=store.catalog.ordinary("deepseek")) as session:
            assert session.agent._api_key == "preset-key"
        async with store.open(Mock(), value=store.preview(connection(apiKey=""))) as session:
            assert session.agent._provider.name == "custom" and not session.agent._api_key
        async with store.open(Mock(), value=store.preview(connection(model="another"))) as session:
            assert session.agent._provider.name == "custom" and session.agent._provider.model == "another"

    asyncio.run(check())


@pytest.mark.parametrize("suffix", [".yaml", ".json"])
def test_restart_restores_saved_connections_and_preserves_legacy(tmp_path, monkeypatch, suffix):
    path = tmp_path / ("config" + suffix)
    monkeypatch.setattr(config, "config_path", lambda: path)
    legacy = {
        "model": "legacy",
        "api_base": "https://legacy.example/v1",
        "api_key": "unrelated",
        "allow_global_input": False,
    }
    path.write_text(json.dumps(legacy), encoding="utf-8")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "from-env")
    panel = AsyncModels()
    deepseek = panel.save(connection(apiKey="saved-secret"))
    custom = panel.save(connection(model="lab", baseUrl="http://localhost:8012/v1", apiKey=""))
    panel.set_default(custom)
    text = path.read_text(encoding="utf-8")
    assert "from-env" not in text and "saved-secret" not in text
    document = config.read()
    assert document["allow_global_input"] is False and document["default_model"] == custom
    (original,) = [name for name, item in document["models"].items() if item["model"] == "legacy"]
    assert config.load(model_id=original)["api_key"] == "unrelated"
    assert config.load(model_id=deepseek)["api_key"] == "saved-secret"
    if sys.platform != "win32":
        assert path.stat().st_mode & 0o077 == 0
    restored = AsyncModels()
    assert restored.catalog.default == custom
    settings = restored.catalog.ordinary(custom)
    assert settings["model"] == "lab" and settings["api_base"] == "http://localhost:8012/v1"
    assert "saved-secret" not in json.dumps(restored.panel(deepseek))
    assert restored.catalog.ordinary(deepseek)["api_key"] == "saved-secret"
    restored.set_default(deepseek)
    assert AsyncModels().catalog.default == deepseek
    assert config.load()["api_key"] == "saved-secret"
    restored.delete(custom, deepseek)
    assert custom not in AsyncModels().catalog.entries and custom not in config.read()["models"]
    assert config.load(model_id=original)["api_key"] == "unrelated"
    assert config.load()["allow_global_input"] is False


def test_chat_edits_and_keys_are_shared_but_desktop_permissions_are_not():
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    permissions = {"allow_global_input": False, "mcp": {"command": "test-mcp"}}
    path.write_text(json.dumps(permissions))
    full = ModelStore(path, ModelCatalog.parse(config.read(path)))
    shared = full.save(connection(label="办公", apiKey="first-key"))
    other = full.save(connection(model="other", apiKey="other-key"))
    original_ref = config.read()["models"][shared]["api_key_ref"]
    desktop = AsyncModels()
    assert desktop.panel(shared)["globalInput"] is True
    assert desktop.catalog.ordinary(shared)["api_key"] == "first-key"
    assert desktop.save(connection(modelId=shared, label="改名", apiKey="")) == shared
    assert config.read()["models"][shared]["api_key_ref"] == original_ref
    assert config.load()["api_key"] == "first-key"
    full = ModelStore(path, ModelCatalog.parse(config.read(path)))
    assert full.catalog.entries[shared]["label"] == "改名"
    assert full.save(connection(modelId=shared, model="edited", apiKey="second-key")) == shared
    desktop = AsyncModels()
    value = desktop.catalog.ordinary(shared)
    assert value["model"] == "edited" and value["api_key"] == "second-key"
    assert "second-key" not in path.read_text(encoding="utf-8")
    assert "second-key" not in str(desktop.panel(shared))
    desktop.delete(shared, other)
    assert shared not in config.read()["models"]
    assert config.load()["api_key"] == "other-key"
    assert config.load()["mcp"] == permissions["mcp"] and not config.load()["allow_global_input"]


def test_desktop_keeps_a_separate_default_when_the_shared_model_is_hidden():
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = {
        "responses": {"protocol": "responses", "model": "vision", "api_key_env": "UNSET_RESPONSES_TEST_KEY"},
        "voice": {
            "protocol": "realtime",
            "provider": "openai",
            "model": "realtime",
            "api_key_env": "UNSET_VOICE_TEST_KEY",
        },
    }
    path.write_text(json.dumps({"models": entries, "default_model": "responses"}))
    desktop = AsyncModels()
    assert [item["id"] for item in desktop.panel("")["models"]] == ["voice"]
    first = desktop.save(connection(model="first", apiKey="first-key"))
    second = desktop.save(connection(model="second", apiKey="second-key"))
    desktop.set_default("voice")
    assert AsyncModels().catalog.default == "voice"
    assert config.read()["default_model"] == "responses"
    desktop.set_default(second)
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["default_model"] == "responses" and document["async_agent"]["default_model"] == second
    assert "models" not in document["async_agent"]
    assert all(document["models"][name] == item for name, item in entries.items())
    assert config.load(model_id=second)["api_key"] == "second-key"
    desktop = AsyncModels()
    assert desktop.catalog.default == second
    assert {m["id"] for m in desktop.panel(second)["models"]} == {first, second, "voice"}
    with pytest.raises(SelectionError):
        desktop.delete("responses", second)
    desktop.delete(second, first)
    assert AsyncModels().catalog.default == first
    full = ModelStore(path, ModelCatalog.parse(config.read(path)))
    assert full.catalog.default == "responses"
    assert set(full.catalog.entries) == {first, *entries}
    assert all(full.catalog.entries[name] == item for name, item in entries.items())
    desktop.delete("voice", first)
    assert "voice" not in config.read()["models"]
    assert AsyncModels().catalog.default == first


def test_desktop_preserves_an_existing_override_when_realtime_becomes_available():
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = {
        "voice": {"protocol": "realtime", "provider": "openai", "model": "voice"},
        "chat": {"protocol": "chat_completions", "model": "chat", "api_base": "https://example.org/v1"},
    }
    path.write_text(json.dumps({"models": entries, "default_model": "voice", "async_agent": {"default_model": "chat"}}))
    desktop = AsyncModels()
    assert desktop.catalog.default == "chat"
    other = desktop.save(realtime_connection())
    assert config.read()["default_model"] == "voice"
    desktop.set_default(other)
    assert AsyncModels().catalog.default == other
    assert config.read()["default_model"] == "voice"
    full = ModelStore(path, ModelCatalog.parse(config.read()))
    full.save(connection(modelId="chat", label="普通"))
    assert AsyncModels().catalog.default == other
    AsyncModels().set_default("voice")
    assert AsyncModels().catalog.default == "voice"


def test_imports_existing_desktop_presets_and_custom_urls(monkeypatch):
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = {
        "bailian": {"api_key": "saved"},
        "custom": {"model": "lab", "api_base": "http://localhost:8012/v1/chat/completions", "api_key": ""},
    }
    path.write_text(json.dumps({"async_agent": {"models": entries, "default_model": "custom"}}))
    monkeypatch.setenv("DASHSCOPE_API_KEY", "ambient")
    store = AsyncModels()
    assert store.catalog.default == "custom"
    assert store.catalog.ordinary("custom")["api_base"] == "http://localhost:8012/v1"
    bailian = store.catalog.ordinary("bailian")
    assert bailian["model"] == PROVIDERS["bailian"].model and bailian["api_key"] == "saved"
    assert bailian["api_base"] + "/chat/completions" == PROVIDERS["bailian"].endpoint
    assert "saved" not in str(store.panel("custom"))
    store.set_default("bailian")
    document = json.loads(path.read_text(encoding="utf-8"))
    assert set(document["models"]) == {"custom", "bailian"}
    assert "models" not in document.get("async_agent", {})
    assert config.load()["api_key"] == "saved"
    assert config.load(model_id="custom")["model"] == "lab"


def test_model_settings_do_not_overwrite_an_invalid_document(monkeypatch, tmp_path):
    path = tmp_path / "config.json"
    monkeypatch.setattr(config, "config_path", lambda: path)
    path.write_text('{"private": broken')
    with pytest.raises(SelectionError, match="配置文件"):
        AsyncModels()
    assert path.read_text() == '{"private": broken'


def test_failed_model_switch_does_not_save_an_unopened_connection(monkeypatch):
    create = Mock(side_effect=RuntimeError("private"))
    monkeypatch.setitem(vars(async_agent), "AsyncAgent", create)
    sent = []
    store = AsyncModels()

    async def commands():
        yield json.dumps(connection(request="1")).encode() + b"\n"

    asyncio.run(live.serve(commands(), lambda data: sent.append(json.loads(data)), store=store, normal=store.open))
    create.assert_called_once()
    assert sent[-1]["success"] is False
    assert not config.config_path().exists()
    assert not store.catalog and "private" not in str(sent)


def test_windows_panel_ignores_leading_blank_line_before_window_identity(monkeypatch):
    import os

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(live, "desktop_command", lambda **kwargs: ["electron"])
    name = "COMPUTER_USE_WINDOWS_PASSIVE_WINDOW"
    monkeypatch.delenv(name, raising=False)

    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(b'\r\n{"window":123}\n{"action":"check_permissions"}\n')
        reader.feed_eof()
        child = Mock(pid=456, stdout=reader, returncode=0, wait=AsyncMock())
        monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=child))
        async with live._panel_channel(async_agent=True) as (incoming, _):
            assert os.environ[name] == "456:123"
            assert await anext(live._commands(incoming)) == {"action": "check_permissions"}
        assert name not in os.environ

    asyncio.run(run())


def test_desktop_overlay_identity_belongs_to_child_and_reaches_packaged_driver(monkeypatch):
    from computer_use.native import macos_app

    monkeypatch.setattr(sys, "platform", "darwin")
    key = "COMPUTER_USE_MACOS_PASSIVE_WINDOW"
    monkeypatch.delenv(key, raising=False)
    with live._panel_identity(456, b'{"window":123,"pid":999}'):
        args = macos_app._launch("/test.app")
        assert args[args.index("--env") + 1] == key + "=456:123"
    assert "--env" not in macos_app._launch("/test.app")
    for bad in (b'{"window":0}', b'{"window":true}', b'{"window":"42"}'):
        with pytest.raises(RuntimeError), live._panel_identity(456, bad):
            pytest.fail("invalid identity")


def test_overlay_startup_ignores_empty_lines_only(monkeypatch):
    import os

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(live, "desktop_command", lambda **kw: ["electron"])
    key = "COMPUTER_USE_WINDOWS_PASSIVE_WINDOW"
    monkeypatch.delenv(key, raising=False)

    async def start(lines):
        child = Mock(pid=123, returncode=0, wait=AsyncMock())
        child.stdout = asyncio.StreamReader()
        child.stdout.feed_data(lines)
        child.stdout.feed_eof()
        monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=child))
        async with live._panel_channel(async_agent=True) as (stream, _):
            assert os.environ[key] == "123:456"
            assert await stream.readline() == b"next\n"
        assert key not in os.environ

    asyncio.run(start(b'\r\n{"window":456}\nnext\n'))
    with pytest.raises(RuntimeError):
        asyncio.run(start(b"\r\n"))
    with pytest.raises(json.JSONDecodeError):
        asyncio.run(start(b'wrong\n{"window":456}\nnext\n'))


def test_high_waits_for_real_reasoning_before_showing_thinking():
    events = []
    panel = AsyncSession(events.append, "deepseek", "")
    panel.event("request", actor="think")
    panel.event("model_progress", actor="supervisor", phase="reasoning")
    panel.event("model_progress", actor="think", phase="reasoning")
    panel.event("model_progress", actor="think", phase="text")
    assert [e["phase"] for e in events] == ["waiting", "thinking"]


def test_keyboard_stop_is_only_two_separate_presses():
    from computer_use_agent.cli.async_session import _double_escape

    def pressed(samples):
        sample = _double_escape(samples[0][0])
        return [now for down, now in samples[1:] if sample(down, now)]

    assert pressed([(True, 0), (True, 0.1), (False, 0.2), (True, 0.3)]) == []
    assert pressed([(False, 0), (True, 0.1), (True, 0.2), (False, 0.3), (True, 0.7)]) == []
    assert pressed([(False, 0), (True, 0.1), (False, 0.2), (True, 0.4)]) == [0.4]


def test_no_preview_from_old_revision_or_monitor():
    events = []
    panel = AsyncSession(events.append, "deepseek", "")
    panel.event("request", actor="think", call=42)
    panel.event("answer_delta", actor="supervisor", call=41, text="secret")
    panel.event("answer_delta", actor="think", call=42, text="public")
    assert events[-1]["type"] == "answer_delta"
    panel.revision += 1
    panel.event("answer_delta", actor="think", call=42, text="obsolete")
    panel.event("fact", actor="think", text="secret")
    assert [e["text"] for e in events if e["type"] == "answer_delta"] == ["public"]
    assert "secret" not in str(events)


def test_confirmation_mid_response_never_previews_only_the_suffix():
    events = []
    panel = AsyncSession(events.append, "deepseek", "")
    phrase = {"capture": "c", "utterance": "u", "version": 1, "text": "查地址"}
    panel.inputs.receive(dict(phrase, event="update", seq=1))
    panel.inputs.take()
    panel.event("request", actor="think", call=1)
    panel.event("answer_delta", actor="think", call=1, text="地址是")
    panel.inputs.receive(dict(phrase, event="final", seq=2))
    panel.event("answer_delta", actor="think", call=1, text="北京")
    panel.event("request", actor="think", call=2)
    panel.event("answer_delta", actor="think", call=2, text="新回复")
    assert [e["text"] for e in events if e["type"] == "answer_delta"] == ["新回复"]


def test_only_one_input_grant_per_batch_and_no_stale_resume():
    from computer_use_agent.cli.desktop_activity import DesktopInput

    messages = []
    owner = DesktopInput(messages.append)
    owner.offer()
    owner.acquire()
    claim = messages[-1]["claim"]
    owner.receive({"claim": claim, "editing": True})
    assert owner.editing and not owner.ready.is_set()
    owner.acquire()
    owner.receive({"claim": claim, "editing": False})
    owner.acquire()
    assert owner.ready.is_set()
    assert [m["owner"] for m in messages] == ["user", "device"]
    owner.offer()
    owner.acquire()
    owner.receive({"claim": claim, "editing": False})
    assert not owner.ready.is_set()
    owner.receive({"claim": messages[-1]["claim"], "editing": False})
    assert owner.ready.is_set()


def test_queries_skip_focus_and_first_write_claims_once(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_MACOS_PASSIVE_WINDOW", "123:456")
    messages = []
    panel = AsyncSession(messages.append, "deepseek", "")
    panel.event("request", actor="fast", call=4)
    for op in ("list_windows", "list_apps"):
        panel.event("submitted", actor="fast", command={"op": op}, call=4)
        assert panel.input_owner.ready.is_set()
    assert [m["owner"] for m in messages if "owner" in m] == ["user"]
    panel.event("submitted", actor="fast", command={"op": "key"}, call=4)
    assert not panel.input_owner.ready.is_set()
    owner = panel.input_owner
    owner.receive({"claim": owner.claim, "editing": True, "reason": "typing"})
    owner.receive({"claim": owner.claim, "editing": False, "reason": "idle"})
    panel.event("submitted", actor="fast", command={"op": "type"}, call=4)
    assert [m["owner"] for m in messages if "owner" in m] == ["user", "device"]
    assert owner.ready.is_set()
    handoff, = panel.activity.handoffs
    assert handoff["call"] == 4 and handoff["held"] == "typing" and handoff["release"] == "idle"
    assert handoff["wait_ms"] >= 0


def test_windows_text_route_logged_without_path(monkeypatch):
    from computer_use_agent.cli import desktop_activity

    activity = desktop_activity.Activity("probe", "offline")
    monkeypatch.setattr(desktop_activity.sys, "platform", "win32")
    for path in (r"D:\private\name.txt", r"Dprivate\name.txt", "D:\temp\name.txt"):
        activity.observe(None, "receipt", {
            "command": {"op": "type", "text": path}, "status": "dispatched", "text_channel": "type_text",
        })
    assert [row["drive_path"] for row in activity.inputs] == [True, False, False]
    assert [row["control_chars"] for row in activity.inputs] == [False, False, True]
    assert activity.inputs[0]["text_channel"] == "type_text"
    assert "private" not in json.dumps(activity.inputs)


def test_panel_compaction_setting_survives_model_save_and_reset(tmp_path, monkeypatch):
    from computer_use_agent.cli import config

    path = tmp_path / "config.json"
    monkeypatch.setattr(config, "config_path", lambda: path)
    path.write_text('{"async_agent": {"compact_wait_tokens": 196608}}')
    models = AsyncModels()
    key = models.save(connection(apiKey="offline"))
    models.set_default(key)

    async def verify():
        restored = AsyncModels()
        async with restored.open(Mock(), value=restored.catalog.ordinary(key)) as panel:
            assert panel.agent.history.limit == 196608
            panel.agent.reset()
            assert panel.agent.history.limit == 196608

    asyncio.run(verify())


def test_activity_keeps_raw_model_output_without_prompts_or_screens(tmp_path, monkeypatch):
    from computer_use_agent.cli import desktop_activity

    monkeypatch.setattr(desktop_activity, "activity_root", lambda: tmp_path)
    panel = AsyncSession(lambda data: None, "deepseek", "")
    panel.agent = Mock()
    raw = 'fact 原文\r\nclick: 2\ntype "第一行\n第二行"  \n'
    panel.agent.journal.trace.log = {
        "context_limit": 524288,
        "calls": [
            {"actor": "think", "ttft_ms": 120, "text": raw, "history_content": "rewritten",
             "body": "private", "reasoning_content": "private", "finish": "stop",
             "image_usage": {"history_files": 4, "history_inline": 0, "extra": "private"}},
            {"actor": "fast", "text": "click ", "error": "CancelledError"},
        ],
        "events": [
            {"kind": "capture", "at": 20, "image": "private", "tree": "private"},
            {"kind": "compact_wait", "at": 25, "estimated": 524290},
        ],
    }
    panel.event("receipt", command={"op": "type", "text": "private"}, status="ok")

    async def finish():
        panel.activity.finish(1, "answered", panel.event)
        await panel.activity.flush()

    asyncio.run(finish())
    path = tmp_path / panel.conversation / "1.json"
    text = path.read_text(encoding="utf-8")
    assert "private" not in text
    record = json.loads(text)
    assert record["calls"][0]["ttft_ms"] == 120
    assert record["compact_wait_tokens"] == 524288
    assert record["calls"][0]["raw_output"] == raw
    assert record["calls"][0]["image_usage"] == {"history_files": 4, "history_inline": 0}
    assert record["calls"][1]["raw_output"] == "click "
    assert record["calls"][1]["error"] == "CancelledError"
    assert record["events"] == [{"kind": "capture", "at": 20}, {"kind": "compact_wait", "at": 25, "estimated": 524290}]
    assert record["inputs"][0]["op"] == "type"
