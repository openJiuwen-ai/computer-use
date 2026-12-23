# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The route verifier reads the current MCP output. Advice remains visible to the agent."""

import asyncio
from hashlib import sha256
from unittest.mock import AsyncMock, Mock

import pytest
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, ComputerUseToolkit
from computer_use_agent.routing import PathKind, SdkSpec, TaskPath, VerifySpec


def _reply(body, *, recovery=False, dispatched=False):
    current = {"executionId": 7 if dispatched else 8, "completion": "finished", "receiptCount": int(dispatched)}
    meta = {"progress": current}
    if dispatched:
        meta["progress"]["dispatchCount"] = 1
        meta["receipts"] = [{"status": "dispatched", "target": "Run", "intent": "click"}]
    if recovery:
        meta["interruptedProgress"] = {
            "executionId": 6,
            "completion": "finished",
            "receiptCount": 1,
            "dispatchCount": 1,
            "receipts": [{"target": "Saved invoice 528", "status": "dispatched"}],
        }
    return CallToolResult(content=[TextContent(type="text", text=body)], _meta={"computer-use": meta})


def _route(tmp_path, spec, *responses):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.routing.registry.register(
        TaskPath(
            id="sdk.run", kind=PathKind.GUI, app="test", intent="run", sdk=SdkSpec(code_template="run"), verify=spec,
        )
    )
    toolkit.connection.call = AsyncMock(side_effect=responses)
    output = asyncio.run(toolkit.call("route_task", {"task": "run", "choose": "sdk.run"}))
    assert toolkit.connection.call.await_count == len(responses)
    assert output.success
    return output.data["route"]


@pytest.mark.parametrize("kind", ["output_contains", "output_regex", "json_field", "gui_observe"])
def test_route_confirmation_uses_only_current_script_output(tmp_path, kind):
    observation = kind == "gui_observe"
    structured = kind == "json_field"
    expected = {
        "output_contains": "A toggle counts once",
        "output_regex": "Saved invoice [0-9]+",
        "json_field": "pending",
        "gui_observe": "Saved invoice 528",
    }[kind]
    spec = VerifySpec(kind=kind, field="check" if observation else "state" if structured else None, expect=expected)
    reply = _reply('{"state":"pending"}', recovery=True)
    written = _reply("Action [dispatched]: #1 Run.", dispatched=True)
    if observation:
        route = _route(tmp_path, spec, written, reply)
    else:
        route = _route(tmp_path, spec, written if kind == "output_contains" else reply)
    outcome = route["outcome"]
    assert outcome["success"] is structured
    execution = outcome["executions"][0]
    assert execution["verdict"] == ("pass" if structured else "fail")
    if observation or kind == "output_contains":
        assert "OUTCOME: unconfirmed" in execution["output"]
    else:
        assert "Execution #6 " in execution["output"] and "Do not replay" in execution["output"]


@pytest.mark.parametrize("valid", [False, True])
def test_gui_observe_recognizes_only_an_intact_marked_read(tmp_path, valid):
    body = "Window 5: Inspector\nTree: unchanged"
    reply = _reply(body)
    digest = sha256((body if valid else "changed").encode()).hexdigest()
    reply.meta["computer-use"]["observationBlocks"] = [{"index": 0, "sha256": digest}]
    spec = VerifySpec(kind="gui_observe", field="check", expect="saved")
    route = _route(tmp_path, spec, _reply("saved", dispatched=True), reply)
    assert route["outcome"]["success"] is (None if valid else False)
    (execution,) = route["outcome"]["executions"]
    assert execution.get("observation") == (body if valid else None)


@pytest.mark.parametrize("printed", [False, True])
def test_gui_observe_keeps_the_matching_excerpt_and_excludes_unrelated_prints(tmp_path, printed):
    needle = "已核对 7314"
    body = "Window 5: Inspector\nTree: diff\n" + "long tree " * 500 + ("" if printed else needle)
    reply = _reply(body)
    reply.meta["computer-use"]["observationBlocks"] = [{"index": 0, "sha256": sha256(body.encode()).hexdigest()}]
    reply.content.append(TextContent(type="text", text="unrelated print " * 500 + (needle if printed else "")))
    spec = VerifySpec(kind="gui_observe", field="check", expect=needle)
    route = _route(tmp_path, spec, _reply("Run", dispatched=True), reply)
    assert route["outcome"]["success"] is True
    observation = route["outcome"]["executions"][0]["observation"]
    assert len(observation) <= 1500 and needle in observation and "Window 5: Inspector" in observation
    assert "unrelated print" not in observation and "long tree" not in route["reason"]


