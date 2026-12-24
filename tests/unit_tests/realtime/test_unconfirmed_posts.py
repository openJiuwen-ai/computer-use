# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A completed Python script may have caught a lost native input receipt."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from desktop_fixture import desktop_call

from computer_use_agent.realtime.executor import DesktopExecutor
from computer_use_agent.realtime.session import FunctionCall
from computer_use_agent.realtime.task import DesktopTask


def run_with_progress(**progress):
    state = "Order status"
    data = {
        "content": state,
        "execution_progress": {"completion": "finished", **progress},
        "mcp_result": {"content": [{"text": state}], "_meta": {"computer-use": {"readback": [[0, 0, len(state)]]}}},
    }
    tool = SimpleNamespace(card=SimpleNamespace(name="computer_use", description="", input_params={}))
    invoke = desktop_call(return_value=SimpleNamespace(success=True, data=data, error=None))
    executor = DesktopExecutor(SimpleNamespace(tools=[tool], call=invoke))
    action = FunctionCall("first", "computer_use", {"code": "submit()"})
    result = json.loads(asyncio.run(executor.execute(action, early=True)).content)
    assert result["success"] and result["execution_progress"] == data["execution_progress"]
    return executor, FunctionCall("second", "computer_use", action.arguments)


STEP = {
    "number": 1,
    "completion": "finished",
    "failure": {"effect": "unknown"},
    "nativeRequest": {"inputEventPosted": True},
}


@pytest.mark.parametrize("progress", [{"steps": [STEP]}, {"omittedStepPosts": {"partialDispatch": True}}])
def test_lost_native_reply_blocks_replay_and_same_script_evidence(progress):
    executor, repeat = run_with_progress(**progress)
    assert executor.uncertain and executor.would_replay(repeat)
    assert not executor.can_check_frame and not executor.readback
    task = DesktopTask(executor, lambda: None)
    other = FunctionCall("third", "computer_use", {"code": "next_step()"})
    assert json.loads(task.pending_batch(other))["dispatched"] is False


def test_matching_receipt_does_not_block_independent_next_step():
    executor, _ = run_with_progress(steps=[STEP], receipts=[{"step": 1, "status": "verified"}])
    assert not executor.uncertain and executor.can_check_frame and executor.readback
    task = DesktopTask(executor, lambda: None)
    assert task.pending_batch(FunctionCall("third", "computer_use", {"code": "next_step()"})) is None
