# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A background keyboard contract can prepare its own original control."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.pipeline import WritePipeline
from computer_use.native.contracts import (
    Binding,
    Channel,
    Cleanup,
    Confirmation,
    Dispatch,
    Facts,
    HostPolicy,
    Intent,
    Knowledge,
    OpenedOperation,
    Primitive,
    StepResult,
)
from computer_use.native.lifecycle import CallLifecycle


@pytest.mark.parametrize(("kind", "lost"), [("focus", False), ("key", False), ("key", True)])
def test_original_combo_prepares_without_reading_unavailable_children(kind, lost):
    target = Binding("session", "instance", "window", "surface", "combo")
    intent = Intent(kind, {"key": "Down"} if kind == "key" else {})
    steps = []

    async def inspect(_operation, binding, _timeout, **scope):
        assert binding == target and "actuator" not in scope
        unit = Primitive(
            "combo", "key_sequence" if kind == "key" else "prepare_receiver", Channel.KEYBOARD,
            Knowledge.YES, readiness=Knowledge.YES if steps else Knowledge.NO,
            pending=() if steps else ("receiver",), preparation_options=("background",), global_input=Knowledge.NO,
        )
        identity = Knowledge.NO if lost and steps else Knowledge.YES
        return Facts(binding, "current", "Combination box", identity, Knowledge.YES, Knowledge.YES, (), (unit,),
                     platform="macos", native_role="AXComboBox")

    async def execute(_operation, _seq, command, _timeout):
        assert command.target == target and not command.foreground and command.receiver is None
        steps.append("prepare" if command.prepare else "key")
        if command.prepare:
            return StepResult(target, Dispatch.NOT_DISPATCHED, "Prepared original receiver",
                              preparation=("receiver",), confirmation=Confirmation.CONFIRMED)
        return StepResult(target, Dispatch.DISPATCHED, "Key delivered")

    native = SimpleNamespace(
        platform="macos", capabilities={"nativeActuators"}, policy=HostPolicy(allow_global_input=False),
        begin=AsyncMock(return_value=OpenedOperation("operation", target)), finish=AsyncMock(return_value=Cleanup.COMPLETE),
        inspect=inspect, execute=execute, query_nodes=AsyncMock(side_effect=AssertionError("No child tree available")),
    )
    native.calls = CallLifecycle(native)

    async def write():
        with native.calls.claim(2000) as remaining:
            return await WritePipeline(native).run_in_call(intent, target, remaining)

    if lost:
        with pytest.raises(ComputerUseError) as failure:
            asyncio.run(write())
        assert failure.value.code == "stale_target" and steps == ["prepare"]
    else:
        assert asyncio.run(write())["status"] == ("verified" if kind == "focus" else "dispatched")
        assert steps == (["prepare"] if kind == "focus" else ["prepare", "key"])
    native.query_nodes.assert_not_awaited()
