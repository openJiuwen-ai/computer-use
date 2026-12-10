# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Ordinary Python SDK calls publish drag facts through the generic MCP worker."""

import asyncio
import base64
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from computer_use.client.computer import computer_for_controller
from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.client.images import register_image
from computer_use.diagnostics import local_failure
from computer_use.interaction.agent.requests import ObserveUI
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.requests import ComputerInput
from computer_use.protocol.png import PNG as ImagePNG
from computer_use.session import events, images
from computer_use.session.observation import lazy_observation
from computer_use.session.results import result_receipt
from computer_use_mcp.runtime import Runtime
from computer_use_mcp.server import ComputerUseServer
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.server.lowlevel.server import request_ctx
from mcp.shared.context import RequestContext

from regression.test_drag_feedback import FeedbackController, inputs

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAE0lEQVR4nGP8//8/AwMDEwMYAAAkBgMBXaJOiAAAAABJRU5ErkJggg=="
)


class PublishedController(FeedbackController):
    async def run(self, request):
        result = await super().run(request)
        if isinstance(request, ComputerInput):
            events.action_completed(result_receipt(result))
        elif isinstance(request, ObserveUI):
            document = DisplayDocument.join(("Fresh image after movement",))
            png = ImagePNG(self.screenshot) if self.screenshot is not None else None
            if png is not None:
                register_image(png, {"kind": "window", "selector": "Editor", "windows": [7]})
            result = lazy_observation(document, png)
            events.explicit_observation_completed({
                "source": self, "scope": "window", "view": "image", "state": result,
                "document": document, "refs": {}, "full": False, "publicApi": True,
            })
        return result


@pytest.fixture(autouse=True)
def clean_hooks(monkeypatch):
    monkeypatch.setattr(images, "_delivery_required", images.image_delivery_required())
    yield
    for setter in (set_action_handler, set_diagnostic_handler, set_execution_guard,
                   set_observation_handler, set_preview_handler, set_text_page_handler):
        setter(None)


def records(result):
    return [json.loads(line.removeprefix("Drag feedback: "))
            for block in result["content"] if block["type"] == "text"
            for line in block["text"].splitlines() if line.startswith("Drag feedback: ")]


def text(result):
    return "\n".join(block["text"] for block in result["content"] if block["type"] == "text")


async def setup():
    controller = PublishedController()
    controller.screenshot = PNG
    runtime = Runtime(lambda _event: None, computer_factory=lambda: computer_for_controller(controller))
    result = await runtime.execute({"executionId": 1, "code":
        "app = computer.app('Editor')\ng = computer.begin_drag((10, 20))"})
    assert not result.get("isError"), result
    return runtime, controller


@pytest.mark.parametrize("code", [
    "feedback = g.move_and_observe((50, 60), app=app)",
    "g.move_and_observe((50, 60), app=app)",
    "def move():\n    return g.move_and_observe((50, 60), app=app)\nitems = [move()]",
    "feedback = g.move_and_observe((50, 60), app=app)\nprint(feedback)\nprint(feedback)",
])
def test_assigned_nested_and_explicit_results_publish_once(code):
    async def scenario():
        runtime, controller = await setup()
        try:
            result = await runtime.execute({"executionId": 2, "code": code})
            assert not result.get("isError"), result
            feedback = records(result)
            assert len(feedback) == 1, result
            assert feedback[0]["gesture"]["remainingMs"] == 19900
            assert len([block for block in result["content"] if block["type"] == "image"]) == 1
            assert len(result["_meta"]["computer-use"]["receipts"]) == 1
            assert inputs(controller) == ["drag_begin", "drag_move"]
        finally:
            await runtime.close()
    asyncio.run(scenario())


def test_partial_failure_keeps_move_and_original_error_in_generic_result():
    async def scenario():
        runtime, controller = await setup()
        controller.read_failure = local_failure("capture permission revoked", "permission_required")
        try:
            result = await runtime.execute({"executionId": 2, "code":
                "g.move_and_observe((50, 60), app=app)\nprint('UNREACHED')"})
            assert result.get("isError"), result
            feedback = records(result)
            assert len(feedback) == 1, result
            assert feedback[0]["action_status"] == "dispatched"
            assert feedback[0]["observation_error"]["code"] == "permission_required"
            assert feedback[0]["observation_error"]["effect"] == "possible"
            assert "capture permission revoked" in text(result)
            assert "Effect: possible" in text(result) and "Effect: none" not in text(result)
            assert "UNREACHED" not in text(result)
            assert inputs(controller) == ["drag_begin", "drag_move"]
        finally:
            await runtime.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("caught", [False, True])