@pytest.mark.parametrize(
    "mode,needle,printed,expected",
    [
        ("full", "full", "", None),
        ("partial", "missing", "", None),
        ("full", "Window 37", "", None),
        ("full", 37, "", None),
        ("full", "Window 18", "", None),
        ("full", "Report 18", "", True),
        ("unchanged", "window=37", "", None),
        ("full", "collected", "", None),
        ("full", "1\n\nWindow 37", "1", None),
        ("full", "Invoice", "", True),
        ("unchanged", "Invoice", "", True),
        ("full", "full", "Tree: full", True),
        ("unchanged", "changed", "changed", True),
        ("full", "Ready", "", True),
        ("full", "missing", "", False),
    ],
)
def test_gui_observe_separates_frame_metadata_and_prints(tmp_path, mode, needle, printed, expected):
    body = (
        'Window 37: "Invoice", App: "Editor"; computer.app(2).read(window=37).\n'
        f"Tree: {mode}\nAX: collected; Image: not requested.\n"
    )
    if mode != "unchanged":
        body += '1 button Ready\nWindow 18: "Report 18" (parent=37); window=18\nAX: collected; Image: not requested.'
    reply = _reply(body)
    if printed:
        reply.content.insert(0, TextContent(type="text", text=printed))
    reply.meta["computer-use"]["observationBlocks"] = [
        {"index": int(bool(printed)), "sha256": sha256(body.encode()).hexdigest()}
    ]
    spec = VerifySpec(kind="gui_observe", field="check", expect=needle)
    route = _route(tmp_path, spec, _reply("Run", dispatched=True), reply)
    assert route["outcome"]["success"] is expected
    assert body in route["outcome"]["executions"][0]["observation"]


def test_verification_does_not_remove_identical_text_supplied_by_the_script(tmp_path):
    expected = "A toggle counts once."
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect=expected), _reply(expected, dispatched=True))
    assert route["outcome"]["success"] is True


@pytest.mark.parametrize(
    "kind, expected, text, success",
    [
        ("output_contains", "Saved 528", "x" * 6000 + "Saved 528", True),
        ("output_regex", "Saved$", "x" * 4091 + "Saved" + " provisionally", False),
        ("json_field", "paid", '{"label":"' + "x" * 6000 + '","status":"paid"}', True),
        ("json_field", "paid", '{"status":"paid"}'.ljust(4096) + "pending", False),
    ],
    ids=["late-confirmation", "false-regex-end", "long-json", "false-json-end"],
)
def test_sdk_verification_reads_the_complete_reply_before_excerpting_it(tmp_path, kind, expected, text, success):
    spec = VerifySpec(kind=kind, field="status" if kind == "json_field" else None, expect=expected)
    route = _route(tmp_path, spec, _reply(text))
    execution = route["outcome"]["executions"][0]
    assert route["outcome"]["success"] is success
    assert execution["verdict"] == ("pass" if success else "fail")
    assert len(execution["output"]) <= 2000
    assert text not in route["reason"]


def test_long_sdk_reply_keeps_real_receipts_and_verifies_the_original_number(tmp_path):
    text = "Details\n" + "cell text " * 1000
    result = _reply(text + "\nAction [dispatched]: #1 Save.\nAction [verified]: #2 Close.")
    meta = result.meta["computer-use"]
    meta["progress"].update(receiptCount=2, dispatchCount=1, verifiedCount=1)
    meta["receipts"] = [
        {"status": "dispatched", "target": "Save", "intent": "click", "impact": {"private": "internal diagnostic"}},
        {"status": "verified", "target": "Close", "intent": "click"},
    ]
    spec = VerifySpec(kind="json_field", field="receipts.1.status", expect="verified")
    route = _route(tmp_path, spec, result)
    assert route["outcome"]["success"] is True
    body = route["outcome"]["executions"][0]["output"]
    assert len(body) <= 2000
    assert "#1 Save" in body and "dispatched" in body
    assert "#2 Close" in body and "verified" in body
    assert "internal diagnostic" not in body


def test_failed_sdk_confirmation_does_not_repeat_clipped_input_or_internal_impact(tmp_path):
    reply = _reply("Control details " * 1200, dispatched=True)
    reply.meta["computer-use"]["receipts"][0]["impact"] = {"private": "internal diagnostic"}
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="Verified 529"), reply)
    assert route["outcome"]["success"] is False
    assert "Verified 529" in route["reason"]
    assert "internal diagnostic" not in route["reason"]
    assert "Control details" not in route["reason"]


def test_clipped_route_preserves_progress_ordinals_and_cleanup_without_renumbering(tmp_path):
    result = _reply("Tree " * 6000)
    result.meta["computer-use"]["progress"].update(
        receiptCount=12,
        dispatchCount=11,
        receipts=[
            {"number": 5, "target": "Earlier", "status": "dispatched"},
            {"number": 12, "target": "Commit", "status": "verified", "scope_cleanup": "unknown"},
        ],
    )
    route = _route(tmp_path, None, result)
    body = route["outcome"]["executions"][0]["output"]
    assert "#5 Earlier" in body and "#12 Commit" in body
    assert "cleanup" in body.lower() and "unknown" in body
    assert len(body) <= 2000


