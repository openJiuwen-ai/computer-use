# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The same MCP facts govern desktop retries, turn progress and host reporting."""

import asyncio
from types import SimpleNamespace

import pytest

from computer_use_agent.realtime.executor import DesktopExecutor
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.session import FunctionCall


def _run(data):
    async def send(name, inputs, *, before_dispatch=None):
        if before_dispatch is not None:
            assert before_dispatch()
        return SimpleNamespace(success=False, data={"content": "Failed", **data}, error="Failed")

    tool = SimpleNamespace(card=SimpleNamespace(name="computer_use", description="", input_params={}))
    metrics = RealtimeMetrics()
    executor = DesktopExecutor(SimpleNamespace(tools=[tool], call=send), metrics=metrics)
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


def test_preparation_only_receipt_does_not_block_an_authorized_retry():
    impact = {
        "attempts": [
            {
                "dispatch": "notDispatched",
                "actual": {
                    "coverage": "complete",
                    "omitted_effects": 0,
                    "effects": [],
                },
            }
        ]
    }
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
        receipt["impact"] = {
            "attempts": [
                {
                    "dispatch": "notDispatched",
                    "actual": {
                        "coverage": "complete",
                        "omitted_effects": 0,
                        "effects": [],
                    },
                }
            ]
        }
    progress = {"completion": "finished", "receiptCount": int(source != "failure"), "receipts": []}
    meta = {} if source == "failure" else {"receipts": [receipt]}
    if source in ("failure", "both"):
        meta["failure"] = {"receipt": receipt, "effect": "partial"}
    local = {"execution_progress": progress, "mcp_result": {"_meta": {"computer-use": meta}}}
    metrics = RealtimeMetrics()
    runtime = RealtimeRuntime(None, "incremental", metrics, None, None, str, str, execute=True)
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
