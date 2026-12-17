# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A passive child and its canvas can share a single post-acquisition directory check."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest
from compat_read_fixtures import children, element, snapshot
from computer_use.interaction.query.instances.scope import adopt
from computer_use.interaction.read.accessibility.frame import NativeReadCapture
from computer_use.interaction.read.app import NativeAppReader
from computer_use.interaction.read.views.related import RelatedRead
from computer_use.interaction.read.views.source import observation_source
from computer_use.interaction.read.views.window_collection import collect_window_batch
from computer_use.interaction.read.views.window_parts import ViewRequest
from computer_use.interaction.read.views.window_reader import WindowReader
from computer_use.native.contracts import Binding
from computer_use.protocol.session import failure_error
from computer_use.session.interfaces import WindowIdentity

from regression.test_compat_d34_read_contracts import directory, setup, window
from regression.test_compat_observation_budget_delivery import Port, captured_part

pytestmark = pytest.mark.usefixtures("native_read")


@pytest.mark.parametrize("isolated", [False, True])
@pytest.mark.parametrize("mode", [
    "normal", "partial", "changed", "focused", "modal", "closed", "new", "same_stamp", "denied", "tight",
    "no_prior", "rich", "document", "timeout", "cancel", "retired", "moved", "replaced", "caption",
    "lost_recheck", "native_deadline", "retry_partial", "retry_same", "retry_scope_event", "retry_failed",
    "begin_slow", "begin_spent", "active_child", "modal_child",
])
def test_canvas_and_scheduled_attached_tree_share_one_directory_recheck(monkeypatch, mode, isolated):
    parent = window("A")
    child = dict(window("B", parent="A"), kind="dialog")
    if mode == "document":
        child["kind"] = "window"
    if mode == "modal_child":
        child["modal"] = True
    focus = "B" if mode == "active_child" else "A"
    initial = directory(parent, child, focused=focus)
    current = dict(child)
    if mode == "changed":
        current["node"] = "other"
    if mode == "replaced":
        current.update(surface="other-surface", instance="other-instance")
    if mode == "caption":
        current["title"] = "Another"
    if mode == "modal":
        current["modal"] = True
    if mode == "moved":
        current.update(parent=None, parentState="none")
    members = [] if mode == "closed" else [current]
    if mode == "new":
        members.append(dict(window("New", parent="A"), kind="sheet", modal=True))
    final = directory(parent, *members, focused="B" if mode == "focused" else focus,
                      reasons=("another child",) if mode in {"partial", "retry_partial"} else (),
                      ended=(child,) if mode == "closed" else ())
    if mode == "tight":
        initial["observed"]["completedAt"] = 6500
    final["observed"] = {"id": "later", "startedAt": 4, "completedAt": 5}
    if mode in {"same_stamp", "retry_same"}:
        final["observed"] = initial["observed"]
    timed = mode in {"begin_slow", "begin_spent"}
    if timed:
        initial["observed"].update(startedAt=1, completedAt=901)
    controller, app, _ = setup(initial)
    port = Port(SimpleNamespace(now=100.0), isolated=isolated, expired_at="none", partial=False)
    controller.port = port
    controller.reader = reader = NativeAppReader(port)
    adopt(controller, app, initial, app._instance.anchor)
    target = Binding("session", "instance:A", "A", "surface:A")
    related = RelatedRead(target, (WindowIdentity.of(parent), WindowIdentity.of(child)),
                          visual_target=None if mode == "no_prior" else WindowIdentity.of(parent))
    steps = []

    timeouts = []
    if timed:
        monkeypatch.setattr("computer_use.native.lifecycle.time.monotonic", lambda: port.clock.now)
        begin = port.begin_read

        async def slow_begin(selected, timeout):
            if selected.root_window == "B":
                port.clock.now += 1.2 if mode == "begin_spent" else 0.220
            return await begin(selected, timeout)

        port.begin_read = slow_begin

    async def nodes(_token, selected, _fields, max_nodes, _depth, timeout, **_options):
        if timed:
            if selected.root_window == "A":
                port.clock.now += 2.75
            else:
                timeouts.append((max_nodes, timeout))
        steps.append(selected.root_window)
        root = element(selected.node, "AXWindow", "Canvas" if selected.root_window == "A" else "Read me")
        body = [root]
        if selected.root_window == "A":
            if mode == "rich":
                root["properties"].append(children(["field"]))
                body.append(element("field", "AXTextField", "Visible"))
        else:
            if mode in {"timeout", "retired"}:
                port.calls.retired = mode == "retired"
                raise TimeoutError("child timeout")
            if mode == "cancel":
                raise asyncio.CancelledError()
            name = "before" if "recheck" not in steps else "after"
            root["properties"].append(children(["detail"]))
            body.append(element("detail", "AXButton", name))
        return NativeReadCapture(snapshot(selected, nodes=body, scope="window").capture)

    async def capture(_read, **_options):
        if timed:
            port.clock.now += 0.211
        steps.append("image")
        if mode == "denied":
            raise TimeoutError("no pixels")
        return replace(
            captured_part("A").image, target=replace(target, capture="new"), scope_changed=mode == "retry_scope_event",
        )

    async def discover(*_args, **_options):
        steps.append("recheck")
        if mode == "lost_recheck" or mode.startswith("retry_"):
            raise TimeoutError("recheck delayed")
        if mode == "native_deadline":
            raise failure_error("inspect", {
                "code": "deadline_exceeded",
                "detail": "request deadline exceeded",
                "effect": "none",
                "next": "read the target before continuing; do not replay input automatically",
                "target": "native request",
            })
        return app._instance.anchor, final

    async def refresh(*_args, **_options):
        steps.append("again")
        if mode == "retry_failed":
            raise TimeoutError("still incomplete")
        adopt(controller, app, final, app._instance.anchor)
        return final

    port.nodes = nodes
    reader.images.collect = capture
    reader._discover = discover
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    request = ViewRequest("tree", False, None, related, None, False, False)

    async def run():
        with port.calls.limit(5000):
            return await collect_window_batch(
                WindowReader(controller), app, request, initial, None, observation_source("macos"), started=0,
            )

    if mode in {"cancel", "retired"}:
        with pytest.raises(asyncio.CancelledError if mode == "cancel" else TimeoutError):
            asyncio.run(run())
        assert steps == ["A", "image", "B"]
        assert not port.calls.busy
        return
    batch = asyncio.run(run())
    assert not port.calls.busy and not port.calls.retired
    assert steps.count("image") == (0 if mode in {"rich", "no_prior"} else 1)
    if mode == "retry_failed":
        assert steps == ["A", "image", "B", "recheck", "again"]
        assert not batch.parts[0].confirms_image(initial)
        return
    assert batch.scope.directory is final
    if mode in {"same_stamp", "lost_recheck", "native_deadline"} or mode.startswith("retry_"):
        if mode == "retry_scope_event":
            assert steps == ["A", "image", "recheck", "B", "again"]
        else:
            assert steps == ["A", "image", "B", "recheck", "again"]
        assert batch.parts[0].tree is not None and batch.parts[0].image is not None
        if mode != "same_stamp":
            part = batch.parts[0]
            source = part.source
            assert part.confirms_image(final) == (mode != "retry_same")
            if mode == "retry_scope_event":
                # The event did not change the root. A fresh catalogue
                # confirms its pixels, but not a different parent chain.
                assert part.image.scope_changed and part.image.rechecked_scope is not None
                other = window("Owner")
                moved = dict(parent, parent="Owner", parentState="known")
                assert not part.confirms_image(directory(other, moved, child))
            assert part.image.target.capture == "new" and part.image.image is source.image.image
            assert source.source_directory is initial and not source.scope_confirmed
            assert any(gap.component == "directory" for gap in source.gaps)
        assert batch.parts[1].tree is not None and batch.parts[1].tree_directory is initial
        return
    if mode == "begin_spent":
        assert steps == ["A", "image", "recheck"]
        assert not timeouts and batch.parts[1].gaps
        return
    if mode == "begin_slow":
        assert len(timeouts) == 1 and timeouts[0][0] == 200
        assert 915 <= timeouts[0][1] <= 919
    if mode in {"normal", "partial", "timeout", "begin_slow"}:
        assert steps == ["A", "image", "B", "recheck"]
        assert [p.identity.window for p in batch.parts] == ["A", "B"]
        assert batch.parts[0].image is not None
        if mode == "timeout":
            assert batch.parts[1].tree is None and batch.parts[1].gaps
        else:
            assert batch.parts[1].tree is not None and batch.parts[1].tree_directory is initial
        return
    if mode == "modal_child":
        assert steps.index("recheck") < steps.index("image") and steps[-1] == "again"
        return
    if mode in {"rich", "no_prior", "document", "tight", "denied", "active_child"}:
        assert steps[-3:] == ["recheck", "B", "again"]
        assert steps.count("B") == 1
        return
    if mode in {"closed", "moved"}:
        assert not any(p.identity.window == "B" for p in batch.parts)
        return
    if mode == "new":
        assert any(p.identity.window == "New" and p.tree is not None for p in batch.parts)
        assert steps[-1] == "again"
        return
    assert steps[-2:] == ["B", "again"]
    newest = next(p for p in batch.parts if p.identity.window == "B")
    assert newest.target.node == current["node"]
    assert newest.target.surface == current["surface"]
    assert newest.tree_directory is final
