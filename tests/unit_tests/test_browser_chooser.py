# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Narrow, one-shot transfer to the system Open panel."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.browser import BrowserSession
from computer_use.browser.native import Blocked, BrowserDesktop
from computer_use_mcp.browser import BrowserWorker, input_schema

ACTION = {"kind": "checkFileChooser", "target": {"by": "text", "query": "Choose image"}}
ORIGIN = {"pid": 6, "contextId": "C", "windowId": 3, "targetId": "T", "documentId": "D",
              "focused": True, "visible": True, "bounds": {"x": 0}, "url": "https://shop.test/"}


def test_disabled_by_default():
    with BrowserSession(backend="cdp") as sdk:
        result = sdk.perform(ACTION)
        assert result["reason"] == "chooser_unavailable"
        assert sdk._adapter is None


def test_chooser_needs_headed_chrome():
    with pytest.raises(ValueError):
        BrowserWorker(backend="cdp", headless=True, chooser_cancel=True)
    for headless in (True, False):
        assert "checkFileChooser" not in input_schema(headless=headless)["properties"]["kind"]["enum"]


def test_chooser_cannot_authorize_a_file():
    with BrowserSession(backend="cdp", chooser_cancel=True) as sdk:
        for extra in ({"files": ["anything"]}, {"text": "filename"}, {"mode": "vision"}):
            assert sdk.perform({**ACTION, **extra})["status"] != "ok"
            assert sdk._adapter is None


@pytest.fixture
def panel(monkeypatch):
    from computer_use.browser import chooser

    with BrowserSession(backend="cdp", native=False, chooser_cancel=True) as sdk:
        driver = sdk._adapter = AsyncMock()
        driver.identity.return_value = ORIGIN
        driver.has_empty_file_controls.return_value = True
        driver.perform.return_value = {"status": "ok", "dispatch": "dispatched"}
        sdk._computer.focused_window = AsyncMock(return_value=(1, 2, 3))
        for method, result in (("prepare_open_panel", "ticket"), ("observe_open_panel", "open"),
                               ("cancel_open_panel", {"dispatch": "dispatched", "closed": True})):
            monkeypatch.setattr(chooser, method, AsyncMock(return_value=result))
        yield sdk, driver, chooser


def test_bound_panel_returns_to_dom_only_once(panel):
    sdk, driver, chooser = panel
    result = sdk.perform(ACTION)
    assert result["status"] == "ok" and result["value"]["sameDocument"]
    assert [step["route"] for step in result["attempts"]] == ["dom", "native", "dom"]
    assert "ticket" not in str(result)
    assert sdk.perform(ACTION)["reason"] == "chooser_unavailable"
    driver.perform.assert_awaited_once()
    chooser.cancel_open_panel.assert_awaited_once()


@pytest.mark.parametrize("changed", ["documentId", "pid", "windowId", "contextId", "targetId", "url"])
def test_foreign_target_is_never_cancelled(panel, changed):
    sdk, driver, chooser = panel
    driver.identity.side_effect = [ORIGIN, ORIGIN, {**ORIGIN, changed: "changed"}]
    result = sdk.perform(ACTION)
    assert result["status"] == "unknown" and result["reason"] == "page_changed"
    chooser.cancel_open_panel.assert_not_awaited()


def test_cancelled_does_not_imply_restored(panel):
    sdk, driver, chooser = panel
    driver.identity.side_effect = [ORIGIN] * 3 + [{**ORIGIN, "documentId": "reloaded"}]
    result = sdk.perform(ACTION)
    assert result["status"] == "unknown" and result["panelClosed"]
    chooser.cancel_open_panel.assert_awaited_once()


def test_already_chosen_file_refused_before_open(panel):
    sdk, driver, chooser = panel
    driver.has_empty_file_controls.return_value = False
    assert sdk.perform(ACTION)["reason"] == "empty_file_control_required"
    driver.perform.assert_not_awaited()
    chooser.prepare_open_panel.assert_not_awaited()


