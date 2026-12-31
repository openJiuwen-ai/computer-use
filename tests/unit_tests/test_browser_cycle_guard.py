# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Reproduce a moving calendar's repeated click cycle without desktop access."""

import asyncio
import json
import sys
from types import SimpleNamespace

import pytest
from computer_use.browser.progress import ObservationProgress
from computer_use.browser.worker import BrowserWorker
from computer_use_mcp.browser import project

_POINTS = ((612, 696), (650, 696), (955, 362))


def _pair(index, image, *, point=(1, 2), tab="tab", document="document"):
    token = f"private-ref-{index}"
    identity = {"targetId": tab, "documentId": document, "status": "ok"}
    read = {"kind": "snapshot", "mode": "vision"}
    frame = {
        **identity, "actionId": f"s{index}", "coordinateSpace": "window_image",
        "imageBase64": image, "screenshotRef": token,
        "attempts": [{"route": "native", "dispatch": "notDispatched", "phase": "observe"}],
    }
    click = {"kind": "click", "actionId": f"c{index}", "target": {
        "by": "vision", "x": point[0], "y": point[1], "screenshotRef": token,
    }}
    done = {**identity, "actionId": f"c{index}", "attempts": [
        {"route": "native", "dispatch": "dispatched", "phase": "input"}
    ]}
    return (read, frame), (click, done)


def _pass(progress, pair):
    for action, reply in pair:
        assert progress.before(action) is None
        assert progress.record(action, reply) is reply


def test_calendar_cycle_stops_before_third_round_reaches_worker(monkeypatch):
    # One transient element changes in phase B. The other two phases and all points repeat.
    steps = []
    for index, image in enumerate(("AA==", "AQ==", "Ag==", "AA==", "Aw==", "Ag==", "AA==")):
        steps.extend(_pair(index, image, point=_POINTS[index % 3]))
    performed = []

    def perform(action, **options):
        expected, reply = steps[len(performed)]
        assert action == expected
        performed.append(action)
        return reply

    def make_session(**options):
        return SimpleNamespace(perform=perform, close=lambda: None)

    monkeypatch.setitem(sys.modules, "computer_use.browser", SimpleNamespace(BrowserSession=make_session))

    async def run():
        worker = BrowserWorker()
        try:
            for action, _ in steps[:-1]:
                assert not project(await worker.call(action)).isError
            result = project(await worker.call(steps[-1][0]))
            stop = result.structuredContent
            assert result.isError and stop["status"] == "blocked" and stop["reason"] == "no_progress"
            assert stop["terminal"] and stop["writesBlocked"] and not stop["attempts"]
            assert stop["actionId"] == "c6" and stop["blockers"][0]["cause"] == "visual_cycle"
            assert "dispatched" in stop["guidance"] and json.loads(result.content[0].text) == stop
            assert "private-ref" not in str(result) and "AA==" not in str(result)
            retry = {"kind": "click", "target": {"by": "text", "query": "Retry"}}
            assert project(await worker.call(retry)).isError
            assert len(performed) == len(steps) - 1
        finally:
            await worker.close()

    asyncio.run(run())


def test_unchanged_image_and_point_block_before_third_dispatch():
    progress = ObservationProgress()
    for index in range(2):
        _pass(progress, _pair(index, "same"))
    observation, click = _pair(2, "same")
    _pass(progress, [observation])
    assert progress.before(click[0])["reason"] == "no_progress"


@pytest.mark.parametrize("change", ["pixels", "document", "tab", "point", "form"])
def test_progress_does_not_block_pagination_or_form_edits(change):
    progress = ObservationProgress()
    for index in range(12):
        page = {"tab": "tab", "document": "doc", "point": (10, 20), "pixels": "same"}
        if change == "form":
            _pass(progress, [({"kind": "type"}, {"status": "ok"})])
        else:
            page[change] = (index, 20) if change == "point" else str(index)
        _pass(progress, _pair(index, page.pop("pixels"), **page))


def test_uncertain_or_unmatched_dispatch_cannot_count_as_a_confirmed_click():
    progress = ObservationProgress()
    for index in range(10):
        pair = _pair(index, "same")
        if index % 2:
            pair[1][1]["attempts"][0]["dispatch"] = "unknown"
        else:
            pair[1][0]["target"]["screenshotRef"] = "stale"
        _pass(progress, pair)


def test_three_point_cycle_across_reloads_with_a_transient_frame():
    progress = ObservationProgress()
    for index in range(10):
        round_number, phase = divmod(index, 3)
        # A refreshed status panel changes the first screenshot of each round.
        image = f"clock-{round_number}" if not phase else f"screen-{phase}"
        _pass(progress, _pair(index, image, point=_POINTS[phase], document=f"doc-{round_number}"))
    observation, click = _pair(10, "screen-1", point=_POINTS[1], document="doc-3")
    _pass(progress, [observation])
    stop = progress.before(click[0])
    assert stop["reason"] == "no_progress" and stop["blockers"][0]["count"] == 9
    assert stop["blockers"][0]["period"] == 3


@pytest.mark.parametrize("change", ["tab", "pixels", "anchor"])
def test_another_tab_new_results_or_changed_current_screen_remain_available(change):
    progress = ObservationProgress()
    for index in range(10):
        round_number, phase = divmod(index, 3)
        changed = change == "pixels" or (index == 9 and change == "anchor")
        image = f"result-{index}" if changed else f"screen-{phase}"
        tab = f"new-{round_number}" if change == "tab" else "same-tab"
        _pass(progress, _pair(index, image, point=_POINTS[phase], tab=tab, document=f"doc-{round_number}"))
