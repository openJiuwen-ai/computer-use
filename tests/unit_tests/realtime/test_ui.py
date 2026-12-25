# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Drive the panel protocol without a desktop, microphone or model account."""

import asyncio
import base64
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from computer_use_agent.cli import live
from computer_use_agent.cli import realtime_ui as ui


def start(kind="text", **fields):
    return {"action": "start", "id": "a", "kind": kind, "text": "观察窗口", **fields}


def test_type_and_stream(monkeypatch):
    events = []

    async def run(args, metrics, *, audio_chunks, on_text, on_status):
        assert audio_chunks is None and not args.allow_global_input
        assert args.task == "观察窗口" and args.mode == "observe" and args.app is None
        on_status("ready")
        on_status("thinking")
        on_text("第")
        on_text("一")
        metrics.frame_sent()

    monkeypatch.setattr(ui.realtime, "run_turn", run)

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start())
        await bridge.job

    asyncio.run(scenario())
    assert [e["type"] for e in events] == ["ready", "thinking", "text", "text", "done"]
    assert [e["text"] for e in events if e["type"] == "text"] == ["第", "一"]
    assert all(e["id"] == "a" for e in events) and events[-1]["frames"] == 1


def test_live_mic_ignores_stale_frames_and_sends_once(monkeypatch):
    events = []

    async def run(args, metrics, *, audio_chunks, on_text, on_status):
        assert args.audio == "-" and args.task is None
        assert (args.app, args.window, args.mode, args.allow_global_input) == ("Editor", "Report", "execute", True)
        on_status("ready")
        assert [chunk async for chunk in audio_chunks] == [b"ab", b"cd"]

    monkeypatch.setattr(ui.realtime, "run_turn", run)

    async def scenario():
        bridge = ui.Stream(events.append)
        bridge.identities["key"] = ("Editor", "Report", (42, 8))
        await bridge.receive(
            start("voice", app="Editor", window="Report", windowKey="key", execute=True, globalInput=True)
        )
        await asyncio.sleep(0)
        await bridge.receive(start(id="duplicate"))
        for label, data in [("old", b"xx"), ("a", b"ab"), ("a", b"cd")]:
            await bridge.receive({"action": "audio", "id": label, "pcm": base64.b64encode(data).decode()})
        await bridge.receive({"action": "finish", "id": "a"})
        await bridge.receive({"action": "finish", "id": "a"})
        await asyncio.wait_for(bridge.job, 2)

    asyncio.run(scenario())
    assert [e["type"] for e in events if e["id"] == "a"] == ["ready", "done"]


@pytest.mark.parametrize("running", [True, False])
def test_stop_before_or_during_action_joins_once(monkeypatch, running):
    events = []

    async def run(args, metrics, **kw):
        metrics.tool_started()
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            events.append({"type": "clean"})

    monkeypatch.setattr(ui.realtime, "run_turn", run)

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start())
        if running:
            await asyncio.sleep(0)
        await bridge.receive({"action": "cancel", "id": "stale"})
        await bridge.receive({"action": "cancel", "id": "a"})
        await bridge.close()

    asyncio.run(scenario())
    assert [e["type"] for e in events] == (["clean", "cancelled"] if running else ["cancelled"])
    assert events[-1]["calls"] == int(running)


def test_failure_does_not_expose_input_or_credentials(monkeypatch):
    async def run(*args, **kwargs):
        raise RuntimeError("sensitive workspace or task")

    monkeypatch.setattr(ui.realtime, "run_turn", run)
    events = []

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start())
        await bridge.job

    asyncio.run(scenario())
    assert events[-1]["type"] == "error" and "sensitive" not in str(events)


def test_only_explicit_mode_enables_dispatch():
    args = ui.options(start(execute="true", globalInput=True))
    assert args.mode == "observe" and not args.allow_global_input
    with pytest.raises(ValueError):
        ui.options(start(app="Editor"))


