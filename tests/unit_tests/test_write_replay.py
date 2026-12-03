# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio

from computer_use.interaction.write.progress import WriteRunState
from computer_use.native.contracts import Dispatch, InputEffect, Knowledge, NativeImpact, StepResult
from computer_use.pipeline import Done
from unit_tests.test_write_execution_boundaries import chain, port, scenario


def test_precondition_refresh_stops_when_native_effects_report_requested_input():
    unit, state = scenario(), WriteRunState()
    impact = NativeImpact(
        "complete",
        (InputEffect("input", "element", "accessibility", "AXValue", "invoked"),),
        Knowledge.NO,
        "notUsed",
    )
    step = StepResult(
        unit.command.target,
        Dispatch.NOT_DISPATCHED,
        "precondition changed after the native invocation",
        error_code="input_unavailable",
        retry_reason="preconditionChanged",
        impact=impact,
    )
    native = port(return_value=step)
    transition = asyncio.run(chain(native, state).arun(unit))
    assert isinstance(transition, Done) and transition.reason.kind == "stop"
    assert transition.reason.error.code == "execution_unknown"
    assert transition.reason.error.effect == "possible"
    native.execute.assert_awaited_once()