def test_state_failure_retains_image_and_is_never_retried(caught):
    async def scenario():
        runtime, controller = await setup()
        controller.transport.failure = local_failure("native state unavailable", "stale_target")
        code = "g.move_and_observe((50, 60), app=app)"
        if caught:
            code = "try:\n    " + code + "\nexcept Exception as error:\n    print(error.drag_feedback)\n    print(error)"
        try:
            result = await runtime.execute({"executionId": 2, "code": code})
            assert bool(result.get("isError")) is not caught, result
            feedback = records(result)
            assert len(feedback) == 1
            assert feedback[0]["gesture"] is None
            assert feedback[0]["state_error"]["code"] == "stale_target"
            assert feedback[0]["action_status"] == "dispatched"
            assert len([b for b in result["content"] if b["type"] == "image"]) == 1
            assert len(controller.transport.queries) == 1
            assert inputs(controller) == ["drag_begin", "drag_move"]
        finally:
            await runtime.close()
    asyncio.run(scenario())


def test_missing_image_is_partial_feedback_not_an_extra_move():
    async def scenario():
        runtime, controller = await setup()
        controller.screenshot = None
        try:
            result = await runtime.execute({"executionId": 2, "code": "g.move_and_observe((50, 60), app=app)"})
            assert not result.get("isError"), result
            feedback = records(result)[0]
            assert feedback["observation"]["image_capture"] == "unavailable"
            assert feedback["observation_error"]["code"] == "observation_incomplete"
            assert feedback["gesture"]["state"] == "holding"
            assert inputs(controller) == ["drag_begin", "drag_move"]
        finally:
            await runtime.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("code", [
    "g.move_and_observe((50, 60), app=object())", "g.move_and_observe((50, 60), app=app, window=-1)",
    "this is invalid Python !!!",
])
def test_not_started_code_or_invalid_scope_does_not_invent_feedback(code):
    async def scenario():
        runtime, controller = await setup()
        try:
            result = await runtime.execute({"executionId": 2, "code": code})
            assert result.get("isError") and records(result) == []
            assert controller.transport.queries == []
            assert inputs(controller) == ["drag_begin"]
        finally:
            await runtime.close()
    asyncio.run(scenario())


def test_multiple_results_keep_order_and_ordinary_python_still_releases():
    async def scenario():
        runtime, controller = await setup()
        try:
            result = await runtime.execute({"executionId": 2, "code":
                "first = g.move_and_observe((50, 60), app=app)\n"
                "second = g.move_and_observe((55, 60), app=app)\nprint(first)\nprint(second)\ng.release()"})
            assert not result.get("isError"), result
            feedback = records(result)
            assert len(feedback) == 2
            assert [r["action_number"] for r in feedback] == [1, 2]
            assert len([b for b in result["content"] if b["type"] == "image"]) == 2
            assert inputs(controller) == ["drag_begin", "drag_move", "drag_move", "drag_end"]
            assert len(controller.transport.queries) == 2
            shown = text(result)
            assert shown.index('"action_number": 1') < shown.index('"action_number": 2') < shown.rindex("drag_end")
            historical = await runtime.execute({"executionId": 3, "code": "print(first)"})
            assert len(records(historical)) == 1
            assert "native sample" in text(historical)
            assert not any(b["type"] == "image" for b in historical["content"])
            assert len(controller.transport.queries) == 2
        finally:
            await runtime.close()
    asyncio.run(scenario())


