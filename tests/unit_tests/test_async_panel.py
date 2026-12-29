# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline tests for the Live panel's AsyncAgent boundary. No desktop or model calls."""

import asyncio
import json
import sys
import zipfile
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock

import pytest

from computer_use_agent import async_agent
from computer_use_agent.cli import live
from computer_use_agent.cli.async_session import AsyncModels, AsyncSession

pytestmark = pytest.mark.usefixtures("isolated_realtime")


@pytest.fixture(autouse=True)
def no_ambient_keys(monkeypatch):
    for name in ("DEEPSEEK_API_KEY", "MODEL_NAME", "OPENAI_MODEL", "QWEN_BASE_URL"):
        monkeypatch.delenv(name, raising=False)


def test_only_clean_desktop_launch_defaults_to_async(monkeypatch):
    launch = AsyncMock(return_value=None)
    monkeypatch.setattr(live, "launch", launch)
    assert live.main([]) == 0
    assert launch.await_args.args[0].async_agent
    assert live.main(["--legacy"]) == 1
    assert launch.await_count == 1
    monkeypatch.setattr(live, "read", lambda *_: {"allow_global_input": False})
    assert live.main([]) == 1
    assert launch.await_count == 1
    with pytest.raises(SystemExit):
        live.main(["--async-agent", "--realtime"])


def test_first_launch_rejects_unknown_providers_and_never_echoes_keys(monkeypatch):
    agent = Mock(
        accepting=False, run=AsyncMock(return_value={"status": "reported", "answer": "完成"}), aclose=AsyncMock()
    )
    create = Mock(return_value=agent)
    monkeypatch.setitem(vars(async_agent), "AsyncAgent", create)
    sent = []

    async def commands():
        assert sent[-1]["asyncAgent"] and not sent[-1]["configured"]
        assert not any(m["ready"] for m in sent[-1]["models"])
        for provider, key in (("another", "secret"), ("deepseek", "invalid secret")):
            yield {"action": "configure_model", "modelId": provider, "apiKey": key, "request": "a"}
            assert not sent[-1]["success"]
            create.assert_not_called()
        yield {"action": "configure_model", "modelId": "bailian", "apiKey": "secret", "request": "b"}
        assert sent[-1]["configured"] and sent[-1]["success"] and sent[-1]["globalInput"]
        assert sent[-1]["modelId"] == "bailian" and not sent[-1]["models"][0]["ready"]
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
    assert AsyncModels().default == "bailian"
    assert AsyncModels().panel("bailian")["configured"]
    for call in create.call_args_list:
        assert call.kwargs["provider"] == "bailian" and call.kwargs["api_key"] == "secret"
        assert call.kwargs["scope"] == "desktop" and call.kwargs["observation"] == "hybrid"
    assert "secret" not in str(sent)


def test_supplements_dictation_stop_and_followup_share_one_agent(monkeypatch):
    async def run():
        started = asyncio.Event()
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
            await stopped.wait()
            agent.accepting = False
            return {"status": "stopped"}

        agent.run = AsyncMock(side_effect=turn)
        session = AsyncSession(events.append, "deepseek", "secret")
        session.submit("开始")
        await started.wait()
        session.submit("补充文字")
        phrase = {"id": "2", "type": "speech", "capture": "x", "utterance": "1", "seq": 2, "version": 1}
        await session.receive(dict(phrase, event="update", text="未确认"))
        for _ in range(2):
            await session.receive(dict(phrase, event="final", text="语音补充"))
        assert [c.args[0] for c in agent.send.call_args_list] == ["补充文字", "语音补充"]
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
    assert not AsyncModels().panel("deepseek")["configured"]
    monkeypatch.setenv("DASHSCOPE_API_KEY", "other-private")
    models = AsyncModels()
    assert models.default == "bailian" and not models.panel("deepseek")["configured"]
    assert "private" not in repr(models)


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
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    models = AsyncModels()
    sent = []
    root = tmp_path / ".computer-use" / "diagnostics" / "async-agent"

    async def commands():
        assert not root.exists()
        yield {"action": "new_session", "request": "on", "diagnostics": True, "logDir": "/ignored"}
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

    asyncio.run(live.serve(lines(), lambda data: sent.append(json.loads(data)), catalog=models, normal=start))
    assert opened[0].agent.log_path is None
    assert "test-only" not in str(sent)


