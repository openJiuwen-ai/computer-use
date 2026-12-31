# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""A host selects one backend. A model selects exactly one node in one observation."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from computer_use.browser import BrowserSession
from computer_use_mcp import server
from computer_use.browser.schema import INPUT_SCHEMA
from computer_use.browser.worker import BrowserWorker
from jsonschema import Draft202012Validator

REF = {"by": "ref", "snapshotId": "S", "ref": "e7"}


def test_ref_schema_and_host_boundary():
    schema = Draft202012Validator(INPUT_SCHEMA)
    action = {"kind": "click", "target": REF}
    assert schema.is_valid(action)
    assert not schema.is_valid({**action, "backend": "cdp"})
    for bad in ({"by": "ref"}, {**REF, "name": "other"}, {**REF, "by": "role"}, {**REF, "ref": ""}):
        assert not schema.is_valid({**action, "target": bad})
    with pytest.raises(ValueError):
        BrowserSession(backend="other")
    with pytest.raises(SystemExit):
        server.cli(["--browser-backend", "cdp"])


def test_backend_setting_reaches_worker(monkeypatch):
    async def main(*, browser, **kwargs):
        try:
            assert browser.headless and browser.backend == "cdp"
        finally:
            await browser.close()

    monkeypatch.setattr(server, "main", main)
    server.cli(["--browser-headless", "--browser-backend", "cdp"])


def test_failed_ref_is_not_an_invitation_to_click_pixels():
    with BrowserSession() as session:
        adapter = session._adapter = AsyncMock()
        adapter.perform.return_value = {
            "status": "unavailable",
            "dispatch": "notDispatched",
            "reason": "no_dom",
        }
        for action in (
            {"kind": "click", "target": {**REF, "query": "other"}},
            {"kind": "click", "target": {"by": "role", "ref": "e3"}},
            {"kind": "drag", "target": REF},
            {"kind": "drag", "target": {"by": "text", "query": "a"}, "to": REF},
            {"kind": "type", "target": {"by": "ref", "ref": "e2"}},
        ):
            assert session.perform(action)["reason"] == "invalid_target"
        adapter.perform.assert_not_called()
        result = session.perform({"kind": "click", "target": REF})
        assert result["reason"] == "no_dom"
        adapter.identity.assert_not_called()
        assert len(result["attempts"]) == 1


@pytest.mark.parametrize("cancelled", [False, True])
def test_incomplete_release_blocks_another_pointer_write_but_allows_reads(cancelled):
    with BrowserSession(headless=True) as session:
        adapter = session._adapter = AsyncMock()
        if cancelled:
            error = asyncio.CancelledError()
            error.dispatch, error.cleanup = "partial", "unknown"
            adapter.perform.side_effect = error
        else:
            adapter.perform.return_value = {
                "status": "error",
                "dispatch": "partial",
                "cleanup": "failed",
                "reason": "timeout",
            }
        click = {"kind": "click", "target": REF}
        result = session.perform(click)
        assert result["status"] == "unknown"
        assert result["attempts"][0]["cleanup"] in ("failed", "unknown")
        assert session.perform(click)["reason"] == "web_cleanup_uncertain"
        write = {"kind": "type", "target": REF, "text": "hello"}
        assert session.perform(write)["reason"] == "web_cleanup_uncertain"
        assert session.perform({**write, "entry": "keys"})["reason"] == "web_cleanup_uncertain"
        adapter.perform.side_effect = None
        adapter.perform.return_value = {"status": "ok", "dispatch": "notDispatched"}
        assert session.perform({"kind": "snapshot"})["status"] == "ok"


def test_worker_starts_only_selected_driver():
    async def run():
        worker = BrowserWorker(backend="cdp", headless=True)
        try:
            result = await worker.call({"kind": "click", "target": {"by": "ref"}})
            assert result["reason"] == "invalid_action"
            assert worker._session is None
        finally:
            await worker.close()

    asyncio.run(run())