def test_bare_and_printed_status_are_visible_without_duplicate_query_or_image():
    async def scenario():
        runtime, controller = await setup()
        try:
            result = await runtime.execute({"executionId": 2, "code": "state = g.status()\nprint(state)"})
            assert not result.get("isError"), result
            assert len(records(result)) == 1
            assert records(result)[0]["kind"] == "status"
            assert len(controller.transport.queries) == 1
            assert inputs(controller) == ["drag_begin"]
            assert not any(b["type"] == "image" for b in result["content"])
        finally:
            await runtime.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("expression,state_expression,expected_inputs", [
    ("g.status()", "sample", ["drag_begin"]),
    ("g.move_and_observe((50, 60), app=app)", "sample.gesture", ["drag_begin", "drag_move"]),
])
def test_script_coordinate_calculation_cannot_change_published_native_sample(
    expression, state_expression, expected_inputs,
):
    async def scenario():
        runtime, controller = await setup()
        try:
            result = await runtime.execute({"executionId": 2, "code":
                f"sample = {expression}\n{state_expression}['position']['x'] += 42\nprint(sample)"})
            assert not result.get("isError"), result
            published = records(result)
            assert len(published) == 1
            assert published[0]["gesture"]["position"] == {"x": 50, "y": 60}
            metadata = result["_meta"]["computer-use"]["dragResults"]
            assert metadata == published
            sample = runtime.task_namespace["sample"]
            mutable = sample if state_expression == "sample" else sample.gesture
            assert mutable["position"]["x"] == 92  # The public return value remains a normal mutable mapping.
            assert inputs(controller) == expected_inputs
            assert len(controller.transport.queries) == 1
        finally:
            await runtime.close()
    asyncio.run(scenario())


def test_cancel_during_read_publishes_move_without_another_query(monkeypatch):
    async def scenario():
        runtime, controller = await setup()
        reading = asyncio.Event()
        original = controller.run

        async def wait_for_cancellation(request):
            if isinstance(request, ObserveUI):
                reading.set()
                await asyncio.Future()
            return await original(request)

        monkeypatch.setattr(controller, "run", wait_for_cancellation)
        try:
            active = asyncio.create_task(runtime.execute({"executionId": 2, "code":
                "g.move_and_observe((50, 60), app=app)\nprint('UNREACHED')"}))
            await asyncio.wait_for(reading.wait(), 1)
            active.cancel()
            result = await asyncio.wait_for(active, 2)
            assert result.get("isError"), result
            feedback = records(result)
            assert len(feedback) == 1
            assert feedback[0]["action_status"] == "dispatched"
            assert feedback[0]["error"]["code"] == "CancelledError"
            assert feedback[0]["gesture"] is None
            assert controller.transport.queries == []
            assert inputs(controller) == ["drag_begin", "drag_move"]
            assert "UNREACHED" not in text(result)
            assert [x[0] for x in controller.transport.close_events] == ["close", "closed"]
        finally:
            await runtime.close()
    asyncio.run(scenario())


def test_image_publication_failure_does_not_claim_delivery_or_erase_move(monkeypatch):
    async def scenario():
        runtime, controller = await setup()

        def unavailable(_delivery, **_kwargs):
            raise RuntimeError("image omitted by output budget")

        monkeypatch.setattr(runtime, "emit_image", unavailable)
        try:
            result = await runtime.execute({"executionId": 2, "code": "g.move_and_observe((50, 60), app=app)"})
            assert result.get("isError"), result
            assert not any(b["type"] == "image" for b in result["content"])
            feedback = records(result)[0]
            assert feedback["observation"] == {"image_capture": "available"}
            assert feedback["action_status"] == "dispatched"
            assert "image omitted by output budget" in text(result)
            assert len(result["_meta"]["computer-use"]["receipts"]) == 1
            assert inputs(controller) == ["drag_begin", "drag_move"]
        finally:
            await runtime.close()
    asyncio.run(scenario())