def _stop(result, source):
    meta = result.meta["computer-use"]
    if source == "current":
        meta["progress"]["stopReason"] = "user_stopped"
        result.isError = True
        result.content.insert(0, TextContent(type="text", text="Execution stopped by the user (Esc)."))
    elif source == "recovered":
        meta["interruptedProgress"]["stopReason"] = "user_stopped"
    else:
        meta["omittedInterruptions"] = {"count": 1, "dispatchCount": 0, "verifiedCount": 0, "userStopped": True}
    return result


@pytest.mark.parametrize("stage", ["current", "recovered", "omitted", "reading"])
def test_route_stops_without_sending_or_recommending_another_read(tmp_path, stage):
    spec = VerifySpec(kind="gui_observe", field="check", expect="Saved")
    written = _reply("Action [dispatched]: #1 Run.", dispatched=True, recovery=stage in ("recovered", "omitted"))
    if stage == "reading":
        route = _route(tmp_path, spec, written, _stop(_reply("Hints"), "current"))
    else:
        route = _route(tmp_path, spec, _stop(written, stage))
    assert route["next"] == {"action": "ask_user", "tool": None, "subtask_index": None}
    assert "user" in route["reason"].lower() and "stop" in route["reason"].lower()
    assert route["outcome"]["success"] is None and route["outcome"]["dispatched"] is True
    execution = route["outcome"]["executions"][0]
    assert execution["status"] == ("cancelled" if stage == "current" else "completed")
    assert execution["verdict"] == "unknown" and "#1 Run" in execution["output"]


def test_user_stop_is_not_an_application_verdict(tmp_path):
    stopped = _stop(_reply("Saved", dispatched=True), "current")
    spec = VerifySpec(kind="output_contains", expect="Saved")
    route = _route(tmp_path, spec, stopped)
    assert route["outcome"]["success"] is None
    assert route["outcome"]["executions"][0]["verdict"] == "unknown"
    assert route["next"]["action"] == "ask_user" and route["next"]["tool"] is None


def test_script_text_that_mentions_a_user_stop_does_not_prevent_confirmation(tmp_path):
    spec = VerifySpec(kind="gui_observe", field="check", expect="Saved")
    route = _route(tmp_path, spec, _reply("Execution stopped by the user (Esc)."), _reply("Saved"))
    assert route["outcome"]["success"] is True
    assert route["next"]["action"] == "done"


@pytest.mark.parametrize("stopped", [False, True])
def test_recovery_evidence_survives_long_output_and_receipt_traffic(tmp_path, stopped):
    result = _reply("Window " * 2400, dispatched=True, recovery=True)
    meta = result.meta["computer-use"]
    current = meta["progress"]
    current["executionId"] = 70
    current["receiptCount"] = current["dispatchCount"] = 8
    current["receipts"] = [
        {"number": n, "status": "dispatched", "target": f"Run {n} " + "x" * 200} for n in range(1, 9)
    ]
    old = meta["interruptedProgress"]
    old["executionId"] = 69
    meta["earlierInterruptedProgress"] = [{**old, "executionId": i} for i in range(54, 69)]
    meta["omittedInterruptions"] = {
        "count": 5, "dispatchCount": 5, "verifiedCount": 2, "userStopped": stopped,
    }
    route = _route(tmp_path, None, result)
    body = route["outcome"]["executions"][0]["output"]
    assert len(body) <= 2000 and "#8 Run 8" in body
    assert "Execution #69" in body and "21 dispatched" in body and "2 verified" in body
    if stopped:
        assert "Do not continue" in body and route["next"]["tool"] is None
    else:
        assert "Do not replay" in body and route["next"]["action"] == "observe"


