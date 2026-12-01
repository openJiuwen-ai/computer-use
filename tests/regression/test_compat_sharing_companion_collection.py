# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Do not capture a proved system status child while reading its parent window."""

import asyncio
import gzip
import json
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_read_fixtures import scalar, snapshot_from_wire
from computer_use.interaction.query.instances.scope import member_target
from computer_use.interaction.read.views.source import WindowSource
from computer_use.interaction.read.views.window_collection import collect_window_batch
from computer_use.interaction.read.views.window_parts import ViewRequest, WindowPart
from computer_use.session.interfaces import WindowIdentity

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
        detail["state"], detail["total"] = scalar("partial"), scalar(2)
        relation["read"]["details"] = list(detail.items())
    return snapshot_from_wire(raw) if ordinary or incomplete else native


def window(key, *, parent=None):
    return {"window": key, "instance": "instance:" + key, "surface": "surface:" + key, "node": "node:" + key,
                "title": "", "kind": "dialog" if parent else "window", "nativeWindow": True, "accessibility": True,
                "modal": False, "parent": parent, "parentState": "known" if parent else "none"}


def scenario(monkeypatch, *, view="both", full=False, ordinary=False, incomplete=False, no_parent_pixels=False,
             visual_only=False, rootless=False, modal=False, focused=None, explicit_child=False,
             stale_probe=False, wrong_session=False, missing_parent=False):
    a, child = window("A"), window("C", parent="A")
    snapshot = sharing_snapshot(ordinary=ordinary, incomplete=incomplete)
    child.update(node=None if rootless else snapshot.roots[0], modal=modal)
    if missing_parent:
        child.update(parent=None, parentState="unknown")
    source_child = {**child, "node": None, "accessibility": False} if visual_only else child
    catalog = {"kind": "surfaces", "platform": "macos", "session": "session", "application": "application",
                   "observed": {"id": "directory", "startedAt": 1, "completedAt": 2}, "surfaces": [a, source_child],
                   "focusedWindow": focused, "rootDiscoveryComplete": True, "stopReasons": [], "endedWindows": [],
                   "provider": {"status": "notRequested", "attribute": None, "writeStatus": None}}
    state = SimpleNamespace(directory=catalog, members={w["window"]: w for w in catalog["surfaces"]}, anchor=None)
    ui = SimpleNamespace(_instance=state, _anchor="C" if explicit_child else "A", _strict_window=False)
    controller = SimpleNamespace(port=SimpleNamespace(calls=SimpleNamespace(retired=False)),
                                 transport=SimpleNamespace(session="session"))
    calls, remembered = [], []

    def image(item):
        return SimpleNamespace(target=replace(member_target(state, item), node=None, capture="pixels:" + item["window"]),
                               scope_changed=False)

    async def member(owner, item, requested, **kwargs):
        calls.append((item["window"], requested, kwargs))
        if item["window"] == "A":
            return WindowPart(member_target(state, a), image=None if no_parent_pixels else image(a))
        target = member_target(state, item)
        if kwargs.get("max_nodes") == 8:
            if stale_probe:
                target = replace(target, instance="old-instance")
            if wrong_session:
                target = replace(target, session="old-session")
            return WindowPart(target, tree=snapshot)
        return WindowPart(target, tree=snapshot if requested != "image" else None,
                          image=image(item) if requested != "tree" else None)

    async def refresh(*args, **kwargs):
        assert kwargs["accessibility"] is True
        upgraded = {**catalog, "surfaces": [a, child]}
        state.directory, state.members = upgraded, {w["window"]: w for w in upgraded["surfaces"]}
        return upgraded

    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.remember",
                        lambda _c, _u, part: remembered.append(part))
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    reader = SimpleNamespace(controller=controller, member=AsyncMock(side_effect=member))
    request = ViewRequest(view, full, None, None, None, True, True)
    batch = asyncio.run(collect_window_batch(reader, ui, request, catalog, None, WindowSource, started=time.monotonic()))
    return batch, calls, remembered, child


@pytest.mark.parametrize(("view", "full", "visual_only"), [("both", False, False), ("image", False, True),
                                                            ("both", True, False)])
def test_recorded_system_child_keeps_tree_and_parent_pixels_without_child_capture(monkeypatch, view, full, visual_only):
    batch, calls, remembered, child = scenario(monkeypatch, view=view, full=full, visual_only=visual_only)
    assert [(key, kind) for key, kind, _ in calls] == [("A", view), ("C", "tree")]
    assert calls[-1][2]["max_nodes"] == 8 and calls[-1][2]["max_depth"] == 2
    assert (calls[-1][2]["fields"] is None) is full
    assert batch.parts[0].image is not None and batch.parts[1].image is None
    assert batch.parts[1].tree is not None and batch.parts[1].capture_status is not None
    assert remembered[-1] is batch.parts[1]  # actual child AX facts still enter the existing reference path
    identity = WindowIdentity.of(child)
    assert batch.plan.requested[identity] == batch.plan.attempted[identity] == frozenset({"tree"})
    assert child["window"] in batch.scope.members
    coverage = {row["window"]: row for row in batch.plan.coverage(
        batch.scope.directory, batch.parts, included_images=("A",), included_trees=(identity,),
    )}
    assert coverage["C"]["captured"] == coverage["C"]["included"] == ("tree",)
    assert coverage["C"]["missing"] == ()
    # A later catalogue recheck must not reschedule the omitted pixels.
    batch.plan.update(batch.scope.directory, batch.scope.members)
    assert batch.plan.next() is None


@pytest.mark.parametrize("case", ["ordinary", "incomplete", "no_parent_pixels", "rootless", "modal", "focused",
                                  "explicit_child", "stale_probe", "wrong_session"])
def test_unproved_or_explicit_child_keeps_normal_image_capability(monkeypatch, case):
    args = {"focused": "C"} if case == "focused" else {case: True}
    batch, calls, _, child = scenario(monkeypatch, **args)
    captured = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert captured.image is not None
    assert any(call[0:2] == ("C", "both") for call in calls)
    assert "image" in batch.plan.requested[WindowIdentity.of(child)]
