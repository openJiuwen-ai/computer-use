# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An interrupted worker can still report the end of an in-flight native write."""

import asyncio
import inspect

import pytest
from computer_use_mcp.session import ExecutionSession


def pending_click(directory, *, unresponsive=False):
    import asyncio
    from pathlib import Path
    from types import SimpleNamespace

    from computer_use.client.execution import session_executor
    from computer_use.diagnostics import diagnostic
    from computer_use.interaction.controller import SessionController
    from computer_use.native.lifecycle import CallLifecycle
    from computer_use.session.events import action_completed, observations_before_write

    controller = SessionController.__new__(SessionController)
    controller.port = SimpleNamespace()
    controller.port.calls = CallLifecycle(controller.port)

    async def run(request, control):
        observations_before_write(controller)
        trace = {"traceId": "click", "method": "execute"}
        diagnostic({"kind": "command_start", **trace, "params": {"command": {"kind": "click"}}})
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            if unresponsive:
                (Path(directory) / "stopping").touch()
                await asyncio.Event().wait()
            await asyncio.sleep(0.01)
            (Path(directory) / "release").write_text("once")
            result = {"dispatch": "complete", "cleanup": "complete"}
            diagnostic({"kind": "command_end", **trace, "status": "ok", "result": result})
            action_completed({"status": "dispatched", "intent": "click", "target": "A", "detail": "Sent once."})
            raise

    controller.pipeline = SimpleNamespace(arun=run)
    session_executor().run(lambda: controller.run("click"))


def script(directory, *, unresponsive=False):
    next_step = f"open({str(directory / 'second')!r}, 'w').close()"
    call = f"pending_click({str(directory)!r}, unresponsive={unresponsive!r})"
    return f"{inspect.getsource(pending_click)}\n{call}\n{next_step}"


@pytest.mark.parametrize("how", ["task", "signal", "recovery", "esc_task", "esc_recovery"])
def test_cancel_retains_cleanup_without_resuming_the_script(monkeypatch, tmp_path, how):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        signal = asyncio.Event()
        try:
            task = session.execute(script(tmp_path), signal=signal, request_id=915)
            async with asyncio.timeout(8):
                while True:
                    progress = session.read_progress()["progress"]
                    if progress.get("steps") and progress["steps"][0].get("nativeRequest"):
                        break
                    assert not task.done()
                    await asyncio.sleep(0.01)
            stopped = how.startswith("esc_")
            if stopped:
                session._stop_by_user(progress["executionId"])
            if how in ("task", "esc_task"):
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            elif how == "signal":
                signal.set()
                assert (await task)["isError"]
            else:
                await session.reset(recover_request=915)
                assert (await task)["isError"]

            reset = await session.reset(recover_request=915)
            recovery = reset["_meta"]["computer-use"]
            assert (tmp_path / "release").read_text() == "once"
            assert not (tmp_path / "second").exists()
            end = recovery["progress"]
            assert recovery["progressRequestId"] == 915
            assert end["executionId"] == progress["executionId"]
            assert end["completion"] == "finished" and end["isError"]
            assert end["replyInterrupted"] is True
            assert end.get("stopReason") == ("user_stopped" if stopped else None)
            assert end["receiptCount"] == end["dispatchCount"] == 1
            assert end["steps"][0]["nativeRequest"]["cleanup"] == "complete"
            notice = reset["content"][0]["text"]
            assert notice.count("1 dispatched") == 1
            assert ("reply was lost" in notice) is not stopped
            assert ("Do not continue" in notice) is stopped
            current = await session.execute("assert 'pending_click' not in globals()")
            assert not current.get("isError")
            assert current["_meta"]["computer-use"]["progress"]["workerGeneration"] != end["workerGeneration"]
            assert session.read_progress()["interruptedProgress"] == end
        finally:
            await session.close()

    asyncio.run(run())