def test_an_acknowledged_stop_does_not_block_new_user_work(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.routing.registry.register(TaskPath(
        id="sdk.resume", kind=PathKind.GUI, app="test", intent="resume", sdk=SdkSpec(code_template="run"),
        verify=VerifySpec(kind="gui_observe", field="check", expect="Saved"),
    ))
    toolkit.connection.call = AsyncMock(side_effect=[
        _stop(_reply("Prior stop", recovery=True), "recovered"), _reply("New request"), _reply("Saved"),
    ])

    async def run():
        async def invoke():
            async with toolkit.connection.activity_turn() as turn:
                reply = await turn.run(toolkit.call("route_task", {"task": "resume", "choose": "sdk.resume"}))
                return reply.data["route"]

        assert (await invoke())["next"]["action"] == "ask_user"
        assert (await invoke())["outcome"]["success"] is True

    asyncio.run(run())
    codes = [call.args[1]["code"] for call in toolkit.connection.call.await_args_list]
    assert codes == ["run", "run", "check"]


@pytest.mark.parametrize("stopped", [False, True])
def test_confirmation_read_preserves_its_recovery_without_confirming_from_it(tmp_path, stopped):
    spec = VerifySpec(kind="gui_observe", field="check", expect="Saved invoice 528")
    result = _reply("Pending " * 5000, recovery=True)
    if stopped:
        _stop(result, "recovered")
    route = _route(tmp_path, spec, _reply("Action [dispatched]: #1 Run.", dispatched=True), result)
    assert route["outcome"]["success"] is (None if stopped else False)
    assert "Execution #6" in route["reason"] and "1 dispatched" in route["reason"]
    assert ("Do not continue" if stopped else "Do not replay") in route["reason"]


def test_decomposed_route_retains_completed_steps_and_stops_at_the_current_request(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.routing.registry.register(TaskPath(
        id="sdk.run", kind=PathKind.API, app="test", intent="complete stage", sdk=SdkSpec(code_template="run"),
        verify=VerifySpec(kind="output_contains", expect="Saved"),
    ))
    toolkit.connection.call = AsyncMock(side_effect=[
        _reply("Saved", dispatched=True), _stop(_reply("Action [dispatched]: #1 Run.", dispatched=True), "current"),
    ])
    output = asyncio.run(toolkit.call("route_task", {"task": "all", "subtasks": ["complete stage"] * 3}))
    assert toolkit.connection.call.await_count == 2
    route = output.data["route"]
    assert route["outcome"]["success"] is None
    assert [item["status"] for item in route["outcome"]["executions"]] == ["completed", "cancelled"]
    assert route["next"]["action"] == "ask_user" and route["next"]["tool"] is None


@pytest.mark.parametrize("stopped", [False, True])
def test_later_observation_budget_preserves_route_outcome_and_stop(model_server, tmp_path, stopped):
    import json

    from openjiuwen.core.single_agent import create_agent_session

    from computer_use_agent import create_agent
    from computer_use_agent.history import MAX_TOOL_CHARS

    from .conftest import answer, tool_call

    route = tool_call("run")
    request = route["tool_calls"][0]
    request["id"] = "call_route"
    request["function"] = {"name": "route_task", "arguments": json.dumps({"task": "run", "choose": "sdk.run"})}
    server = model_server([route, answer("End of turn"), tool_call("read"), answer("New request")])
    first = _reply("Panel " * 2400, dispatched=True, recovery=True)
    if stopped:
        _stop(first, "recovered")
    current = _reply('Window 1, App: "Tools"\nTree: full\n' + "x" * MAX_TOOL_CHARS)

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path))) as agent:
            agent.toolkit.routing.registry.register(TaskPath(
                id="sdk.run", kind=PathKind.GUI, app="test", intent="run", sdk=SdkSpec(code_template="run"),
            ))
            agent.toolkit.connection.call = AsyncMock(side_effect=[first, current])
            session = create_agent_session(card=agent.card)
            await agent.invoke({"query": "Run the route."}, session=session)
            session = create_agent_session(session_id=session.get_session_id(), card=agent.card)
            await agent.invoke({"query": "I authorize this new read."}, session=session)

    asyncio.run(run())
    before = next(message for message in server.requests[1]["messages"] if message["role"] == "tool")
    old, new = [message for message in server.requests[-1]["messages"] if message["role"] == "tool"]
    assert "#1 Run" in old["content"] and "Execution #6" in old["content"]
    assert "dropped from the model" not in old["content"]
    assert json.loads(old["content"])["outcome"] == json.loads(before["content"])["outcome"]
    assert json.loads(old["content"])["next"]["action"] == ("ask_user" if stopped else "observe")
    assert len(new["content"]) > MAX_TOOL_CHARS


@pytest.mark.parametrize("shape", ["plain_text", "different_reply", "later_edit"])
def test_route_history_protection_is_bound_to_the_actual_tool_reply(shape):
    import json

    from openjiuwen.core.foundation.llm import ToolMessage

    from computer_use_agent.history import remember_route, trim_tool_text

    route = {"outcome": {"executions": [{"output": "UI " * 1200}]}}
    text = json.dumps(route)
    message = ToolMessage(content=text, tool_call_id="first")
    data = {"content": text, "route": route}
    if shape == "plain_text":
        data.pop("route")
    if shape == "different_reply":
        message.content += " edited"
    remember_route(message, data)
    if shape == "later_edit":
        message.content += " changed later"
    messages = [message, ToolMessage(content="New result", tool_call_id="latest")]
    assert trim_tool_text(messages, budget=200, head=80)
    assert "dropped from the model" in messages[0].content