def test_catalogue_only_lists_running_apps_and_unique_titles(monkeypatch):
    import computer_use

    instance = MagicMock()
    monkeypatch.setattr(computer_use, "Computer", instance)
    mock = instance.return_value.__enter__.return_value
    mock.list_apps.return_value = [
        SimpleNamespace(display_name="Editor", is_running=True),
        SimpleNamespace(display_name="Closed", is_running=False),
    ]
    from computer_use.identity import FrozenRecord
    from computer_use.session.window_catalogue import retain_window_identity

    windows = [FrozenRecord({"title": t}) for t in ["Report", "Other", None, "Other", " ", "Unverified"]]
    for index, row in enumerate(windows[:-1], 1):
        retain_window_identity(row, {"pid": 77, "windowId": index})
    mock.list_windows.return_value = SimpleNamespace(stop_reasons=(), windows=windows)
    identities = {}
    assert ui.catalogue("", identities) == (["Editor"], {})
    titles, keys = ui.catalogue("Editor", identities)
    assert titles == ["Report"] and identities[keys["Report"]] == ("Editor", "Report", (77, 1))
    mock.app.assert_not_called()
    mock.read.assert_not_called()


def test_finish_before_consumer_scheduled_keeps_audio(monkeypatch):
    events = []

    async def run(args, metrics, *, audio_chunks, **kwargs):
        assert [chunk async for chunk in audio_chunks] == [b"ab"]

    monkeypatch.setattr(ui.realtime, "run_turn", run)

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start("voice"))
        await bridge.receive({"action": "audio", "id": "a", "pcm": "YWI="})
        await bridge.receive({"action": "finish", "id": "a"})
        await asyncio.wait_for(bridge.job, 2)

    asyncio.run(scenario())
    assert events[-1]["type"] == "done"


@pytest.mark.parametrize("blocks", [60, 600])
def test_finish_during_audio_backlog_drains_the_entire_phrase(monkeypatch, blocks):
    events = []
    received = bytearray()
    release = asyncio.Event()

    async def run(args, metrics, *, audio_chunks, **kwargs):
        await release.wait()
        async for chunk in audio_chunks:
            received.extend(chunk)

    monkeypatch.setattr(ui.realtime, "run_turn", run)
    pcm = [index.to_bytes(2, "little") * 1600 for index in range(blocks)]

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start("voice"))
        for chunk in pcm:
            await bridge.receive({"action": "audio", "id": "a", "pcm": base64.b64encode(chunk).decode()})
        await bridge.receive({"action": "finish", "id": "a"})
        await bridge.receive({"action": "audio", "id": "a", "pcm": "YWI="})
        release.set()
        await asyncio.wait_for(bridge.job, 2)

    asyncio.run(scenario())
    assert [event["type"] for event in events] == ["done"]
    assert received == b"".join(pcm)


@pytest.mark.parametrize("finish", [False, True])
def test_stop_interrupts_stalled_audio_even_after_finish(monkeypatch, finish):
    events = []
    stalled = asyncio.Event()

    async def run(args, metrics, *, audio_chunks, **kwargs):
        await anext(audio_chunks)
        stalled.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(ui.realtime, "run_turn", run)

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start("voice"))
        audio = {"action": "audio", "id": "a", "pcm": base64.b64encode(bytes(3200)).decode()}
        await bridge.receive(audio)
        await asyncio.wait_for(stalled.wait(), 1)
        for _ in range(61):
            await bridge.receive(audio)
        if finish:
            await bridge.receive({"action": "finish", "id": "a"})
        await asyncio.wait_for(bridge.receive({"action": "cancel", "id": "a"}), 1)
        assert bridge.job.cancelled()

    asyncio.run(scenario())
    assert [event["type"] for event in events] == ["cancelled"]


def test_overlong_utterance_is_rejected_instead_of_dropping_audio(monkeypatch):
    events = []

    async def blocked(*args, **kwargs):
        await asyncio.Event().wait()

    monkeypatch.setattr(ui.realtime, "run_turn", blocked)

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start("voice"))
        audio = {"action": "audio", "id": "a", "pcm": base64.b64encode(bytes(32000)).decode()}
        for _ in range(61):
            await bridge.receive(audio)
        assert bridge.busy
        await bridge.receive({"action": "audio", "id": "a", "pcm": "YWI="})
        assert bridge.job.cancelled()

    asyncio.run(scenario())
    assert len(events) == 1 and events[0]["type"] == "error" and "过长" in events[0]["text"]


