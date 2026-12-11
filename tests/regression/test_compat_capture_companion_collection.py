# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A proved sharing companion can reuse requested parent pixels."""

import asyncio
import gzip
import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from compat_read_fixtures import scalar, snapshot_from_wire
from computer_use.interaction.query.instances.scope import adopt, member_target
from computer_use.interaction.read.views.capture_companions import SHARING_CONTROL_FIELDS
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.related import RelatedRead
from computer_use.interaction.read.views.window_parts import WindowPart
from computer_use.native.queries import OptionalObservationBudgetExceeded
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data

from regression.test_compat_d34_read_contracts import directory, setup, window
from regression.test_compat_dynamic_observation import parent_result, pixels, tree

pytestmark = pytest.mark.usefixtures("native_read")


def sharing_snapshot(*, ordinary=False, incomplete=False):
    path = Path(__file__).parents[1] / "fixtures/recorded/offscreen-mute-sharing-control.json.gz"
    raw = json.loads(gzip.decompress(path.read_bytes()))["narrow_raw_reply"]
    raw["session"] = "session"
    native = snapshot_from_wire(raw)
    root = native.roots[0]
    button = next(token for token in native.source_tokens if token != root)
    if ordinary:
        row = next(item for item in raw["nodes"] if item["id"] == button)
        prop = next(item for item in row["properties"] if item["key"] == ["macos.ax", "AXTitle"])
        prop["value"] = scalar("Continue")
    if incomplete:
        row = next(item for item in raw["nodes"] if item["id"] == root)
        relation = next(item for item in row["properties"] if item["key"] == ["macos.ax", "AXChildren"])
        relation["read"]["complete"] = False
        detail = dict(relation["read"]["details"])
        detail["state"] = scalar("partial")
        detail["total"] = scalar(2)
        relation["read"]["details"] = list(detail.items())
    return snapshot_from_wire(raw) if ordinary or incomplete else native


def scenario(
    monkeypatch, *, ordinary=False, incomplete=False, parent_image=True, full=False, rootless=False,
    related_read=True, view="tree", focused_sheet=False, soft_budget=False, visual_catalogue=False,
    probe_error=None, child_pixel_error=None,
):
    a, child = window("A"), {**window("C", parent="A"), "kind": "dialog", "modal": False}
    snapshot = sharing_snapshot(ordinary=ordinary, incomplete=incomplete)
    child["node"] = None if rootless else snapshot.roots[0]
    if focused_sheet:
        first = {**window("S", parent="A"), "kind": "sheet", "modal": True}
        before, after = directory(child, a, first, focused="S"), directory(child, a, first, focused="S")
    else:
        first = a
        before, after = directory(a), directory(a, child)
    if visual_catalogue:
        before["surfaces"] = [{**item, "node": None, "accessibility": False} for item in before["surfaces"]]
    before["observed"] = {"id": "before-image", "startedAt": 0, "completedAt": 0.5}
    after["observed"] = {"id": "after-image", "startedAt": 3, "completedAt": 4}
    controller, app, state = setup(before)
    if focused_sheet:
        adopt(controller, app, before)
        app._anchor = a["window"]
    if soft_budget:
        controller.transport.capabilities = ("nativeOptionalObservationBudgetV1",)
    image = pixels(state, first) if parent_image and view != "tree" else None
    initial = replace(parent_result(state, first, before, after), image=image)
    controller.reader.read = AsyncMock(return_value=initial)
    pipeline = InterfaceReadPipeline(controller)
    calls = []

    async def member(owner, item, view, **kwargs):
        calls.append((view, kwargs))
        if kwargs.get("fields") is not None:
            if probe_error is not None:
                raise probe_error
            return WindowPart(member_target(state, item), tree=snapshot)
        if item["window"] == child["window"] and view != "tree" and child_pixel_error is not None:
            raise child_pixel_error
        return WindowPart(
            member_target(state, item), tree=None if rootless or item["node"] is None else tree(item, "Ordinary dialog"),
            image=pixels(state, item) if view != "tree" else None,
        )

    pipeline.windows.member = AsyncMock(side_effect=member)

    async def refresh(*args, **kwargs):
        adopt(controller, app, after)
        return after

    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", AsyncMock(side_effect=refresh))
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),)) if related_read else None
    result = asyncio.run(pipeline.collect_resolved(
        app, view, full, None, before, None, None, related, explicit_window=focused_sheet,
    ))
    return controller, app, state, child, pipeline, result, calls


@pytest.mark.parametrize("related_read", [True, False], ids=["related-both", "initial-app-both"])
def test_recorded_sharing_status_uses_one_small_tree_and_retains_parent_pixels(monkeypatch, related_read):
    controller, _app, state, child, _pipeline, result, calls = scenario(
        monkeypatch, related_read=related_read, view="both"
    )

    assert controller.reader.read.await_args.kwargs["view"] == "both"
    assert len(calls) == 1 and calls[0][0] == "tree"
    assert calls[0][1]["fields"] == list(SHARING_CONTROL_FIELDS)
    assert calls[0][1]["max_nodes"] == 8 and calls[0][1]["max_depth"] == 2
    assert result.screenshot is not None and "Parent content" in result.text
    assert "Capture status (system sharing indicator, Window 1)" in result.text
    assert "WindowSharingSessionButton" in result.text
    metadata = observation_data(result)
    covered = {row["window"]: row for row in metadata["window_coverage"]}
    assert covered["C"]["requested"] == ("tree",)
    assert covered["C"]["attempted"] == ("tree",)
    assert covered["C"]["captured"] == ("tree",)
    assert covered["C"]["included"] == ("tree",)
    assert child["window"] in state.members and any(key == "C" for key in state.windows.values())
    assert controller.interfaces.windows.reference("session", "application", WindowIdentity.of(child)) is not None
    assert not metadata["partial"]


