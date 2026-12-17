# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Distinguish preflight rejection from the script interrupted by a reset."""

import asyncio
from uuid import uuid4

import pytest
from computer_use_mcp.server import ComputerUseServer
from computer_use_mcp.session import ExecutionSession
from mcp.shared.memory import create_connected_server_and_client_session


def _unsent(meta):
    assert meta.get("scriptDispatched") is False
    assert "progress" not in meta and "executionId" not in meta and "progressRequestId" not in meta


def test_script_rejected_before_reservation_has_no_execution_identity(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        host = ComputerUseServer(allow_global_input=False)
        try:
            async with create_connected_server_and_client_session(host.server) as client:
                for code in ("  ", "x" * 65537):
                    result = await client.call_tool("computer_use", {"code": code})
                    assert result.isError and host.session is None
                    _unsent((result.meta or {}).get("computer-use", {}))
                key, scope = "computer-use-activity-scope", str(uuid4())
                await client.call_tool("computer_use", {}, meta={key: {"id": scope, "end": True}})
                refused = await client.call_tool("computer_use", {"code": "pass"}, meta={key: {"id": scope}})
                assert refused.isError
                _unsent((refused.meta or {}).get("computer-use", {}))
                fresh = await client.call_tool("computer_use", {"code": "print('Current')"})
                assert fresh.content[0].text == "Current"
                assert fresh.meta["computer-use"]["progress"]["executionId"] == 1
        finally:
            await host.close()

    asyncio.run(run())


def _delayed_cleanup(session):
    session._retiring = asyncio.get_running_loop().create_future()
    session._retiring.set_exception(TimeoutError())
    return session.reset()


def test_failed_cleanup_cannot_make_old_progress_or_stop_current(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            session._history.start(7, 1)
            session._history.finish("finished", stopped=True)
            session._history.start(9, 1)
            session._history.current.record_receipt({"number": 1, "target": "Save", "status": "dispatched"})
            prior = session._history.finish("finished")
            session._request = (56, prior["sessionId"], 9)
            reset = _delayed_cleanup(session)
            waiting = session.execute("raise AssertionError('unsent')", request_id=57)
            report, rejected = await asyncio.gather(reset, waiting)
            original = report["_meta"]["computer-use"]
            assert original["progress"] == prior and original["interruptedProgress"]["executionId"] == 7
            assert rejected["isError"] and "cleanup" in rejected["content"][0]["text"]
            meta = rejected["_meta"]["computer-use"]
            _unsent(meta)
            assert "interruptedProgress" not in meta and "Execution #7" not in rejected["content"][0]["text"]
        finally:
            await session.close()

    asyncio.run(run())


@pytest.mark.parametrize("stopped", [False, True])
def test_waiting_script_keeps_only_the_interruption_it_waited_for(monkeypatch, tmp_path, stopped):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            active = session.execute(
                "from computer_use.session.events import action_completed\n"
                "action_completed(dict(status='dispatched', target='Save', intent='click', detail='Sent once.'))\n"
                "import time; time.sleep(20)", request_id=41,
            )
            async with asyncio.timeout(5):
                while session.read_progress()["progress"]["dispatchCount"] != 1:
                    await asyncio.sleep(0.01)
            if stopped:
                session._stop_by_user(1)
            reset = _delayed_cleanup(session)
            waiting = session.execute("raise AssertionError('unsent')", request_id=42)
            active_reply, report, rejected = await asyncio.gather(active, reset, waiting)
            interrupted = active_reply["_meta"]["computer-use"]["progress"]
            assert interrupted["completion"] == "unknown" and interrupted["dispatchCount"] == 1
            assert (interrupted.get("stopReason") == "user_stopped") is stopped
            assert report["_meta"]["computer-use"]["progressRequestId"] == 41
            meta = rejected["_meta"]["computer-use"]
            _unsent(meta)
            assert meta["interruptedProgress"] == interrupted
            meta["interruptedProgress"]["receipts"].clear()
            assert report["_meta"]["computer-use"]["progress"] == interrupted
            assert rejected["content"][0]["text"].count("Execution #1") == 1
            fresh = await session.execute("print('Current')", request_id=43)
            assert fresh["_meta"]["computer-use"]["progress"]["executionId"] == 2
            assert fresh["content"][0]["text"] == "Current"
            assert session.read_progress(session_id=interrupted["sessionId"], execution_id=1)["progress"] == interrupted
        finally:
            await session.close()

    asyncio.run(run())


@pytest.mark.parametrize("blocked", ["cancelled", "pending", "retiring", "closed"])
def test_session_preflight_does_not_start_or_advance_an_execution(monkeypatch, tmp_path, blocked):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        signal = asyncio.Event()
        if blocked == "cancelled":
            signal.set()
        elif blocked == "pending":
            session._starting = True
        elif blocked == "retiring":
            session._retiring = asyncio.get_running_loop().create_future()
            session._retiring.set_result(None)
        else:
            await session.close()
        try:
            result = await session.execute("raise AssertionError('unsent')", signal=signal)
            assert result["isError"] and session.read_progress() == {"progress": None}
            _unsent(result.get("_meta", {}).get("computer-use", {}))
        finally:
            session._starting = False
            await session.close()

    asyncio.run(run())