def test_audio_timeout_after_finish_identifies_the_upload_and_hides_details(monkeypatch):
    events = []
    release = asyncio.Event()

    async def run(args, metrics, *, audio_chunks, **kwargs):
        await anext(audio_chunks)
        await release.wait()
        raise TimeoutError("sensitive network details")

    monkeypatch.setattr(ui.realtime, "run_turn", run)

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start("voice"))
        await bridge.receive({"action": "audio", "id": "a", "pcm": "YWI="})
        await bridge.receive({"action": "finish", "id": "a"})
        release.set()
        await asyncio.wait_for(bridge.job, 1)

    asyncio.run(scenario())
    assert events[-1]["type"] == "error" and "语音" in events[-1]["text"] and "超时" in events[-1]["text"]
    assert "sensitive" not in str(events)


@pytest.mark.parametrize("pcm", ["", "!", "YQ=="])
def test_invalid_audio_aborts_the_turn_instead_of_committing_a_prefix(monkeypatch, pcm):
    events = []

    async def run(*args, **kwargs):
        await asyncio.Event().wait()

    monkeypatch.setattr(ui.realtime, "run_turn", run)

    async def scenario():
        bridge = ui.Stream(events.append)
        await bridge.receive(start("voice"))
        await bridge.receive({"action": "audio", "id": "a", "pcm": "YWI="})
        await bridge.receive({"action": "audio", "id": "a", "pcm": pcm})
        assert bridge.job.cancelled()

    asyncio.run(scenario())
    assert events[-1]["type"] == "error" and "无效" in events[-1]["text"]


def test_native_process_isolated_from_provider_credentials(monkeypatch):
    import json

    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "test-workspace")
    assert not {"DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID"}.intersection(live.child_environment())
    events = []

    async def incoming():
        yield b'{"type":"text","text":"ordinary mode"}\n'
        yield b'{"action":"start"}'

    asyncio.run(live.serve(incoming(), events.append))
    assert [json.loads(e) for e in events] == [
        {
            "type": "config",
            "configured": True,
            "restricted": False,
            "configError": "",
            "profile": "百炼 · qwen3.8-omni-flash-realtime",
            "canActEarly": True,
        }
    ]


@pytest.mark.parametrize("args", [["--case", "cars", "--realtime"], ["--realtime", "--case", "cars"]])
def test_explicit_default_case_conflicts_with_realtime_in_either_order(monkeypatch, args):
    start_panel = MagicMock()
    monkeypatch.setattr(live, "_realtime_panel", start_panel)
    with pytest.raises(SystemExit) as error:
        live.main(args)
    assert error.value.code == 2
    start_panel.assert_not_called()


def test_explicit_realtime_mode_shares_the_launcher_but_never_loads_normal_settings(monkeypatch):
    from contextlib import asynccontextmanager

    calls = []

    @asynccontextmanager
    async def channel(*, realtime):
        calls.append(realtime)

        async def incoming():
            if False:
                yield

        yield incoming(), calls.append

    monkeypatch.setattr(live, "_panel_channel", channel)
    monkeypatch.setattr(live, "settings_for", MagicMock(side_effect=AssertionError))
    assert live.main(["--realtime"]) == 0
    assert calls[0] is True and b'"config"' in calls[1]
    for opt in (["--desktop"], ["--window", "X", "Y"], ["--case", "studio"], ["--text", "x"], ["--config", "other"]):
        with pytest.raises(SystemExit):
            live.main(["--realtime", *opt])


@pytest.mark.parametrize(
    "detail",
    ["connecting through a SOCKS proxy requires python-socks", "python-socks is required to use a SOCKS proxy"],
)
def test_missing_proxy_support_identifies_dependency_without_leaking_details(detail):
    message = ui.failure(ImportError(detail))
    assert "python-socks" in message and "SOCKS" in message
    assert "agent" not in message
    other = ui.failure(ImportError("sensitive input"))
    assert "sensitive" not in other and "python-socks" not in other


@pytest.mark.parametrize("module,extra", [("websockets", "realtime"), ("mcp", "agent"), ("openjiuwen", "agent")])
def test_panel_names_missing_extra(module, extra):
    assert extra in ui.failure(ModuleNotFoundError(name=module))