def _failed_reply(*, dispatched=False, effect="none", refused=False):
    result = _reply("Action [dispatched]: #1 Run." if dispatched else "Control changed", dispatched=dispatched)
    result.isError = True
    meta = result.meta["computer-use"]
    failure = {"code": "stale_target", "target": "Status label", "effect": effect}
    if refused:
        failure["inputRefusal"] = "notDispatched"
    meta["failure"] = failure
    meta["progress"].update(failure=failure, isError=True)
    return result


@pytest.mark.parametrize(
    "spec",
    [
        VerifySpec(kind="output_contains", expect="Saved"),
        VerifySpec(kind="output_contains", expect="Action [dispatched]"),
        VerifySpec(kind="json_field", field="receipts.0.status", expect="dispatched"),
        VerifySpec(kind="gui_observe", field="check"),
        None,
    ],
)
def test_failed_later_read_cannot_invite_replanning_or_confirm_an_earlier_action(tmp_path, spec):
    route = _route(tmp_path, spec, _failed_reply(dispatched=True))
    execution = route["outcome"]["executions"][0]
    assert route["outcome"]["success"] is None and route["outcome"]["dispatched"] is True
    assert execution["verdict"] == "unknown" and "#1 Run" in execution["output"]
    assert route["next"]["action"] == "observe"


@pytest.mark.parametrize(
    "effect, refusal, observe",
    [("partial", False, True), ("possible", False, True), ("possible", True, False), ("none", False, False)],
)
def test_route_uses_the_current_input_evidence_without_presuming_a_dispatch(tmp_path, effect, refusal, observe):
    result = _failed_reply(effect=effect, refused=refusal)
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="Saved"), result)
    assert route["outcome"]["success"] is (None if observe else False)
    assert route["next"]["action"] == ("observe" if observe else "replan")


@pytest.mark.parametrize("no_input", [True, False])
def test_verified_action_and_confirmed_no_input_are_distinct_after_later_failure(tmp_path, no_input):
    result = _failed_reply()
    meta = result.meta["computer-use"]
    receipt = {"status": "verified", "target": "Run"}
    if no_input:
        actual = {"coverage": "complete", "omitted_effects": 0, "effects": []}
        receipt["impact"] = {"attempts": [{"dispatch": "notDispatched", "actual": actual}]}
    meta["receipts"] = [receipt]
    meta["progress"].update(receiptCount=1, verifiedCount=1)
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="Saved"), result)
    assert route["outcome"]["success"] is (False if no_input else None)
    assert route["next"]["action"] == ("replan" if no_input else "observe")


@pytest.mark.parametrize("structured", [True, False])
def test_clipped_errors_keep_the_current_failure_separate_from_successful_actions(tmp_path, structured):
    result = _failed_reply(dispatched=True)
    result.content.insert(0, TextContent(type="text", text="Inspection " * 800))
    meta = result.meta["computer-use"]
    if structured:
        meta["failure"].update(scope_cleanup="unknown", impact={"private": "internal diagnostic"})
    else:
        del meta["failure"], meta["progress"]["failure"]
        meta["terminalDiagnostic"] = "ValueError: invalid amount"
    route = _route(tmp_path, None, result)
    body = route["outcome"]["executions"][0]["output"]
    assert len(body) <= 2000 and "#1 Run" in body
    assert "internal diagnostic" not in body
    if structured:
        assert "stale_target" in body and "Status label" in body and "none" in body
        assert "cleanup" in body.lower() and "unknown" in body
    else:
        assert "ValueError: invalid amount" in body


def test_pending_execution_and_previous_receipt_belong_to_different_tasks(tmp_path):
    result = _failed_reply()
    result.meta["computer-use"]["interruptedProgress"] = _reply("", recovery=True).meta["computer-use"][
        "interruptedProgress"
    ]
    spec = VerifySpec(kind="output_contains", expect="Saved")
    route = _route(tmp_path, spec, result)
    assert route["outcome"]["success"] is False and route["next"]["action"] == "replan"
    result.meta["computer-use"]["progress"]["completion"] = "unknown"
    route = _route(tmp_path, spec, result)
    assert route["outcome"]["success"] is None and route["next"]["action"] == "observe"


@pytest.mark.parametrize("completion", ["not_started", "unknown", "finished"])
def test_script_dispatch_and_business_input_have_separate_evidence(tmp_path, completion):
    result = _failed_reply(effect="none", refused=True)
    result.meta["computer-use"]["progress"]["completion"] = completion
    result.content[0].text = "Saved. Code dispatch: not sent."
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="Saved"), result)
    outcome = route["outcome"]
    assert outcome["dispatched"] is (completion != "not_started")
    assert outcome["success"] is (False if completion == "finished" else None)
    assert route["next"]["action"] == ("observe" if completion == "unknown" else "replan")
    if completion == "not_started":
        assert outcome["executions"][0]["verdict"] == "unknown"


