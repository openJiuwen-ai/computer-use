# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recovery at the public MCP boundary. No fixture issues native desktop input."""

import asyncio
import inspect
import json
import os
import sys
from pathlib import Path

import pytest
from computer_use_mcp.output import OutputBuffer
from computer_use_mcp.session import ExecutionSession

ROOT = Path(__file__).resolve().parents[3]
PROGRESS = "computer-use://execution/progress"


def script_fixture():
    """Exercise real SDK operation boundaries with a controlled, non-native body."""
    import asyncio
    from types import SimpleNamespace

    from computer_use.diagnostics import diagnostic
    from computer_use.errors import ComputerUseError
    from computer_use.interaction.controller import SessionController
    from computer_use.native.lifecycle import CallLifecycle
    from computer_use.session.events import action_completed, observations_before_write

    async def run(request, control):
        if request != "read":
            observations_before_write(controller)
        target = "Window 3 / Element 6"
        receipt = {"status": "dispatched", "target": target, "intent": "click", "detail": "Sent once."}
        cleanup = request in ("cleanup", "delayed_cleanup", "gap_cleanup")
        if cleanup or request in ("read", "refuse"):
            error = ComputerUseError(
                {
                    "code": "execution_unknown" if cleanup else "stale_target",
                    "target": target,
                    "effect": "possible" if cleanup else "none",
                    "detail": "Test failure",
                }
            )
            if cleanup:
                if request == "delayed_cleanup":
                    # Foreground return can deliver a copy with additional cleanup evidence.
                    action_completed({**receipt, "scope_cleanup": "unknown"})
                error.action_receipt = receipt
                error.scope_cleanup = "unknown"
                if request == "gap_cleanup":
                    from computer_use.identity import Record
                    from computer_use.session.events import action_observation_completed, observation_completed

                    observation_completed(
                        {
                            "source": controller,
                            "scope": "fixture",
                            "view": "window",
                            "state": Record(text="Partial result after second click"),
                            "refs": {},
                            "full": False,
                        }
                    )
                    error.observation_status = "partial"
                    error.observation_error = {"detail": "Part of the view is unavailable"}
                    action_observation_completed(error)
            raise error
        if request in ("hold", "posted", "posted_eof", "dispatch_before_cleanup", "positioned"):
            stopped = request == "positioned"
            command = {"kind": "key_sequence" if stopped else "click", "text": "private-field-value"}
            trace = {"traceId": "hold", "method": "execute"}
            diagnostic({"kind": "command_start", **trace, "params": {"command": command}})
            if request in ("posted", "posted_eof"):
                for stage in ("preparation", "input"):
                    event = {
                        "kind": "input_activity", "version": 1, "phase": "didReturn", "stage": stage,
                        "device": "mouse", "transport": "process", "eventRole": "event", "nativeInvoked": True,
                        "target": "private-field-value",
                    }
                    diagnostic({"kind": "backend_diagnostic", "traceId": "hold", "value": event})
            if request == "posted_eof":
                failure = {
                    "code": "execution_unknown",
                    "target": target,
                    "detail": "Lost native reply",
                    "effect": "possible",
                }
                diagnostic(
                    {"kind": "command_end", **trace, "status": "error", "stage": "connection", "failure": failure}
                )
                raise ComputerUseError(failure)
            if request in ("hold", "posted"):
                await asyncio.Event().wait()
            move = {
                "stage": "preparation",
                "device": "mouse",
                "transport": "process",
                "mechanism": "CGEvent.postToPid",
                "state": "invoked",
            }
            events = [move] if stopped else [move, {**move, "stage": "input"}]
            actual = {"coverage": "complete", "omitted_effects": 0, "effects": events}
            evidence = {
                "dispatch": "notDispatched" if stopped else "partial",
                "cleanup": "complete" if stopped else "unknown",
            }
            impact = {"coverage": "complete", "omittedEffects": 0, "effects": events}
            result = {**evidence, "impact": impact, "context": "private native context"}
            diagnostic({"kind": "command_end", **trace, "status": "ok", "result": result})
            if stopped:
                raise ComputerUseError(
                    {
                        "code": "input_unavailable",
                        "target": target,
                        "detail": "Changed focus",
                        "effect": "possible",
                        "impact": {"attempts": [{"actual": actual, **evidence}]},
                    }
                )
            await asyncio.Event().wait()
        action_completed(receipt)
        if request == "defer":

            async def capture():
                from computer_use.identity import Record
                from computer_use.session.events import observation_completed
                from computer_use.session.operations import operation_budget

                with operation_budget():
                    observation_completed(
                        {
                            "source": controller,
                            "scope": "fixture",
                            "view": "window",
                            "state": Record(text="Captured after batch"),
                            "refs": {},
                            "full": False,
                            "afterReceipt": receipt,
                        }
                    )

            return {**receipt, "observation_status": "not_requested", "capture": lambda: asyncio.run(capture())}
        return receipt

    controller = SessionController.__new__(SessionController)
    controller.port = SimpleNamespace()
    controller.port.calls = CallLifecycle(controller.port)
    controller.pipeline = SimpleNamespace(arun=run)
    return lambda request: asyncio.run(controller.run(request))


SETUP = inspect.getsource(script_fixture) + "\nstep = script_fixture()\n"


def progress(result):
    return result["_meta"]["computer-use"]["progress"]


