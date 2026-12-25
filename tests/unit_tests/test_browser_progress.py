# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Browser MCP progress checks use real wire shapes, with no browser or native driver."""

import asyncio
import json
import sys
from types import SimpleNamespace

import pytest
from computer_use_mcp.browser import BrowserWorker


def _observe(monkeypatch, steps):
    responses = iter(receipt for _, receipt in steps)

    class Session:
        def __init__(self, **kwargs):
            pass

        def perform(self, action, **kwargs):
            return next(responses)

        def close(self):
            pass

    monkeypatch.setitem(sys.modules, "computer_use.browser", SimpleNamespace(BrowserSession=Session))

    async def run():
        worker = BrowserWorker()
        try:
            return [await worker.call(action) for action, _ in steps]
        finally:
            await worker.close()

    return asyncio.run(run())


def _snapshot(index, **fields):
    return {"kind": "snapshot"}, {
        "actionId": f"a{index}",
        "status": "ok",
        "remainingMs": 3000 - index,
        "targetId": "tab",
        "value": {
            "documentId": "document",
            "text": f"[i1] image private-photo\nCanvas [within=canvas-{index:012x}]",
            "snapshotId": f"id-{index}",
            **fields,
        },
        "attempts": [{"dispatch": "notDispatched", "route": "dom", "reason": None}],
    }


def _inspect(index, *, ref="i1", image=None):
    return (
        {"kind": "inspectImage", "target": {"by": "ref", "ref": ref, "snapshotId": f"id-{index}"}},
        {
            "actionId": f"i{index}",
            "targetId": "tab",
            "attempts": [{"route": "web", "dispatch": "notDispatched", "phase": "observe"}],
            **(
                {"status": "ok", "coordinateSpace": "image_only", "imageBase64": image}
                if image
                else {"status": "error", "reason": "image_obscured"}
            ),
        },
    )


def test_obscured_photo_and_refresh_loop_stops_without_leaking_content(monkeypatch):
    steps = [_snapshot(1), _inspect(1), _snapshot(2), _inspect(2), _snapshot(3), _inspect(3)]
    results = _observe(monkeypatch, steps)
    assert results[1].structuredContent["reason"] == "image_obscured"
    assert results[2].structuredContent["value"]["snapshotId"] == "id-2"
    for result in results[-2:]:
        data = result.structuredContent
        assert data["status"] == "blocked" and data["reason"] == "no_progress"
        assert result.isError and len(result.content) == 1
        assert json.loads(result.content[0].text) == data
        assert "private-photo" not in str(result) and "id-3" not in str(result)
        assert any(b["cause"] == "image_obscured" for b in data["blockers"])
        assert "stop" in data["guidance"].lower()


@pytest.mark.parametrize("kind", ["inspectImage", "snapshot"])
def test_only_matching_images_count_and_duplicate_blocker_has_no_pixels(monkeypatch, kind):
    images = ["AA==", "AQ==", "Ag==", "Ag==", "Ag==", "Aw=="]
    if kind == "inspectImage":
        steps = [_inspect(1, image=image) for image in images]
    else:
        steps = [
            (
                {"kind": "snapshot", "mode": "vision"},
                {"status": "ok", "actionId": str(i), "screenshotRef": f"token-{i}", "imageBase64": image},
            )
            for i, image in enumerate(images)
        ]
    results = _observe(monkeypatch, steps)
    assert [r.isError for r in results] == [False, False, False, False, True, False]
    stop = results[4]
    assert stop.structuredContent["blockers"] == [
        {"trigger": "no_progress", "kind": kind, "count": 3, "cause": "unchanged"}
    ]
    assert len(stop.content) == 1 and "Ag==" not in str(stop) and "token-" not in str(stop)
    assert results[-1].content[1].data == "Aw=="


def test_legitimate_steps_and_same_page_readback_remain_available(monkeypatch):
    steps = []
    for i in range(1, 6):
        steps.extend((_snapshot(i), _inspect(i, ref=f"i{i}", image="AA==")))
    for i in range(6, 10):
        steps.extend((_snapshot(i), _inspect(i, image=f"AA{i}=")))
    steps.extend(
        [
            _snapshot(10, rootColorScheme="dark"),
            _snapshot(11, documentId="another"),
            _snapshot(12, text="different"),
            _snapshot(13),
            _snapshot(14),
            ({"kind": "type", "text": "3"}, {"status": "ok", "value": {"verifiedQuantity": "3"}}),
            _snapshot(15),
            _snapshot(16),
            ({"kind": "click"}, {"status": "needs_grounding", "continuation": "go", "imageBase64": "AA=="}),
            ({"kind": "continue", "continuation": "go", "x": 1, "y": 2}, {"status": "ok"}),
            _snapshot(17),
        ]
    )
    results = _observe(monkeypatch, steps)
    assert all(not r.isError for r in results)
    assert results[-3].structuredContent["continuation"] == "go"


@pytest.mark.parametrize(
    "status,reason", [("blocked", "session_paused"), ("cancelled", "cancelled"), ("unknown", None)]
)
def test_control_receipts_never_become_observation_blockers(monkeypatch, status, reason):
    change = {"kind": "snapshot"}, {"status": status, "reason": reason}
    results = _observe(monkeypatch, [_snapshot(1), _snapshot(2), change, _snapshot(3)])
    assert results[2].structuredContent == change[1]
    assert not results[3].isError


def test_cursor_advances_even_for_identical_segments_but_random_handles_do_not(monkeypatch):
    steps = [_snapshot(i, truncated=True, nextCursor=f"{i:032x}") for i in range(1, 5)]
    assert _observe(monkeypatch, steps)[2].structuredContent.get("reason") == "no_progress"
    for i in range(1, len(steps)):
        steps[i][0]["cursor"] = steps[i - 1][1]["value"]["nextCursor"]
    assert all(not result.isError for result in _observe(monkeypatch, steps))


def test_changed_control_value_and_dispatched_effects_are_preserved(monkeypatch):
    action = {"kind": "locate", "target": {"by": "role", "role": "spinbutton", "name": "Qty"}}
    steps = [(action, {"status": "ok", "value": {"value": value}}) for value in ("1", "1", "2", "2")]
    dispatched = {"status": "error", "attempts": [{"dispatch": "partial", "route": "web"}]}
    steps.extend([(action, dispatched)] * 3)
    results = _observe(monkeypatch, steps)
    assert all(not result.isError for result in results[:4])
    assert all(result.structuredContent == dispatched for result in results[4:])


def test_blocker_does_not_echo_target_text_or_untrusted_error(monkeypatch):
    action = {"kind": "locate", "target": {"by": "text", "query": "private-value"}}
    response = {
        "status": "error",
        "reason": "unexpected-private-value",
        "attempts": [{"dispatch": "notDispatched", "route": "dom", "reason": "private-value"}],
    }
    result = _observe(monkeypatch, [(action, response)] * 3)[-1]
    assert result.structuredContent["blockers"][0]["cause"] == "observation_failed"
    assert "private-value" not in str(result)


def test_resume_document_preflight_is_not_a_repeated_unbound_read(monkeypatch):
    steps = [_snapshot(i) for i in range(1, 6)]
    for i in (1, 3):
        steps[i][0].update(targetId="tab", documentId="document")
    results = _observe(monkeypatch, steps)
    assert all(not r.isError for r in results[:4])
    assert results[-1].structuredContent["reason"] == "no_progress"
    for action, _ in steps:
        action.update(targetId="tab", documentId="document")
    assert _observe(monkeypatch, steps)[2].structuredContent["reason"] == "no_progress"