def test_old_host_failure_without_script_evidence_does_not_prove_dispatch(tmp_path):
    reply = CallToolResult(isError=True, content=[TextContent(type="text", text="Connection closed.")])
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="Saved"), reply)
    assert route["outcome"]["dispatched"] is None
    assert route["outcome"]["success"] is None and route["next"]["action"] == "observe"


@pytest.mark.parametrize(
    "kind, field, expected, body",
    [
        ("output_regex", None, "(", "Action [dispatched]: #1 Run."),
        ("output_regex", None, "x{9999999999999999999}", "Action [dispatched]: #1 Run."),
        ("json_field", 1, "0", "Action [dispatched]: #1 Run."),
        ("gui_observe", 1, "0", "Action [dispatched]: #1 Run."),
    ],
    ids=["invalid-pattern", "oversize-count", "invalid-path", "invalid-read"],
)
def test_bad_verifier_keeps_the_dispatched_script_and_receipt(tmp_path, kind, field, expected, body):
    _check_unconfirmed_dispatch(tmp_path, VerifySpec(kind=kind, field=field, expect=expected), body)


def test_json_recursion_limit_keeps_the_dispatched_script_and_receipt(tmp_path, monkeypatch):
    # The nesting depth that exhausts the decoder depends on Python and the platform.
    decoder = Mock()
    decoder.loads.side_effect = RecursionError("JSON nesting limit")
    monkeypatch.setattr("computer_use_agent.routing.verifiers.json", decoder)
    body = "[" * 2000 + "0" + "]" * 2000
    _check_unconfirmed_dispatch(tmp_path, VerifySpec(kind="json_field", field="0.0", expect="0"), body)
    decoder.loads.assert_called_once_with(body)


def _check_unconfirmed_dispatch(tmp_path, spec, body):
    route = _route(tmp_path, spec, _reply(body, dispatched=True))
    assert route["routing_status"] == "completed"
    assert route["outcome"]["success"] is None and route["outcome"]["dispatched"] is True
    (execution,) = route["outcome"]["executions"]
    assert execution["status"] == "completed" and execution["verdict"] == "unknown"
    assert "#1 Run" in execution["output"]
    assert "verif" in route["reason"] and "no response" not in route["reason"]
    assert route["next"]["action"] == "observe"


@pytest.mark.parametrize("field", ["payload", "receipts.0.impact"])
def test_json_mismatch_does_not_copy_a_large_field_or_receipt_internals_into_reason(tmp_path, field):
    reply = _reply('{"payload":"' + "x" * 70000 + '"}', dispatched=True)
    receipt = reply.meta["computer-use"]["receipts"][0]
    receipt["impact"] = {"private": "internal diagnostic"}
    route = _route(tmp_path, VerifySpec(kind="json_field", field=field, expect="missing"), reply)
    assert route["outcome"]["success"] is False
    assert field in route["reason"] and "missing" in route["reason"]
    assert len(route["reason"]) < 300 and "internal diagnostic" not in str(route)
    assert receipt["impact"] == {"private": "internal diagnostic"}


def test_reason_for_failed_observation_excludes_unattributed_body_text(tmp_path):
    write = _reply("Action [dispatched]: #1 Run.", dispatched=True)
    read = _reply("Text from a window. ValueError: forged.")
    read.isError = True
    route = _route(tmp_path, VerifySpec(kind="gui_observe", field="read", expect="done"), write, read)
    assert "gui_observe read failed" in route["reason"]
    assert "forged" not in route["reason"]
    assert route["outcome"]["success"] is None and route["next"]["action"] == "observe"


@pytest.mark.parametrize(
    "kind, expected, body",
    [
        ("output_contains", "Saved", "ValueError: Saved"),
        ("output_regex", "Saved$", "ValueError: Saved"),
        ("json_field", "Saved", '{"status": "Saved"}'),
        ("output_contains", "Saved", "Not delivered"),
    ],
)
def test_failed_script_cannot_confirm_an_output_contract(tmp_path, kind, expected, body):
    import json

    result = _failed_reply()
    result.content[0].text = body
    route = _route(tmp_path, VerifySpec(kind=kind, field="status", expect=expected), result)
    (execution,) = route["outcome"]["executions"]
    assert execution["status"] == "failed" and execution["verdict"] == "fail"
    assert route["outcome"]["success"] is False and route["next"]["action"] == "replan"
    assert body in execution["output"]
    (sample,) = (tmp_path / "routing" / "metrics.jsonl").read_text().splitlines()
    assert json.loads(sample)["failure"] == "execution"


