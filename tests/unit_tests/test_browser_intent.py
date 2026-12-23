# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Policy regressions: no switch of coordinate space or authority on a missing target."""

from unittest.mock import AsyncMock

from computer_use.browser import BrowserSession
from computer_use_mcp.browser import _VALIDATOR


def test_scoped_click_is_a_business_intent():
    target = {"by": "intent", "within": "Palette", "query": "Ocean"}
    assert _VALIDATOR.is_valid({"kind": "click", "target": target})


def test_sensitive_input_is_not_an_ordinary_fill():
    with BrowserSession(headless=True) as sdk:
        adapter = sdk._adapter = AsyncMock()
        adapter.perform.return_value = {"status": "ok", "dispatch": "dispatched"}
        action = {"kind": "type", "sensitive": True, "target": {"by": "selector", "query": "input"}, "text": "demo"}
        assert sdk.perform(action).get("reason") == "grant_required"
        adapter.perform.assert_not_awaited()


def test_uncertain_web_release_blocks_more_clicks_but_not_readback():
    from computer_use_browser.browser_driver import WebFrame

    identity = {"targetId": "tab", "documentId": "doc"}
    action = {"kind": "click", "target": {"by": "intent", "within": "Palette", "query": "Ocean"}}
    with BrowserSession(headless=True) as sdk:
        adapter = sdk._adapter = AsyncMock()
        adapter.identity.return_value = identity
        adapter.perform.return_value = {"status": "unavailable", "dispatch": "notDispatched", "reason": "no_dom"}
        adapter.observe_region.return_value = WebFrame(identity, "Palette", 7, (0, 0, 40, 40), b"png")
        adapter.click_region.return_value = {
            "status": "error",
            "reason": "timeout",
            "dispatch": "partial",
            "cleanup": "unknown",
        }
        request = sdk.perform(action)
        resume = {"kind": "continue", "continuation": request["continuation"], "x": 15, "y": 15}
        result = sdk.perform(resume)
        assert result["status"] == "unknown"
        assert result["attempts"][-1]["cleanup"] == "unknown"
        assert sdk.perform(action)["reason"] == "web_cleanup_uncertain"
        adapter.perform.return_value = {"status": "ok", "dispatch": "notDispatched", "value": "done"}
        assert sdk.perform({"kind": "snapshot"})["value"] == "done"
        adapter.click_region.assert_awaited_once()


def test_scoped_pending_cannot_be_silently_replaced_with_a_fresh_window_budget():
    from computer_use_browser.browser_driver import WebFrame

    identity = {"targetId": "tab", "documentId": "doc"}
    choice = {"kind": "click", "target": {"by": "intent", "within": "Palette", "query": "Ocean"}}
    with BrowserSession() as sdk:
        adapter = sdk._adapter = AsyncMock()
        adapter.identity.return_value = identity
        adapter.perform.return_value = {"status": "unavailable", "dispatch": "notDispatched", "reason": "no_dom"}
        adapter.observe_region.return_value = WebFrame(identity, "Palette", 7, (1, 2, 41, 42), b"png")
        before = sdk.perform(choice)
        token = before["continuation"]
        for action in ({"kind": "snapshot", "mode": "vision"}, choice):
            blocked = sdk.perform(action)
            assert blocked.get("reason") == "grounding_pending"
            assert blocked["remainingMs"] <= before["remainingMs"]
            assert not blocked["attempts"] and "imageBase64" not in blocked
        assert sdk.perform({"kind": "discard", "continuation": "invalid"})["reason"] == "stale_continuation"
        after = sdk.perform({"kind": "discard", "continuation": token})
        assert after["status"] == "ok" and after["actionId"] == before["actionId"]
        assert (
            sdk.perform({"kind": "continue", "continuation": token, "x": 1, "y": 1})["reason"] == "stale_continuation"
        )
        assert sdk.perform(choice)["status"] == "needs_grounding"
        adapter.click_region.assert_not_awaited()
