# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Idle held input is retired on cancellation without admitting another write."""

import asyncio
import threading
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from computer_use.client.computer import computer_for_controller
from computer_use.client.execution import ExecutionCancellation, SessionExecutor, execution_scope
from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.session import images, operations
from computer_use_mcp.runtime import Runtime

from regression.test_held_drag import Recording


class HeldTransport:
    """Model the existing driver's synchronous up and asynchronous shutdown."""

    def __init__(self):
        self.session_identity = (0, "held-session")
        self.close_calls = 0
        self.closed = asyncio.Event()
        self.settled = asyncio.Event()

    def close(self):
        self.close_calls += 1
        self.session_identity = None
        self.closed.set()

    async def wait_closed(self):
        await self.settled.wait()

    @contextmanager
    def retain_session(self, identity):
        assert identity == self.session_identity
        yield


@pytest.fixture(autouse=True)
def reset_host_hooks(monkeypatch):
    monkeypatch.setattr(operations, "_guard", None)
    monkeypatch.setattr(images, "_delivery_required", images.image_delivery_required())
    yield
    for setter in (
        set_action_handler, set_diagnostic_handler, set_execution_guard,
        set_observation_handler, set_preview_handler, set_text_page_handler,
    ):
        setter(None)


def test_idle_public_hold_cancellation_waits_for_shutdown_and_denies_release_dispatch():
    async def scenario():
        executor = SessionExecutor(loop=asyncio.get_running_loop())
        cancellation = ExecutionCancellation()
        controller = Recording()
        controller.transport = transport = HeldTransport()
        with execution_scope(executor, cancellation):
            computer = computer_for_controller(controller)
            gesture = await asyncio.to_thread(computer.begin_drag, (20, 30))
            cancellation.cancel()
            cancellation.cancel()
            await asyncio.wait_for(transport.closed.wait(), 1)
            with pytest.raises(asyncio.CancelledError):
                await asyncio.to_thread(gesture.release)
        draining = asyncio.create_task(executor.drain(cancellation))
        await asyncio.sleep(0)
        draining.cancel()
        await asyncio.sleep(0)
        draining.cancel()
        await asyncio.sleep(0)
        assert not draining.done()
        transport.settled.set()
        await asyncio.wait_for(draining, 1)
        assert transport.close_calls == 1
        assert [request.intent.kind for request in controller.actions] == ["drag_begin"]
        assert not getattr(controller, "_sdk_closed", False)
        await executor.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("released", [False, True])
def test_cancellation_does_not_close_replacement_or_already_released_session(released):
    async def scenario():
        executor = SessionExecutor(loop=asyncio.get_running_loop())
        cancellation = ExecutionCancellation()
        controller = Recording()
        controller.transport = transport = HeldTransport()
        transport.settled.set()
        with execution_scope(executor, cancellation):
            computer = computer_for_controller(controller)
            gesture = await asyncio.to_thread(computer.begin_drag, (20, 30))
            if released:
                await asyncio.to_thread(gesture.release)
            else:
                transport.session_identity = (1, "replacement-session")
            cancellation.cancel()
        await executor.drain(cancellation)
        assert transport.close_calls == 0
        await executor.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("cross_call", [False, True])
def test_mcp_cancellation_between_sdk_calls_releases_before_publishing(cross_call):
    async def scenario():
        controller = Recording()
        controller.transport = transport = HeldTransport()
        runtime = Runtime(lambda _event: None, computer_factory=lambda: computer_for_controller(controller))
        started = threading.Event()
        runtime.task_namespace["started"] = started
        cancellation = ExecutionCancellation()
        prefix = "with computer.begin_drag((20, 30)):\n    started.set()\n    while True:\n        pass"
        if cross_call:
            first = await runtime.execute({"executionId": 1, "code": "gesture = computer.begin_drag((20, 30))"})
            assert not first.get("isError"), first
            assert transport.close_calls == 0
            prefix = "started.set()\nwhile True:\n    pass"
        active = asyncio.create_task(runtime.execute(
            {"executionId": 2, "code": prefix}, cancellation=cancellation,
        ))
        assert await asyncio.to_thread(started.wait, 1)
        cancellation.cancel()
        await asyncio.wait_for(transport.closed.wait(), 1)
        await asyncio.sleep(0)
        assert not active.done(), "MCP published before owned-input cleanup settled"
        transport.settled.set()
        result = await asyncio.wait_for(active, 1)
        assert result.get("isError"), result
        assert transport.close_calls == 1
        assert [request.intent.kind for request in controller.actions] == ["drag_begin"]
        await runtime.close()

    asyncio.run(scenario())


def test_successful_mcp_calls_keep_hold_until_explicit_release():
    async def scenario():
        controller = Recording()
        controller.transport = transport = HeldTransport()
        transport.settled.set()
        runtime = Runtime(lambda _event: None, computer_factory=lambda: computer_for_controller(controller))
        for index, code in enumerate((
            "gesture = computer.begin_drag((20, 30))",
            "gesture.move_to((80, 30))",
            "gesture.release()",
        )):
            result = await runtime.execute({"executionId": index, "code": code})
            assert not result.get("isError"), result
            assert transport.close_calls == 0
        assert [request.intent.kind for request in controller.actions] == ["drag_begin", "drag_move", "drag_end"]
        await runtime.close()

    asyncio.run(scenario())


def test_public_close_releases_hold_before_retaining_host_activity():
    async def scenario():
        executor = SessionExecutor(loop=asyncio.get_running_loop())
        controller = Recording()
        controller.transport = transport = HeldTransport()
        controller.port = SimpleNamespace(activity_scopes=("host-activity",))
        transport.settled.set()
        with execution_scope(executor):
            computer = computer_for_controller(controller)
            await asyncio.to_thread(computer.begin_drag, (20, 30))
            await asyncio.to_thread(computer.close)
        assert [request.intent.kind for request in controller.actions] == ["drag_begin", "drag_end"]
        assert transport.close_calls == 0
        assert controller.port.activity_scopes == ("host-activity",)
        assert id(controller) in executor._resources
        assert id(controller) not in executor._held_drags
        assert controller._sdk_closed
        await executor.aclose()

    asyncio.run(scenario())
