# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A write may have taken effect even when the original document is no longer available."""

import asyncio
import threading
from unittest.mock import AsyncMock

import pytest
from computer_use.browser import BrowserSession
from computer_use_mcp.browser import BrowserWorker

_CLICK = {
    "kind": "click",
    "target": {"by": "role", "role": "button", "name": "Continue"},
    "actionId": "first",
}
_LOST = {"status": "error", "dispatch": "dispatched", "reason": "browser_error", "targetId": "tab"}
_SNAPSHOT = {
    "status": "ok",
    "dispatch": "notDispatched",
    "targetId": "tab",
    "value": {"documentId": "new", "snapshotId": "next", "text": "[e1] button Continue"},
}


@pytest.fixture
def session():
    with BrowserSession(backend="cdp", native=False) as sdk:
        adapter = sdk._adapter = AsyncMock()
        adapter.perform.return_value = _LOST
        yield sdk


def test_changed_document_and_fresh_ref_never_reauthorize_a_write(session):
    # Reproduce the observed click -> tabs -> snapshot(new document) -> click loop.
    adapter = session._adapter
    first = session.perform(_CLICK)
    assert (first["status"], first["reason"]) == ("unknown", "browser_error")
    adapter.perform.return_value = _SNAPSHOT
    reads = [session.perform({"kind": kind}) for kind in ("tabs", "snapshot")]
    replay = session.perform(
        {
            "kind": "click",
            "actionId": "new-id",
            "documentId": "new",
            "targetId": "tab",
            "target": {"by": "ref", "ref": "e1", "snapshotId": reads[-1]["value"]["snapshotId"]},
        }
    )
    assert adapter.perform.await_count == 3
    assert replay["reason"] == "unresolved_write"
    assert replay["attempts"] == []
    for receipt in (first, *reads, replay):
        assert receipt["writesBlocked"] and receipt["uncertainActionId"] == "first"
        assert receipt["guidance"]
    assert all(r["status"] == "ok" for r in reads)


@pytest.mark.parametrize("dispatch", ["dispatched", "unknown", "partial"])
def test_unresolved_action_cannot_be_retried_by_other_means(session, dispatch):
    session._adapter.perform.return_value = {**_LOST, "dispatch": dispatch}
    first = session.perform({**_CLICK, "kind": "type", "text": "private text"})
    assert first["status"] == "unknown" and "private text" not in str(first)
    for action in (
        _CLICK,
        {"kind": "click", "target": {"by": "vision", "screenshotRef": "new", "x": 5, "y": 6}},
        {"kind": "continue", "continuation": "old", "x": 3, "y": 7},
        {"kind": "snapshot", "mode": "vision"},
        {"kind": "inspectImage", "target": {"by": "ref", "ref": "i1", "snapshotId": "s"}},
        {"kind": "checkFileChooser", "target": _CLICK["target"]},
        {"kind": "navigate", "url": "https://example.org"},
        {"kind": "type", "target": _CLICK["target"], "text": "text"},
        {"kind": "switch", "targetId": "another"},
        {"kind": "newPage"},
        {"kind": "closePage"},
        {"kind": "drag"},
        {"kind": "resolve", "uncertainActionId": "first"},
    ):
        result = session.perform(action)
        assert (result["status"], result["reason"], result["attempts"]) == ("blocked", "unresolved_write", [])
    session._adapter.perform.assert_awaited_once()
    session._adapter.perform.return_value = _SNAPSHOT
    for kind in ("locate", "waitFor"):
        receipt = session.perform({"kind": kind, "target": _CLICK["target"]})
        assert receipt["status"] == "ok" and receipt["writesBlocked"]


def test_pause_and_resume_cannot_clear_a_possible_write(session):
    session.perform(_CLICK)
    session._adapter.identity.return_value = {"targetId": "tab", "documentId": "new"}
    paused = session.pause(target_id="tab", document_id="new")
    assert paused["status"] == "paused"
    session._adapter.perform.return_value = _SNAPSHOT
    resumed = session.resume(paused["ticket"])
    assert resumed["status"] == "ok" and resumed["writesBlocked"]
    assert session.perform({**_CLICK, "actionId": "other"})["reason"] == "unresolved_write"
    assert session._adapter.perform.await_count == 2


