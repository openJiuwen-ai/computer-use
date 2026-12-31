# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Regression cases for shared budgets, independently proven effects, and live page binding."""

import asyncio
import io
import subprocess
import sys
import threading
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from computer_use.browser import BrowserSession
from computer_use.browser import session as module
from computer_use.browser.native import Blocked, Frame, _check_pixels, _check_viewport
from computer_use.session.operations import current_operation_budget
from computer_use.visual.rulers import MARGINS

IDENTITY = {"targetId": "tab", "documentId": "doc"}
CLICK = {"kind": "click", "target": {"by": "role", "role": "button", "name": "navy"}}
MISSING = {"status": "unavailable", "reason": "no_dom", "dispatch": "notDispatched", "targetId": "tab"}
READ = {"status": "ok", "dispatch": "notDispatched", "targetId": "tab", "value": "draft"}


@pytest.fixture
def session(monkeypatch):
    with BrowserSession() as sdk:
        adapter = sdk._adapter = AsyncMock()
        adapter.identity.return_value = IDENTITY
        adapter.perform.return_value = MISSING
        frame = Frame(IDENTITY, ("gen", 1, 2), None, b"pixels")
        monkeypatch.setattr(module, "capture", AsyncMock(return_value=frame))
        monkeypatch.setattr(module, "dispatch", AsyncMock(return_value={"status": "ok"}))
        yield sdk


def resume(request):
    return {"kind": "continue", "continuation": request["continuation"], "x": 1, "y": 2}


def test_continuation_is_one_action_one_deadline_then_returns_to_dom(session):
    request = session.perform(CLICK, timeout_ms=3000)
    assert request["status"] == "needs_grounding"
    first = request["attempts"]
    assert session.perform({**resume(request), "continuation": "wrong"})["status"] == "blocked"
    result = session.perform(resume(request), timeout_ms=90000)
    assert result["status"] == "ok" and result["actionId"] == request["actionId"]
    assert result["remainingMs"] <= request["remainingMs"]
    assert len(first) == 2 and result["attempts"][:2] == first
    assert session.perform(resume(request))["reason"] == "stale_continuation"
    assert session.perform({**CLICK, "actionId": request["actionId"]})["reason"] == "duplicate_action"
    module.dispatch.assert_awaited_once()
    session._adapter.perform.return_value = READ
    read = session.perform({"kind": "snapshot"})
    assert read["attempts"][0]["route"] == "dom" and read["value"] == "draft"


@pytest.mark.parametrize("reason", ["target_disabled", "target_not_unique", "target_not_visible", "session_lost"])
def test_no_visual_recovery_for_wrong_or_disabled_receivers(session, reason):
    session._adapter.perform.return_value = {**MISSING, "status": "error", "reason": reason}
    assert session.perform(CLICK)["reason"] == reason
    module.capture.assert_not_awaited()


@pytest.mark.parametrize("dispatch", ["unknown", "partial", "dispatched"])
def test_possible_input_never_replayed(session, dispatch):
    session._adapter.perform.return_value = {**MISSING, "dispatch": dispatch}
    result = session.perform(CLICK)
    assert result["status"] == "unknown" and result["attempts"][0]["dispatch"] == dispatch
    module.capture.assert_not_awaited()


def test_cancel_original_while_resuming_with_new_host_event(session):
    cancel = threading.Event()
    request = session.perform(CLICK, cancel=cancel)

    async def verify(*args):
        cancel.set()
        current_operation_budget().checkpoint()
        pytest.fail("Input started after cancellation")

    module.dispatch.side_effect = verify
    result = session.perform(resume(request), cancel=threading.Event())
    assert result["status"] == "cancelled" and result["attempts"][-1]["dispatch"] == "notDispatched"


def test_expiry_between_grounding_and_input_does_not_renew(session):
    request = session.perform(CLICK)
    session._pending = replace(session._pending, deadline=0)
    assert session.perform(resume(request))["status"] == "timeout"
    module.dispatch.assert_not_awaited()


