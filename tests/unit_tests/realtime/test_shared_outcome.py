# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The same MCP facts govern desktop retries, turn progress and host reporting."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from desktop_fixture import desktop_executor

from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.session import FunctionCall
from computer_use_agent.realtime.task import DesktopTask


def _run(data):
    result = SimpleNamespace(success=False, data={"content": "Failed", **data}, error="Failed")
    metrics = RealtimeMetrics()
    executor = desktop_executor(result, metrics=metrics)
    request = FunctionCall("first", "computer_use", {"code": "app.read()"})
    asyncio.run(executor.execute(request, early=True))
    retry = FunctionCall("second", "computer_use", request.arguments)
    return executor, retry, metrics


@pytest.mark.parametrize(
    "progress,metadata",
    [
        ({"failure": {"effect": "none", "receipt": {"status": "dispatched", "intent": "click"}}}, {}),
        ({"receiptCount": 2, "dispatchCount": 1, "receipts": []}, {}),
        ({"receiptCount": 1, "receipts": []}, {}),
        ({"verifiedCount": 1, "receipts": [], "failure": {"receipt": {"status": "failed"}}}, {}),
        ({"receipts": []}, {"receipts": [{"status": "verified", "intent": "insert"}]}),
        ({}, {"progress": {"completion": "finished", "receipts": [{"status": "dispatched"}]}}),
    ],
)
def test_a_later_error_cannot_erase_a_write_from_any_mcp_receipt_location(progress, metadata):
    data = {"mcp_result": {"_meta": {"computer-use": metadata}}}
    if progress:
        data["execution_progress"] = {"completion": "finished", "isError": True, **progress}
    executor, retry, _ = _run(data)
    assert executor.would_replay(retry)


def test_full_failure_supplies_progress_when_summary_is_incomplete():
    failure = {"effect": "partial", "receipt": {"status": "verified", "intent": "insert"}}
    data = {
        "execution_progress": {"completion": "finished", "isError": True, "receiptCount": 0},
        "mcp_result": {"_meta": {"computer-use": {"failure": failure}}},
    }
    executor, retry, metrics = _run(data)
    assert executor.uncertain and executor.would_replay(retry)
    assert metrics.failure_kind == "partial" and "文字输入已核实" in metrics.failure_detail
    assert "未收到桌面写入回执" not in metrics.failure_detail


def _preparation():
    actual = {"coverage": "complete", "omitted_effects": 0, "effects": []}
    return {"attempts": [{"dispatch": "notDispatched", "actual": actual}]}


def test_preparation_only_receipt_does_not_block_an_authorized_retry():
    impact = _preparation()
    receipt = {"status": "verified", "intent": "launch"}
    data = {
        "execution_progress": {"completion": "finished", "receipts": [receipt], "verifiedCount": 1},
        "mcp_result": {"_meta": {"computer-use": {"receipts": [{**receipt, "impact": impact}]}}},
    }
    executor, retry, _ = _run(data)
    assert not executor.uncertain and not executor.would_replay(retry)


def test_explicit_input_refusal_does_not_erase_preparation_or_block_replanning():
    from computer_use_agent.outcome import execution_facts

    data = {
        "execution_progress": {
            "completion": "finished",
            "isError": True,
            "failure": {"effect": "possible", "inputRefusal": "notDispatched"},
        }
    }
    executor, retry, _ = _run(data)
    assert execution_facts(data).effect == "possible"
    assert not executor.would_replay(retry)


@pytest.mark.parametrize("source", ["failure", "metadata", "both", "preparation"])
def test_metrics_follow_local_receipts_once_without_sending_them_to_the_model(source):
    from computer_use_agent.realtime.executor import ToolReply
    from computer_use_agent.realtime.runtime import Decision, RealtimeRuntime

    receipt = {"intent": "insert", "status": "verified", "detail": "LOCAL"}
    if source == "preparation":
        receipt["impact"] = _preparation()
    progress = {"completion": "finished", "receiptCount": int(source != "failure"), "receipts": []}
    meta = {} if source == "failure" else {"receipts": [receipt]}
    if source in ("failure", "both"):
        meta["failure"] = {"receipt": receipt, "effect": "partial"}
    local = {"execution_progress": progress, "mcp_result": {"_meta": {"computer-use": meta}}}
    metrics = RealtimeMetrics()
    runtime = RealtimeRuntime(None, metrics, None, None, str, str, execute=True)
    runtime.pending["id"] = Decision(1, 0, False, False, None, 0, 0)
    runtime.reader = SimpleNamespace(done=lambda: False)
    assert runtime.before_dispatch("id")
    call = FunctionCall("id", "computer_use", {"code": "app.read()"})
    reply = ToolReply(False, "{}", local)
    asyncio.run(runtime.result(call, reply))
    events = metrics.timeline
    assert next(event for event in events if event["event"] == "tool_returned")["receipts"] == 1
    assert sum(event["event"] == "input_receipt" for event in events) == int(source != "preparation")
    assert runtime.commands.get_nowait() == ("receipt", ("id", "{}"))


STEP = {
    "number": 1,
    "completion": "finished",
    "failure": {"effect": "unknown"},
    "nativeRequest": {"inputEventPosted": True},
}


@pytest.mark.parametrize(
    "progress, confirmed",
    [
        ({"steps": [STEP]}, False),
        ({"omittedStepPosts": {"partialDispatch": True}}, False),
        ({"steps": [STEP], "receipts": [{"step": 1, "status": "verified"}]}, True),
    ],
)
def test_native_posts_need_matching_receipts_before_continuing(progress, confirmed):
    state = "Order status"
    data = {
        "content": state,
        "execution_progress": {"completion": "finished", **progress},
        "mcp_result": {"content": [{"text": state}], "_meta": {"computer-use": {"readback": [[0, 0, len(state)]]}}},
    }
    executor = desktop_executor(SimpleNamespace(success=True, data=data, error=None))
    action = FunctionCall("first", "computer_use", {"code": "submit()"})
    result = json.loads(asyncio.run(executor.execute(action, early=True)).content)
    assert result["success"] and result["execution_progress"] == data["execution_progress"]
    assert executor.uncertain is not confirmed
    assert executor.can_check_frame is confirmed and bool(executor.readback) is confirmed
    task = DesktopTask(executor, lambda: None)
    skip = task.pending_batch(FunctionCall("next", "computer_use", {"code": "next_step()"}))
    if confirmed:
        assert skip is None
    else:
        assert executor.would_replay(FunctionCall("repeat", "computer_use", action.arguments))
        assert json.loads(skip)["dispatched"] is False