def test_actual_stdio_generic_result_retains_image_and_partial_error(tmp_path):
    async def scenario():
        root = Path(__file__).resolve().parents[2]
        parameters = StdioServerParameters(
            command=sys.executable, args=["-m", "computer_use_mcp"], cwd=root,
            env={**os.environ, "COMPUTER_USE_LOG_DIR": str(tmp_path),
                 "PYTHONPATH": os.pathsep.join((os.environ.get("PYTHONPATH", ""), str(root / "tests")))},
        )
        async with (
            stdio_client(parameters) as (read, write),
            ClientSession(read, write, read_timeout_seconds=timedelta(seconds=25)) as client,
        ):
            await client.initialize()
            listed = await client.list_tools()
            assert {tool.name for tool in listed.tools} == {"computer_use", "computer_use_reset"}
            prepared = await client.call_tool("computer_use", {"code":
                "from regression.test_mcp_drag_publication import PublishedController, PNG\n"
                "from computer_use.client.computer import computer_for_controller\n"
                "from computer_use.diagnostics import local_failure\n"
                "controller = PublishedController()\ncontroller.screenshot = PNG\n"
                "computer = computer_for_controller(controller)\napp = computer.app('Editor')\n"
                "g = computer.begin_drag((10, 20))"})
            assert not prepared.isError, prepared
            result = await client.call_tool("computer_use", {"code":
                "feedback = g.move_and_observe((50, 60), app=app)\n"
                "feedback.gesture['position']['x'] += 42\nprint(feedback)"})
            assert not result.isError, result
            assert len([block for block in result.content if block.type == "image"]) == 1
            shown = "\n".join(block.text for block in result.content if block.type == "text")
            assert shown.count("Drag feedback: ") == 1 and '"remainingMs": 19900' in shown
            recorded = [json.loads(line.removeprefix("Drag feedback: ")) for line in shown.splitlines()
                        if line.startswith("Drag feedback: ")]
            assert recorded[0]["gesture"]["position"] == {"x": 50, "y": 60}
            assert result.meta["computer-use"]["dragResults"] == recorded
            partial = await client.call_tool("computer_use", {"code":
                "controller.transport.failure = local_failure('STATE SAMPLE FAILED', 'stale_target')\n"
                "g.move_and_observe((55, 60), app=app)\nprint('UNREACHED')"})
            assert partial.isError, partial
            assert len([block for block in partial.content if block.type == "image"]) == 1
            shown = "\n".join(block.text for block in partial.content if block.type == "text")
            assert shown.count("Drag feedback: ") == 1
            assert '"state_error"' in shown and "STATE SAMPLE FAILED" in shown and "UNREACHED" not in shown
            assert partial.meta["computer-use"]["dragResults"][0]["action_status"] == "dispatched"
            await client.call_tool("computer_use_reset", {})
    asyncio.run(scenario())


def test_failed_feedback_presentation_cannot_replace_original_operation_failure(monkeypatch):
    async def scenario():
        runtime, controller = await setup()
        controller.read_failure = local_failure("ORIGINAL capture failure", "permission_required")
        original = runtime.emit

        def fail_feedback(block, *args, **kwargs):
            if block.get("text", "").startswith("Drag feedback: "):
                raise RuntimeError("SECONDARY host presentation error")
            return original(block, *args, **kwargs)

        monkeypatch.setattr(runtime, "emit", fail_feedback)
        try:
            result = await runtime.execute({"executionId": 2, "code": "g.move_and_observe((50, 60), app=app)"})
            assert result.get("isError") and "ORIGINAL capture failure" in text(result)
            assert "SECONDARY host presentation error" not in text(result)
            assert result["_meta"]["computer-use"]["dragResults"][0]["action_status"] == "dispatched"
            assert len(controller.transport.queries) == 1
            assert inputs(controller) == ["drag_begin", "drag_move"]
        finally:
            await runtime.close()
    asyncio.run(scenario())


def test_only_generic_tool_executes_sdk_code_and_removed_tool_never_dispatches():
    async def scenario():
        runtime, controller = await setup()
        host = ComputerUseServer()
        calls = []

        async def execute(code, **_kwargs):
            calls.append(code)
            return await runtime.execute({"executionId": 2, "code": code})

        host.session = SimpleNamespace(execute=execute)
        token = request_ctx.set(RequestContext(
            request_id=1, meta=None, session=SimpleNamespace(client_params=None), lifespan_context=None,
        ))
        try:
            listed = await host.server.request_handlers[types.ListToolsRequest](types.ListToolsRequest())
            assert {t.name for t in listed.root.tools} == {"computer_use", "computer_use_reset"}
            assert "__computer_use_drag_step__" not in runtime.task_namespace
            handler = host.server.request_handlers[types.CallToolRequest]
            result = await handler(types.CallToolRequest(params=types.CallToolRequestParams(
                name="computer_use", arguments={"code": "g.move_and_observe((50, 60), app=app)"},
            )))
            assert not result.root.isError
            assert any(b.type == "image" for b in result.root.content)
            assert any(b.type == "text" and "remainingMs" in b.text for b in result.root.content)
            removed = await handler(types.CallToolRequest(params=types.CallToolRequestParams(
                name="computer_use_drag", arguments={"action": "release", "gesture_ref": "old"},
            )))
            assert removed.root.isError
            assert "Unknown tool" in removed.root.content[0].text
            assert len(calls) == 1
            assert inputs(controller) == ["drag_begin", "drag_move"]
        finally:
            request_ctx.reset(token)
            await runtime.close()
    asyncio.run(scenario())