@pytest.mark.parametrize("last", ["passed", "mismatch", "stopped"])
def test_decomposed_route_keeps_each_confirmation_recovery_once(tmp_path, last):
    import json

    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.routing.registry.register(TaskPath(
        id="sdk.run", kind=PathKind.API, app="test", intent="complete stage", sdk=SdkSpec(code_template="run"),
        verify=VerifySpec(kind="gui_observe", field="check", expect="Saved"),
    ))
    first = _reply("Saved", recovery=True)
    second = _reply("Saved" if last == "passed" else "Pending", recovery=True)
    second.meta["computer-use"]["interruptedProgress"]["executionId"] = 9
    if last == "stopped":
        _stop(second, "current")
    toolkit.connection.call = AsyncMock(side_effect=[
        _reply("First"), first, _reply("Second"), second,
    ])
    result = asyncio.run(toolkit.call("route_task", {"task": "all", "subtasks": ["complete stage"] * 2}))
    route = json.loads(result.data["content"])
    assert toolkit.connection.call.await_count == 4
    assert result.data["content"].count("Execution #6 ") == result.data["content"].count("Execution #9 ") == 1
    assert route["outcome"]["success"] is {"passed": True, "mismatch": False, "stopped": None}[last]
    assert route["next"]["action"] == {"passed": "done", "mismatch": "replan", "stopped": "ask_user"}[last]
    metrics = [json.loads(line) for line in (tmp_path / "routing" / "metrics.jsonl").read_text().splitlines()]
    assert [sample["path_id"] for sample in metrics] == ["sdk.run", "sdk.run"]
    assert metrics[-1]["failure"] == {"passed": None, "mismatch": "verification", "stopped": "cancelled"}[last]


@pytest.mark.parametrize("printed", [False, True])
def test_only_the_marked_continuation_is_excluded_from_output_verification(tmp_path, printed):
    notice = "Historical capture. Old references are invalid. print(captured_observation_9.read_details())"
    result = _reply(notice)
    if printed:
        result.content.insert(0, TextContent(type="text", text=notice))
    meta = result.meta["computer-use"]
    meta["progress"].update(sessionId="one", workerGeneration=7)
    meta["captureNotices"] = [9]
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="read_details"), result)
    assert route["outcome"]["success"] is printed
    assert notice in route["reason"]
    assert (notice in route["outcome"]["executions"][0]["output"]) is printed


@pytest.mark.parametrize(
    "source", ["current", "older", "omitted", "preparation", "partial", "request", "request_input", "request_release"]
)
def test_long_recovery_keeps_unconfirmed_posts_separate_from_receipt_counts(tmp_path, source):
    reply = _reply("Window " * 900)
    meta = reply.meta["computer-use"]
    entries = [
        {"executionId": n, "completion": "unknown", "receiptCount": 0, "dispatchCount": 0}
        for n in range(1, 12)
    ]
    meta["interruptedProgress"] = entries[-1]
    meta["earlierInterruptedProgress"] = entries[:-1]
    facts = {"inputEventPosted": True, "mouseReleasePosted": True}
    if source == "omitted":
        meta["omittedInterruptions"] = {"count": 1, "dispatchCount": 0, "verifiedCount": 0, **facts}
    else:
        entry = entries[-1] if source == "current" else entries[0]
        step = {"number": 1, "completion": "unknown", "processPreparation": {"mouse": "invoked"}}
        if source == "partial":
            step["nativeRequest"] = {"dispatch": "partial"}
        elif source.startswith("request"):
            step["nativeRequest"] = {"dispatch": "dispatched"}
            if source == "request_input":
                step["nativeRequest"]["inputEventPosted"] = True
            if source == "request_release":
                step["nativeRequest"]["mouseReleasePosted"] = True
        elif source != "preparation":
            step["nativeRequest"] = facts
        entry["steps"] = [step]
    route = _route(tmp_path, None, reply)
    body = route["outcome"]["executions"][0]["output"]
    assert len(body) <= 2000 and "0 dispatched" in body and "Do not replay." in body
    posted = source in ("current", "older", "omitted")
    assert body.count("An input event was posted.") == int(posted or source == "request_input")
    assert body.count("A mouse release was posted.") == int(posted or source == "request_release")
    assert body.count("A native request was dispatched, possibly for preparation.") == int(source.startswith("request"))
    assert body.count("A native request was partially dispatched.") == int(source == "partial")