def test_no_replay_when_cancel_ack_missing(panel):
    sdk, _driver, chooser = panel
    chooser.cancel_open_panel.side_effect = TimeoutError()
    assert sdk.perform(ACTION)["status"] == "unknown"
    assert sdk.perform(ACTION)["status"] == "blocked"
    chooser.cancel_open_panel.assert_awaited_once()


def test_no_replay_when_unexpected_dialog(panel):
    sdk, _driver, chooser = panel
    chooser.observe_open_panel.return_value = "wrong"
    assert sdk.perform(ACTION)["status"] == "unknown"
    chooser.cancel_open_panel.assert_not_awaited()
    assert sdk.perform(ACTION)["status"] == "blocked"


def test_chooser_schema():
    schema = input_schema(headless=False, chooser_cancel=True)
    assert "checkFileChooser" in schema["properties"]["kind"]["enum"]
    assert "vision" not in schema["properties"]["mode"]["enum"]
    assert "checkFileChooser" not in input_schema(headless=False)["properties"]["kind"]["enum"]


def test_missing_cancel_ack_blocks_normal_click_and_navigation(panel):
    sdk, driver, chooser = panel
    chooser.cancel_open_panel.side_effect = TimeoutError()
    assert sdk.perform(ACTION)["status"] == "unknown"
    for action in ({**ACTION, "kind": "click"}, {"kind": "navigate", "url": "https://shop.test/"}, {"kind": "tabs"}):
        assert sdk.perform(action)["reason"] == "chooser_state_unknown"
    driver.perform.assert_awaited_once()


def test_switched_tab_with_same_window(panel):
    sdk, driver, chooser = panel
    driver.identity.side_effect = [ORIGIN, ORIGIN, {**ORIGIN, "visible": False}]
    assert sdk.perform(ACTION)["reason"] == "tab_not_foreground"
    chooser.cancel_open_panel.assert_not_awaited()


def test_no_cancel_dispatch_does_not_undo_web_click(panel):
    sdk, _driver, chooser = panel
    chooser.cancel_open_panel.return_value = {"dispatch": "notDispatched", "closed": False}
    result = sdk.perform(ACTION)
    assert result["status"] == "unknown"
    assert sdk.perform(ACTION)["status"] == "blocked"
    chooser.cancel_open_panel.assert_awaited_once()


@pytest.mark.parametrize("detail,reason", [
    ("panel_focus_unavailable", "panel_focus_unavailable"),
    ("panel_window_changed", "panel_window_changed"),
    ("private panel details", "stale_target"),
])
def test_chooser_fault_reports_safe_enum_only(panel, detail, reason):
    from computer_use.errors import ComputerUseError

    sdk, _, chooser = panel
    chooser.observe_open_panel.side_effect = ComputerUseError(
        {"code": "stale_target", "effect": "none", "target": "openPanel", "detail": detail}
    )
    receipt = sdk.perform(ACTION)
    assert receipt["status"] == "unknown" and receipt["reason"] == reason
    assert receipt["writesBlocked"] and "private" not in str(receipt)
    chooser.cancel_open_panel.assert_not_awaited()


@pytest.mark.parametrize("foreground", [True, False])
def test_edge_window_binding_requires_the_same_focused_process(foreground):
    edge = SimpleNamespace(app_is_foreground=foreground, app_id=7, window_ref="W")

    async def catalogue(name, *, focused_process):
        assert focused_process == ORIGIN["pid"]
        return SimpleNamespace(windows=[edge] if name == "Microsoft Edge" else [])

    desktop = BrowserDesktop()
    try:
        desktop.panel_controller.interfaces.list_windows = catalogue
        if foreground:
            assert asyncio.run(desktop.focused_window(ORIGIN))[1:] == (7, "W")
        else:
            with pytest.raises(Blocked, match="window_not_foreground"):
                asyncio.run(desktop.focused_window(ORIGIN))
    finally:
        desktop.close()
