# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A desktop decision owns its delayed checks even after the next decision starts."""

import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.interaction.agent.observations import current_observations
from computer_use.session import events

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_trace import Trace
from computer_use_agent.ordinary import DeepCommandAgent
from computer_use_agent.ordinary_stream import Decision


def _agent(device, *outputs, trace=None):
    replies = iter(outputs)

    async def stream(**_kwargs):
        yield SimpleNamespace(content=next(replies))

    return DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device, trace=trace)


def test_one_observation_scope_per_decision_including_the_last_read():
    controller = Mock()
    queues = []

    def record(*_):
        queues.append(current_observations(controller))
        return {"status": "dispatched"}

    async def run():
        device = Mock()
        device.execute.side_effect = device.observe.side_effect = record
        async with _agent(device, "key{Home}|key{Right}|key{Right}|key{Right}|key{End}", "key{Home}") as agent:
            await Decision(agent).run([])
            await Decision(agent).run([])
        assert len(queues) == 8 and None not in queues
        assert len(set(queues[:6])) == len(set(queues[6:])) == 1
        assert queues[0] is not queues[6]

    asyncio.run(run())


def test_failed_check_stops_queued_suffix_without_losing_in_flight_dispatch():
    checks = []
    entered = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def execute(_step):
        checks.append(events.input_check())
        if len(checks) == 3:
            entered.set()
            try:
                assert release.wait(3)
            finally:
                finished.set()
        return {"status": "dispatched"}

    async def run():
        device = Mock()
        device.execute.side_effect = execute
        async with _agent(device, "click 1|click 2|click 3|click 4|click 5") as agent:
            decision = Decision(agent)
            future = asyncio.create_task(decision.run([]))
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                checks[1]("failed", "输入已被拒绝")
            finally:
                release.set()
            await asyncio.wait_for(future, 3)
        assert finished.is_set() and len(checks) == 3
        assert decision.failed_index == 2 and decision.error == "输入已被拒绝"
        assert [r["op"] for r in decision.receipts] == ["click"] * 3 + ["observe"]
        assert all(r["status"] == "dispatched" for r in decision.receipts[:3])
        device.observe.assert_called_once()

    asyncio.run(run())


def test_check_wakes_idle_consumer_and_stops_open_generation():
    started = threading.Event()
    closed = asyncio.Event()
    checks = []

    async def stream(**_kwargs):
        try:
            yield SimpleNamespace(content="click 1|")
            await asyncio.Event().wait()
        finally:
            closed.set()

    def execute(_step):
        checks.append(events.input_check())
        started.set()
        return {"status": "dispatched"}

    async def run():
        device = Mock()
        device.execute.side_effect = execute
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            decision = Decision(agent)
            future = asyncio.create_task(decision.run([]))
            assert await asyncio.to_thread(started.wait, 3)
            while not decision.receipts:
                await asyncio.sleep(0)
            checks[0]("failed", "明确失败")
            await asyncio.wait_for(future, 3)
        assert closed.is_set() and decision.failed_index == 1
        device.observe.assert_called_once()

    asyncio.run(run())


def test_late_failure_is_trace_only_and_unconfirmed_check_does_not_stop_input():
    checks = []
    trace = Trace(lambda _: None)
    trace.log = Mock()
    trace.reset(31)

    def execute(_step):
        checks.append(events.input_check())
        if len(checks) == 2:
            checks[0]("unconfirmed", "read timeout")
        if len(checks) == 3:
            checks[1]("failed", "too late")
        return {"status": "dispatched"}

    async def run():
        device = Mock()
        device.execute.side_effect = execute
        async with _agent(device, "click 1|click 2", "click 3|click 4", trace=trace) as agent:
            first = Decision(agent)
            await asyncio.wait_for(first.run([]), 3)
            trace.reset(32)
            second = Decision(agent)
            await asyncio.wait_for(second.run([]), 3)
        assert not first.error and not second.error and len(checks) == 4
        rows = [c.args[1] for c in trace.log.record.call_args_list if c.args[0] == "input_check"]
        late = next(row for row in rows if row["late"])
        assert (late["task"], late["round"], late["index"], late["detail"]) == (31, 1, 2, "too late")

    asyncio.run(run())


