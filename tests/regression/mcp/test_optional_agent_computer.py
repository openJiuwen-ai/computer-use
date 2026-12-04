# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
from pathlib import Path

import pytest
from computer_use_mcp.preview.stream import PreviewStream
from computer_use_mcp.server import ComputerUseServer
from computer_use_mcp.session import ExecutionSession
from mcp import types

from computer_use_agent.config import AgentConfig


@pytest.mark.parametrize("account", [None, "cua-agent"])
def test_optional_desktop_is_lazy_and_survives_worker_reset(tmp_path, monkeypatch, account):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        host = ComputerUseServer(agent_account=account)
        handler = host.server.request_handlers[types.ListToolsRequest]
        response = await handler(types.ListToolsRequest(method="tools/list"))
        tools = response.model_dump(mode="json")["tools"]
        assert ("agent_computer.start()" in tools[0]["description"]) == bool(account)
        assert host.session is None
        session = ExecutionSession(agent_account=account)
        try:
            for _ in range(2):
                result = await session.execute(
                    "print(type(computer).__name__, "
                    "type(agent_computer).__name__ if 'agent_computer' in globals() else 'not loaded')"
                )
                assert not result.get("isError"), result
                assert result["content"][0]["text"] == ("Computer AgentComputer" if account else "Computer not loaded")
                await session.reset()
        finally:
            await session.close()
            await host.close()

    asyncio.run(run())


def test_reference_agent_requests_the_optional_account_only_when_configured():
    from computer_use_agent import ComputerUseToolkit

    assert "--agent-account" not in AgentConfig().mcp_config().args
    assert "agent_computer" not in ComputerUseToolkit().system_prompt
    config = AgentConfig(agent_account="cua-agent")
    assert config.mcp_config().args[-2:] == ("--agent-account", "cua-agent")
    toolkit = ComputerUseToolkit(config)
    assert "agent_computer" in toolkit.system_prompt
    assert "agent_computer.start()" in toolkit.tools[0].card.description


def test_reference_agent_attributes_input_activity_to_the_shared_desktop():
    from computer_use_agent.activity import DesktopPause
    from computer_use_agent.toolkit import _gui_disturbance_cost

    impact = {"attempts": [{"actual": {"foreground_changed": "yes"}}]}
    b = {"desktop": "agent_computer", "status": "dispatched", "intent": "key", "impact": impact}
    a = {**b, "desktop": "computer"}
    tracker = DesktopPause(None)
    tracker.record_input(1.0, 2.0, {"receipts": [b]})
    assert tracker._last_input is None and _gui_disturbance_cost([b]) is None
    tracker.record_input(3.0, 4.0, {"receipts": [a, b]})
    assert tracker._last_input == (3.0, 4.0) and _gui_disturbance_cost([a, b]) == 0.001


def test_reference_agent_passes_managed_session_environment_to_its_worker(tmp_path, monkeypatch):
    import os
    import sys

    from computer_use_agent.config import McpConfig
    from computer_use_agent.connection import McpConnection

    keys = ("COMPUTER_USE_DESKTOP_CONNECTOR",)
    values = [str(tmp_path / "fixture connector")]
    for key, value in zip(keys, values):
        monkeypatch.setenv(key, value)
    config = AgentConfig(
        agent_account="cua-agent",
        mcp=McpConfig(command=sys.executable, args=("-m", "computer_use_mcp"), env={
            "PYTHONPATH": os.environ.get("PYTHONPATH", ""), "COMPUTER_USE_LOG_DIR": str(tmp_path),
        }),
    )

    async def run():
        connection = McpConnection(config.mcp_config())
        try:
            result = await connection.call("computer_use", {
                "code": f"import os, json\nprint(json.dumps([os.getenv(k) for k in {keys!r}]))"
            })
            assert not result.isError and json.loads(result.content[0].text) == values
        finally:
            await connection.close()

    asyncio.run(run())


