# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window authorization and successful delivery are separate consumption boundaries."""

import asyncio
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, MagicMock, Mock

from computer_use.identity import FrozenRecord
from computer_use.session.window_catalogue import retain_window_identity

from computer_use_agent.cli import realtime_ui
from computer_use_agent.live.vision import Frame, FrameSampler


def test_panel_retains_the_selected_instance_before_a_same_title_replacement(monkeypatch):
    computer = MagicMock()
    monkeypatch.setattr("computer_use.Computer", computer)
    catalogue = computer.return_value.__enter__.return_value.list_windows
    window = FrozenRecord({"title": "Draft", "app_id": 0, "window_ref": 1})
    retain_window_identity(window, {"pid": 73, "windowId": 8})
    catalogue.return_value = SimpleNamespace(windows=(window,), stop_reasons=())
    args = []

    async def run_turn(options, *_args, **_kwargs):
        args.append(options.selected_identity)

    monkeypatch.setattr(realtime_ui.realtime, "run_turn", run_turn)

    async def run():
        events = []
        bridge = realtime_ui.Stream(events.append)
        await bridge.receive({"action": "list", "app": "Editor"})
        assert events[-1]["items"] == ["Draft"]
        key = events[-1]["windowKeys"]["Draft"]
        # The picker is reopened and dismissed. The previous selection must survive
        # even if a replacement with the same title now appears in the list.
        replacement = FrozenRecord({"title": "Draft", "app_id": 0, "window_ref": 2})
        retain_window_identity(replacement, {"pid": 73, "windowId": 9})
        catalogue.return_value = SimpleNamespace(windows=(replacement,), stop_reasons=())
        await bridge.receive({"action": "list", "app": "Editor", "windowKey": key})
        assert events[-1]["windowKeys"]["Draft"] != key
        await bridge.receive(
            {
                "action": "start",
                "id": "task",
                "kind": "text",
                "text": "go",
                "app": "Editor",
                "window": "Draft",
                "frontPid": 73,
                "windowKey": key,
                "frontWindow": 9,
            }
        )
        await bridge.job
        assert args == [(73, 8)]
        assert catalogue.call_count == 2

    asyncio.run(run())


def test_ordinary_and_realtime_delivery_cursors_are_independent(monkeypatch):
    from computer_use_agent.live.observation import RequestImages

    monkeypatch.setattr("computer_use.Computer", Mock())
    frame = Frame(b"red", 0, (8, 8), (8, 8), 0, 2, content_version="1")
    source = SimpleNamespace(capture=AsyncMock(return_value=frame), close=AsyncMock())
    factory = Mock(return_value=source)
    monkeypatch.setattr("computer_use_agent.live.observation.WindowSource", factory)

    async def run():
        notify = Mock()
        images = RequestImages()
        engine = Mock()
        context = SimpleNamespace(context=object())
        realtime = FrameSampler(source, fps=1)
        async with images.observe(engine, 1, ("Editor", "Draft", (73, 8)), notify):
            project = engine.register_window_mutator.call_args.args[0]

            async def attached():
                await images.prepare(context.context)
                messages = await project(context.context, SimpleNamespace(context_messages=[]))
                return len(messages.context_messages)

            assert await attached() == 1
            # A cancelled attempt is retried even when the pixels have not changed.
            assert await attached() == 1
            images.sent()
            assert await attached() == 0
            assert await realtime.sample(force=True) is frame
            realtime.cursor.discard()
            assert await realtime.sample(final=True) is frame
            realtime.cursor.sent(frame.key)
            assert await realtime.sample(final=True) is None
            assert await attached() == 0
            assert notify.call_count == 1
            factory.assert_called_once_with(ANY, "Editor", "Draft", native_identity=(73, 8))
        source.close.assert_awaited_once()

    asyncio.run(run())


def test_ordinary_sampling_requires_confirmation_only_after_tool(monkeypatch):
    from openjiuwen.core.single_agent.rail.base import ToolCallInputs

    from computer_use_agent.live.observation import RequestImages
    from computer_use_agent.rails import ComputerUseRail

    monkeypatch.setattr("computer_use.Computer", Mock())
    source = SimpleNamespace(capture=AsyncMock(return_value=None), close=AsyncMock())
    monkeypatch.setattr("computer_use_agent.live.observation.WindowSource", Mock(return_value=source))

    async def run():
        images = RequestImages()
        rail = ComputerUseRail(Mock(), images=images)
        async with images.observe(Mock(), 1, ("Editor", "Draft", (73, 8)), Mock()):
            await images.prepare(object())
            assert not source.capture.await_args.kwargs.get("final")
            await images.prepare(object())
            assert source.capture.await_count == 1
            await rail.after_tool_call(SimpleNamespace(inputs=ToolCallInputs(tool_name="computer_use")))
            await images.prepare(object())
            assert source.capture.await_count == 2
            assert source.capture.await_args.kwargs["final"]

    asyncio.run(run())


def test_standard_harness_only_projects_changes_for_an_authorized_turn(monkeypatch, model_server, tmp_path):
    from io import BytesIO

    from PIL import Image

    from computer_use_agent import AgentConfig, create_agent

    from .conftest import answer, tool_call
    from .test_realtime_adapter import _desktop, _images

    def frame(color):
        encoded = BytesIO()
        Image.new("RGB", (8, 8), color).save(encoded, "JPEG")
        return Frame(encoded.getvalue(), 0, (8, 8), (8, 8), 0, 2, content_version=color)

    red, blue = frame("red"), frame("blue")
    source = SimpleNamespace(capture=AsyncMock(side_effect=[red, blue, blue]), close=AsyncMock())
    factory = Mock(return_value=source)
    monkeypatch.setattr("computer_use_agent.live.observation.WindowSource", factory)
    monkeypatch.setattr("computer_use.Computer", Mock())
    server = model_server([tool_call("change()"), tool_call("read()"), answer("Blue"), answer("Done")])

    async def run():
        config = AgentConfig(workspace=str(tmp_path), continuous_observation=True)
        events = []
        async with create_agent(server.model(), config=config) as agent:
            _desktop(agent)
            engine = agent.react_agent.context_engine
            async with agent.request_images.observe(engine, 1, ("Editor", "Draft", (73, 8)), events.append):
                await agent.invoke({"query": "Change the color"})
            await agent.invoke({"query": "No image shared"})
        assert [event["sent"] for event in events] == [True, True]
        assert factory.call_count == 1
        source.close.assert_awaited_once()

    asyncio.run(run())
    calls = [r["messages"] for r in server.requests if r.get("tools")]
    assert [_images(messages) for messages in calls] == [[red.jpeg], [blue.jpeg], [], []]
    assert all("Draft" not in str(messages) for messages in calls[2:])