@pytest.mark.parametrize(
    "source", ["mouseReleasePosted", "inputEventPosted", "partial", "dispatched", "preparation", "receipted"],
)
def test_unconfirmed_native_step_keeps_its_own_dispatch_despite_a_later_verified_noop(tmp_path, source):
    result = _failed_reply(effect="none", refused=True)
    meta = result.meta["computer-use"]
    native = {
        "partial": {"dispatch": "partial", "cleanup": "complete"},
        "dispatched": {"dispatch": "dispatched"},
        "preparation": {"dispatch": "notDispatched"},
        "receipted": {"inputEventPosted": True},
    }.get(source, {source: True})
    # The verified no-op covers a different step except in the receipted control.
    actual = {"coverage": "complete", "omitted_effects": 0, "effects": []}
    receipt = {"status": "verified", "step": 2 if source == "receipted" else 3}
    meta["receipts"] = [{**receipt, "impact": {"attempts": [{"dispatch": "notDispatched", "actual": actual}]}}]
    lost = {"number": 2, "completion": "finished", "failure": {"effect": "possible"}, "nativeRequest": native}
    meta["progress"].update(receiptCount=1, verifiedCount=1, receipts=[receipt], steps=[lost])
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="Saved"), result)
    uncertain = source not in ("preparation", "receipted")
    assert route["outcome"]["success"] is (None if uncertain else False)
    assert route["next"]["action"] == ("observe" if uncertain else "replan")


def test_recovered_post_cannot_decide_the_new_script_outcome(tmp_path):
    from computer_use_agent.outcome import LAST_STEP_UNSENT_MARKER

    result = _failed_reply()
    meta = result.meta["computer-use"]
    meta["failure"]["inputRefusal"] = "outsideViewport"
    step = {"number": 1, "completion": "unknown", "nativeRequest": {"inputEventPosted": True}}
    meta["interruptedProgress"] = {"executionId": 4, "completion": "unknown", "steps": [step], "receiptCount": 0}
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="Saved"), result)
    assert route["outcome"]["success"] is False and route["next"]["action"] == "replan"
    (execution,) = route["outcome"]["executions"]
    assert execution["output"].startswith(LAST_STEP_UNSENT_MARKER)
    assert execution["output"].count("input event was posted") == 1


def _deferred_reply(*, printed=False):
    notice = "Tree: deferred (MCP text budget).\np = captured_observation_9.read_details()\nprint(p)"
    reply = _reply(notice)
    if printed:
        reply.content.insert(0, TextContent(type="text", text=notice))
    meta = reply.meta["computer-use"]
    meta["progress"].update(sessionId="one", workerGeneration=7)
    meta["omittedObservationBlocks"] = [
        {"index": int(printed), "sha256": sha256(notice.encode()).hexdigest(), "capture": 9}
    ]
    return reply


@pytest.mark.parametrize("printed", [False, True])
def test_deferred_read_instructions_are_not_script_output(tmp_path, printed):
    reply = _deferred_reply(printed=printed)
    route = _route(tmp_path, VerifySpec(kind="output_contains", expect="read_details"), reply)
    assert route["outcome"]["success"] is printed
    assert route["reason"].count("captured_observation_9.read_details()") == 1
    assert route["outcome"]["executions"][0]["output"].count(reply.content[0].text) == int(printed)


def test_deferred_script_capture_is_not_advertised_after_worker_replacement(tmp_path):
    confirmation = _reply("Saved 7314")
    confirmation.meta["computer-use"]["progress"].update(sessionId="one", workerGeneration=8)
    spec = VerifySpec(kind="gui_observe", field="check", expect="Saved 7314")
    route = _route(tmp_path, spec, _deferred_reply(), confirmation)
    assert route["outcome"]["success"] is True
    assert "captured_observation_9" not in str(route)
    assert "Do not use earlier capture variables" in route["reason"]


@pytest.mark.parametrize("mode", ["success", "suffix", "shared", "separate"])
def test_routed_captures_and_terminal_are_distinct_from_the_image_note(tmp_path, mode):
    from mcp.types import ImageContent

    old = "Historical capture. Old references are invalid. print(captured_observation_10.read_details())"
    terminal = "ValueError: late\n" + old
    reply = _deferred_reply(printed=True)
    reply.content[0].text += "\n" + old
    reply.content.insert(1, ImageContent(type="image", data="AAAA", mimeType="image/png"))
    meta = reply.meta["computer-use"]
    meta["interruptedProgress"] = _reply("", recovery=True).meta["computer-use"]["interruptedProgress"]
    meta["captureNotices"] = [10]
    if mode == "success":
        reply.content.append(TextContent(type="text", text=old))
    else:
        reply.isError = True
        if mode == "suffix":
            reply.content.append(TextContent(type="text", text=terminal))
            meta["terminalSuffixChars"] = len(terminal)
        else:
            meta["terminalDiagnostic"] = terminal
            if mode == "shared":
                reply.content[2].text += "\n\n[Printed text shortened to show the error.]\n" + terminal
    meta["omittedObservationBlocks"][0].update(index=2, sha256=sha256(reply.content[2].text.encode()).hexdigest())
    route = _route(tmp_path, None, reply)
    body = route["outcome"]["executions"][0]["output"]
    assert "Execution #6" in body and "Do not replay" in body
    assert body.count("ValueError: late") == int(mode != "success")
    for number in (9, 10):
        name = f"captured_observation_{number}.read_details()"
        assert body.count(name) == route["reason"].count(name) == 1