def test_agent_desktop_failure_leaves_shared_handle_usable(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(agent_account="cua-agent")
        try:
            result = await session.execute("agent_computer.list_apps()")
            assert result["isError"]
            failure = result["_meta"]["computer-use"]["failure"]
            assert (failure["desktop"], failure["code"]) == ("agent_computer", "desktop_unavailable")
            assert result["_meta"]["computer-use"]["progress"]["failure"]["desktop"] == "agent_computer"
            assert "[agent_computer]" in result["content"][-1]["text"]
            preflight = await session.execute(
                "from unittest.mock import AsyncMock\n"
                "from computer_use.native import isolated_screen_sharing\n"
                "isolated_screen_sharing.ensure = AsyncMock(side_effect=ValueError('unknown account'))\n"
                "agent_computer.start()"
            )
            assert preflight["content"][-1]["text"] == "[agent_computer] ValueError: unknown account"
            result = await session.execute("print(type(computer).__name__)")
            assert result["content"][0]["text"] == "Computer"
        finally:
            await session.close()

    asyncio.run(run())


def synthetic_desktop_outputs():
    """Create equal pixels and window numbers on two sources without dispatching input."""
    from io import BytesIO

    from computer_use.client.execution import current_operation_controller
    from computer_use.client.images import register_image
    from computer_use.identity import Record
    from computer_use.interaction.read.presentation.document import DisplayDocument
    from computer_use.protocol.png import PNG
    from computer_use.session.events import action_completed, observation_completed
    from computer_use.session.observation import lazy_observation
    from PIL import Image

    data = BytesIO()
    Image.new("RGB", (2, 2), "blue").save(data, format="PNG")
    for isolated in (False, True):
        source = Record(isolated_desktop=isolated)
        token = current_operation_controller.set(source)
        try:
            png = PNG(data.getvalue())
            register_image(png, {"kind": "desktop", "coordinateScope": ("desktop", "fixture")})
            document = DisplayDocument.join(("Editor",))
            state = lazy_observation(document, png)
            observation_completed(
                {
                    "source": source, "scope": "desktop", "view": "both", "state": state,
                    "document": document, "refs": {}, "full": True, "publicApi": True,
                }
            )
            action_completed({"target": "Editor", "status": "dispatched", "detail": "Sent", "intent": "click"})
        finally:
            current_operation_controller.reset(token)


def test_both_desktops_keep_their_output_labels_and_image_coordinate_instructions(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(agent_account="cua-agent")
        try:
            code = f"import runpy\nrunpy.run_path({__file__!r})['synthetic_desktop_outputs']()"
            result = await session.execute(code)
            assert not result.get("isError"), result
            images = [block["_meta"]["computer-use"] for block in result["content"] if block["type"] == "image"]
            texts = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
            assert [image["desktop"] for image in images] == ["computer", "agent_computer"]
            assert [image["observationScope"] for image in images] == ["computer/desktop", "agent_computer/desktop"]
            assert "p = computer.point((x, y))" in texts
            assert "p = agent_computer.point((x, y))" in texts
            assert "[computer] Editor" in texts and "[agent_computer] Editor" in texts
            receipts = result["_meta"]["computer-use"]["receipts"]
            assert [receipt["desktop"] for receipt in receipts] == ["computer", "agent_computer"]
        finally:
            await session.close()

    asyncio.run(run())


def test_preview_drops_shared_frame_at_desktop_handoff():
    stream = PreviewStream(lambda _: None)
    stream.select("shared-window", application=True, desktop="computer")
    stream.image = "old shared frame"
    stream.select("shared-window", application=True, desktop="agent_computer")
    assert stream.image is None


def test_foreground_input_preview_switches_to_its_own_desktop():
    from types import SimpleNamespace

    from computer_use.native.contracts import GlobalTarget
    from computer_use.native.preview import follow_input_preview
    from computer_use_mcp.preview.targets import PreviewTargets

    changes = []
    viewer = PreviewTargets(lambda token, _: changes.append(token))
    a, b = (
        SimpleNamespace(
            preview_targets=viewer, configure_preview=lambda _: None,
            isolated_desktop=isolated, capabilities=("nativeWindowPreviewV1",),
        )
        for isolated in (False, True)
    )
    viewer.select(a, "same-surface")
    binding = {"isolatedTarget": {"target": {"surface": "same-surface"}}}
    target = GlobalTarget("B")
    follow_input_preview(b, target, target, {"parameters": binding})
    assert viewer.connection is b and viewer.surface == "same-surface"
    assert changes[-1] != changes[0]
    target = GlobalTarget("A")
    follow_input_preview(a, target, target, {"parameters": {"key": "Return"}})
    assert viewer.connection is None and changes[-1] is None


def test_public_isolated_calls_reach_only_fixture_driver_and_label_mcp_receipts(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    fixture = Path(__file__).resolve().parents[2] / "fixtures" / "global_input_driver.py"
    wire = tmp_path / "isolated.jsonl"

    async def run():
        session = ExecutionSession(agent_account="cua-agent")
        try:
            result = await session.execute(
                "import sys\n"
                "from unittest.mock import AsyncMock\n"
                "from computer_use.native import isolated_endpoint, isolated_screen_sharing\n"
                "isolated_screen_sharing.ensure = AsyncMock(return_value=None)\n"
                "isolated_screen_sharing.stop = AsyncMock()\n"
                f"args = [{str(fixture)!r}, {str(wire)!r}, '--isolated', '{{\"uid\": 502, \"securitySession\": 55}}']\n"
                "isolated_endpoint.current_login = lambda uid: 55\n"
                "isolated_endpoint.driver_for = AsyncMock(return_value="
                "{'command': sys.executable, 'args': args, 'isolatedUID': 502, 'isolatedSession': 55})\n"
                "agent_computer.start()\n"
                "agent_computer.read(view='tree')\n"
                "app = agent_computer.app('Stage Zero Fixture')\n"
                "app.read()\n"
                "app.element('Fixture field').click()"
            )
            assert not result.get("isError"), result
            text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
            assert "agent_computer.app(" in text
            assert "[agent_computer] Action" in text
            [receipt] = result["_meta"]["computer-use"]["receipts"]
            assert receipt["desktop"] == "agent_computer"
            events = [json.loads(line) for line in wire.read_text().splitlines()]
            commands = [params["command"]["kind"] for method, params in events if method == "execute"]
            assert commands == ["global_input"]
            stopped = await session.execute(
                "snap = app.read(view='tree', full=True)\nagent_computer.stop()\nprint(type(computer).__name__)"
            )
            assert not stopped.get("isError"), stopped
            text = "\n".join(block["text"] for block in stopped["content"] if block["type"] == "text")
            assert "[agent_computer] Historical observation." in text and "Fixture field" in text
            assert "Computer" in text.splitlines()
        finally:
            await session.close()

    asyncio.run(run())


def interleaved_observations():
    """Deterministically interleave three SDK callback contexts without OS input."""
    import contextvars
    from io import BytesIO

    from computer_use.client.execution import current_operation_controller
    from computer_use.client.images import register_image
    from computer_use.identity import Record
    from computer_use.interaction.read.presentation.document import DisplayDocument
    from computer_use.protocol.png import PNG
    from computer_use.session.events import (
        action_completed,
        observation_completed,
        observations_before_write,
        register_observation_delivery,
    )
    from computer_use.session.observation import lazy_observation
    from computer_use.session.operations import operation_budget
    from computer_use.session.results import action_result
    from PIL import Image

    async def contexts():
        source_a, source_b = (Record(isolated_desktop=isolated, live=True, delivered=[]) for isolated in (False, True))
        entries = []
        for source in (source_a, source_b, source_b):
            token = current_operation_controller.set(source)
            try:
                with operation_budget():
                    entries.append((source, contextvars.copy_context()))
            finally:
                current_operation_controller.reset(token)
        return entries

    def capture(source, name, color):
        buf = BytesIO()
        Image.new("RGB", (2, 2), color).save(buf, format="PNG")
        png = PNG(buf.getvalue())
        register_image(png, {
            "kind": "desktop", "coordinateScope": ("desktop", "fixture"), "current": lambda: source.live,
        })
        document = DisplayDocument.join((name,))
        state = lazy_observation(document, png)
        register_observation_delivery(state, lambda: source.delivered.append(name))
        observation_completed({
            "source": source, "scope": "desktop", "view": "both", "state": state,
            "document": document, "refs": {}, "full": True, "publicApi": True,
        })
        return state

    results = []
    entries = asyncio.run(contexts())
    for source, context in entries:
        context.run(observations_before_write, source)
    for (source, context), status in zip(entries, ("dispatched", "verified", "dispatched")):
        receipt = {"target": "Window 0", "status": status, "intent": "click", "detail": "Sent."}
        context.run(action_completed, receipt)
        results.append(context.run(action_result, receipt))
    facts = (("Shared", "red"), ("Private one", "blue"), ("Private two", "blue"))
    states = [context.run(capture, source, *fact) for (source, context), fact in zip(entries, facts)]
    return results, states, entries[1][0]


def test_interleaved_operations_and_retained_receipts_keep_their_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(agent_account="fixture")
        try:
            setup = f"import runpy\nproduce=runpy.run_path({__file__!r})['interleaved_observations']\n"
            result = await session.execute(setup + "receipts, states, b = produce()\nprint_image(states[-1].screenshot)")
            assert not result.get("isError"), result
            images = [block["_meta"]["computer-use"] for block in result["content"] if block["type"] == "image"]
            assert [(image["desktop"], image.get("capturedAfterAction")) for image in images] == [
                ("computer", 1), ("agent_computer", 2), ("agent_computer", 3)
            ]
            output = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
            receipts = [line for line in output.splitlines() if " / click." in line]
            assert "same as action #1" not in receipts[1] and "same as action #2" in receipts[2]
            again = await session.execute("print(*receipts, sep='\\n')")
            text = again["content"][0]["text"]
            assert text.count("[agent_computer] Earlier action") == 2
            assert text.count("[computer] Earlier action") == 1
        finally:
            await session.close()

    asyncio.run(run())


def test_retiring_b_preserves_captured_evidence_without_restoring_input_authority(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(agent_account="fixture")
        try:
            code = (
                f"import runpy\nproduce=runpy.run_path({__file__!r})['interleaved_observations']\n"
                "from computer_use.session.events import observations_invalidated\n"
                "receipts, states, b = produce()\nprint(states[-1])\nb.live=False\nobservations_invalidated(b)"
            )
            result = await session.execute(code)
            assert not result.get("isError"), result
            text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
            assert "Private one" in text and "Private two" in text and "Historical observation" in text
            images = [block["_meta"]["computer-use"] for block in result["content"] if block["type"] == "image"]
            assert [image["desktop"] for image in images] == ["computer", "agent_computer", "agent_computer"]
            assert "computer.point(" in images[0]["caption"]
            assert all(".point(" not in image["caption"] for image in images[1:])
            retained = await session.execute("print(states[-1])\nprint(states[-1].read_details())\nprint(b.delivered)")
            text = "\n".join(block["text"] for block in retained["content"])
            assert "[agent_computer] Retained observation" in text
            assert "[agent_computer] Captured details (same observation):\nPrivate two" in text
            assert text.endswith("[]")
        finally:
            await session.close()

    asyncio.run(run())


def test_desktop_read_clears_other_desktops_preview():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from computer_use.interaction.agent.pipeline import AgentDispatch
    from computer_use.interaction.agent.requests import ObserveDesktop
    from computer_use_mcp.preview.targets import PreviewTargets

    stream = PreviewStream(lambda _: None)
    viewer = PreviewTargets(lambda token, app: stream.select(token, app, desktop="computer" if token else None))
    a, b = (
        SimpleNamespace(preview_targets=viewer, configure_preview=lambda _: None, isolated_desktop=isolated)
        for isolated in (False, True)
    )
    viewer.select(a, "shared-window")
    stream.image = "A frame"
    api = SimpleNamespace(controller=SimpleNamespace(transport=b), read_desktop=AsyncMock(), write=None, lookup=None)
    asyncio.run(AgentDispatch(api)._arun(ObserveDesktop("tree", True), None))
    assert viewer.connection is None and stream.image is None
    viewer.select(b, "known-fixture-surface")
    assert viewer.token is None


async def send_remote_preview_frames():
    from types import SimpleNamespace

    from computer_use.native.preview import get_preview_handler
    from computer_use.session.events import observations_invalidated
    from computer_use.session.operations import current_operation_controller, operation

    frame = get_preview_handler()
    a, b = (SimpleNamespace(isolated_desktop=isolated) for isolated in (False, True))
    for source, name, select in ((a, "shared", True), (b, None, True), (a, "late shared", False), (b, "B", False)):
        token = current_operation_controller.set(source)
        try:
            if select:
                await operation(lambda: asyncio.sleep(0))
            if name:
                frame({"kind": "frame", "name": name, "png": None})
            await asyncio.sleep(0)
        finally:
            current_operation_controller.reset(token)
    observations_invalidated(b)
    token = current_operation_controller.set(b)
    try:
        frame({"kind": "frame", "name": "retired B", "png": None})
    finally:
        current_operation_controller.reset(token)
    await asyncio.sleep(0)


def test_remote_preview_consumer_drops_old_producer_after_b_read_and_stop(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        events = []
        session = ExecutionSession(agent_account="fixture", on_preview=events.append)
        try:
            result = await session.execute(
                "import runpy\nfrom computer_use.client.execution import session_executor\n"
                f"frames=runpy.run_path({__file__!r})['send_remote_preview_frames']\n"
                "session_executor().run(frames)"
            )
            assert not result.get("isError"), result
            assert [(event["kind"], event.get("name")) for event in events] == [
                ("frame", "[computer] shared"), ("reset", None), ("frame", "[agent_computer] B"), ("reset", None),
            ]
        finally:
            await session.close()

    asyncio.run(run())