def test_custom_model_setup_validates_and_replaces_the_whole_connection(monkeypatch):
    from computer_use_agent.cli.models import SelectionError

    monkeypatch.setenv("DEEPSEEK_API_KEY", "preset-key")
    catalog = AsyncModels()
    assert not catalog.panel("custom")["configured"]
    custom = {"modelId": "custom", "baseUrl": "https://example.org/v1", "model": "lab/vlm", "apiKey": "user-key"}
    assert catalog.configure(custom) == "custom"
    with pytest.raises(SelectionError):
        catalog.configure(dict(custom, baseUrl="invalid"))
    status = catalog.panel("custom")
    assert status["configured"] and "lab/vlm" in json.dumps(status)
    assert "user-key" not in json.dumps(status) and "example.org" not in json.dumps(status)

    async def check():
        async with catalog.open(Mock(), "custom") as session:
            assert session.agent._provider.endpoint == "https://example.org/v1/chat/completions"
            assert session.agent._api_key == "user-key"
        catalog.configure(dict(custom, baseUrl="http://localhost:8080/v1", model="new", apiKey=""))
        async with catalog.open(Mock(), "custom") as session:
            assert session.agent._provider.model == "new"
            assert not session.agent._api_key
        async with catalog.open(Mock(), "deepseek") as session:
            assert session.agent._api_key == "preset-key"

    asyncio.run(check())


@pytest.mark.parametrize("suffix", [".yaml", ".json"])
def test_restart_restores_saved_connections_and_preserves_legacy(tmp_path, monkeypatch, suffix):
    from computer_use_agent.cli import config

    path = tmp_path / ("config" + suffix)
    monkeypatch.setattr(config, "config_path", lambda: path)
    legacy = {"model": "legacy", "api_key": "unrelated", "allow_global_input": False}
    path.write_text(json.dumps(legacy), encoding="utf-8")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "from-env")
    panel = AsyncModels()
    panel.configure({"modelId": "deepseek", "apiKey": "saved-secret"})
    panel.remember("deepseek", configured=True)
    panel.configure({"modelId": "custom", "model": "lab", "baseUrl": "http://localhost:8012/v1", "apiKey": ""})
    panel.remember("custom", configured=True)
    assert "from-env" not in path.read_text()
    assert config.read() == legacy
    if sys.platform != "win32":
        assert path.stat().st_mode & 0o077 == 0
    restored = AsyncModels()
    assert restored.default == "custom"
    assert restored.panel("custom")["configured"]
    assert restored._custom == {"model": "lab", "base_url": "http://localhost:8012/v1/chat/completions"}
    assert "saved-secret" not in json.dumps(restored.panel("deepseek"))
    assert restored._keys["deepseek"] == "saved-secret"
    restored.remember("deepseek", configured=False)
    assert AsyncModels().default == "deepseek"


def test_model_settings_do_not_overwrite_an_invalid_document(monkeypatch, tmp_path):
    from computer_use_agent.cli import config
    from computer_use_agent.cli.models import SelectionError

    path = tmp_path / "config.json"
    monkeypatch.setattr(config, "config_path", lambda: path)
    path.write_text('{"private": broken')
    panel = AsyncModels()
    panel.configure({"modelId": "deepseek", "apiKey": "secret"})
    with pytest.raises(SelectionError, match="保存"):
        panel.remember("deepseek", configured=True)
    assert path.read_text() == '{"private": broken'


def test_failed_model_switch_does_not_save_an_unopened_connection(monkeypatch):
    from computer_use_agent.cli import config

    monkeypatch.setitem(vars(async_agent), "AsyncAgent", Mock(side_effect=RuntimeError("private")))
    sent = []
    catalog = AsyncModels()

    async def commands():
        yield b'{"action":"configure_model","request":"1","modelId":"deepseek","apiKey":"test"}\n'

    asyncio.run(live.serve(commands(), lambda data: sent.append(json.loads(data)), catalog=catalog, normal=catalog.open))
    assert sent[-1]["success"] is False
    assert not config.config_path().exists()
    assert not catalog.panel("deepseek")["configured"]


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


def test_message_preview_never_shows_notes_or_actions():
    from computer_use_agent.async_agent.replies import AnswerPreview

    def read(chunks):
        preview = AnswerPreview()
        return "".join(preview.feed(chunk) for chunk in chunks)

    for message in ("done Hello\n世界\nEND\nextra", "fact HIGH private\ndone：Hello\n世界\nEND"):
        for at in range(len(message)):
            assert read([message[:at], message[at:]]) == "Hello\n世界"
        assert read(list(message)) == "Hello\n世界"
    assert read(["do", "ne ", "开", "始"]) == "开始"
    assert read(["done ENDing"]) == "ENDing"
    for command in ("think ask", "click 7\ndone hidden", 'type "done"', "fact secret\nkey ctrl+v", "doneish"):
        assert read(list(command)) == ""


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
    models.configure({"modelId": "deepseek", "apiKey": "offline"})
    models.remember("deepseek", configured=True)

    async def verify():
        async with AsyncModels().open(Mock(), "deepseek") as panel:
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