def test_stops_pending_query_and_does_not_open_replacement_page(session):
    cancel = threading.Event()

    async def wait(*args, **kwargs):
        cancel.set()
        await asyncio.sleep(10)

    session._adapter.perform.side_effect = wait
    result = session.perform({"kind": "waitFor", "target": CLICK["target"]}, cancel=cancel)
    assert result["status"] == "cancelled"
    session._adapter.start.assert_not_awaited()


def test_vision_constrained_by_mode_document_and_current_image(session):
    snapshot = {"kind": "snapshot", "mode": "vision"}
    for mismatch in ({"targetId": "other"}, {"documentId": "reload"}):
        assert session.perform({**snapshot, **mismatch})["reason"] == "page_changed"
    module.capture.assert_not_awaited()
    image = session.perform(snapshot)
    point = {"kind": "click", "target": {"by": "vision", "screenshotRef": image["screenshotRef"], "x": 4, "y": 6}}
    assert session.perform({**point, "mode": "dom"})["reason"] == "conflicting_mode"
    session.perform(snapshot)
    assert session.perform(point)["reason"] == "stale_screenshot"
    module.dispatch.assert_not_awaited()


def test_missing_native_evidence_cannot_disable_structured_click(session):
    session._adapter.identity.side_effect = RuntimeError()
    session._adapter.perform.return_value = {**READ, "dispatch": "dispatched"}
    assert session.perform(CLICK)["status"] == "ok"
    module.capture.assert_not_awaited()


def test_uncertain_cleanup_stops_native_input_but_dom_reads_continue(session):
    async def lose_receipt(*args):
        args[-1].update(dispatch="dispatched", cleanup="unknown")
        raise TimeoutError()

    module.dispatch.side_effect = lose_receipt
    receipt = session.perform(resume(session.perform(CLICK)))
    assert receipt["status"] == "unknown" and receipt["attempts"][-1]["dispatch"] == "dispatched"
    # Do not start a second grounding cycle or offer even the DOM input.
    assert session.perform(CLICK)["reason"] == "native_cleanup_uncertain"
    session._adapter.perform.assert_awaited_once()
    module.dispatch.assert_awaited_once()
    session._adapter.perform.return_value = READ
    assert session.perform({"kind": "snapshot"})["value"] == "draft"


def png(size, color):
    stream = io.BytesIO()
    Image.new("RGB", size, color).save(stream, "PNG")
    return stream.getvalue()


def test_web_content_rejects_chrome_toolbar_ruler_overlays_and_target_changes():
    dims = {"bounds": {"width": 100, "height": 100}}
    size = (100 + MARGINS[0], 100 + MARGINS[1])
    frame = Frame(dims, (), None, png(size, (38, 78, 149)))
    view = png((100, 80), (24, 77, 154))
    _check_viewport(frame, view, [(50, 50)])
    with pytest.raises(Blocked, match="obscured"):
        _check_viewport(replace(frame, png=png(size, "blue")), png((100, 80), "black"), [(50, 50)])
    for point in ((10, 10), (103, 50), (50, 103)):
        with pytest.raises(Blocked, match="outside"):
            _check_viewport(frame, view, [point])
    with pytest.raises(Blocked, match="changed"):
        _check_pixels(frame, replace(frame, png=png(size, "white")), [(50, 50)])


def test_dom_never_connects_native_driver(session):
    session._adapter.perform.return_value = READ
    assert session.perform({"kind": "snapshot"})["status"] == "ok"
    assert session._computer._controller.transport.session_identity is None


def test_desktop_import_does_not_load_playwright():
    subprocess.run(
        [sys.executable, "-c", "import computer_use, sys; assert 'playwright' not in sys.modules"], check=True
    )