def test_caught_failure_preserves_receipt_before_a_later_unrelated_read_error(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            called = await session.execute(
                SETUP + "step('click')\ntry:\n    step('cleanup')\nexcept Exception:\n    pass\nstep('read')"
            )
            assert called["isError"] and progress(called)["failure"]["effect"] == "none"
            first, failed = progress(called)["steps"]
            assert first["number"] == 1 and failed["number"] == 2
            assert first["sourceId"] == failed["sourceId"]
            assert first["operationId"] != failed["operationId"]
            assert first["outcome"] == "dispatched"
            assert failed["failure"]["scope_cleanup"] == "unknown"
            assert failed["failure"]["receipt"]["target"] == "Window 3 / Element 6"
            assert failed["failure"]["effect"] == "possible"
            assert "Check 2 dispatched actions" in called["content"][-1]["text"]
            assert progress(called)["receiptCount"] == 2
            assert [item["step"] for item in progress(called)["receipts"]] == [1, 2]
            assert len(called["_meta"]["computer-use"]["receipts"]) == 2

            # A script exception or a failed read does not describe a new input.
            read = await session.execute("step('read')")
            assert read["isError"] and not progress(read).get("steps")
            assert progress(read)["receiptCount"] == 0
            raised = await session.execute("raise ValueError('not a write')")
            assert raised["isError"] and not progress(raised).get("steps")
        finally:
            await session.close()

    asyncio.run(run())


def test_receipt_survives_when_print_already_filled_output(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            result = await session.execute(SETUP + f"print('x' * {OutputBuffer.TEXT_LIMIT})\nstep('click')")
            (receipt,) = result["_meta"]["computer-use"]["receipts"]
            assert receipt["status"] == "dispatched"
            (recorded,) = progress(result)["receipts"]
            assert recorded["status"] == "dispatched" and recorded["step"] == 1
            assert "dispatched" in result["content"][-1]["text"]
        finally:
            await session.close()

    asyncio.run(run())


def test_caught_receipt_overflow_preserves_visible_and_missing_actions_through_exit(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            sample = await session.execute(SETUP + "step('click')")
            room = OutputBuffer.TEXT_LIMIT - len(sample["content"][0]["text"].encode()) - 1
            code = SETUP + f"step('click')\nprint('x' * {room})\n"
            caught = "try:\n    step('click')\nexcept RuntimeError:\n    pass\n"
            for ending in ("caught", "refuse", "cleanup", "many", "stop", "reset"):
                missing = 10 if ending == "many" else 2
                script = code + caught * missing
                if ending in ("stop", "reset"):
                    task = session.execute(script + "while True:\n    pass")
                    async with asyncio.timeout(5):
                        while session.read_progress()["progress"]["receiptCount"] < missing + 1:
                            await asyncio.sleep(0.01)
                    if ending == "stop":
                        session._stop_by_user(session.read_progress()["progress"]["executionId"])
                    else:
                        await session.reset()
                    result = await asyncio.wait_for(task, 8)
                else:
                    suffix = f"step('{ending}')" if ending in ("refuse", "cleanup") else ""
                    result = await session.execute(script + suffix)
                record = progress(result)
                count = missing + 1 + (ending == "cleanup")
                assert record["dispatchCount"] == record["receiptCount"] == count
                assert result.get("isError")
                assert record["completion"] == ("unknown" if ending == "reset" else "finished")
                text = "\n".join(block["text"] for block in result["content"])
                assert len(text.encode()) <= OutputBuffer.TEXT_LIMIT
                shown = [1, *range(max(2, count - 7), count + 1)]
                assert text.count("Action [dispatched]") == len(shown)
                assert all(text.count(f"Action [dispatched]: #{number} ") == 1 for number in shown)
                if ending == "many":
                    assert "8 of 10" in text
                if ending == "cleanup":
                    assert "Effect: possible" in text and "Scope cleanup: unknown" in text
                if ending == "refuse":
                    assert "Effect: none" in text and "Check 3 dispatched actions" in text
                if ending == "stop":
                    assert record["stopReason"] == "user_stopped" and "stopped by the user" in text
                if ending == "reset":
                    assert "Completion: unknown" in text
        finally:
            await session.close()

    asyncio.run(run())


def test_progress_is_bounded_independent_of_mutable_results_and_other_sessions(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session, other = ExecutionSession(), ExecutionSession()
        try:
            result = await session.execute(SETUP + "for i in range(11):\n    step('click')")
            assert not result.get("isError"), result
            saved = progress(result)
            assert saved["receiptCount"] == saved["stepCount"] == 11
            assert len(saved["receipts"]) == len(saved["steps"]) == 8
            assert [item["number"] for item in saved["receipts"]] == list(range(4, 12))
            lookup = {"session_id": saved["sessionId"], "execution_id": saved["executionId"]}
            saved["receipts"][0]["target"] = "Caller edit"
            assert session.read_progress(**lookup)["progress"]["receipts"][0]["target"] == "Window 3 / Element 6"
            assert other.read_progress(**lookup)["progress"] is None
            assert other._child is None
            assert progress(await other.execute("pass"))["executionId"] == saved["executionId"]
            assert other.read_progress(**lookup)["progress"] is None
            for _ in range(16):
                await session.execute("pass")
            assert session.read_progress(**lookup)["progress"] is None
            assert session.read_progress()["progress"]["executionId"] == 17
        finally:
            await session.close()
            await other.close()

    asyncio.run(run())


def test_only_returned_events_for_the_active_command_add_submission_evidence():
    from computer_use_mcp.progress import ExecutionProgress, interruption_notice

    record = ExecutionProgress("session", 1, 1)
    record.record_event({"kind": "write_start", "operationId": "op", "step": 1})
    trace = {"method": "execute", "traceId": "native"}
    record.record_event({"kind": "command_start", "operationId": "op", **trace})
    base = {
        "kind": "input_activity", "version": 1, "phase": "didReturn", "nativeInvoked": True, "stage": "input",
        "device": "mouse", "transport": "process", "eventRole": "event", "arbitrary": "private-field-value",
    }

    def stream(token="native", **fields):
        record.record_event({"kind": "backend_diagnostic", "traceId": token, "value": {**base, **fields}})

    stream("other")
    for change in (
        {"kind": "unrelated"}, {"version": 2}, {"phase": "willCall"}, {"nativeInvoked": False},
        {"nativeInvoked": None}, {"stage": "cleanup"}, {"transport": "accessibility"},
        {"device": "clipboard"}, {"eventRole": "release"},
    ):
        stream(**change)
    step = record.steps[0]
    request = step["nativeRequest"]
    assert request == {"traceId": "native", "completion": "unknown"}
    assert "processPreparation" not in step
    stream(stage="preparation")
    assert step["processPreparation"] == {"mouse": "invoked"}
    assert "inputEventPosted" not in request
    stream(device="keyboard", transport="globalHID")
    stream(device="keyboard", transport="globalHID")
    assert request["inputEventPosted"] is True and "dispatch" not in request
    partial = record.snapshot("unknown")
    assert partial["dispatchCount"] == partial["receiptCount"] == 0
    assert "private-field-value" not in json.dumps(partial)
    assert "input event was posted" in interruption_notice({"progress": partial})
    record.record_event({"kind": "command_end", "result": {"dispatch": "partial"}, **trace})
    stream(stage="preparation", device="keyboard")
    assert step["processPreparation"] == {"mouse": "invoked"}
    record.record_event({"kind": "command_start", "method": "execute", "traceId": "next", "operationId": "op"})
    stream()
    assert "inputEventPosted" not in step["nativeRequest"]


@pytest.mark.parametrize(
    "changes, posted",
    [
        ({}, True),
        ({"device": "keyboard", "transport": "globalHID"}, True),
        ({"state": "possible"}, False),
        ({"state": "notInvoked"}, False),
        ({"stage": "preparation"}, False),
        ({"stage": "cleanup"}, False),
        ({"device": "element", "transport": "accessibility"}, False),
    ],
)
def test_interrupted_execute_keeps_returned_impact_without_waiting_for_stderr(changes, posted):
    from computer_use_mcp.progress import ExecutionProgress, interruption_notice

    progress = ExecutionProgress("session", 7, 1)
    progress.record_event({"kind": "write_start", "operationId": "op", "step": 1})
    trace = {"method": "execute", "operationId": "op", "traceId": "pending"}
    progress.record_event({"kind": "command_start", **trace})
    event = {"device": "mouse", "transport": "process", "stage": "input", "state": "invoked", **changes}
    impact = {"coverage": "partial", "effects": [{**event, "mechanism": "private mechanism"}]}
    result = {"dispatch": "unknown", "cleanup": "unknown", "impact": impact}
    progress.record_event({"kind": "command_end", "result": result, **trace})
    progress.record_event({"kind": "sdk_operation_end", "operationId": "op", "status": "error"})
    record = progress.snapshot("finished", failed=True)
    request = record["steps"][-1]["nativeRequest"]
    assert bool(request.get("inputEventPosted")) is posted
    assert record["dispatchCount"] == record["receiptCount"] == 0
    assert "private mechanism" not in json.dumps(record)
    text = interruption_notice({"interruptedProgress": record})
    assert text.count("An input event was posted.") == int(posted)


def test_lost_reply_lists_unreceipted_partial_dispatch_and_post_before_a_later_verified_step():
    from computer_use_mcp.progress import interruption_notice, post_notice, unconfirmed_posts

    record = {
        "executionId": 6,
        "completion": "finished",
        "receiptCount": 1,
        "verifiedCount": 1,
        "receipts": [{"step": 3, "status": "verified", "target": "Window 1"}],
        "steps": [
            {
                "number": 1,
                "completion": "finished",
                "failure": {"effect": "partial"},
                "nativeRequest": {"dispatch": "partial", "cleanup": "complete", "inputEventPosted": True},
            },
            {
                "number": 2,
                "completion": "finished",
                "failure": {"effect": "possible"},
                "nativeRequest": {"inputEventPosted": True},
            },
            {"number": 3, "completion": "finished", "outcome": "verified"},
        ],
    }

    def notice():
        return interruption_notice({"interruptedProgress": record})

    text = notice()
    assert text.count("Step #1 failed. Native request dispatch: partial. Native cleanup: complete.") == 1
    assert text.count("Step #2 failed. An input event was posted.") == 1
    assert "1 verified" in text and "Step #3" not in text
    assert unconfirmed_posts(record) == {"partialDispatch": True, "inputEventPosted": True}
    assert "partially dispatched" in post_notice(unconfirmed_posts(record))
    record["steps"][0]["failure"]["receipt"] = {"status": "dispatched"}
    assert "Step #1" not in notice() and unconfirmed_posts(record) == {"inputEventPosted": True}
    record["receiptCount"] = 2
    record["receipts"].append({"step": 2, "status": "dispatched"})
    assert "Step #2" not in notice() and not unconfirmed_posts(record)


def test_failed_write_after_a_post_loses_neither_the_event_nor_the_earlier_receipt(monkeypatch, tmp_path):
    from computer_use_mcp.progress import interruption_notice, unconfirmed_posts

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            result = await session.execute(SETUP + "step('click')\nstep('posted_eof')")
            record = progress(result)
            assert record["dispatchCount"] == record["receiptCount"] == 1
            assert record["steps"][-1]["nativeRequest"]["inputEventPosted"] is True
            assert record["steps"][-1]["failure"]["effect"] == "possible"
            assert unconfirmed_posts(record) == {"inputEventPosted": True}
            lost = interruption_notice({"interruptedProgress": record})
            assert "Step #2 failed." in lost and "An input event was posted." in lost
            assert "preparation" in lost and "Do not replay." in lost
            assert "private-field-value" not in lost
            caught = await session.execute("try:\n    step('posted_eof')\nexcept Exception:\n    pass")
            assert caught["content"] == [{"type": "text", "text": "Completed (no output)."}]
            assert "An input event was posted." in interruption_notice({"interruptedProgress": progress(caught)})
        finally:
            await session.close()

    asyncio.run(run())


def test_standalone_drag_release_is_a_returned_event_not_a_dispatch_or_cleanup_receipt():
    from computer_use_mcp.progress import ExecutionProgress, interruption_notice, post_notice, unconfirmed_posts

    for intent, transport in (("drag_end", "process"), ("drag_end", "globalHID"), ("drag_move", "process")):
        record = ExecutionProgress("session", 1, 1)
        record.record_event({"kind": "write_start", "operationId": "op", "step": 1})
        record.record_event({"kind": "command_start", "method": "execute", "operationId": "op", "traceId": "drag"})
        release = {
            "kind": "input_activity",
            "version": 1,
            "phase": "didReturn",
            "nativeInvoked": True,
            "stage": "cleanup",
            "device": "mouse",
            "transport": transport,
            "eventRole": "release",
            "intent": intent,
        }

        def stream(record=record, release=release, **changes):
            record.record_event({"kind": "backend_diagnostic", "traceId": "drag", "value": {**release, **changes}})

        stream(intent="click")
        stream(device="keyboard")
        stream(stage="preparation")
        stream(nativeInvoked=False)
        stream(phase="willCall")
        native = record.steps[0]["nativeRequest"]
        assert native == {"traceId": "drag", "completion": "unknown"}
        stream()
        assert native == {"traceId": "drag", "completion": "unknown", "mouseReleasePosted": True}
        assert "A mouse release was posted." in record.pending_notice()
        record.record_event({"kind": "command_end", "traceId": "drag", "stage": "connection", "status": "error"})
        record.record_event({"kind": "sdk_operation_end", "operationId": "op", "status": "error"})
        state = record.snapshot("unknown")
        assert state["receiptCount"] == state["dispatchCount"] == 0
        assert state["steps"][0]["nativeRequest"]["completion"] == "unknown"
        assert unconfirmed_posts(state) == {"mouseReleasePosted": True}
        notice = interruption_notice({"progress": state})
        assert post_notice(unconfirmed_posts(state)) in notice
        assert "A mouse release was posted." in notice and "An input event was posted." not in notice
        assert "A mouse release was posted." in record.pending_notice()
        record.record_receipt({"status": "dispatched", "step": 1})
        assert not record.pending_notice()
        assert not unconfirmed_posts(record.snapshot("unknown"))
        assert "A mouse release was posted." not in interruption_notice({"progress": record.snapshot("unknown")})


@pytest.mark.parametrize("phase", ["hold", "posted"])
def test_cancellation_then_probe_preserves_matching_interruption_over_stdio(tmp_path, phase):
    """Accept the actual cancelled RPC as-is. Recovery cannot rely on its late body."""

    async def run():
        child = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "computer_use_mcp",
            "--no-allow-global-input",
            cwd=ROOT,
            env={**os.environ, "COMPUTER_USE_LOG_DIR": str(tmp_path)},
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        try:

            async def send(method, params, request=None):
                message = {"jsonrpc": "2.0", "method": method, "params": params}
                if request is not None:
                    message["id"] = request
                child.stdin.write((json.dumps(message) + "\n").encode())
                await child.stdin.drain()

            async def read(request):
                while True:
                    message = json.loads(await asyncio.wait_for(child.stdout.readline(), 15))
                    if message.get("id") == request:
                        return message
                    assert "id" not in message, message

            async def resource(request, uri=PROGRESS):
                await send("resources/read", {"uri": uri}, request)
                result = await read(request)
                return json.loads(result["result"]["contents"][0]["text"])

            await send(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "progress-test", "version": "1"},
                },
                1,
            )
            assert "result" in await read(1)
            await send("notifications/initialized", {})
            assert (await resource(2))["progress"] is None
            await send("resources/list", {}, 3)
            assert PROGRESS in [item["uri"] for item in (await read(3))["result"]["resources"]]
            code = SETUP + f"step('click')\nstep({phase!r})"
            await send("tools/call", {"name": "computer_use", "arguments": {"code": code}}, 4)
            async with asyncio.timeout(10):
                while True:
                    live = (await resource(5))["progress"]
                    if live and len(live.get("steps", [])) == 2:
                        request = live["steps"][-1].get("nativeRequest")
                        if request and (phase == "hold" or request.get("inputEventPosted")):
                            break
                    await asyncio.sleep(0.05)
            assert live["completion"] == "running"
            assert "private-field-value" not in json.dumps(live)
            await send("notifications/cancelled", {"requestId": 4, "reason": "test"})
            assert "error" in await read(4)
            await send("tools/call", {"name": "computer_use", "arguments": {"code": "probe = 17"}}, 6)
            probe = (await read(6))["result"]
            assert not probe.get("isError"), probe
            after = await resource(7)
            assert after["progress"] == progress(probe)
            recovered = after["interruptedProgress"]
            assert recovered["completion"] == "unknown"
            assert recovered["executionId"] == live["executionId"]
            assert recovered["workerGeneration"] != progress(probe)["workerGeneration"]
            assert recovered["receiptCount"] == 1
            assert recovered["steps"][-1]["completion"] == "unknown"
            assert recovered["steps"][-1]["nativeRequest"]["completion"] == "unknown"
            if phase == "posted":
                assert recovered["steps"][-1]["nativeRequest"]["inputEventPosted"] is True
                assert recovered["steps"][-1]["processPreparation"] == {"mouse": "invoked"}
            else:
                assert "inputEventPosted" not in recovered["steps"][-1]["nativeRequest"]
                assert "processPreparation" not in recovered["steps"][-1]
            uri = f"{PROGRESS}?sessionId={live['sessionId']}&executionId={live['executionId']}"
            assert (await resource(8, uri))["progress"] == recovered
            await send("tools/call", {"name": "computer_use", "arguments": {"code": "print(probe)"}}, 9)
            assert (await read(9))["result"]["content"][0]["text"] == "17"
            for number in (10, 11):
                await send("tools/call", {"name": "computer_use_reset", "arguments": {}}, number)
                reset = (await read(number))["result"]
                assert reset["_meta"]["computer-use"]["interruptedProgress"] == recovered
                assert "unknown" in reset["content"][0]["text"].lower()
            assert "private-field-value" not in json.dumps(recovered)
        finally:
            child.stdin.close()
            await asyncio.wait_for(child.wait(), 10)

    asyncio.run(run())


def test_transport_loss_after_native_reply_keeps_dispatch_without_synthesizing_an_action(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            task = session.execute(SETUP + "step('dispatch_before_cleanup')")
            async with asyncio.timeout(5):
                while True:
                    current = session.read_progress()["progress"]
                    if (
                        current.get("steps")
                        and current["steps"][-1].get("nativeRequest", {}).get("completion") == "finished"
                    ):
                        break
                    await asyncio.sleep(0.01)
            session._child.kill()
            result = await task
            recovered = progress(result)
            assert recovered["completion"] == "unknown" and recovered["receipts"] == []
            (step,) = recovered["steps"]
            assert step["completion"] == "unknown"
            assert step["nativeRequest"]["dispatch"] == "partial"
            assert step["nativeRequest"]["cleanup"] == "unknown"
            assert step["processPreparation"] == {"mouse": "invoked"}
            assert "private" not in json.dumps(recovered)
            assert "partial" in result["content"][-1]["text"]
            await session.execute("pass")
            reset = await session.reset()
            assert "Native request dispatch: partial" in reset["content"][0]["text"]
            assert "mouse event was sent to the target process during preparation" in reset["content"][0]["text"]
        finally:
            await session.close()

    asyncio.run(run())


def test_executions_cannot_claim_earlier_mutable_failure_evidence(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            reply = await session.execute(SETUP + "step('cleanup')")
            metadata = reply["_meta"]["computer-use"]
            metadata["failure"]["receipt"]["target"] = "caller edit"
            saved = session.read_progress()["progress"]
            assert saved["failure"]["receipt"]["target"] == "Window 3 / Element 6"
            assert saved["failure"]["scope_cleanup"] == "unknown"
            assert "".join(item["text"] for item in reply["content"]).count("Action [dispatched]") == 1
            assert len(saved["receipts"]) == 1
            delayed = await session.execute("step('delayed_cleanup')")
            assert "".join(item["text"] for item in delayed["content"]).count("Action [dispatched]") == 1
            assert progress(delayed)["receipts"][0]["scope_cleanup"] == "unknown"
        finally:
            await session.close()

    asyncio.run(run())


def test_interruption_diagnostic_survives_a_full_print_without_exceeding_budget(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            task = session.execute(SETUP + f"print('x' * {OutputBuffer.TEXT_LIMIT})\nstep('hold')")
            async with asyncio.timeout(5):
                while not session.read_progress()["progress"].get("steps"):
                    await asyncio.sleep(0.01)
            await session.reset()
            result = await task
            delivered = "".join(item["text"] for item in result["content"])
            assert "Code dispatch: sent. Completion: unknown." in delivered
            assert progress(result)["receipts"] == []
            assert len(delivered.encode()) <= OutputBuffer.TEXT_LIMIT
            assert "unknown" in result["_meta"]["computer-use"]["terminalDiagnostic"]
            # The worker never acknowledged an observation. A legacy fallback
            # must not classify interrupted stdout by its visible text.
            assert result["_meta"]["computer-use"]["observationBlocks"] == []
        finally:
            await session.close()

    asyncio.run(run())


def test_unstarted_worker_does_not_report_an_earlier_script_or_send_the_call(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            success = progress(await session.execute(SETUP + "step('click')"))
            await session.reset()
            call = session.execute("raise AssertionError('must not run')")
            interrupted = await session.reset()
            result = await call
            assert progress(result)["completion"] == "not_started"
            assert progress(result)["receipts"] == []
            assert progress(result) == progress(interrupted)
            assert progress(result)["executionId"] != success["executionId"]
        finally:
            await session.close()

    asyncio.run(run())


def test_esc_round_trip_preserves_receipts_and_halts_the_remaining_script(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            task = session.execute(SETUP + "step('click')\nwhile True:\n    pass\nstep('click')")
            async with asyncio.timeout(5):
                while not session.read_progress()["progress"].get("receipts"):
                    await asyncio.sleep(0.01)
            session._stop_by_user(session.read_progress()["progress"]["executionId"])
            assert session.read_progress()["progress"]["stopReason"] == "user_stopped"
            result = await asyncio.wait_for(task, 8)
            assert result["isError"] and "stopped by the user" in result["content"][0]["text"]
            assert progress(result)["receiptCount"] == 1
            assert progress(result)["stopReason"] == "user_stopped"
            assert session.read_progress()["progress"] == progress(result)
            assert "Do not continue" in (await session.reset())["content"][0]["text"]
        finally:
            await session.close()

    asyncio.run(run())


def test_progress_retains_identity_without_unbounded_control_data(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            result = await session.execute(
                "from computer_use.session.events import action_completed\n"
                "action_completed({'target': 'Window 2 / Element 8', 'detail': 'dispatched', "
                "'status': 'dispatched', 'intent': 'click', 'observed_control': "
                "{'role': 'button', 'name': 'Save', 'identifier': 'submit', "
                "'payload': 'private payload' * 5000}})"
            )
            saved = progress(result)
            (retained,) = saved["receipts"]
            assert retained["observed_control"] == {"role": "button", "name": "Save", "identifier": "submit"}
            assert len(json.dumps(saved)) < 4096
            assert "private payload" not in json.dumps(session.read_progress())
        finally:
            await session.close()

    asyncio.run(run())


def test_late_terminal_reply_cannot_complete_another_call_in_the_same_worker(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            previous = progress(await session.execute(SETUP))
            task = session.execute("step('hold')")
            async with asyncio.timeout(5):
                while not session.read_progress()["progress"].get("steps"):
                    await asyncio.sleep(0.01)
            reader = asyncio.StreamReader()
            for event in (
                {"receipt": {"target": "stale", "status": "dispatched"}},
                {"content": [{"type": "text", "text": "stale"}]},
            ):
                payload = json.dumps({"executionId": previous["executionId"], **event}).encode()
                reader.feed_data(len(payload).to_bytes(4, "big") + payload)
            receive = asyncio.create_task(session._receive(session._child, reader, session._worker))
            await asyncio.sleep(0)
            receive.cancel()
            await asyncio.gather(receive, return_exceptions=True)
            current = session.read_progress()["progress"]
            assert current["completion"] == "running" and current["receipts"] == []
            await session.reset()
            assert progress(await task)["completion"] == "unknown"
        finally:
            await session.close()

    asyncio.run(run())


def test_deferred_delivery_remains_linked_after_refusal_and_a_later_probe(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            result = await session.execute(
                SETUP + "deferred = step('defer')\ntry:\n    step('refuse')\nexcept Exception:\n    pass\n"
                "deferred['capture']()"
            )
            assert not result.get("isError"), result
            saved = progress(result)
            first, refused = saved["steps"]
            assert first["observationStatus"] == "not_requested" and refused["failure"]["effect"] == "none"
            (mark,) = result["_meta"]["computer-use"]["observationBlocks"]
            (receipt,) = saved["receipts"]
            assert mark["capturedAfterAction"] == receipt["number"] and first["number"] == receipt["step"]
            assert receipt["deliveredBlocks"] == [mark["index"]]
            assert result["content"][mark["index"]]["text"] == "Captured after batch"
            await session.execute("pass")
            assert (
                session.read_progress(session_id=saved["sessionId"], execution_id=saved["executionId"])["progress"]
                == saved
            )
        finally:
            await session.close()

    asyncio.run(run())


def test_esc_notice_fits_even_when_print_filled_the_entire_reply(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            task = session.execute(f"print('x' * {OutputBuffer.TEXT_LIMIT})\nwhile True:\n    pass")
            async with asyncio.timeout(5):
                while session._pending is None or not session._pending["output"].content:
                    await asyncio.sleep(0.01)
            session._stop_by_user(session.read_progress()["progress"]["executionId"])
            result = await asyncio.wait_for(task, 8)
            body = "".join(item["text"] for item in result["content"])
            assert result["isError"] and "stopped by the user" in body
            assert progress(result)["stopReason"] == "user_stopped"
            assert len(body.encode()) <= OutputBuffer.TEXT_LIMIT
        finally:
            await session.close()

    asyncio.run(run())


def test_esc_diagnostic_merged_into_tree_cannot_be_trimmed_as_observation(monkeypatch):
    import hashlib

    monkeypatch.setattr(OutputBuffer, "BLOCK_LIMIT", 1)
    text = "Window 0\nTree: full\nKeep the stop"
    result = {"content": [{"type": "text", "text": text}]}
    meta = {"observationBlocks": [{"index": 0, "sha256": hashlib.sha256(text.encode()).hexdigest()}]}
    ExecutionSession._stopped_output(result, OutputBuffer(), meta)
    (block,) = result["content"]
    assert "stopped by the user" in block["text"] and text in block["text"]
    assert meta["observationBlocks"] == []


def nested_input_fixture():
    """An older desktop driver delegates one global key press to the bound write pipeline."""
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from computer_use.client.factory import session_controller
    from computer_use.interaction.requests import ComputerInput
    from computer_use.native.contracts import HostPolicy, Intent
    from computer_use.native.transport import ConnectionPort

    connection = SimpleNamespace(
        protocol_version=6, session="session", platform="linux", capabilities=(), session_identity=(1, "session"),
        connect=AsyncMock(return_value={"session": "session"}),
    )
    controller = session_controller(ConnectionPort(connection, HostPolicy()))
    controller.desktop = SimpleNamespace(
        target=lambda coordinates: "capture",
        observed=lambda _: {"binding": {"session": "session"}},
        reset=lambda: None,
    )
    controller.engine.execute = AsyncMock(return_value={"status": "dispatched", "target": "Desktop", "detail": "Sent."})
    asyncio.run(controller.run(ComputerInput(Intent("key", {"key": "t"}, True))))
    controller.engine.execute.assert_awaited_once()


def test_nested_write_boundary_does_not_create_an_unfinished_extra_step(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            result = await session.execute(inspect.getsource(nested_input_fixture) + "\nnested_input_fixture()")
            assert not result.get("isError"), result
            record = progress(result)
            assert record["stepCount"] == record["receiptCount"] == 1
            assert record["steps"][0]["completion"] == "finished"
            assert record["receipts"][0]["step"] == 1
        finally:
            await session.close()

    asyncio.run(run())


def test_late_cleanup_receipt_precedes_its_partial_read_and_gap(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            result = await session.execute(SETUP + "step('click')\nstep('gap_cleanup')")
            assert result.get("isError"), result
            text = "\n".join(block["text"] for block in result["content"])
            assert text.index("#2") < text.index("Partial result after") < text.index("Related observation [partial]")
            assert text.count("Related observation [partial]") == 1
            first, second = progress(result)["receipts"]
            assert not first.get("deliveredBlocks")
            (index,) = second["deliveredBlocks"]
            assert result["content"][index]["text"] == "Partial result after second click"
        finally:
            await session.close()

    asyncio.run(run())


def test_interleaved_observations_use_the_final_utf8_budget_without_resetting_the_worker(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            # Independent sources retain both captures. They separate receipts
            # in the reply, but the progress stream first merges all receipts.
            code = "step('defer')['capture']()\nother('defer')['capture']()\nstep('click')\n"
            sample = await session.execute(SETUP + "other = script_fixture()\n" + code)
            initial = progress(sample)
            room = OutputBuffer.TEXT_LIMIT - sum(len(block["text"].encode()) for block in sample["content"]) - 1
            for extra, failure, terminal in (
                (-1, "", None),
                (0, "", None),
                (0, "raise ValueError('末步失败')", "ValueError: 末步失败"),
                (1, "", "Tree: deferred"),
            ):
                count, tail = divmod(room + extra, len("窗".encode()))
                bulk = f"print('窗' * {count} + 'x' * {tail})\n"
                result = await session.execute(code + bulk + failure)
                record = progress(result)
                assert record["completion"] == "finished" and record["workerGeneration"] == initial["workerGeneration"]
                assert record["dispatchCount"] == record["receiptCount"] == 3
                assert bool(result.get("isError")) == bool(terminal)
                blocks = [block["text"] for block in result["content"]]
                size = sum(len(block.encode()) for block in blocks)
                if terminal:
                    assert size <= OutputBuffer.TEXT_LIMIT
                    assert terminal in blocks[-1] and terminal in result["_meta"]["computer-use"]["terminalDiagnostic"]
                else:
                    assert size == OutputBuffer.TEXT_LIMIT + extra
                text = "\n".join(blocks)
                assert all(f"Action [dispatched]: #{number} " in text for number in (1, 2, 3))
                links = [receipt.get("deliveredBlocks", []) for receipt in record["receipts"]]
                assert links == [[1], [3] if extra <= 0 else [], []]
                assert session.read_progress(
                    session_id=record["sessionId"], execution_id=record["executionId"]
                )["progress"] == record
        finally:
            await session.close()

    asyncio.run(run())


def test_interruption_keeps_dispatch_count_when_the_receipt_falls_out_of_the_tail():
    from computer_use_mcp.progress import ProgressHistory, interruption_notice

    history = ProgressHistory()
    history.start(3, 2)
    history.current.record_receipt({"number": 1, "status": "dispatched", "target": "First"})
    for index in range(2, 18):
        history.current.record_receipt({"number": index, "status": "verified", "target": "Other"})
    record = history.finish("unknown")
    assert all(item["status"] == "verified" for item in record["receipts"])
    notice = interruption_notice({"progress": record})
    assert "17 action receipts" in notice and "1 dispatched" in notice
    assert "completion unknown" in notice and "Do not replay" in notice

    for key in ("progress", "interruptedProgress"):
        stopped = interruption_notice({key: {**record, "stopReason": "user_stopped"}})
        assert "17 action receipts" in stopped and "1 dispatched" in stopped and "16 verified" in stopped
        assert "Other [verified]" in stopped
        assert stopped.endswith("stopped by the user. Do not continue.") and "Do not replay" not in stopped


def test_finished_recovery_reports_lost_reply_only_for_a_specific_interruption():
    from computer_use_mcp.progress import ProgressHistory, interruption_notice

    history = ProgressHistory()
    history.start(4, 2)
    history.current.record_receipt({"number": 1, "status": "dispatched", "target": "First"})
    finished = history.finish("finished", failed=True, failure={"effect": "none"})
    assert not interruption_notice({"progress": finished})
    notice = interruption_notice({"interruptedProgress": finished})
    assert "Execution #4" in notice and "error" in notice and "1 dispatched" in notice
    assert "Do not replay" in notice and "completion unknown" not in notice
    stopped = interruption_notice({"interruptedProgress": {**finished, "stopReason": "user_stopped"}})
    assert "Do not continue" in stopped and "Do not replay" not in stopped


def test_cancellation_after_a_worker_result_cannot_reset_the_next_reserved_script(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        second = []
        finish = session._finish

        def start_next(result, *, interrupted=False):
            finish(result, interrupted=interrupted)
            # The first result is committed. The next request arrives before
            # the first waiting RPC has resumed to deliver that result.
            if not second and not interrupted:
                second.append(session.execute("print(marker)"))
                first.cancel()

        monkeypatch.setattr(session, "_finish", start_next)
        try:
            first = session.execute("marker = 'preserve'")
            await asyncio.gather(first, return_exceptions=True)
            assert first.cancelled()
            next_result = await second[0]
            assert not next_result.get("isError"), next_result["content"]
            assert next_result["content"][0]["text"] == "preserve"
        finally:
            await session.close()

    asyncio.run(run())


def test_reference_client_cancels_the_original_request_with_eager_task_start(tmp_path):
    from computer_use_agent import AgentConfig
    from computer_use_agent.connection import McpConnection

    if not hasattr(asyncio, "eager_task_factory"):
        pytest.skip("Eager task start requires Python 3.12 or later")

    async def run():
        connection = McpConnection(AgentConfig(allow_global_input=False).mcp_config())
        try:
            ready = await connection.call("computer_use", {"code": "print('ready')"})
            assert not ready.isError
            marker = tmp_path / "sent"
            code = SETUP + f"step('click')\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\nstep('hold')"
            loop = asyncio.get_running_loop()
            original = loop.get_task_factory()
            loop.set_task_factory(asyncio.eager_task_factory)
            try:
                waiting = asyncio.create_task(connection.call("computer_use", {"code": code}))
            finally:
                loop.set_task_factory(original)
            async with asyncio.timeout(10):
                while not marker.exists():
                    if waiting.done():
                        raise AssertionError(await waiting)
                    await asyncio.sleep(0.01)
            waiting.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiting
            for _ in range(60):
                response = await connection.session.read_resource(PROGRESS)
                record = json.loads(response.contents[0].text)["progress"]
                if record["completion"] != "running":
                    break
                await asyncio.sleep(0.02)
            assert record["completion"] == "unknown" and record["dispatchCount"] == 1
            probe = await connection.call("computer_use", {"code": "print('ready again')"})
            assert not probe.isError and probe.meta["computer-use"]["interruptedProgress"] == record
        finally:
            await connection.close()

    asyncio.run(run())


def test_reference_client_cancel_before_send_does_not_reset_the_last_script():
    from computer_use_agent import AgentConfig
    from computer_use_agent.connection import McpConnection

    async def run():
        connection = McpConnection(AgentConfig(allow_global_input=False).mcp_config())
        loop = asyncio.get_running_loop()
        original = loop.get_task_factory()

        def cancel_before_start(loop, coroutine, **options):
            loop.set_task_factory(original)
            task = asyncio.Task(coroutine, loop=loop, **options)
            task.cancel()
            return task

        try:
            ready = await connection.call("computer_use", {"code": "marker = 'original'"})
            assert not ready.isError
            loop.set_task_factory(cancel_before_start)
            with pytest.raises(asyncio.CancelledError):
                await connection.call("computer_use", {"code": "marker = 'unexpected'"})
            probe = await connection.call("computer_use", {"code": "print(marker)"})
            assert not probe.isError and probe.content[0].text == "original"
            assert "interruptedProgress" not in probe.meta["computer-use"]
        finally:
            loop.set_task_factory(original)
            await connection.close()

    asyncio.run(run())


def test_reference_client_notifies_even_from_a_cancelled_anyio_scope(tmp_path):
    from anyio import CancelScope

    from computer_use_agent import AgentConfig
    from computer_use_agent.connection import McpConnection

    async def run():
        connection = McpConnection(AgentConfig(allow_global_input=False).mcp_config())
        try:
            ready = await connection.call("computer_use", {"code": "print('ready')"})
            assert not ready.isError
            marker = tmp_path / "sent"
            code = SETUP + f"step('click')\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\nstep('hold')"

            async def after_dispatch(scope):
                while not marker.exists():
                    await asyncio.sleep(0.01)
                scope.cancel()

            async with asyncio.timeout(10):
                with CancelScope() as scope:
                    stop = asyncio.create_task(after_dispatch(scope))
                    await connection.call("computer_use", {"code": code})
                await stop
            assert scope.cancelled_caught
            for _ in range(60):
                response = await connection.session.read_resource(PROGRESS)
                record = json.loads(response.contents[0].text)["progress"]
                if record["completion"] != "running":
                    break
                await asyncio.sleep(0.02)
            assert record["completion"] == "unknown" and record["dispatchCount"] == 1
        finally:
            await connection.close()

    asyncio.run(run())


def test_preparation_evidence_keeps_only_reported_process_events_until_success():
    from computer_use_mcp.progress import ExecutionProgress
    from computer_use_mcp.receipts import process_preparation_lines

    move = {"stage": "preparation", "device": "mouse", "transport": "process", "state": "invoked"}
    record = ExecutionProgress("session", 1, 1)
    record.record_event({"kind": "write_start", "operationId": "op", "step": 1})

    def reply(token, *events):
        trace = {"method": "execute", "traceId": token}
        record.record_event({"kind": "command_start", "operationId": "op", **trace})
        result = {"preparation": ["mouse event sent"], "impact": {"effects": events}}
        record.record_event({"kind": "command_end", "status": "ok", "result": result, **trace})
        return record.steps[0].get("processPreparation", {})

    assert not reply(
        "unrelated",
        {**move, "stage": "cleanup"},
        {**move, "stage": "input"},
        {**move, "device": "focus"},
        {**move, "device": "private-field-value"},
        {**move, "state": "notInvoked"},
        {**move, "transport": "globalHID"},
    )
    possible = reply("first", {**move, "state": "possible"})
    assert possible == {"mouse": "possible"}
    assert "A mouse event may have been sent" in next(process_preparation_lines(possible))
    assert reply("second", move, {**move, "state": "possible"}) == {"mouse": "invoked"}
    assert reply("third", {**move, "device": "keyboard"}) == {"mouse": "invoked", "keyboard": "invoked"}
    assert reply("later") == {"mouse": "invoked", "keyboard": "invoked"}
    record.record_event({"kind": "sdk_operation_end", "operationId": "op", "outcome": "dispatched"})
    assert "processPreparation" not in record.steps[0]


def test_positioning_before_a_failed_key_keeps_the_preparation_only_on_its_step(monkeypatch, tmp_path):
    from computer_use_mcp.progress import interruption_notice

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            called = await session.execute(SETUP + "step('click')\nstep('positioned')")
            assert called["isError"]
            failure = called["_meta"]["computer-use"]["failure"]
            assert failure["inputRefusal"] == "notDispatched"
            assert failure["effect"] == "possible"
            text = called["content"][-1]["text"]
            assert "Requested input was not dispatched." in text
            assert text.count("A mouse event was sent to the target process during preparation.") == 1
            assert "keyboard event" not in text
            record = progress(called)
            assert record["receiptCount"] == record["dispatchCount"] == 1
            prior, failed = record["steps"]
            assert "processPreparation" not in prior
            assert failed["processPreparation"] == {"mouse": "invoked"}
            assert failed["nativeRequest"]["dispatch"] == "notDispatched"
            assert "private-field-value" not in json.dumps(record)
            lost = interruption_notice({"interruptedProgress": record})
            assert "Step #2" in lost and "mouse event was sent to the target process during preparation" in lost
            assert session.read_progress()["progress"] == record
        finally:
            await session.close()

    asyncio.run(run())


def test_native_dispatch_is_not_an_input_or_receipt_and_is_superseded_by_a_same_step_receipt():
    from computer_use_mcp.progress import aggregate_posts, unconfirmed_posts

    step = {"number": 2, "completion": "unknown", "nativeRequest": {"dispatch": "dispatched"}}
    record = {"steps": [step], "receipts": [{"step": 1, "status": "verified"}]}
    facts = {"requestDispatched": True}
    assert unconfirmed_posts(record) == facts
    step.update(completion="finished", failure={"effect": "possible"})
    assert unconfirmed_posts(record) == facts
    step["nativeRequest"]["dispatch"] = "notDispatched"
    assert not unconfirmed_posts(record)
    step["nativeRequest"]["dispatch"] = "dispatched"
    record["receipts"].append({"step": 2, "status": "dispatched"})
    assert not unconfirmed_posts(record)
    assert aggregate_posts({**facts, "count": 1, "mouseReleasePosted": 1, "inputEventPosted": "yes"}) == facts
    assert not aggregate_posts(None)


@pytest.mark.parametrize(
    "dispatch, posted, message",
    [
        ("unknown", "inputEventPosted", "An input event was posted."),
        ("unknown", "mouseReleasePosted", "A mouse release was posted."),
        ("notDispatched", "mouseReleasePosted", "A mouse release was posted."),
    ],
)
def test_native_reply_does_not_erase_an_independently_reported_post(dispatch, posted, message):
    from computer_use_mcp.progress import cooperative_stop_notice, interruption_notice, unconfirmed_posts

    native = {"completion": "finished", "dispatch": dispatch, "cleanup": "unknown", posted: True}
    step = {"number": 1, "completion": "finished", "failure": {"effect": "unknown"}, "nativeRequest": native}
    record = {"executionId": 7, "completion": "finished", "replyInterrupted": True, "steps": [step], "receipts": []}
    for notice in (cooperative_stop_notice(record), interruption_notice({"progress": record})):
        assert notice.count(message) == 1 and f"Native request dispatch: {dispatch}." in notice
        assert "Native cleanup: unknown." in notice
    assert unconfirmed_posts(record) == {posted: True}
    native.pop(posted)
    assert not unconfirmed_posts(record)
    assert "was posted" not in cooperative_stop_notice(record)


def test_short_notice_keeps_only_reported_events_after_a_native_request_was_dispatched():
    from computer_use_mcp.progress import incomplete_steps

    request = {"dispatch": "dispatched", "cleanup": "complete"}
    steps = [{"number": 1, "completion": "unknown", "nativeRequest": request}]
    before = incomplete_steps(steps, [])
    assert "Native request dispatch: dispatched." in before and "was posted" not in before
    for key, event in (("inputEventPosted", "An input event"), ("mouseReleasePosted", "A mouse release")):
        steps[0]["nativeRequest"] = {**request, key: True}
        notice = incomplete_steps(steps, [], brief=True)
        assert f"{event} was posted." in notice and notice.count("was posted.") == 1
        assert "Native request dispatch: dispatched." in notice and "Native cleanup: complete." in notice


@pytest.mark.parametrize("first", ["partial", "receipted", "preparation", "late"])
def test_evicted_steps_preserve_only_unreceipted_posts_and_no_target_data(first):
    from computer_use_mcp.progress import ExecutionProgress, interruption_notice, unconfirmed_posts

    record = ExecutionProgress("s", 7, 0)
    for number in range(1, 19):
        operation = f"private-{number}"
        trace = {"operationId": operation, "traceId": operation, "method": "execute"}
        record.record_event({"kind": "write_start", "operationId": operation, "step": number})
        record.record_event({"kind": "command_start", **trace})
        dispatched = number == 1 and first != "preparation"
        dispatch = "partial" if dispatched else "notDispatched"
        record.record_event({"kind": "command_end", "result": {"dispatch": dispatch}, **trace})
        if number == 1 and first == "receipted":
            record.record_receipt({"step": number, "number": 1, "status": "dispatched"})
        if first == "late":
            if number == 1:
                continue
            if number == 9:
                record.record_receipt({"step": 1, "number": 1, "status": "dispatched"})
        failure = {"effect": "partial" if dispatched else "none"}
        record.record_event({
            "kind": "sdk_operation_end", "operationId": operation, "status": "error", "failure": failure,
        })
        if number == 8:
            assert "omittedStepPosts" not in record.snapshot()
    saved = record.snapshot("finished", failed=True)
    assert len(saved["steps"]) == 8 and saved["steps"][0]["number"] == 11
    assert saved["dispatchCount"] == saved["receiptCount"] == int(first in ("receipted", "late"))
    expected = {"partialDispatch": True} if first == "partial" else {}
    assert saved.get("omittedStepPosts", {}) == unconfirmed_posts(saved) == expected
    assert ("omittedStepPosts" in saved) is bool(expected)
    for notice in (record.pending_notice(), interruption_notice({"interruptedProgress": saved})):
        assert notice.count("partially dispatched") == int(bool(expected))
        assert "private-" not in notice


@pytest.mark.parametrize("late", ["receipt", "failure", "native_reply"])
def test_cancel_still_drains_a_write_displaced_by_eight_other_completions(late):
    from types import SimpleNamespace

    from computer_use_mcp.progress import ExecutionProgress, unconfirmed_posts

    evidence = ExecutionProgress("s", 7, 0)
    evidence.record_event({"kind": "write_start", "step": 1, "operationId": "early"})
    trace = {"operationId": "early", "traceId": "early-trace", "method": "execute"}
    evidence.record_event({"kind": "command_start", **trace})
    reply = {"kind": "command_end", **trace, "result": {"dispatch": "dispatched"}}
    if late != "native_reply":
        evidence.record_event(reply)

    for step in range(2, 10):
        key = {"operationId": str(step)}
        evidence.record_event({"kind": "write_start", "step": step, **key})
        evidence.record_receipt({"step": step, "number": step - 1, "status": "verified"})
        evidence.record_event({"kind": "sdk_operation_end", "status": "ok", "outcome": "verified", **key})

    async def cancel():
        sent = []
        session = SimpleNamespace(_child=SimpleNamespace(returncode=None), _writer=SimpleNamespace(write=sent.append))
        pending = {"sent": True, "evidence": evidence, "id": 7, "userStopped": False}
        drain = ExecutionSession._cancel_write(session, pending)
        assert drain is not None and len(sent) == 1
        drain.cancel()

    asyncio.run(cancel())
    if late == "native_reply":
        assert not unconfirmed_posts(evidence.snapshot())
        evidence.record_event(reply)
    current = evidence.snapshot()
    assert [step["number"] for step in current["steps"]] == list(range(2, 10))
    assert "early" not in str(current)
    assert unconfirmed_posts(current) == {"requestDispatched": True}
    assert "A native request was dispatched" in evidence.pending_notice()

    if late == "receipt":
        evidence.record_receipt({"step": 1, "number": 9, "status": "dispatched"})
        assert not unconfirmed_posts(evidence.snapshot())
    evidence.record_event({"kind": "sdk_operation_end", "status": "error", "operationId": "early"})
    assert not evidence.writing
    expected = {} if late == "receipt" else {"requestDispatched": True}
    assert unconfirmed_posts(evidence.snapshot("finished", failed=True)) == expected


@pytest.mark.parametrize("receipted", [True, False])
def test_cancel_during_read_keeps_its_write_receipt_when_earlier_clicks_complete_later(receipted):
    from computer_use_mcp.progress import ExecutionProgress, unconfirmed_posts

    progress = ExecutionProgress("s", 7, 0)
    for step in range(1, 10):
        progress.record_event({"kind": "write_start", "step": step, "operationId": str(step)})
    trace = {"operationId": "9", "traceId": "last", "method": "execute"}
    progress.record_event({"kind": "command_start", **trace})
    progress.record_event({
        "kind": "command_end", **trace, "result": {"dispatch": "dispatched", "cleanup": "complete"},
    })
    # The last write can reach its automatic read while the first eight are
    # still awaiting native replies. A verified reopen has no write step.
    first = {"status": "dispatched", "step": 9} if receipted else {"status": "verified"}
    progress.record_receipt({"number": 1, **first})
    expected = {} if receipted else {"requestDispatched": True}
    assert unconfirmed_posts(progress.snapshot()) == expected
    for step in range(1, 9):
        progress.record_receipt({"number": step + 1, "step": step, "status": "dispatched"})
        progress.record_event({
            "kind": "sdk_operation_end", "status": "ok", "outcome": "dispatched", "operationId": str(step),
        })

    interrupted = progress.snapshot("unknown")
    assert [r["number"] for r in interrupted["receipts"]] == list(range(2, 10))
    latest = interrupted["steps"][-1]
    assert latest["nativeRequest"]["cleanup"] == "complete"
    assert latest.get("receiptNumber") == (1 if receipted else None)
    assert unconfirmed_posts(interrupted) == expected
    progress.record_event({"kind": "sdk_operation_end", "operationId": "9", "status": "error"})
    assert unconfirmed_posts(progress.snapshot()) == expected
    assert bool(progress.pending_notice()) is not receipted
    # Compacting that same step later must not revive an already matched post.
    for step in range(10, 18):
        progress.record_event({"kind": "write_start", "step": step, "operationId": str(step)})
    assert progress.snapshot().get("omittedStepPosts", {}) == expected