def test_lost_worker_terminal_keeps_uncertainty_and_retires_before_the_next_call(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession()
        try:
            task = session.execute(script(tmp_path, unresponsive=True), request_id=72)
            async with asyncio.timeout(8):
                while not any(s.get("nativeRequest") for s in session.read_progress()["progress"].get("steps", ())):
                    assert not task.done()
                    await asyncio.sleep(0.01)
            child = session._child
            unrelated = await session.reset(recover_request=71)
            assert unrelated["content"] == [] and child.returncode is None and not task.done()
            async with asyncio.timeout(3):
                reset = await session.reset(recover_request=72)
                assert (await task)["isError"]
            assert (tmp_path / "stopping").exists()
            assert not (tmp_path / "release").exists() and not (tmp_path / "second").exists()
            assert child.returncode is not None
            evidence = reset["_meta"]["computer-use"]["progress"]
            assert evidence["completion"] == "unknown" and "replyInterrupted" not in evidence
            assert evidence["steps"][-1]["nativeRequest"]["completion"] == "unknown"
            assert "Do not replay." in reset["content"][0]["text"]
            fresh = await session.execute("print('fresh')")
            assert fresh["content"][0]["text"].strip() == "fresh"
            assert session.read_progress()["interruptedProgress"] == evidence
        finally:
            await session.close()

    asyncio.run(run())


def test_cancelled_write_reports_the_latest_native_refusal_only_for_that_step():
    from computer_use_mcp.progress import ExecutionProgress, interruption_notice, unconfirmed_posts

    current = ExecutionProgress("session", 3, 0)
    trace = {"operationId": "op", "method": "execute", "traceId": "current"}
    current.record_receipt({"step": 1, "status": "dispatched", "target": "first"})
    current.record_event({"kind": "write_start", "step": 2, "operationId": "op"})
    current.record_event({"kind": "command_start", **trace})
    current.record_event({
        "kind": "command_end", **trace, "status": "ok",
        "result": {"dispatch": "notDispatched", "cleanup": "complete"},
    })
    current.record_event({"kind": "sdk_operation_end", "operationId": "op", "status": "error"})
    record = current.snapshot("finished", failed=True)
    assert not unconfirmed_posts(record)
    for text in (current.pending_notice(), interruption_notice({"interruptedProgress": record})):
        assert "Step #2 failed." in text and "Native request dispatch: notDispatched." in text
        assert text.count("Native cleanup: complete.") == 1
        assert "Step #1" not in text and "Do not replay." in text
    assert record["dispatchCount"] == 1
    current.record_receipt({"step": 2, "status": "verified", "target": "second"})
    assert not current.pending_notice()


@pytest.mark.parametrize("stage,effect", [("backend", "none"), ("backend", "possible"), ("connection", "possible")])
def test_cancelled_native_error_preserves_only_its_own_effect(stage, effect):
    from computer_use_mcp.progress import ExecutionProgress, interruption_notice

    progress = ExecutionProgress("session", 3, 0)
    progress.record_receipt({"step": 1, "status": "dispatched", "target": "first"})
    progress.record_event({"kind": "write_start", "step": 2, "operationId": "op"})
    trace = {"traceId": "active", "operationId": "op", "method": "execute"}
    progress.record_event({"kind": "command_start", **trace})
    failure = {"code": "cancelled", "effect": effect, "detail": "private driver context"}
    progress.record_event({"kind": "command_end", "stage": stage, "status": "error", "failure": failure, **trace})
    progress.record_event({"kind": "sdk_operation_end", "operationId": "op", "status": "error"})
    record = progress.snapshot("finished", failed=True)
    step = record["steps"][-1]
    assert step["failure"]["effect"] == "unknown" and record["dispatchCount"] == 1
    assert step["nativeRequest"].get("effect") == (effect if stage == "backend" else None)
    assert "private driver context" not in str(record)
    notice = interruption_notice({"interruptedProgress": record})
    assert (f"Native request effect: {effect}." in notice) is (stage == "backend")
    assert "1 dispatched" in notice and "Do not replay." in notice


def test_verified_edit_keeps_unknown_scope_cleanup_when_the_final_reply_is_interrupted():
    from computer_use_mcp.progress import interruption_notice

    record = {
        "executionId": 3, "completion": "finished", "replyInterrupted": True, "isError": True,
        "receiptCount": 2, "dispatchCount": 1, "verifiedCount": 1,
        "receipts": [
            {"step": 1, "status": "dispatched", "target": "first"},
            {"step": 2, "status": "verified", "target": "second", "scope_cleanup": "unknown"},
        ],
    }
    notice = interruption_notice({"progress": record})
    assert "1 verified" in notice and "1 dispatched" in notice
    assert "Step #2 scope cleanup unknown." in notice
    assert "Step #1" not in notice and "Do not replay." in notice
    record["receipts"][-1].pop("scope_cleanup")
    assert "scope cleanup" not in interruption_notice({"progress": record})
