# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recovery advice follows SDK failure evidence, not the model's script spelling."""

import asyncio
import json

import pytest
from openjiuwen.core.foundation.llm import ToolMessage
from openjiuwen.core.foundation.tool.schema import ToolOutput
from openjiuwen.core.single_agent.rail.base import AgentCallbackContext, ToolCallInputs

from computer_use_agent import AgentConfig, create_agent
from computer_use_agent.diagnosis import diagnose
from computer_use_agent.outcome import execution_facts
from computer_use_agent.rails import ComputerUseRail
from computer_use_agent.script_policy import SDKScriptPolicy

from .conftest import answer, tool_call

_ADVISORY = "returned the same no-effect failure 3 times"


def _failure(rail, *, target="Test window", code="input_unavailable"):
    return _progress(rail, isError=True, failure={"code": code, "target": target, "effect": "none"})


def _progress(rail, **progress):
    facts = execution_facts({"execution_progress": {"completion": "finished", **progress}})
    return rail._failure_advisory(facts)


def test_no_input_progress_does_not_reset_failure_counts():
    rail = ComputerUseRail(None)
    assert _failure(rail) is None
    assert _failure(rail) is None
    assert _progress(rail) is None
    note = _failure(rail)
    assert _ADVISORY in note
    assert "Test window" in note
    assert "exact" not in note


@pytest.mark.parametrize("other", [{"target": "Other window"}, {"code": "stale_target"}])
def test_different_failure_targets_and_codes_do_not_share_counts(other):
    rail = ComputerUseRail(None)
    assert _failure(rail) is None
    assert _failure(rail) is None
    assert _failure(rail, **other) is None
    assert _ADVISORY in _failure(rail)
    assert _failure(rail, **other) is None


@pytest.mark.parametrize("status", ["verified", "dispatched"])
@pytest.mark.parametrize("location", ["success", "earlier_step", "failure"])
def test_action_receipts_without_full_evidence_reset_failure_counts(status, location):
    rail = ComputerUseRail(None)
    assert _failure(rail) is None
    assert _failure(rail) is None
    receipt = {"status": status, "target": "Test window", "intent": "click"}
    progress = {"receipts": [receipt]}
    if location != "success":
        progress.update(isError=True, failure={"code": "stale_target", "target": "Dialog", "effect": "none"})
    if location == "failure":
        progress["receipts"] = []
        progress["failure"]["receipt"] = receipt
    assert _progress(rail, **progress) is None
    assert _failure(rail) is None
    assert _failure(rail) is None
    assert _ADVISORY in _failure(rail)


def test_generic_request_label_does_not_merge_unidentified_targets():
    rail = ComputerUseRail(None)
    for _ in range(4):
        assert _failure(rail, target="request", code="stale_target") is None


@pytest.mark.parametrize("location", ["success", "earlier_step", "failure"])
@pytest.mark.parametrize(
    "dispatch,coverage", [("notDispatched", "complete"), ("notDispatched", "partial"), ("dispatched", "complete")],
)
def test_full_receipt_evidence_controls_no_input_reset(location, dispatch, coverage):
    rail = ComputerUseRail(None)
    assert _failure(rail) is None
    assert _failure(rail) is None
    impact = {
        "attempts": [{"dispatch": dispatch, "actual": {"coverage": coverage, "omitted_effects": 0, "effects": []}}],
    }
    receipt = {"status": "verified", "target": "Notes", "intent": "launch", "detail": "Launch result"}
    progress = {"executionId": 3, "completion": "finished", "receipts": [{"number": 1, **receipt}]}
    metadata = {"receipts": [{**receipt, "impact": impact}], "progress": progress}
    if location != "success":
        progress.update(isError=True, failure={"code": "stale_target", "target": "Other window", "effect": "none"})
    if location == "failure":
        progress["receipts"] = []
        progress["failure"]["receipt"] = receipt
        metadata.update(receipts=[], failure={**progress["failure"], "impact": impact})
    content = "Action completed"
    inputs = ToolCallInputs(
        tool_name="computer_use",
        tool_result=ToolOutput(
            success=location == "success",
            data={
                "execution_progress": progress,
                "mcp_result": {"_meta": {"computer-use": metadata}, "content": [{"type": "text", "text": content}]},
            },
        ),
        tool_msg=ToolMessage(content=content, tool_call_id="launch"),
    )
    asyncio.run(rail.after_tool_call(AgentCallbackContext(agent=None, inputs=inputs)))
    note = _failure(rail)
    if dispatch == "notDispatched" and coverage == "complete":
        assert _ADVISORY in note
    else:
        assert note is None