def test_no_lock_when_preflight_rejected_or_action_succeeded(session):
    session._adapter.perform.side_effect = [
        {**_LOST, "dispatch": "notDispatched", "reason": "target_obscured"},
        {"status": "ok", "dispatch": "dispatched"},
        {"status": "ok", "dispatch": "dispatched"},
    ]
    for i, status in enumerate(("error", "ok", "ok")):
        receipt = session.perform({**_CLICK, "actionId": str(i)})
        assert receipt["status"] == status and not receipt.get("writesBlocked")


def test_mcp_retains_lock_even_when_alternating_reads_and_writes(session):
    async def run():
        worker = BrowserWorker(backend="cdp", headless=True)
        worker._session = session
        try:
            receipt = await worker.call(_CLICK)
            assert receipt.structuredContent["writesBlocked"]
            session._adapter.perform.return_value = _SNAPSHOT
            for _ in range(3):
                result = await worker.call({"kind": "snapshot"})
                blocked = await worker.call({**_CLICK, "actionId": "again"})
                assert blocked.structuredContent["reason"] == "unresolved_write"
            assert result.structuredContent["reason"] == "no_progress"
            assert result.structuredContent["writesBlocked"]
            assert result.structuredContent["uncertainActionId"] == "first"
            assert session._adapter.perform.await_count == 4
        finally:
            await worker.close()

    asyncio.run(run())


def test_caller_cancellation_after_dispatch_retains_the_block(session):
    dispatched = threading.Event()

    async def hold_after_dispatch(*args, **kwargs):
        dispatched.set()
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError as exc:
            exc.dispatch = "dispatched"
            raise

    async def run():
        worker = BrowserWorker(backend="cdp", headless=True)
        worker._session = session
        session._adapter.perform.side_effect = hold_after_dispatch
        try:
            call = asyncio.create_task(worker.call(_CLICK))
            assert await asyncio.to_thread(dispatched.wait, 3)
            in_flight = worker._pending
            call.cancel()
            with pytest.raises(asyncio.CancelledError):
                await call
            await asyncio.wait_for(in_flight, 3)
            replay = await worker.call({**_CLICK, "actionId": "retry"})
            assert replay.structuredContent["reason"] == "unresolved_write"
            assert replay.structuredContent["uncertainActionId"] == "first"
            session._adapter.perform.assert_awaited_once()
        finally:
            await worker.close()

    asyncio.run(run())


def test_lost_executor_reply_cannot_allow_a_second_write(session, monkeypatch):
    run = session._computer.run_on_session
    session._adapter.perform.return_value = {"status": "ok", "dispatch": "dispatched"}

    def drop_reply(operation):
        run(operation)
        raise RuntimeError("private draft")

    with monkeypatch.context() as patch:
        patch.setattr(session._computer, "run_on_session", drop_reply)
        lost = session.perform(_CLICK)
    assert lost["status"] == "unknown" and lost["writesBlocked"] and "private draft" not in str(lost)
    assert session.perform({**_CLICK, "actionId": "retry"})["reason"] == "unresolved_write"
    session._adapter.perform.assert_awaited_once()


@pytest.mark.parametrize("dispatch", ["partial", "unknown"])
def test_incomplete_dispatch_takes_precedence_over_an_ok_envelope(session, dispatch):
    session._adapter.perform.return_value = {"status": "ok", "dispatch": dispatch}
    first = session.perform(_CLICK)
    assert first["status"] == "unknown" and first["reason"] == "dispatch_uncertain"
    assert session.perform({**_CLICK, "actionId": "new"})["reason"] == "unresolved_write"
    session._adapter.perform.assert_awaited_once()