@pytest.mark.parametrize("view", ["image", "both"])
@pytest.mark.parametrize("case", ["sharing", "ordinary", "older_driver"])
def test_focused_sheet_keeps_its_pixels_when_classifying_a_sibling(monkeypatch, view, case):
    _, _, _, _, _, result, calls = scenario(
        monkeypatch, focused_sheet=True, soft_budget=case != "older_driver", ordinary=case == "ordinary",
        related_read=False, view=view,
    )

    covered = {row["window"]: row for row in observation_data(result)["window_coverage"]}
    assert "image" in covered["S"]["included"]
    probes = sum(options.get("max_nodes") == 8 for _, options in calls)
    if case == "sharing":
        assert probes == 1
        assert "Capture status (system sharing indicator" in result.text
        assert covered["C"]["requested"] == ("tree",)
        assert covered["C"]["captured"] == ("tree",)
    else:
        assert "Capture status (system sharing indicator" not in result.text
        assert "image" in covered["C"]["included"]
    assert probes <= (case != "older_driver")


def test_focused_sheet_survives_optional_sibling_probe_timeout(monkeypatch):
    _, _, _, _, _, result, calls = scenario(
        monkeypatch, focused_sheet=True, soft_budget=True, related_read=False, view="image",
        probe_error=OptionalObservationBudgetExceeded("classification expired"),
        child_pixel_error=TimeoutError("sibling image would block"),
    )
    coverage = {row["window"]: row for row in observation_data(result)["window_coverage"]}
    assert "image" in coverage["S"]["included"]
    assert coverage["C"]["attempted"] == ()
    assert sum(view == "tree" and options.get("max_nodes") == 8 for view, options in calls) == 1


@pytest.mark.parametrize("case", ["sharing", "ordinary", "still_rootless"])
def test_image_catalogue_enriches_a_sibling_of_the_captured_sheet(monkeypatch, case):
    _, _, _, _, _, result, calls = scenario(
        monkeypatch, focused_sheet=True, soft_budget=True, ordinary=case == "ordinary",
        rootless=case == "still_rootless", related_read=False, view="image", visual_catalogue=True,
    )

    covered = {row["window"]: row for row in observation_data(result)["window_coverage"]}
    assert "image" in covered["S"]["included"]
    assert sum(options.get("max_nodes") == 8 for _, options in calls) == (case != "still_rootless")
    if case == "sharing":
        assert "Capture status (system sharing indicator" in result.text
        assert covered["C"]["included"] == ("tree",)
    else:
        assert "Capture status (system sharing indicator" not in result.text
        assert "image" in covered["C"]["included"]


@pytest.mark.parametrize("case", ["ordinary", "incomplete", "no_parent_pixels", "explicit_full", "rootless"])
@pytest.mark.parametrize(("related_read", "view"), [(True, "tree"), (False, "both")],
                         ids=["related-read", "initial-app-both"])
def test_unknown_ordinary_and_explicit_requests_keep_normal_window_capabilities(monkeypatch, case, related_read, view):
    _controller, _app, state, child, _pipeline, result, calls = scenario(
        monkeypatch, ordinary=case == "ordinary", incomplete=case == "incomplete",
        parent_image=case != "no_parent_pixels", full=case == "explicit_full", rootless=case == "rootless",
        related_read=related_read, view=view,
    )

    assert calls[-1][0] == view and "fields" not in calls[-1][1]
    assert len(calls) == (2 if view == "both" and case in ("ordinary", "incomplete", "explicit_full") else 1)
    assert (result.screenshot is None) is (view == "tree")
    assert "Capture status (system sharing indicator" not in result.text
    coverage = {row["window"]: row for row in observation_data(result)["window_coverage"]}
    assert set(coverage["C"]["requested"]) == ({"tree", "image"} if view == "both" else {"tree"})
    assert ("image" in coverage["C"]["included"]) is (view == "both")
    assert child["window"] in state.members


def test_explicit_fixed_window_read_is_not_folded(monkeypatch):
    child = window("C")
    snapshot = sharing_snapshot()
    child["node"] = snapshot.roots[0]
    catalog = directory(child)
    controller, app, state = setup(catalog)
    adopt(controller, app, catalog)
    app._anchor = child["window"]
    pipeline = InterfaceReadPipeline(controller)
    pipeline.windows.member = AsyncMock(return_value=WindowPart(
        member_target(state, child), tree=snapshot, image=pixels(state, child),
    ))

    result = asyncio.run(pipeline.collect_resolved(app, "both", False, None, catalog, None, None, None))

    pipeline.windows.member.assert_awaited_once()
    assert pipeline.windows.member.call_args.args[2] == "both"
    assert "fields" not in pipeline.windows.member.call_args.kwargs
    assert result.screenshot is not None
    assert "Capture status (system sharing indicator" not in result.text