def test_explicit_scoped_read_replaces_unneeded_capture_and_final_read_is_shared():
    """Use the real SDK pipeline, including new scope resolution and deferred captures."""
    from contextlib import nullcontext
    from unittest.mock import AsyncMock

    from compat_application_fixtures import setup
    from computer_use.session.observation import CapturedTextDocument, lazy_observation
    from computer_use.session.observation_data import retain_observation_data

    reads = []
    trace = Trace(lambda _: None)
    trace.log = Mock()
    computer = Mock()

    def application(_name):
        controller, app = setup()
        controller.transport.retain_session = lambda _: nullcontext()
        controller.reader.directory.scoped_surfaces = AsyncMock(return_value=app._instance.directory)
        controller.reader.directory._query = AsyncMock(return_value=app._instance.directory)
        controller.engine.execute = AsyncMock(
            return_value={"status": "dispatched", "target": "field", "detail": "sent"}
        )

        async def read(*_args, **kwargs):
            reads.append((controller.engine.execute.await_count, kwargs.get("explicit_read", False)))
            view = lazy_observation(CapturedTextDocument("editor"))
            retain_observation_data(view, (), (), directory=app._instance.directory)
            return view

        controller.interfaces.read = read
        return app

    async def stream(**_kwargs):
        yield SimpleNamespace(content="read@w1|key@w1{Home}|read@w0|key@w0{Right}|key@w0{End}")

    async def run():
        computer.app.side_effect = application
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(),
            computer=computer,
            app="Editor",
            window=0,
            view="tree",
            trace=trace,
        ) as agent:
            decision = Decision(agent)
            await decision.run([])
        assert not decision.error and len(decision.actions) == 3
        assert reads == [(0, True), (1, True), (3, True)]
        checks = [c.args[1] for c in trace.log.record.call_args_list if c.args[0] == "input_check"]
        assert [(row["index"], row["state"]) for row in checks] == [
            (2, "superseded"),
            (4, "superseded"),
            (5, "observed"),
        ]

    asyncio.run(run())


def test_failure_during_final_read_keeps_all_dispatched_steps_and_does_not_read_twice():
    checks = []

    def execute(_step):
        checks.append(events.input_check())
        return {"status": "dispatched"}

    async def run():
        device = Mock()
        device.execute.side_effect = execute
        device.observe.side_effect = lambda: checks[1]("failed", "第二步失败")
        async with _agent(device, "click 1|click 2|click 3|click 4|click 5") as agent:
            decision = Decision(agent)
            await decision.run([])
        assert decision.failed_index == 2 and decision.error == "第二步失败"
        assert len(decision.actions) == 5 and len(decision.receipts) == 6
        device.observe.assert_called_once()

    asyncio.run(run())


@pytest.mark.parametrize("idle", [True, False])
def test_deferred_native_return_failure_reaches_waiting_host_once(idle):
    from computer_use.client.execution import session_executor
    from computer_use.diagnostics import local_failure
    from computer_use.session.operations import operation_budget

    controller = Mock()
    result = Mock()

    async def complete(_outcome, _primary):
        raise local_failure("foreground return failed", "execution_failed")

    async def register():
        with operation_budget():
            controller._executor = session_executor()
            queue = current_observations(controller)
            related = SimpleNamespace(
                changes=SimpleNamespace(
                    response=SimpleNamespace(release_at=0 if idle else float("inf"), presentation=True)
                )
            )
            queue.defer(SimpleNamespace(owner=object()), (1, "session"), {}, related, Mock())
            queue.protect(result, complete)

    def execute(_step):
        session_executor().run(register)
        return {"status": "dispatched"}

    async def stream(**_kwargs):
        yield SimpleNamespace(content="key{Home}|" if idle else "key{Home}")
        if idle:
            await asyncio.Event().wait()

    async def run():
        device = Mock()
        device.execute.side_effect = execute
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            decision = Decision(agent)
            await asyncio.wait_for(decision.run([]), 3)
        assert decision.failed_index == 1 and "foreground return failed" in decision.error
        assert decision.receipts[0]["status"] == "dispatched"
        result.seal_impact.assert_called_once()
        device.observe.assert_called_once()

    asyncio.run(run())


def test_failure_stops_stream_before_waiting_for_in_flight_release():
    checks = []
    released = threading.Event()
    started = threading.Event()
    closed = asyncio.Event()

    async def stream(**_kwargs):
        try:
            yield SimpleNamespace(content="click 1|click 2|click 3|")
            await asyncio.Event().wait()
        finally:
            closed.set()

    def execute(_step):
        checks.append(events.input_check())
        if len(checks) == 2:
            started.set()
            assert released.wait(3)
        return {"status": "dispatched"}

    async def run():
        device = Mock()
        device.execute.side_effect = execute
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            decision = Decision(agent)
            future = asyncio.create_task(decision.run([]))
            try:
                assert await asyncio.to_thread(started.wait, 3)
                checks[0]("failed")
                await asyncio.wait_for(closed.wait(), 1)
                assert not future.done()
            finally:
                released.set()
                await asyncio.wait_for(future, 3)
        assert decision.failed_index == 1 and decision.error and len(checks) == 2
        assert [r["status"] for r in decision.receipts] == ["dispatched", "dispatched", "observed"]

    asyncio.run(run())
