# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A delayed failure during input preparation must stop the pending native send."""

import asyncio
from contextlib import asynccontextmanager, nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from compat_application_fixtures import setup
from computer_use.interaction.write.model import NativeInvocation
from computer_use.interaction.write.progress import WriteRunState
from computer_use.interaction.write.routes.native_unit.dispatch import before_native_send, send_native_unit
from computer_use.native.contracts import Dispatch, GlobalTarget, OpenedOperation, StepResult
from computer_use.session.events import input_check
from computer_use.session.observation import CapturedTextDocument, lazy_observation
from computer_use.session.observation_data import retain_observation_data
from unit_tests.test_write_execution_boundaries import port, scenario

from computer_use_agent import AgentConfig
from computer_use_agent.ordinary import DeepCommandAgent
from computer_use_agent.ordinary_stream import Decision


def _run(commands, **options):
    async def stream(**_kwargs):
        yield SimpleNamespace(content=commands)

    async def run():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), **options) as agent:
            decision = Decision(agent)
            await decision.run([])
        return decision

    return asyncio.run(run())


def test_previous_failure_during_foreground_preparation_stops_the_pending_input():
    posted = []
    checks = []

    @asynccontextmanager
    async def operation(target, _remaining, *, intent):
        if intent.parameters["key"] == "Right":
            checks[0]("failed", "first failure")
        yield OpenedOperation("operation", target)

    async def post(_token, target, intent, _timeout):
        posted.append(intent.parameters["key"])
        checks.append(input_check())
        return StepResult(target, Dispatch.DISPATCHED, "posted")

    def application(_name):
        controller, app = setup()
        controller.input_mode = "foreground"
        controller.transport.capabilities = (
            "nativeGlobalInputIntentsV1",
            "nativeForegroundInputV1",
            "nativeGlobalInput:key",
        )
        controller.transport.retain_session = lambda _: nullcontext()
        controller.reader.directory.scoped_surfaces = AsyncMock(return_value=app._instance.directory)
        controller.port.connect = AsyncMock(return_value=GlobalTarget("session"))
        controller.port.calls.operation = operation
        controller.port.execute_global = post
        state = lazy_observation(CapturedTextDocument("editor"))
        retain_observation_data(state, (), (), directory=app._instance.directory)
        controller.interfaces.read = AsyncMock(return_value=state)
        return app

    computer = Mock()
    computer.app.side_effect = application
    decision = _run(
        "key{Home}|key{Right}|key{End}",
        config=AgentConfig(input_mode="foreground"),
        computer=computer,
        app="Editor",
        window=0,
        view="tree",
    )
    assert posted == ["Home"], decision.receipts
    assert (decision.failed_index, decision.error) == (1, "first failure")
    assert [row["op"] for row in decision.receipts if row["ok"]] == ["key", "observe"]


def test_failure_during_directed_revalidation_stops_native_send_before_recording_an_attempt():
    native, state = port(), WriteRunState()
    checks = []

    async def revalidate():
        checks[0]("failed", "first failure")

    def execute(_step):
        if not checks:
            checks.append(input_check())
        else:
            with before_native_send(revalidate):
                asyncio.run(send_native_unit(NativeInvocation(scenario(), 1000), native, state))
        return {"status": "dispatched"}

    device = Mock()
    device.execute.side_effect = execute
    decision = _run("key{Home}|key{super+s}", config=AgentConfig(), executor=device)
    native.execute.assert_not_awaited()
    assert not state.steps
    assert (decision.failed_index, decision.error) == (1, "first failure")