@pytest.mark.parametrize("action", [
    {"kind": "snapshot", "cursor": None},
    {"kind": "snapshot", "cursor": "a" * 33},
    {"kind": "snapshot", "cursor": "?" * 32},
    {"kind": "click", "cursor": "a" * 32},
    {"kind": "snapshot", "mode": "vision", "cursor": "a" * 32},
])
def test_page_cursor_only_on_structured_snapshot(session, action):
    from computer_use.browser.schema import _VALIDATOR

    assert not _VALIDATOR.is_valid(action)
    assert session.perform(action)["reason"] == "invalid_action"
    session._adapter.perform.assert_not_called()


def test_page_cursor_reaches_driver(session):
    from computer_use.browser.schema import _VALIDATOR

    action = {"kind": "snapshot", "cursor": "a" * 32}
    assert _VALIDATOR.is_valid(action)
    session._adapter.perform.return_value = READ
    assert session.perform(action)["status"] == "ok"
    assert session._adapter.perform.await_args.args[0]["cursor"] == action["cursor"]


def test_web_delta_requires_acknowledged_baseline_and_renews_snapshot(session):
    text = "\n".join(f"[e{i}] button Choice {i}" for i in range(1, 21))

    def read(number, body, base=None, **extra):
        snap = dict(IDENTITY, text=body, snapshotId=str(number) * 32, truncated=False)
        action = {"kind": "snapshot", **extra}
        if base:
            snap["_verifiedBase"] = action["afterSnapshotId"] = base * 32
        session._adapter.perform.return_value = {**READ, "value": snap}
        result = session.perform(action)["value"]
        assert "_verifiedBase" not in result
        return result

    assert read(1, text)["text"] == text
    same = read(2, text, "1")
    assert same["delivery"] == "unchanged" and same["snapshotId"] == "2" * 32
    changed = text.replace("Choice 8", "Choice 8 [disabled]")
    delta = read(3, changed, "2")
    assert delta["delivery"] == "patch" and "[e8]" in delta["text"] and "[e9]" not in delta["text"]
    assert read(4, changed, "1")["text"] == changed
    assert read(5, changed + "\nStatus", "4")["text"] == changed + "\nStatus"


@pytest.mark.parametrize("extra", [{"cursor": "b" * 32}, {"mode": "vision"}, {"kind": "tabs"}])
def test_incremental_web_snapshot_excludes_unrelated_modes(session, extra):
    from computer_use.browser.schema import _VALIDATOR

    action = {"kind": "snapshot", "afterSnapshotId": "a" * 32, **extra}
    assert _VALIDATOR.is_valid({"kind": "snapshot", "afterSnapshotId": "a" * 32})
    assert not _VALIDATOR.is_valid(action)
    assert session.perform(action)["reason"] == "invalid_action"


def test_web_snapshot_respects_shared_switches_and_does_not_diff_partial_views(monkeypatch):
    from computer_use.browser.delivery import SnapshotDelivery

    text = "\n".join(f"[e{i}] button Choice {i}" for i in range(1, 21))
    first = dict(IDENTITY, snapshotId="a" * 32, text=text, truncated=False)
    following = dict(first, _verifiedBase=first["snapshotId"], snapshotId="b" * 32)
    request = {"afterSnapshotId": first["snapshotId"]}
    delivery = SnapshotDelivery()
    for field in ({"truncated": True}, {"documentId": "other"}, {"targetId": "another"}):
        delivery.present({}, first)
        assert delivery.present(request, {**following, **field})["text"] == text
    delivery.present({}, dict(first, truncated=True))
    assert delivery.present(request, following)["text"] == text
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_GATE", "0")
    delivery.present({}, first)
    assert delivery.present(request, following)["text"] == text
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_PATCH", "0")
    delivery.present({}, first)
    updated = text.replace("Choice 9", "Choice 9 [disabled]")
    assert delivery.present(request, dict(following, text=updated))["text"] == updated