@pytest.mark.parametrize(
    "progress", [{"completion": "unknown"}, {"failure": {"effect": "possible"}}, {"failure": {"effect": "partial"}}]
)
def test_uncertain_effect_requires_observation_and_resets_failure_counts(progress):
    rail = ComputerUseRail(None)
    assert _failure(rail) is None
    assert _failure(rail) is None
    assert "Observe the affected state before retrying" in _progress(rail, **progress)
    assert _failure(rail) is None


def test_unclassified_python_errors_are_not_confirmed_no_effect_failures():
    rail = ComputerUseRail(None)
    for _ in range(3):
        assert _progress(rail, isError=True) is None
        assert _progress(rail, isError=True, failure={"code": "input_unavailable", "target": "Test window"}) is None


def test_agent_delivers_equivalent_failure_advice_without_blocking_calls(model_server, tmp_path):
    failure = """
from computer_use.errors import ComputerUseError
raise ComputerUseError(dict(code='input_unavailable', target='Test window', effect='none', detail='Not ready'))
"""
    scripts = [failure, "# another attempt\n" + failure, "print('Observed')", "print('Trying again')\n" + failure]
    server = model_server([*(tool_call(code) for code in scripts), answer("I will inspect the target.")])
    events = []

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            await agent.invoke({"query": "Try the operation."})

    asyncio.run(run())
    assert _ADVISORY not in json.dumps(server.requests[3]["messages"])
    final_messages = json.dumps(server.requests[4]["messages"])
    assert _ADVISORY in final_messages
    assert "Trying again" in final_messages
    assert sum(kind == "tool_result" and data["name"] == "computer_use" for kind, data in events) == len(scripts)


@pytest.mark.parametrize("posted", [False, True])
def test_unreceipted_input_resets_no_effect_counts_without_counting_preparation(posted):
    rail = ComputerUseRail(None)
    assert _failure(rail) is None
    assert _failure(rail) is None
    native = {"inputEventPosted": True} if posted else {"dispatch": "notDispatched"}
    step = {"number": 1, "completion": "finished", "failure": {"effect": "possible"}, "nativeRequest": native}
    failure = {"code": "input_unavailable", "target": "Test window", "effect": "none"}
    note = _progress(rail, steps=[step], isError=True, failure=failure)
    assert (_ADVISORY in (note or "")) is not posted
    assert _failure(rail) is None


def test_ordinary_rail_explains_an_sdk_binding_error_using_only_worker_diagnostics():
    code = "app.windows()"
    terminal = "AttributeError: 'App' object has no attribute 'windows'"
    for trusted in (False, True):
        metadata = {"terminalDiagnostic": terminal} if trusted else {}
        progress = {"completion": "finished", "isError": True, "receipts": []}
        data = {
            "content": terminal,
            "execution_progress": progress,
            "mcp_result": {"_meta": {"computer-use": metadata}, "content": [{"type": "text", "text": terminal}]},
        }
        inputs = ToolCallInputs(
            tool_name="computer_use",
            tool_args={"code": code},
            tool_result=ToolOutput(success=False, data=data),
            tool_msg=ToolMessage(content=terminal, tool_call_id="read"),
        )
        rail = ComputerUseRail(None)
        asyncio.run(rail.after_tool_call(AgentCallbackContext(agent=None, inputs=inputs)))
        assert ("computer.list_windows(app_name=" in inputs.tool_msg.content) == trusted
        assert "finish_task" not in inputs.tool_msg.content


def test_sdk_only_policy_uses_common_diagnosis_without_a_realtime_session():
    policy = SDKScriptPolicy()
    code = "app.read()"
    assert policy.check(code) is None
    assert policy.check("import subprocess").kind == "script_policy"
    failure = {"code": "input_unavailable", "target": "Test window", "effect": "none"}
    progress = {"completion": "finished", "isError": True, "receiptCount": 0, "failure": failure}
    facts = execution_facts({"execution_progress": progress})
    diagnosis = diagnose(code, facts, {})
    policy.observe(code, diagnosis)
    assert policy.check(code) is None
    policy.observe(code, diagnosis)
    assert policy.check("app.read( ) # retry").kind == "repeat"
    assert policy.check("computer.list_apps()") is None
    assert SDKScriptPolicy().check(code) is None
