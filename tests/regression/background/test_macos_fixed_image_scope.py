# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Replay exact window lifetimes across a visible-only directory refresh."""

import asyncio
import json
import re
from base64 import b64encode
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from functools import partial
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import App, ClickOption
from computer_use.client.computer import observation_state
from computer_use.client.factory import session_controller
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.scope import window_scope
from computer_use.interaction.query.instances.scope import adopt
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.images.capture import WindowImage
from computer_use.interaction.read.acquisition.images.composite.pipeline import InterfaceImagePipeline
from computer_use.interaction.read.acquisition.images.fixed import FixedWindowImagePipeline
from computer_use.interaction.read.views.changes import PostwriteChanges
from computer_use.interaction.read.views.close_transition import wait_for_close_transition
from computer_use.interaction.read.views.collection import CollectionPlan
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.related import RelatedRead
from computer_use.interaction.read.views.window_parts import WindowPart
from computer_use.interaction.read.views.windows_content import ObservationPreparationPipeline
from computer_use.interaction.write.request.observation import WriteWithObservation
from computer_use.native.contracts import Binding
from computer_use.native.lifecycle import OperationLease
from computer_use.native.scopes import FixedWindowInvalidated, FixedWindowUnconfirmed, RunningApplication
from computer_use.native.transport import encode_target
from computer_use.protocol.captures import decode_capture
from computer_use.protocol.execution import decode_inspect_query
from computer_use.protocol.session import failure_error
from computer_use.session import events
from computer_use.session.images import image_delivered
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import OperationDeadlineExceeded, operation_budget
from computer_use.session.state import AppState
from PIL import Image


class _App:
    _anchor = None


class _CaptureReached(BaseException):
    """Stop the test at the existing native image acquisition boundary."""


def _scenario(monkeypatch, *, observed, ended=False, replaced=False, controller=None, window_id="old-window"):
    original = {
        "window": window_id,
        "surface": "original-surface",
        "instance": "original-instance",
        "nativeWindow": True,
        "kind": "window",
        "parent": None,
        "parentState": "none",
        "modal": None,
        "node": None,
        "accessibility": False,
        "title": "Fixture",
    }
    initial = {
        "session": "test-session",
        "application": "test-app",
        "platform": "macos",
        "surfaces": [original],
        "stopReasons": [],
        "observed": {"id": "catalogue", "startedAt": 1, "completedAt": 2},
        "provider": {"status": "notRequested"},
    }
    current = {**original, "instance": "replacement-instance"} if replaced else original
    fresh = {
        **initial,
        "surfaces": [current] if observed else [],
        "endedWindows": [original] if ended else [],
        "stopReasons": [] if observed or ended else ["AX surface catalogue temporarily unavailable"],
    }
    if controller is None:
        controller = session_controller(allow_global_input=False)
    monkeypatch.setattr(controller.transport, "_hello", {
        "session": initial["session"], "platform": "macos", "capabilities": ["nativeVisualSurfaceQuery"],
    })
    monkeypatch.setattr(controller.reader.directory, "scoped_surfaces", AsyncMock(return_value=fresh))
    aliases = controller.interfaces.windows.register_directory(initial, "Fixture")
    app = _App()
    app._instance = controller.interfaces.windows.application(initial["session"], initial["application"], "Fixture")
    ref = int(next(iter(aliases)))
    state = AppState(initial["application"], running=RunningApplication(
        initial["application"], "Fixture", initial["session"],
    ))
    controller.register(app, {"selector": initial["application"], "_nativeState": state})
    scope = window_scope(controller, app, ref)
    expected = Binding(initial["session"], original["instance"], original["window"], original["surface"])
    requested = []

    async def capture(_pipeline, binding, *_args, **_kwargs):
        requested.append(binding)
        raise _CaptureReached

    monkeypatch.setattr(FixedWindowImagePipeline, "arun", capture)
    return InterfaceReadPipeline(controller), scope, expected, requested


@pytest.mark.parametrize("view", ["tree", "both"])
def test_explicit_ax_window_can_publish_covered_content_on_the_first_read(monkeypatch, view):
    from computer_use.interaction.read.views.macos_content import MacWindowSource

    pipeline, scope, _, _ = _scenario(monkeypatch, observed=True)
    controller = pipeline.controller
    item, = controller.reader.directory.scoped_surfaces.return_value["surfaces"]
    item = {**item, "node": "window-root", "accessibility": True}
    request = SimpleNamespace(explicit_read=True, explicit_window=True, related=None, full=False, preparation=None)

    def visibility(target=item):
        return MacWindowSource.member_options(controller, scope, request, target, view, False).get("window_visibility")

    assert not visibility()
    controller.transport._hello["capabilities"].append("nativeWindowReadVisibility")
    assert visibility()
    assert not visibility({**item, "window": "other"})
    assert not visibility({**item, "nativeWindow": False})
    if view == "tree":
        assert not visibility({**item, "node": None})
    request.explicit_read = False
    assert not visibility()
    request.related = object()
    assert not visibility()
    # A pending action cannot reduce the fixed, explicit read's coverage.
    request.explicit_read = True
    assert visibility()
    assert not visibility({**item, "window": "unrequested companion"})


@pytest.mark.parametrize(
    ("view", "expected_steps"), [("tree", ("tree",)), ("both", ("tree", "image")), ("image", ("image",))]
)
def test_explicit_window_holds_one_exact_native_read(monkeypatch, view, expected_steps):
    pipeline, scope, expected, _ = _scenario(monkeypatch, observed=True)
    controller = pipeline.controller
    item, = controller.reader.directory.scoped_surfaces.return_value["surfaces"]
    operation = OperationLease("prepared-read", expected, lambda: 1000)
    steps = []

    @asynccontextmanager
    async def open_read(target, timeout, *, window_visibility):
        assert target == expected
        assert window_visibility
        steps.append("ready")
        try:
            yield operation
        finally:
            steps.append("stopped")

    async def collect_tree(read, **options):
        assert read is operation
        assert options["scope_kind"] == "window"
        steps.append("tree")

    async def capture(component, target):
        assert component.read is operation
        assert target == expected
        steps.append("image")
        return SimpleNamespace(image=None, gap=None)

    monkeypatch.setattr(controller.port.calls, "open", open_read)
    monkeypatch.setattr(controller.reader.reader, "collect", collect_tree)
    monkeypatch.setattr(FixedWindowImagePipeline, "arun", capture)
    result = asyncio.run(pipeline.windows.member(scope, item, view, window_visibility=True))
    assert result.target == expected
    assert steps == ["ready", *expected_steps, "stopped"]


def prepared_window_read(monkeypatch, finish):
    from computer_use.interaction.read.accessibility._native import require_read_engine
    from computer_use.native.contracts import Cleanup

    from regression.test_migrated_read_projection import ax_field, macos_node
    from regression.test_migrated_read_provider_facts import observation, open_capture

    pipeline, scope, expected, _ = _scenario(monkeypatch, observed=True)
    controller = pipeline.controller
    port = controller.port
    item, = controller.reader.directory.scoped_surfaces.return_value["surfaces"]
    raw = observation("macos")
    raw["session"] = expected.session
    status = macos_node("opaque-token", "AXStaticText", "")
    status["properties"].append(ax_field("AXValue", "Saved entry 173"))
    secure = macos_node("old-node", "AXTextField", "private title")
    secure["properties"].append(ax_field("AXSubrole", "AXSecureTextField"))
    for key in ("AXValue", "AXDescription", "AXSelectedText", "AXHelp"):
        secure["properties"].append(ax_field(key, "private " + key))
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Form", children=["opaque-token", "old-node"]), status, secure,
    ]
    capture = open_capture(require_read_engine(), raw)
    assert capture.node_view("old-node")["states"]["protected"]
    tree = NativeSnapshot.number(capture, {key: str(i) for i, key in enumerate(capture.source_tokens)})
    if finish == "projection_error":
        tree = SimpleNamespace(capture=None)
    collect = AsyncMock(return_value=tree if finish != "no_tree" else None)
    monkeypatch.setattr(controller.reader.reader, "collect", collect)
    monkeypatch.setattr(controller.reader, "number_snapshots", lambda trees, **_: trees)
    opened = SimpleNamespace(token="lease", target=expected, app_change_baseline=None, window_visibility_prepared=True)
    begin = AsyncMock(return_value=opened)
    cleanup = AsyncMock(return_value=Cleanup.COMPLETE if finish == "complete" else Cleanup.UNKNOWN)
    if finish == "cancel":
        cleanup.side_effect = asyncio.CancelledError()
    monkeypatch.setattr(port, "begin_read", begin)
    monkeypatch.setattr(port, "finish", cleanup)

    async def observe():
        with port.calls.public_call():
            return await pipeline.windows.member(scope, item, "tree", window_visibility=True)

    return controller, observe, tree, (begin, collect, cleanup)


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("finish", ["complete", "unknown", "no_tree", "cancel", "projection_error"])
def test_explicit_window_keeps_only_captured_text_when_cleanup_is_unknown(monkeypatch, finish):
    controller, observe, tree, (begin, collect, cleanup) = prepared_window_read(monkeypatch, finish)
    port = controller.port
    delivered = []
    monkeypatch.setattr(events, "_observation_handler", delivered.append)
    if finish == "complete":
        assert asyncio.run(observe()).tree is tree
        assert not port.calls.retired and controller.transport.session_identity is not None
        assert not delivered
    else:
        if finish == "cancel":
            with pytest.raises(asyncio.CancelledError):
                asyncio.run(observe())
        else:
            with pytest.raises(RuntimeError, match="Native operation cleanup is unconfirmed") as caught:
                asyncio.run(observe())
            if finish == "unknown":
                notes = "\n".join(getattr(caught.value, "__notes__", ()))
                assert "Saved entry 173" in notes and "private" not in notes
        assert port.calls.retired and controller.transport.session_identity is None
        assert delivered[-1]["kind"] == "invalidate"
        if finish == "unknown":
            capture, _ = delivered
            assert capture["kind"] == "retired-read"
            facts = capture["state"].read_details().text
            assert "Saved entry 173" in facts and "old-node" not in facts and "opaque-token" not in facts
            assert "private" not in facts and capture["state"].screenshot is None
        else:
            assert len(delivered) == 1
    begin.assert_awaited_once()
    collect.assert_awaited_once()
    cleanup.assert_awaited_once_with("lease")


@pytest.mark.parametrize(
    "scenario", ["attached", "sheet_without_event", "timeout", "clean", "clean_transition", "clean_unconfirmed",
                 "clean_transition_after_fast_collection",
                 "unknown_document", "sibling_sheet", "missing_original", "lost_session", "cancelled", "peek_failure",
                 "event_wait_native_deadline", "event_wait_deadline_budget_spent", "event_wait_deadline_lost_session",
                 "event_peek_timeout", "event_peek_native_deadline", "event_peek_cancelled", "event_peek_lost_session"],
)
def test_document_close_wait_preserves_exact_original_observation(monkeypatch, scenario):
    pipeline, scope, original, _ = _scenario(monkeypatch, observed=True)
    controller = pipeline.controller
    catalogue = controller.reader.directory.scoped_surfaces
    before = catalogue.return_value
    window, = before["surfaces"]
    window = {**window, "node": "original-root", "accessibility": True}
    stamp = {"session": original.session, "application": before["application"], "incarnation": "same-app", "token": "old"}
    before = {**before, "surfaces": [window], "appChange": stamp}
    after_stamp = {**stamp, "token": "after-sheet"}
    sheet = {
        **window, "window": "save-sheet", "instance": "sheet-instance", "surface": "sheet-surface",
        "node": "save-sheet-root", "kind": "sheet", "parent": window["window"], "parentState": "known",
        "modal": True, "title": "Save before closing?",
    }
    after = {**before, "surfaces": [window, sheet], "appChange": after_stamp}
    fast_collection = scenario == "clean_transition_after_fast_collection"
    timed_out_wait = scenario in {
        "event_wait_native_deadline", "event_wait_deadline_budget_spent", "event_wait_deadline_lost_session",
    }
    timed_out_peek = scenario in {"event_peek_timeout", "event_peek_native_deadline"}
    native_only = scenario in {"clean_transition", "clean_unconfirmed"} or fast_collection
    if scenario == "clean":
        catalogue.return_value = {**before, "surfaces": [], "endedWindows": [window]}
    elif native_only:
        catalogue.return_value = {**before, "surfaces": [{**window, "node": None, "accessibility": False}]}
    else:
        catalogue.return_value = before
    related = RelatedRead(
        original, (WindowIdentity.of(window),), window_family_application=before["application"],
        close_dispatched=True, close_document_observed=native_only,
    )
    captured, delays, peek_limits = [], [], []

    @asynccontextmanager
    async def operation(target, remaining):
        yield SimpleNamespace(target=target, token="lease", remaining=remaining)

    native_limit = controller.port.calls.limit

    @contextmanager
    def limit(milliseconds):
        peek_limits.append(milliseconds)
        if scenario == "clean_transition":
            catalogue.return_value = {**after, "surfaces": [], "endedWindows": [window]}
        if fast_collection:
            if milliseconds < 25:
                catalogue.side_effect = TimeoutError("the normal directory query needs 25 ms")
            else:
                catalogue.return_value = {**after, "surfaces": [], "endedWindows": [window]}
        with native_limit(milliseconds):
            yield

    async def member(_owner, item, _view, **_kwargs):
        captured.append(item["window"])
        if item["window"] == sheet["window"]:
            raise _CaptureReached
        if native_only:
            return WindowPart(replace(original, node=None))

        def node_view(token, fields):
            assert token == window["node"] and fields == ("supplements",)
            if scenario == "unknown_document":
                return {}
            return {"supplements": [{"key": "document_uri", "value": "file:///original.cuadoc"}]}

        capture = SimpleNamespace(session=original.session, surface=original.surface, roots=(item["node"],),
                                  node_view=node_view, menu_presentations=list)
        tree = SimpleNamespace(capture=capture)
        return WindowPart(replace(original, node=item["node"]), tree=tree, snapshots_numbered=False)

    clock = [0.0]

    async def app_changes(_token, _target, application, timeout_ms, *, after: str, delay_ms: int):
        assert application == before["application"]
        delays.append(delay_ms)
        assert 0 < delay_ms <= 400
        if scenario == "cancelled":
            raise asyncio.CancelledError
        if scenario == "lost_session":
            controller.transport._hello["session"] = "another-session"
            return {**after_stamp, "reason": "event", "events": ["AXSheetCreated"], "windowLifecycleChanged": True}
        if timed_out_wait and len(delays) == 2:
            clock[0] += timeout_ms / 1000
            catalogue.return_value = after_directory
            if scenario == "event_wait_deadline_budget_spent":
                clock[0] = 1.0
            elif scenario == "event_wait_deadline_lost_session":
                controller.transport._hello["session"] = "another-session"
            raise failure_error("inspect", {
                "code": "deadline_exceeded", "target": "window event wait", "effect": "none",
                "detail": "the native event wait expired", "next": "return the current observation",
            })
        if scenario == "sheet_without_event" and len(delays) == 2:
            clock[0] += delay_ms / 1000
            catalogue.return_value = after_directory
            return {**after_stamp, "reason": "timeout", "events": []}
        if len(delays) == 1 or scenario == "timeout" or len(delays) > 2:
            clock[0] += delay_ms / 1000
            return {**stamp, "token": after, "reason": "timeout", "events": []}
        assert after == stamp["token"]
        if scenario == "sibling_sheet":
            sibling = {**window, "window": "sibling-window", "instance": "sibling-instance", "surface": "sibling-surface"}
            other_sheet = {**sheet, "parent": sibling["window"]}
            catalogue.return_value = {**after_directory, "surfaces": [window, sibling, other_sheet]}
        elif scenario == "missing_original":
            catalogue.return_value = {**after_directory, "surfaces": [], "stopReasons": ["catalogue incomplete"]}
        elif scenario == "peek_failure":
            catalogue.side_effect = ValueError("invalid directory")
        elif timed_out_peek:
            timeout = (
                TimeoutError("late directory") if scenario == "event_peek_timeout" else failure_error("inspect", {
                    "code": "deadline_exceeded", "target": "directory", "effect": "none",
                    "detail": "late directory", "next": "return the current observation",
                })
            )
            catalogue.side_effect = [timeout, after_directory]
        elif scenario == "event_peek_cancelled":
            catalogue.side_effect = asyncio.CancelledError
        elif scenario == "event_peek_lost_session":
            def lose_session(*args, **kwargs):
                controller.transport._hello["session"] = "another-session"
                raise TimeoutError("directory session changed")

            catalogue.side_effect = lose_session
        else:
            catalogue.return_value = after_directory
        clock[0] += 0.11
        return {**after_stamp, "reason": "event", "events": ["AXSheetCreated"], "windowLifecycleChanged": True}

    after_directory = after
    monkeypatch.setattr(controller.port.calls, "operation", operation)
    monkeypatch.setattr(controller.port.calls, "limit", limit)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.remember", lambda *_args: None)
    published = object()
    publish_first = []
    monkeypatch.setattr("computer_use.interaction.read.views.window_delivery.publish",
                        lambda *_args, **kwargs: (publish_first.append(kwargs["directory"]), published)[1])
    monkeypatch.setattr(controller.port, "app_changes", app_changes)
    monkeypatch.setattr(pipeline.windows, "member", member)
    if fast_collection:
        async def wait_after_fast_collection(*args, collection_ms, initial_directory):
            return await wait_for_close_transition(*args, initial_directory=initial_directory, collection_ms=3)

        monkeypatch.setattr("computer_use.interaction.read.views.window_collection.wait_for_close_transition",
                            wait_after_fast_collection)

    async def read():
        with operation_budget() as budget:
            budget._clock = lambda: clock[0]
            budget.started, budget.target_deadline = 0.0, 1.0
            clock[0] = 0.20
            return await pipeline.run(scope._app, "tree", False, None, related=related)

    if scenario in {"attached", "sheet_without_event", "event_wait_native_deadline"} or timed_out_peek:
        with pytest.raises(_CaptureReached):
            asyncio.run(read())
        assert captured == [window["window"], sheet["window"]]
        assert len(delays) == 2
        if timed_out_peek:
            assert len(peek_limits) == 2 and 0 < peek_limits[1] < peek_limits[0] < 300
        else:
            assert len(peek_limits) == 1 and 0 < peek_limits[0] < 300
    elif scenario in {"cancelled", "event_peek_cancelled"}:
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(read())
        assert publish_first == []
        assert len(peek_limits) == (scenario == "event_peek_cancelled")
    else:
        assert asyncio.run(read()) is published
        assert captured == ([] if scenario == "clean" else [window["window"]])
        assert len(publish_first) == 1
        if scenario in {"clean", "clean_transition"} or fast_collection:
            assert publish_first[0]["endedWindows"] == [window]
        elif scenario != "clean_unconfirmed":
            assert publish_first[0]["surfaces"] == [window]
        if scenario in {"clean", "unknown_document"} or native_only:
            assert not delays
        if native_only:
            assert len(peek_limits) == 1
        if fast_collection:
            assert 25 <= peek_limits[0] <= 800
        if scenario == "lost_session":
            assert delays and not peek_limits
        if timed_out_wait:
            assert len(delays) == 2 and not peek_limits
        if scenario == "timeout":
            assert delays and len(peek_limits) == 1
        if scenario in {"peek_failure", "event_peek_lost_session"}:
            assert len(peek_limits) == 1


def test_present_fixed_window_reaches_its_image_acquisition(monkeypatch):
    pipeline, scope, expected, requested = _scenario(monkeypatch, observed=True)
    with pytest.raises(_CaptureReached):
        asyncio.run(pipeline.run(scope, "image", False, None, explicit_read=True))
    assert requested == [expected]


@pytest.mark.parametrize(
    "case", [
        "original", "sibling", "already_sampled", "not_prepared", "no_progress", "early_progress", "hard_budget",
        "same_event", "later_event", "no_lease_same_event", "incomplete_same_event", "intervening_event",
        "layout_on_wake", "layout_on_wake_published", "sibling_layout_on_wake",
    ],
)
def test_late_layout_recovers_the_original_window_once(monkeypatch, case):
    pipeline, scope, original, _ = _scenario(monkeypatch, observed=True)
    scope._strict_window = True
    controller = pipeline.controller
    controller.transport._hello["capabilities"].append("nativeWindowReadVisibility")
    directory = controller.reader.directory.scoped_surfaces
    base = directory.return_value
    window, = base["surfaces"]
    window = {**window, "node": "original-root", "accessibility": True}
    sibling = {**window, "window": "peer", "surface": "peer-surface", "instance": "peer-instance"}

    def stamp(epoch):
        return {"session": original.session, "application": base["application"], "incarnation": "app",
                "token": f"app:{epoch}"}

    directory.return_value = {**base, "surfaces": [window, sibling], "appChange": stamp(2)}

    def snapshot(content, *, complete=True):
        return SimpleNamespace(content=content, session=original.session, roots=(window["node"],), node_count=1,
                               capture=SimpleNamespace(menu_presentations=list,
                                                       prefer_earlier_budget_capture=lambda _after: False,
                                                       same_content_scope=lambda _after: True,
                                                       collection_issues=list,
                                                       complete_content=lambda _root: complete))

    related = RelatedRead(original, tuple(WindowIdentity.of(row) for row in (window, sibling)),
                          changes=PostwriteChanges(stamp(1), snapshot("old"), recover_window_layout=True))
    leases, collections, waited_after = [], [], []
    layout_on_wake = case in {"layout_on_wake", "layout_on_wake_published", "sibling_layout_on_wake"}
    read = SimpleNamespace(window_visibility_prepared=case not in {"not_prepared", "no_lease_same_event"})

    @asynccontextmanager
    async def open_read(target, timeout, *, window_visibility):
        assert target == original and window_visibility and 0 < timeout <= 1000
        if case in {"hard_budget", "layout_on_wake"}:
            assert timeout <= 800  # Sampling within one timer tick can retain the entire original budget.
        leases.append(target)
        yield read

    async def member(_scope, item, view, **kwargs):
        assert (item["window"], view) == (original.root_window, "tree")
        prepared = kwargs.get("read")
        collections.append(prepared)
        if layout_on_wake and not waited_after:
            return WindowPart(replace(original, node=item["node"]), tree=snapshot("old"))
        late_for_original = case not in {"sibling", "sibling_layout_on_wake"}
        token = "app:2" if case == "already_sampled" else "app:3"
        epoch = 4 if case == "intervening_event" or case == "later_event" and waited_after else 3
        directory.return_value = {**base, "appChange": stamp(epoch), "surfaces": [
            {**window, **({"windowLayoutToken": token} if late_for_original else {})},
            {**sibling, **({"windowLayoutToken": token} if not late_for_original else {})},
        ]}
        progressing = (
            case in {"original", "hard_budget", "layout_on_wake"} and prepared is read
            or case in {"early_progress", "layout_on_wake_published"}
        )
        later_published = case == "later_event" and bool(waited_after) and prepared is None
        return WindowPart(
            replace(original, node=item["node"]),
            tree=snapshot("new field" if progressing or later_published else "old",
                          complete=case != "incomplete_same_event" or prepared is None),
        )

    async def wait(_changes, _controller, sampled, **_kwargs):
        after = sampled["appChange"]["token"]
        waited_after.append(after)
        if layout_on_wake and len(waited_after) == 1:
            directory.return_value = {**base, "appChange": stamp(3), "surfaces": [
                {**window, **({"windowLayoutToken": "app:3"} if case != "sibling_layout_on_wake" else {})},
                {**sibling, **({"windowLayoutToken": "app:3"} if case == "sibling_layout_on_wake" else {})},
            ]}
            return ("windowLayout",)
        if case == "later_event" and len(waited_after) == 1:
            directory.return_value = {**directory.return_value, "appChange": stamp(4)}
            return ("windowLayout",)
        if (case in {"same_event", "no_lease_same_event", "incomplete_same_event", "intervening_event"}
                and after == "app:2" and len(waited_after) == 1):
            return ("windowLayout",)
        return ()

    monkeypatch.setattr(controller.port.calls, "open", open_read)
    monkeypatch.setattr(pipeline.windows, "member", member)
    monkeypatch.setattr(pipeline.preparation, "run", lambda request, _control: SimpleNamespace(
        snapshot=request.snapshot, recovery_units=0,
    ))
    monkeypatch.setattr(PostwriteChanges, "wait", wait)
    monkeypatch.setattr("computer_use.interaction.read.views.changes.has_content_progress",
                        lambda before, after: before.content != after.content)
    monkeypatch.setattr("computer_use.interaction.read.views.macos_content.has_content_progress",
                        lambda before, after: before.content != after.content)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.remember", lambda *_args: None)
    monkeypatch.setattr("computer_use.interaction.read.views.window_delivery.tree_document",
                        lambda _controller, _target, tree, **_kwargs: tree.content)
    monkeypatch.setattr("computer_use.interaction.read.views.window_delivery.publish",
                        lambda *_args, **kwargs: [tree.content for _target, tree in kwargs["trees"]])

    async def collect():
        with operation_budget(800 if case in {"hard_budget", "layout_on_wake"} else None):
            return await pipeline.run(scope, "tree", False, None, related=related)

    assert asyncio.run(collect()) == [
        "new field" if case in {
            "original", "early_progress", "hard_budget", "later_event", "layout_on_wake", "layout_on_wake_published",
        } else "old"
    ]
    assert leases == ([] if case in {
        "sibling", "already_sampled", "early_progress", "layout_on_wake_published", "sibling_layout_on_wake",
    } else [original])
    expected = [None]
    if case in {"original", "no_progress", "hard_budget", "same_event", "later_event",
                "incomplete_same_event", "intervening_event"}:
        expected.append(read)
    if case in {"later_event", "no_lease_same_event", "incomplete_same_event", "intervening_event"}:
        expected.append(None)
    if layout_on_wake:
        expected.append(None)
        if case == "layout_on_wake":
            expected.append(read)
    assert collections == expected
    if case in {"same_event", "later_event"}:
        assert waited_after[0] == "app:3"
    elif case in {"no_lease_same_event", "incomplete_same_event", "intervening_event"}:
        assert waited_after[0] == "app:2"


@pytest.mark.parametrize(
    "case", [
        "additive", "root_changed", "root_unknown", "reordered", "reparented", "empty_branch", "reused_descendant",
        "probe_timeout", "slow_successful_probe",
        "branch_presentation_timeout", "transient_gap", "current_gap", "directory_gap_after_transient",
        "layout_after_wait",
    ],
)
def test_public_read_resolves_number_from_recovered_original_window(monkeypatch, native_read, case):
    pipeline, scope, original, _ = _scenario(monkeypatch, observed=True)
    controller = pipeline.controller
    state = scope._instance
    ref = controller.interfaces.windows.reference(original.session, state.selector, scope.identity)
    app = object.__new__(App)
    app._controller, app._instance = controller, state
    app._executor = controller._executor = SimpleNamespace(run=lambda call: asyncio.run(call()))
    app._anchor, app._window_title = None, None
    controller.register(app, {"selector": "test-app", "_nativeState": AppState(
        "test-app", running=RunningApplication("test-app", "Fixture", original.session),
    )})
    scope = window_scope(controller, app, ref)
    gap_case = case in {"transient_gap", "current_gap", "directory_gap_after_transient"}
    scope._strict_window = not gap_case
    controller.transport._hello["capabilities"].append("nativeWindowReadVisibility")
    directory = controller.reader.directory.scoped_surfaces
    base = directory.return_value
    window, = base["surfaces"]
    window = {**window, "node": "root", "accessibility": True}
    peer = {**window, "window": "peer", "surface": "peer-surface", "instance": "peer-instance",
            "title": "New window with no AX root", "node": None, "accessibility": False}
    if case == "current_gap":
        peer.update(parent=original.root_window, parentState="known", modal=False)
    peer_gap = ObservationGap("tree", "observation_incomplete", "AX root unavailable in this observation.")
    initial = {"session": original.session, "application": base["application"], "incarnation": "app", "token": "app:2"}
    directory.return_value = {**base, "surfaces": [window], "appChange": initial}

    def prop(name, data, native_type="CFString"):
        return {"key": ["macos.ax", name], "value": {"nativeType": native_type, "data": data}}

    def node(token, role, title):
        return {"id": token, "kind": "element", "nativeType": "AXUIElement", "source": "macos.ax",
                "properties": [prop("AXRole", role), prop("AXTitle", title)]}

    def declaration(token):
        return {**node(token, None, None), "properties": None}

    def relation(name, *targets):
        if name == "AXParent":
            (target,) = targets
            record = prop(name, {"ref": target}, "AXUIElement")
        else:
            record = prop(name, {"items": [{"nativeType": "AXUIElement", "data": {"ref": target}}
                                           for target in targets]}, "CFArray")
        fields = {"relation": True, "certainty": "confirmed", "state": "complete", "offset": 0, "total": len(targets)}
        details = [[key, {"nativeType": "provider", "data": value}] for key, value in fields.items()]
        return {**record, "read": {"complete": True, "details": details}}

    def capture(which):
        title = "Read back from original window" if which == "element" else "Recovered command field"
        field = node("field", "AXTextField", title)
        if which == "branch" and case in {"branch_presentation_timeout", "root_unknown"}:
            field = node("field", "AXButton", "Original live marker")
        root = node("root", "AXWindow", "Fixture")
        web = node("web", "AXWebArea", "Document")
        opener = node("opener", "AXLink", "Open command")
        marker = node("marker", "AXButton", "Original live marker")
        branch = node("branch", "AXGroup", "New command region")
        root["properties"].append(relation("AXChildren", "web"))
        children = ("marker", "opener") if which == "witness" and case == "reordered" else ("opener", "marker")
        if which != "initial":
            children += ("branch",)
        web["properties"].extend((relation("AXParent", "root"), relation("AXChildren", *children)))
        opener["properties"].append(relation("AXParent", "web"))
        marker["properties"].append(relation("AXParent", "web"))
        if case in {"branch_presentation_timeout", "root_unknown"}:
            opener["properties"].append(relation("AXChildren"))
            marker["properties"].append(relation("AXChildren"))
        branch_parent = "other" if which == "branch" and case == "reparented" else "web"
        branch_children = ("field",)
        branch_nodes = [branch, field, declaration(branch_parent)]
        if which == "branch" and case == "empty_branch":
            branch_children = ()
            branch_nodes.remove(field)
        if which == "branch" and case == "reused_descendant":
            branch_children += ("marker",)
            marker["properties"][-1] = relation("AXParent", "branch")
            branch_nodes.append(marker)
        branch["properties"].extend((
            relation("AXParent", branch_parent),
            relation("AXChildren", *branch_children),
        ))
        field["properties"].append(relation("AXParent", "branch"))
        payload = {
            "kind": "observation", "session": original.session, "platform": "macos",
            "roots": [{"element": "field", "branch": "branch", "witness": "web"}.get(which, "root")],
            "nodes": {"initial": [root, web, opener, marker],
                      "witness": [web, opener, marker, branch, declaration("root"), declaration("field")],
                      "recovered": [root, web, opener, marker, branch, field],
                      "branch": branch_nodes,
                      "element": [field, declaration("branch")]}[which],
            "read": {"intervalNs": [1, 2] if which == "initial" else [3, 4], "details": [
                ["surface", {"nativeType": "CFString", "data": original.surface}],
                ["observation_id", {"nativeType": "CFString", "data": which}],
            ]},
        }
        if which == "witness":
            for row in payload["nodes"]:
                if row["properties"] is not None:
                    row["properties"] = [
                        prop for prop in row["properties"] if prop["key"] != ["macos.ax", "AXTitle"]
                    ]
        frame = native_read.open_read_frame("json", json.dumps(payload).encode(), 8192)
        native = frame.capture("window" if which in {"initial", "recovered"} else None, [])
        snapshot = NativeSnapshot.number(native, {token: str(i) for i, token in enumerate(native.source_tokens)})
        (numbered,) = controller.reader.number_snapshots((snapshot,))
        return numbered

    baseline = capture("initial")
    if case == "additive":
        branch = capture("branch")
        assert branch.capture.has_recovery_parent("branch", "web")
        assert branch.capture.complete_content("branch")
        assert set(branch.source_tokens).intersection(baseline.source_tokens) == {"web"}
        assert not branch.capture.contains_observed("web")
    related = RelatedRead(replace(original, node="opener"), (scope.identity,), changes=PostwriteChanges(
        {**initial, "token": "app:1"}, baseline, recover_window_layout=True,
    ))
    lease = SimpleNamespace(window_visibility_prepared=True)
    lease.bounded = lambda _limit: lease
    probe_clock = 1.0
    if case == "slow_successful_probe":
        monkeypatch.setattr("computer_use.native.lifecycle.time", SimpleNamespace(monotonic=lambda: probe_clock))
        lease = OperationLease(
            "same-window-visibility", original, lambda: int(176 - (probe_clock - 1.0) * 1000),
            window_visibility_prepared=True,
        )
    attempts = []

    @asynccontextmanager
    async def open_read(target, _timeout, *, window_visibility):
        assert target == original and window_visibility
        yield lease

    async def member(_ui, item, view, **kwargs):
        if item["window"] == peer["window"]:
            assert gap_case and view == "tree"
            attempts.append("peer")
            if case != "current_gap":
                directory.return_value["surfaces"].remove(peer)
            if case == "directory_gap_after_transient":
                directory.return_value.update(stopReasons=["AX catalogue incomplete"], rootDiscoveryComplete=False)
            return WindowPart(Binding(original.session, peer["instance"], peer["window"], peer["surface"]),
                              gaps=(peer_gap,))
        assert (item["window"], view) == (original.root_window, "tree")
        prepared = kwargs.get("read")
        detail = kwargs.get("detail")
        attempts.append(detail.node if detail is not None else "full" if prepared is lease else "initial")
        if case == "layout_after_wait" and len(attempts) == 1:
            return WindowPart(replace(original, node="root"), tree=baseline)
        directory.return_value = {**base, "appChange": {**initial, "token": "app:3"},
                                  "surfaces": [{**window, "windowLayoutToken": "app:3"}]}
        if detail is not None:
            if case == "slow_successful_probe":
                assert (prepared.token, prepared.target) == (lease.token, lease.target)
                assert 0 < prepared.remaining() <= 36
            if case == "root_changed":
                directory.return_value["surfaces"][0]["node"] = "replacement-root"
            elif case == "root_unknown":
                directory.return_value.update(stopReasons=["AX root unavailable"], rootDiscoveryComplete=False)
                directory.return_value["surfaces"] = [{**window, "node": None, "accessibility": False,
                                                       "parentState": "unknown"}]
            if gap_case:
                directory.return_value["surfaces"].append(peer)
            return WindowPart(detail, tree=capture("branch"), local_detail=True)
        tree = capture("recovered") if prepared is lease else baseline
        return WindowPart(replace(original, node="root"), tree=tree)

    read_field = AsyncMock(return_value=capture("element"))
    read_witness = AsyncMock(return_value=capture("witness"))
    if case == "probe_timeout":
        read_witness.side_effect = TimeoutError("bounded parent probe expired")
    elif case == "slow_successful_probe":
        async def probe(read, **_kwargs):
            nonlocal probe_clock
            assert read.token == lease.token
            assert 0 < read.remaining() <= 120
            probe_clock += 0.140
            return capture("witness")
        read_witness.side_effect = probe
    monkeypatch.setattr(controller.port.calls, "open", open_read)
    monkeypatch.setattr(pipeline.windows, "member", member)
    monkeypatch.setattr(controller.reader.reader, "read", read_field)
    monkeypatch.setattr(controller.reader.reader, "collect", read_witness)
    if case == "layout_after_wait":
        async def layout_wait(_changes, _controller, sampled, **_kwargs):
            assert sampled["appChange"]["token"] == "app:2"
            directory.return_value = {**base, "appChange": {**initial, "token": "app:3"},
                                      "surfaces": [{**window, "windowLayoutToken": "app:3"}]}
            return ("windowLayout",)

        monkeypatch.setattr(PostwriteChanges, "wait", layout_wait)
    if case == "branch_presentation_timeout":
        prepare = pipeline.preparation.run

        def prepare_with_branch_cutoff(request, control):
            if request.snapshot.roots == ("branch",):
                raise OperationDeadlineExceeded("supplement exceeded its presentation budget")
            return prepare(request, control)

        monkeypatch.setattr(pipeline.preparation, "run", prepare_with_branch_cutoff)

    async def observe():
        with operation_budget():
            return await pipeline.run(scope, "tree", False, None, related=related)

    observation = asyncio.run(observe())
    assert "Original live marker" in observation.text
    info = observation_data(observation)
    captures = info["captured_trees"]
    assert [snapshot.roots for _target, snapshot in captures] == (
        [("root",), ("branch",)] if gap_case or case in {"additive", "slow_successful_probe", "layout_after_wait"}
        else [("root",)]
    )
    if gap_case:
        assert info["partial"] is (case != "transient_gap")
        assert (peer_gap in info["gaps"]) is (case == "current_gap")
        assert (peer["title"] in observation.text) is (case == "current_gap")
        assert (peer["window"] in (item["window"] for item in info["directory"]["surfaces"])) is (case == "current_gap")
        assert bool(info["directory"]["stopReasons"]) is (case == "directory_gap_after_transient")
    if case in {"root_changed", "root_unknown", "branch_presentation_timeout"}:
        assert info["directory"]["surfaces"][0]["node"] == {
            "root_changed": "replacement-root", "root_unknown": None, "branch_presentation_timeout": "root",
        }[case]
        assert "Recovered command field" not in observation.text
        assert "Additional AX content" not in observation.text
        assert all(snapshot["binding"].node != "field" for snapshot in state.refs.values())
        if case == "root_unknown":
            live_lookup = AsyncMock(side_effect=ComputerUseError({
                "code": "ambiguous_target", "effect": "none", "target": "element path",
                "detail": "Live lookup found two same-name buttons",
            }))
            monkeypatch.setattr(controller.pipeline.lookup, "arun", live_lookup)
            with pytest.raises(ComputerUseError, match="two same-name buttons"):
                app.element([{"role": "button", "name": "Original live marker"}], window=ref)
            live_lookup.assert_awaited_once()
        (old_names,) = state.lookup_observations.values()
        assert old_names.target == replace(original, node="root")
        assert old_names.facts is None
        old_number = re.search(r"(?m)^\s*(\d+) .*Original live marker", observation.text)
        assert old_number is not None
        old_element = app.element(int(old_number[1]), window=ref)
        assert old_element._snapshot["binding"] == replace(original, node="marker")
        read_field.assert_not_awaited()
    else:
        match = re.search(r"(?m)^\s*(\d+) .*Recovered command field", observation.text)
        assert match is not None
        element = app.element(int(match[1]), window=ref)
        assert "Read back from original window" in element.read().text
        read_field.assert_awaited_once()
        assert read_field.await_args.args == (replace(original, node="field"),)
    assert attempts == {
        "additive": ["initial", "branch"],
        "root_changed": ["initial", "branch"],
        "root_unknown": ["initial", "branch"],
        "branch_presentation_timeout": ["initial", "branch"],
        "reordered": ["initial", "full"],
        "reparented": ["initial", "branch", "full"],
        "empty_branch": ["initial", "branch", "full"],
        "reused_descendant": ["initial", "branch", "full"],
        "probe_timeout": ["initial", "full"],
        "slow_successful_probe": ["initial", "branch"],
        "transient_gap": ["initial", "branch", "peer"],
        "current_gap": ["initial", "branch", "peer"],
        "directory_gap_after_transient": ["initial", "branch", "peer"],
        "layout_after_wait": ["initial", "initial", "branch"],
    }[case]
    witness_lease = read_witness.await_args.args[0] if case == "slow_successful_probe" else lease
    read_witness.assert_awaited_once_with(
        witness_lease, node="web", fields=["AXRole"], max_nodes=17, max_depth=1, strict_window=not gap_case,
    )


@pytest.mark.parametrize(
    ("scenario", "expected_waits", "expected_trees"),
    [
        ("sampled_sibling", ["sibling"], ["old", "command field"]),
        ("unrelated_focus", ["sibling", "focus"], ["old", "old"]),
        ("budget_limited_recheck", ["sibling", "focus"], ["old", "old"]),
        ("budget_limited_progress", ["sibling"], ["old", "command field"]),
        ("early_focus", ["input", "focus"], ["old", "old", "command field"]),
        ("already_published", [], ["command field"]),
        ("no_signal", ["input"], ["old"]),
        ("settling_expired", ["input"], ["old", "old"]),
    ],
)
def test_related_fixed_window_waits_for_its_late_content(monkeypatch, scenario, expected_waits, expected_trees):
    pipeline, scope, original, _ = _scenario(monkeypatch, observed=True)
    scope._strict_window = True
    controller = pipeline.controller
    catalogue = controller.reader.directory.scoped_surfaces
    base = catalogue.return_value
    window, = base["surfaces"]
    window = {**window, "node": "original-root", "accessibility": True}
    other = {**window, "window": "sibling", "instance": "peer-instance", "surface": "peer-surface", "node": "peer-root"}
    stamp = {"session": original.session, "application": base["application"], "incarnation": "same-app", "token": "input"}
    budget_limited = scenario in {"budget_limited_recheck", "budget_limited_progress"}
    unrelated_focus = scenario in {"unrelated_focus", "budget_limited_recheck"}
    expanded_tree = scenario == "unrelated_focus" or budget_limited
    sampled = "sibling" if scenario == "sampled_sibling" or expanded_tree else "input"
    catalogue.return_value = {**base, "surfaces": [window, other], "appChange": {**stamp, "token": sampled}}

    def snapshot(content, node_count=1, budget_exhausted=False):
        capture = SimpleNamespace(
            menu_presentations=list, content=content, node_count=node_count, budget_exhausted=budget_exhausted,
        )
        # Same bound window throughout this fixture. Match the native predicate's
        # distinction between incomplete coverage and actual new content.
        capture.prefer_earlier_budget_capture = lambda after: (
            after.budget_exhausted and after.content == capture.content and after.node_count < capture.node_count
        )
        return SimpleNamespace(
            content=content, session=original.session, roots=(window["node"],), node_count=node_count, capture=capture,
        )

    related = RelatedRead(
        original, (WindowIdentity.of(window), WindowIdentity.of(other)),
        changes=PostwriteChanges(stamp, snapshot("old")),
    )
    trees, waits, clock = [], [], [0.2]
    content = "command field" if scenario == "already_published" else "old"

    async def member(_scope, item, view, **_kwargs):
        assert (item["window"], item["surface"], item["instance"], view) == (
            original.root_window, original.surface, original.instance, "tree",
        )
        trees.append(content)
        if scenario == "settling_expired" and len(trees) == 2:
            clock[0] += 0.401
        exhausted = budget_limited and len(trees) > 1
        limit = 200 if exhausted else _kwargs["max_nodes"]
        tree = snapshot(content, min(251, limit) if expanded_tree else 1, exhausted)
        return WindowPart(replace(original, node=item["node"]), tree=tree)

    @asynccontextmanager
    async def operation(target, remaining):
        yield SimpleNamespace(target=target, token="read", remaining=remaining)

    async def app_changes(_token, _target, application, timeout, *, after, delay_ms):
        nonlocal content
        assert application == stamp["application"] and 0 < delay_ms <= min(timeout, 400)
        waits.append(after)
        if scenario == "no_signal" or (unrelated_focus and len(waits) == 2):
            return {**stamp, "token": after, "reason": "timeout", "events": []}
        if (unrelated_focus or scenario in {"early_focus", "settling_expired"}) and len(waits) == 1:
            token, event = "focus", "AXFocusedUIElementChanged"
            clock[0] += 0.001
        else:
            token, event, content = "layout", "AXLayoutChanged", "command field"
            clock[0] += 0.105
        changed = {**stamp, "token": token}
        catalogue.return_value = {**catalogue.return_value, "appChange": changed}
        return {**changed, "reason": "event", "events": [event]}

    monkeypatch.setattr(pipeline.windows, "member", member)

    def monotonic():
        return clock[0]

    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.time", SimpleNamespace(monotonic=monotonic))
    monkeypatch.setattr("computer_use.interaction.read.views.changes.monotonic", monotonic)
    monkeypatch.setattr(pipeline.preparation, "run", lambda request, _control: SimpleNamespace(
        snapshot=request.snapshot, recovery_units=0,
    ))
    monkeypatch.setattr(controller.port.calls, "operation", operation)
    monkeypatch.setattr(controller.port, "app_changes", app_changes)
    monkeypatch.setattr("computer_use.interaction.read.views.changes.has_content_progress",
                        lambda before, after: before.content != after.content)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.remember", lambda *_args: None)
    monkeypatch.setattr("computer_use.interaction.read.views.window_delivery.tree_document",
                        lambda _controller, _target, tree, **_kwargs: tree.content)
    gaps = []

    def publish(*_args, **kwargs):
        gaps.extend(kwargs["gaps"])
        return [(target.root_window, tree.content, tree.node_count) for target, tree in kwargs["trees"]]

    monkeypatch.setattr("computer_use.interaction.read.views.window_delivery.publish", publish)

    async def read():
        with operation_budget() as budget:
            budget._clock = lambda: clock[0]
            budget.started, budget.target_deadline = 0.0, 1.0
            return await pipeline.run(scope, "tree", False, None, related=related)

    expected_nodes = 200 if scenario == "budget_limited_progress" else 251 if expanded_tree else 1
    assert asyncio.run(read()) == [(original.root_window, expected_trees[-1], expected_nodes)]
    assert waits == expected_waits
    assert trees == expected_trees
    assert any(gap.component == "tree" for gap in gaps) == (scenario == "budget_limited_recheck")


@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize("sharing_control", [False, True])
def test_fixed_read_keeps_new_child_pixels_unless_the_exact_sharing_control_is_identified(monkeypatch, full, sharing_control):
    pipeline, scope, expected, _ = _scenario(monkeypatch, observed=True)
    pipeline.controller.transport._hello["capabilities"].append("nativeWindowReadVisibility")
    catalogue = pipeline.controller.reader.directory.scoped_surfaces
    before = catalogue.return_value
    parent, = before["surfaces"]
    child = {
        **parent, "window": "child-window", "surface": "child-surface", "node": "child-dialog",
        "kind": "dialog", "parent": parent["window"], "parentState": "known", "modal": False, "accessibility": True,
    }
    after = {
        **before, "surfaces": [parent, child], "observed": {"id": "after-capture", "startedAt": 5, "completedAt": 6},
    }
    catalogue.side_effect = [before, after]
    pixel_requests = []
    prepared_windows = []
    tree_fields = []
    composited_windows = []

    def pixels(target):
        data = BytesIO()
        Image.new("RGB", (2, 2), "green").save(data, format="PNG")
        capture = f"{target.surface}-capture"
        image = decode_capture({
            "id": capture, "kind": "window", "scope": target.surface, "width": 2, "height": 2,
            "startedAt": 3, "completedAt": 4, "png": b64encode(data.getvalue()).decode(),
        }, "window", target.surface)
        return WindowImage(replace(target, capture=capture), image, {}, {}, scope_changed=target == expected)

    async def member(ui, item, view, *, fields=None, window_visibility=False, **_kwargs):
        if window_visibility:
            prepared_windows.append(item["window"])
        target = Binding(expected.session, item["instance"], item["window"], item["surface"], item["node"])
        image = None
        tree = None
        if view in ("image", "both"):
            pixel_requests.append(target.root_window)
            image = pixels(target)
        if item["window"] == child["window"] and view in ("tree", "both"):
            tree_fields.append(fields)
            signature = ("child-dialog", "sharing-button") if sharing_control else None
            tree = SimpleNamespace(capture=SimpleNamespace(sharing_control_signature=lambda node: signature))
        return WindowPart(target, tree=tree, image=image, image_directory=ui._instance.directory)

    def composition(_self, _ui, parts, **_kwargs):
        composited_windows.extend(part.identity.window for part in parts)
        raise _CaptureReached

    monkeypatch.setattr(pipeline.windows, "member", member)
    monkeypatch.setattr(InterfaceImagePipeline, "run", composition)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.remember", lambda *_args: None)
    with pytest.raises(_CaptureReached):
        asyncio.run(pipeline.run(scope, "both", full, None, explicit_read=True))
    wanted = [parent["window"], child["window"]]
    from computer_use.interaction.read.views.capture_companions import SHARING_CONTROL_FIELDS

    assert pixel_requests == ([parent["window"]] if sharing_control else wanted)
    assert prepared_windows == [parent["window"]]
    assert composited_windows == pixel_requests
    probe_fields = None if full else list(SHARING_CONTROL_FIELDS)
    assert tree_fields == ([probe_fields] if sharing_control else [probe_fields, None])


@pytest.mark.parametrize(
    ("case", "pixels"),
    [
        ("window_key", True), ("image_click", True), ("missing_tree", True), ("rich", False),
        ("element", False), ("global", False), ("expired", False), ("undelivered", False),
        ("other_session", False), ("other_lifetime", False), ("refused", False),
    ],
)
def test_only_the_delivered_canvas_recovers_pixels_after_input(monkeypatch, native_read, case, pixels):
    from computer_use.interaction.requests import ExecuteAction
    from computer_use.native.contracts import Intent

    from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
    from regression.test_migrated_read_provider_facts import observation

    pipeline, scope, target, _ = _scenario(monkeypatch, observed=True)
    controller = pipeline.controller
    directory = controller.reader.directory.scoped_surfaces.return_value
    instance = scope._instance
    instance.directory = directory
    item, = directory["surfaces"]
    identity = WindowIdentity.of(item)
    image = SimpleNamespace(
        expired=case == "expired", delivered=None if case == "undelivered" else controller.adapters.image_delivery_epoch(),
    )
    instance.window_images[identity] = image
    if case == "other_session":
        target = replace(target, session="other")
    elif case == "element":
        target = replace(target, node="canvas")
    elif case == "image_click":
        target = replace(target, capture="previous-image")
    intent = (
        Intent("click", {"x": 4, "y": 4}) if case == "image_click"
        else Intent("key", {"key": "A"}, case == "global")
    )
    body = SimpleNamespace(
        contract=SimpleNamespace(effects=set()),
        arun=AsyncMock(return_value={"status": "dispatched", "detail": "delivered"}),
    )
    write = WriteWithObservation(controller, body)
    observe = AsyncMock()
    monkeypatch.setattr(write, "observe", observe)
    asyncio.run(write.run_observed(ExecuteAction(scope, intent, target), None))
    related = observe.await_args.args[-1]

    # AX can expose the title, document icon and window buttons but no viewport.
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Sketch", children=["title", "icon", "close", "content"])
    root["properties"].append(ax_relation("AXTitleUIElement", ["title"]))
    close = macos_node("close", "AXButton", "")
    close["properties"].append(ax_field("AXSubrole", "AXCloseButton"))
    content = macos_node("content", "AXGroup", "")
    if case == "rich":
        content = macos_node("content", "AXStaticText", "One selected")
    raw["nodes"] = [
        root, macos_node("title", "AXStaticText", "Sketch"), macos_node("icon", "AXImage", "Sketch"), close, content,
    ]
    data = json.dumps(raw).encode()
    capture = native_read.open_read_frame("json", data, len(data)).capture("window", ["nativeActionIntents"])
    tree = NativeSnapshot.number(capture, {key: str(i) for i, key in enumerate(capture.source_tokens)})
    if case == "missing_tree":
        tree = None
    if case == "other_lifetime":
        item = {**item, "instance": "replacement"}
        identity = WindowIdentity.of(item)
    plan = CollectionPlan(identity.window, "tree", related=related, order=(identity,))
    plan.requested[identity] = frozenset({"tree"})
    assert plan.next() == (identity, "tree", False)
    plan.capture_access_unavailable = case == "refused"
    plan.captured(item, SimpleNamespace(tree=tree, image=None, gaps=()))
    assert plan.next() == ((identity, "image", False) if pixels else None)
    assert plan.next() is None
    body.arun.assert_awaited_once()


def test_related_read_adds_pixels_when_a_child_tree_has_no_exposed_content():
    item = {"window": "child-window", "surface": "child-surface", "instance": "app"}
    plan = CollectionPlan("parent", "both", related=SimpleNamespace())
    identity = WindowIdentity.of(item)
    plan.requested[identity] = frozenset({"tree"})
    tree = SimpleNamespace(capture=SimpleNamespace(window_content_unexposed=lambda: True))
    plan.captured(item, SimpleNamespace(tree=tree, image=None, gaps=()))
    assert "image" in plan.requested[identity]


@pytest.mark.parametrize("capture_refused", [True, False])
def test_window_read_keeps_collecting_trees_after_system_refuses_pixels(monkeypatch, capture_refused):
    collect = FixedWindowImagePipeline.arun
    pipeline, scope, expected, _ = _scenario(monkeypatch, observed=True)
    monkeypatch.setattr(FixedWindowImagePipeline, "arun", collect)
    catalogue = pipeline.controller.reader.directory.scoped_surfaces
    parent, = catalogue.return_value["surfaces"]
    child = {
        **parent, "window": "child-window", "surface": "child-surface",
        "kind": "dialog", "parent": parent["window"], "parentState": "known", "modal": False,
    }
    catalogue.return_value = {**catalogue.return_value, "surfaces": [parent, child]}
    trees = []
    pixels = []

    @asynccontextmanager
    async def operation(target, remaining):
        yield SimpleNamespace(target=target, token="lease", remaining=remaining)

    async def read(target, **_kwargs):
        trees.append(target.root_window)

    async def capture(_token, target, *_args, **_kwargs):
        pixels.append(target.root_window)
        code = "capture_access_unavailable" if capture_refused else "desktop_unavailable"
        raise failure_error("capture", {
            "code": code, "target": "native request", "effect": "none", "detail": "Capture access unavailable",
            "next": "Check capture access",
        })

    monkeypatch.setattr(pipeline.controller.port.calls, "operation", operation)
    monkeypatch.setattr(pipeline.controller.port, "capture", capture)
    monkeypatch.setattr(pipeline.controller.reader.reader, "read", read)
    observation = asyncio.run(pipeline.run(scope, "both", False, None, explicit_read=True))
    assert trees == [expected.root_window, child["window"]]
    assert pixels == ([expected.root_window] if capture_refused else trees)
    gaps = observation_data(observation)["gaps"]
    assert [gap.code for gap in gaps if gap.component == "image"] == ["desktop_unavailable"] * len(pixels)


def test_offscreen_directory_omission_does_not_block_exact_image_acquisition(monkeypatch):
    # captureprobe rev4/5/7 retained the same physical ID, returned current
    # pixels, and omitted the window from the on-screen list. Inject the AX
    # directory outage at this boundary while retaining the observed binding.
    pipeline, scope, expected, requested = _scenario(monkeypatch, observed=False)
    with pytest.raises(_CaptureReached):
        asyncio.run(pipeline.run(scope, "image", False, None, explicit_read=True))
    assert requested == [expected]
    assert expected.root_window not in scope._instance.members


@pytest.mark.parametrize("replaced", [False, True])
def test_ended_or_conflicting_lifetime_never_reaches_image_acquisition(monkeypatch, replaced):
    pipeline, scope, _, requested = _scenario(monkeypatch, observed=replaced, ended=not replaced, replaced=replaced)
    with pytest.raises(FixedWindowInvalidated):
        asyncio.run(pipeline.run(scope, "image", False, None, explicit_read=True))
    assert requested == []


@pytest.mark.parametrize(("view", "explicit"), [("tree", True), ("both", False)])
def test_tree_only_or_automatic_followup_does_not_probe_omitted_window_pixels(monkeypatch, view, explicit):
    pipeline, scope, _, requested = _scenario(monkeypatch, observed=False)
    with pytest.raises(FixedWindowUnconfirmed):
        asyncio.run(pipeline.run(scope, view, False, None, explicit_read=explicit))
    assert requested == []


@pytest.mark.parametrize("view", ["image", "both"])
@pytest.mark.parametrize("live", [False, True])
@pytest.mark.parametrize("allow_foreground", [False, True])
def test_omitted_window_pixels_need_native_confirmation_and_never_update_membership(
    monkeypatch, recwarn, view, live, allow_foreground,
):
    collect = FixedWindowImagePipeline.arun
    pipeline, scope, expected, _ = _scenario(monkeypatch, observed=False)
    monkeypatch.setattr(FixedWindowImagePipeline, "arun", collect)
    buffer = BytesIO()
    Image.new("RGB", (2, 2), "green").save(buffer, format="PNG")
    image = decode_capture({
        "id": "test-image", "kind": "window", "scope": expected.surface, "width": 2, "height": 2,
        "startedAt": 3, "completedAt": 4, "png": b64encode(buffer.getvalue()).decode(),
        "windowState": {"sampledAt": 3, "onScreen": False, "ownerForeground": False},
    }, "window", expected.surface)

    @asynccontextmanager
    async def operation(target, remaining):
        yield SimpleNamespace(target=target, token="lease", remaining=remaining)

    if live:
        capture = AsyncMock(return_value={"image": image, "observed": {"id": "capture"}, "coordinates": {}})
    else:
        capture = AsyncMock(side_effect=ComputerUseError({
            "code": "observation_incomplete", "effect": "none", "target": "working window",
            "detail": "No current window declaration",
        }))
    monkeypatch.setattr(pipeline.controller.port.calls, "operation", operation)
    monkeypatch.setattr(pipeline.controller.port, "capture", capture)
    prepare = AsyncMock(side_effect=AssertionError("recovering the exact omitted window needs no activation"))
    monkeypatch.setattr(ObservationPreparationPipeline, "arun", prepare)
    result = pipeline.run(scope, view, False, None, allow_foreground=allow_foreground, explicit_read=True)
    if live:
        observed = asyncio.run(result)
        assert observed.source_screenshot is image
        with Image.open(BytesIO(observed.screenshot)) as frame, Image.open(BytesIO(image)) as original:
            assert frame.size == (original.width + 64, original.height + 38)
            assert frame.crop((0, 0, *original.size)).tobytes() == original.convert("RGBA").tobytes()
        metadata = observation_data(observed)
        assert metadata["partial"] and metadata["content_available"]
        assert {gap.component for gap in metadata["gaps"]} == (
            {"directory", "tree"} if view == "both" else {"directory"}
        )
        assert "Image: Window " in observed.text
    else:
        with pytest.raises(FixedWindowUnconfirmed) as failure:
            asyncio.run(result)
        assert "lifetime is unconfirmed" in failure.value.detail
        assert "No current window declaration" in failure.value.detail
    migration_warnings = [item for item in recwarn if item.category is FutureWarning and "background" in str(item.message)]
    assert len(migration_warnings) == int(allow_foreground)
    assert capture.await_count == 1
    prepare.assert_not_awaited()
    args, kwargs = capture.await_args
    assert args[:2] == ("lease", expected)
    assert kwargs == {"confirm_retained_window": True}
    assert scope._instance.members == {}
    assert scope._instance.delivered_image is None


def test_failed_optional_native_image_refresh_retains_original_image_and_failure(monkeypatch):
    pipeline, scope, target, _ = _scenario(monkeypatch, observed=True)
    current = pipeline.controller.reader.directory.scoped_surfaces.return_value
    member, = current["surfaces"]
    earlier = {**current, "surfaces": [{**member, "nativeWindow": False, "accessibility": True}]}
    buffer = BytesIO()
    Image.new("RGB", (2, 2), "green").save(buffer, format="PNG")
    pixels = decode_capture({
        "id": "historical-image", "kind": "window", "scope": target.surface, "width": 2, "height": 2,
        "startedAt": 3, "completedAt": 4, "png": b64encode(buffer.getvalue()).decode(),
    }, "window", target.surface)
    original = WindowImage(replace(target, capture="historical-image"), pixels, {}, {}, scope_changed=True)
    part = WindowPart(target, image=original, source=SimpleNamespace(scope_confirmed=False), image_directory=earlier)
    failure = ComputerUseError({
        "code": "observation_incomplete", "effect": "none", "target": "working window",
        "detail": "Current native pixels were unavailable",
    })
    capture = AsyncMock(side_effect=failure)
    monkeypatch.setattr(pipeline.controller.reader.images, "window", capture)

    asyncio.run(pipeline.windows._refresh_new_native_image(part, current))

    capture.assert_awaited_once_with(target, timeout_ms=600)
    assert part.identity == scope.identity
    assert part.image is original and part.image_directory is earlier
    assert part.gaps == (ObservationGap("image", failure.code, failure.detail),)


def _deliver_recovered_pixels(monkeypatch, *, earlier_image=False):
    capture = FixedWindowImagePipeline.arun
    pipeline, scope, expected, _ = _scenario(monkeypatch, observed=False)
    monkeypatch.setattr(FixedWindowImagePipeline, "arun", capture)
    controller, state = pipeline.controller, scope._instance
    ref = controller.interfaces.windows.reference(expected.session, state.selector, scope.identity)
    app = object.__new__(App)
    app._controller, app._instance = controller, state
    app._executor = SimpleNamespace(run=lambda call: asyncio.run(call()))
    app._anchor, app._window_title = None, None
    controller.register(app, {"selector": "test-app", "_nativeState": AppState(
        "test-app", running=RunningApplication("test-app", "Fixture", "test-session"),
    )})
    entry = controller.interfaces.windows.resolve(ref, expected.session, application=state.selector)
    adopt(controller, app, entry.directory)

    def pixels(identifier, color):
        buffer = BytesIO()
        Image.new("RGB", (4, 3), color).save(buffer, format="PNG")
        return decode_capture({
            "id": identifier, "kind": "window", "scope": expected.surface, "startedAt": 5, "completedAt": 6,
            "width": 4, "height": 3, "png": b64encode(buffer.getvalue()).decode(),
        }, "window", expected.surface)

    earlier = None
    if earlier_image:
        old_image = WindowImage(replace(expected, capture="earlier"), pixels("earlier", "red"), {}, {})
        images = InterfaceImagePipeline(controller)
        canvas = images.single(scope.identity, old_image, state.members)
        images.register(scope, canvas, old_image.target, images.metadata(
            canvas, ((scope.identity, old_image),), (scope.identity,), "single", {scope.identity: ref},
            {scope.identity: True},
        ), historical=(), has_confirmed_pixels=True)
        image_delivered(old_image.image)
        earlier = app.point((1, 1), window=ref)

    @asynccontextmanager
    async def operation(target, remaining):
        yield SimpleNamespace(target=target, token="lease", remaining=remaining)

    new_image = pixels("recovered", "blue")
    monkeypatch.setattr(controller.port.calls, "operation", operation)
    monkeypatch.setattr(controller.port, "capture", AsyncMock(return_value={
        "image": new_image, "observed": {"id": "capture"},
        "coordinates": {"toNative": [1, 0, 0, 1, 0, 0]},
    }))
    observation = asyncio.run(pipeline.run(scope, "image", False, None, explicit_read=True))
    assert observation.source_screenshot is new_image
    with Image.open(BytesIO(observation.screenshot)) as frame, Image.open(BytesIO(new_image)) as original:
        assert frame.size == (original.width + 64, original.height + 38)
        assert frame.crop((0, 0, *original.size)).tobytes() == original.convert("RGBA").tobytes()
    assert not state.members

    recovered = app.point((1, 1), window=ref)
    assert recovered._image.png is observation.source_screenshot
    assert recovered._binding == replace(expected, capture="recovered")
    return controller, state, app, ref, entry, recovered, earlier


@pytest.mark.parametrize(
    ("method", "relation"),
    [(method, relation) for method in ("read", "read_text")
     for relation in ("unknown", "attached", "independent", "same", "app")]
    + [("click", "unknown"), ("click", "attached")],
)
def test_public_numbered_element_keeps_explicit_window(monkeypatch, method, relation):
    controller, state, app, ref, entry, point, _ = _deliver_recovered_pixels(monkeypatch)
    (root,) = entry.directory["surfaces"]
    peer = {
        **root, "window": "peer", "surface": "peer-surface", "instance": "peer-instance", "node": "peer-root",
        "parentState": "unknown", "parent": None,
    }
    directory = {**entry.directory, "surfaces": [root, peer]}
    adopt(controller, app, directory)
    source = root if relation == "same" else peer
    identity = WindowIdentity.of(source)
    target = Binding(point._binding.session, identity.instance, identity.window, identity.surface, node="selected")
    state.refs["15"] = {"binding": target, "window_identity": identity, "scope_kind": "window"}
    if relation in {"attached", "independent"}:
        peer = {
            **peer, "parentState": "known" if relation == "attached" else "none",
            "parent": root["window"] if relation == "attached" else None,
        }
        directory = {**directory, "surfaces": [root, peer]}
    refresh_directory = controller.reader.directory.scoped_surfaces
    refresh_directory.reset_mock()
    refresh_directory.return_value = directory
    native_read = AsyncMock(side_effect=_CaptureReached)
    monkeypatch.setattr(controller.reader.reader, "read", native_read)
    write = AsyncMock(return_value={"status": "dispatched"})
    monkeypatch.setattr(controller.pipeline.write, "arun", write)

    def use_element():
        element = app.element(15, window=None if relation == "app" else ref)
        return getattr(element, method)()

    if relation in {"unknown", "independent"}:
        with pytest.raises(ComputerUseError) as failure:
            use_element()
        assert failure.value.code == ("observation_incomplete" if relation == "unknown" else "stale_target")
        native_read.assert_not_awaited()
        write.assert_not_awaited()
    elif method == "click":
        assert use_element()["status"] == "dispatched"
        write.assert_awaited_once()
        request = write.await_args.args[0]
        assert request.target == target
        assert request.intent.kind == "click"
        native_read.assert_not_awaited()
    else:
        with pytest.raises(_CaptureReached):
            use_element()
        native_read.assert_awaited_once()
        assert native_read.await_args.args == (target,)
    assert refresh_directory.await_count == (0 if relation in {"same", "app"} else 1)


@pytest.mark.parametrize("earlier_image", [False, True])
def test_delivered_omitted_window_pixels_bind_the_public_point(monkeypatch, earlier_image):
    controller, _, app, ref, entry, recovered, earlier = _deliver_recovered_pixels(monkeypatch, earlier_image=earlier_image)
    controller.reader.directory.scoped_surfaces.return_value = entry.directory
    write = AsyncMock(return_value={"status": "dispatched"})
    monkeypatch.setattr(controller.pipeline.write, "arun", write)
    assert app.click(at=(1, 1), window=ref)["status"] == "dispatched"
    operation = write.await_args.args[0]
    assert operation.target == recovered._binding
    assert operation.intent.parameters == {"x": 1.0, "y": 1.0, "button": "left", "count": 1}
    if earlier is not None:
        assert earlier._binding == replace(recovered._binding, capture="earlier")
        assert app.click(at=earlier, window=ref)["status"] == "dispatched"
        assert write.await_args.args[0].target == earlier._binding


def test_app_image_keeps_its_native_capture_after_a_new_fixed_window_image(monkeypatch):
    controller, state, app, _, entry, recovered, earlier = _deliver_recovered_pixels(
        monkeypatch, earlier_image=True,
    )
    old_binding, new_binding = earlier._binding, recovered._binding
    del earlier, recovered  # Only the delivered images own the two captures now.
    assert state.delivered_image.pieces[0].image.target == old_binding
    assert controller.interfaces.windows.capture_references() == {old_binding.capture, new_binding.capture}

    controller.reader.directory.scoped_surfaces.return_value = entry.directory
    write = AsyncMock(return_value={"status": "dispatched"})
    monkeypatch.setattr(controller.pipeline.write, "arun", write)
    assert app.click(at=(1, 1))["status"] == "dispatched"
    assert write.await_args.args[0].target == old_binding

    adopt(controller, app, {**entry.directory, "surfaces": [], "endedWindows": entry.directory["surfaces"]})
    assert controller.interfaces.windows.capture_references() == frozenset()


@pytest.mark.parametrize("gesture", ["click", "drag", "scroll"])
def test_retained_point_preserves_its_fixed_window_without_repeating_the_reference(monkeypatch, gesture):
    controller, state, app, _, entry, point, _ = _deliver_recovered_pixels(monkeypatch)
    write = AsyncMock(return_value={"status": "dispatched", "detail": "sent once", "target": "original window"})
    if gesture == "click":
        monkeypatch.setattr(controller.engine, "execute", write)
        result = app.click(at=point)
        intent, target = write.await_args.args
        assert not state.members
        assert intent.parameters == {"x": 1.0, "y": 1.0, "button": "left", "count": 1}
    elif gesture == "drag":
        monkeypatch.setattr(controller.engine, "execute", write)
        result = app.drag((3, 2), point)
        intent, target = write.await_args.args
        assert not state.members
        assert intent.parameters == {"fromX": 3.0, "fromY": 2.0, "toX": 1.0, "toY": 1.0}
    else:
        controller.reader.directory.scoped_surfaces.return_value = entry.directory
        monkeypatch.setattr(controller.pipeline.write, "arun", write)
        result = app.scroll("down", at=point, pages=0.5)
        request = write.await_args.args[0]
        assert request.owner._window_identity == replace(point._binding, capture=None)
        intent, target = request.intent, request.target
        assert intent.parameters == {"x": 1.0, "y": 1.0, "direction": "down", "pages": 0.5}
    assert result["status"] == "dispatched"
    write.assert_awaited_once()
    assert target == point._binding and intent.kind == gesture


def test_retained_point_does_not_override_an_explicit_other_window(monkeypatch):
    controller, _, app, _, entry, point, _ = _deliver_recovered_pixels(monkeypatch)
    original, = entry.directory["surfaces"]
    other = {**original, "window": "other-window", "surface": "other-surface", "instance": "other-instance"}
    complete = {**entry.directory, "surfaces": [original, other]}
    aliases = controller.interfaces.windows.register_directory(complete, "Fixture")
    other_ref = int(next(ref for ref, window in aliases.items() if window == other["window"]))
    controller.reader.directory.scoped_surfaces.return_value = complete
    write = AsyncMock(return_value={"status": "dispatched", "detail": "sent once", "target": "original window"})
    monkeypatch.setattr(controller.engine, "execute", write)
    with pytest.raises(ComputerUseError) as failure:
        app.click(at=point, window=other_ref)
    assert failure.value.code == "snapshot_expired"
    write.assert_not_awaited()

    controller.reader.directory.scoped_surfaces.return_value = entry.directory
    assert app.click(at=point)["status"] == "dispatched"
    assert write.await_args.args[1] == point._binding
    write.assert_awaited_once()


def test_retained_point_does_not_override_another_application(monkeypatch):
    controller, _, app, _, entry, point, _ = _deliver_recovered_pixels(monkeypatch)
    other = object.__new__(App)
    other._controller, other._executor = controller, app._executor
    other._anchor, other._window_title = None, None
    other._instance = controller.interfaces.windows.application(entry.session, "another-app", "Other")
    controller.register(other, {"selector": "another-app", "_nativeState": AppState(
        "another-app", running=RunningApplication("another-app", "Other", entry.session),
    )})
    original, = entry.directory["surfaces"]
    different = {**original, "window": "other-window", "surface": "other-surface", "instance": "other-instance"}
    controller.reader.directory.scoped_surfaces.return_value = {
        **entry.directory, "application": "another-app", "surfaces": [different],
    }
    write = AsyncMock(return_value={"status": "dispatched", "detail": "sent once", "target": "original window"})
    monkeypatch.setattr(controller.engine, "execute", write)
    with pytest.raises(ComputerUseError) as failure:
        other.click(at=point)
    assert failure.value.code == "snapshot_expired"
    assert controller.reader.directory.scoped_surfaces.await_args.args == ("another-app",)
    write.assert_not_awaited()

    controller.reader.directory.scoped_surfaces.return_value = entry.directory
    assert app.click(at=point)["status"] == "dispatched"
    assert write.await_args.args[1] == point._binding
    write.assert_awaited_once()


@pytest.mark.parametrize(
    ("gesture", "selection"),
    [("click", "app"), ("click", "fixed"), ("scroll", "app"), ("scroll", "fixed"),
     ("click", "sibling"), ("scroll", "sibling"), ("click", "foreign"), ("click", "expired"),
     ("click", "pointer-only")],
)
def test_app_pointer_gesture_retains_element_scope(monkeypatch, gesture, selection):
    controller, state, app, ref, entry, _, _ = _deliver_recovered_pixels(monkeypatch)
    original, = entry.directory["surfaces"]
    sibling = {**original, "window": "other-window", "surface": "other-surface", "instance": "other-instance"}
    directory = {**entry.directory, "surfaces": [original, sibling]}
    adopt(controller, app, directory)
    controller.reader.directory.scoped_surfaces.return_value = directory
    binding = Binding(entry.session, original["instance"], original["window"], original["surface"],
                      node="retained-element")
    state.refs["15"] = {
        "binding": binding,
        "window_identity": entry.identity,
        "source": {"ref": "15"},
        "container": False,
        "scope_kind": "window",
        "text": None,
        "children": None,
    }
    target = app.element(15, window=ref).target
    selected, window = app, ref if selection == "fixed" else None
    if selection == "sibling":
        window = controller.interfaces.windows.reference(entry.session, entry.application, WindowIdentity.of(sibling))
    if selection == "foreign":
        selected = object.__new__(App)
        selected._controller, selected._executor = controller, app._executor
        selected._anchor, selected._window_title = None, None
        selected._instance = controller.interfaces.windows.application(entry.session, "another-app", "Other")
    if selection == "expired":
        controller.transport._hello["session"] = "replacement-session"
    write = AsyncMock(return_value={"status": "dispatched", "detail": "sent once", "target": "original element"})
    monkeypatch.setattr(controller.engine, "execute", write)
    if gesture == "click":
        action = partial(selected.click, at=target, window=window, force_pointer=selection == "pointer-only")
        expected = {"button": "left", "count": 1}
    else:
        action = partial(selected.scroll, "down", at=target, window=window, pages=0.5)
        expected = {"direction": "down", "pages": 0.5}
    if selection in {"sibling", "foreign", "expired", "pointer-only"}:
        with pytest.raises(ComputerUseError) as failure:
            action()
        assert failure.value.code == ("invalid_request" if selection == "pointer-only" else "stale_target")
        write.assert_not_awaited()
    else:
        assert action()["status"] == "dispatched"
        write.assert_awaited_once()
        intent, target_binding = write.await_args.args
        assert intent.kind == gesture and intent.parameters == expected and not intent.global_input
        assert target_binding == binding


def _replay_element_click(monkeypatch, outcome, computer=None):
    local_menu = outcome == "local-menu"
    pipeline, scope, window, _ = _scenario(
        monkeypatch, observed=True, controller=computer._controller if computer else None,
        window_id="19" if local_menu else "old-window",
    )
    controller, state = pipeline.controller, scope._instance
    ref = controller.interfaces.windows.reference(window.session, state.selector, scope.identity)
    app = object.__new__(App)
    app._controller, app._instance = controller, state
    app._executor = computer._executor if computer else SimpleNamespace(run=lambda call: asyncio.run(call()))
    app._anchor, app._window_title = None, None
    controller.register(app, {"selector": state.selector, "_nativeState": AppState(
        state.selector, running=RunningApplication(state.selector, "Fixture", window.session),
    )})
    entry = controller.interfaces.windows.resolve(ref, window.session, application=state.selector)
    adopt(controller, app, entry.directory)
    binding = replace(window, node="original-element")
    state.refs["15"] = {
        "binding": binding, "window_identity": entry.identity, "source": {"ref": "15"},
        "container": False, "scope_kind": "window", "text": None, "children": None,
    }
    controller.transport._hello["capabilities"].extend(["nativeClickPipelineV2", "nativeElementPointer"])
    if local_menu:
        controller.transport._hello["capabilities"].append("nativeMenuActions")
    target = encode_target(binding)
    methods, deliveries = [], []
    pointer_family = "macos.windowDirected.v1"
    press_family = "macos.presentedPopupPress.v1" if local_menu else "macos.axAction.AXPress"

    def offer(identifier, unit, family, *, pointer):
        return {
            "id": identifier, "unit": unit, "channel": "pointer" if pointer else "object",
            "supported": "yes", "readiness": "yes", "pending": [], "backgroundPreparation": "no",
            "globalInput": "no", **({} if pointer else {"action": {"name": "AXPress"}}),
            "click": {"routeFamily": family, "interaction": "pointer" if pointer else "semantic",
                      "delivery": "surface_pointer" if pointer else "object_action", "admission": "ready",
                      "reason": None, "preparationOptions": [],
                      "preferenceProfile": "windowDirectedPreferred" if pointer else "default"},
        }

    async def request(method, params, _budget):
        methods.append(method)
        if method == "begin":
            assert params["target"] == target
            assert params["intent"] == {"kind": "click", "parameters": {"button": "left", "count": 1},
                                        "globalInput": False}
            assert params["clickContract"] == "v2"
            return {"operation": "one-click", "target": target, "clickContract": "v2"}
        assert params["operation"] == "one-click"
        if method == "inspect":
            assert params["target"] == target
            assert params["query"] == {"kind": "inputContext", "within": []}
            first = not deliveries and outcome not in ("press-only", "local-menu")
            inspected = (
                {**target, "node": "same-label-replacement"} if not first and outcome == "replacement-node" else target
            )
            press = offer("press", "native_action", press_family, pointer=False)
            pointer = offer("pointer" if first else "refreshed-pointer", "pointer_sequence", pointer_family, pointer=True)
            if outcome.startswith("repeated-pointer"):
                primitives = [pointer]
                if len(deliveries) >= 2 and outcome == "repeated-pointer-fallback":
                    primitives.append(press)
            elif first or outcome == "requalified-both":
                primitives = [pointer, press]
            else:
                primitives = [pointer] if outcome == "requalified-pointer" else [press]
            return {
                "kind": "inputContext", "binding": inspected, "observed": f"observed-{len(deliveries)}",
                "targetLabel": "Copy" if local_menu else "Fixture button",
                "nativeRole": "AXMenuItem" if local_menu else "AXButton", "actionsComplete": True,
                **({"applicationMenu": False} if local_menu else {}),
                "identity": "yes", "withinScope": "yes", "enabled": "yes", "blockedBy": [],
                "primitives": primitives, "within": [],
                "input": {"foregroundSurface": None, "keyboardSurface": None, "focusedNode": None,
                          "focusAncestors": [], "editor": None, "editorOwner": None, "selectionKnown": "unknown",
                          "geometryCurrent": "yes", "windowRoute": "unknown", "pointerRoute": "yes"},
            }
        if method == "finish":
            return {"cleanup": "complete"}
        assert method == "execute", params
        first = not deliveries and outcome not in ("press-only", "local-menu")
        pointer = first or outcome == "requalified-pointer" or (
            outcome.startswith("repeated-pointer") and len(deliveries) < 2
        )
        identifier = ("pointer" if first else "refreshed-pointer") if pointer else "press"
        family = pointer_family if pointer else press_family
        assert params["step"] == len(deliveries) + 1
        assert params["command"] == {
            "kind": "pointer_sequence" if pointer else "native_action",
            "primitiveId": identifier, "target": target, "foreground": False,
        }
        deliveries.append(identifier)
        document_changed = outcome.startswith("document-refresh") and not first and (
            len(deliveries) == 2 or outcome == "document-refresh-stuck"
        )
        point_changed = first or pointer and outcome.startswith("repeated-pointer")
        blocked = point_changed or document_changed
        continuation = "sameCandidateRefresh" if outcome == "old-refresh" or document_changed else "reselectWithinScope"
        return {
            "target": target, "dispatch": "notDispatched" if blocked else "dispatched",
            "detail": "AXPress document selection changed" if document_changed else
                      "element pointer geometry changed during the sequence" if point_changed else "Input dispatched",
            "preparation": [], "confirmation": "notRequested" if blocked else "unavailable",
            "cleanup": "complete", "errorCode": "input_unavailable" if blocked else None,
            "retryReason": "preconditionChanged" if blocked else None, "context": None,
            "click": {
                "preparationEvidence": [],
                "transportEvidence": {
                    "kind": "none" if blocked else "posted" if pointer else "nativeAction",
                    "callEntered": not blocked, "callReturned": not blocked,
                    "submitted": 2 if pointer and not blocked else None,
                    "expected": 2 if pointer and not blocked else None,
                },
                "continuation": {"kind": continuation if blocked else "stop", "target": target, "routeFamily": family},
            },
        }

    monkeypatch.setattr(controller.transport, "request", request)
    select = partial(app.element, 15) if local_menu else partial(app.element, 15, window=ref)
    return controller, select, methods, deliveries


@pytest.mark.parametrize("confirmed_closed", [True, False])
def test_public_local_popup_copy_keeps_dispatch_when_popup_disappears(monkeypatch, confirmed_closed):
    controller, resolve, methods, deliveries = _replay_element_click(monkeypatch, "local-menu")
    element = resolve()
    binding = element._snapshot["binding"]
    assert binding.root_window == "19"
    monkeypatch.setattr(controller.transport, "_child", object())
    published = []
    monkeypatch.setattr(events, "_action_handler", published.append)
    complete_methods = ["begin", "inspect", "inspect", "execute", "finish"]

    async def after_copy(*_args, **options):
        assert methods == complete_methods
        assert len(published) == 1
        assert options["related"].original == binding
        if confirmed_closed:
            raise FixedWindowInvalidated(binding, "The original popup closed after Copy.")
        raise FixedWindowUnconfirmed(binding)

    monkeypatch.setattr(controller.interfaces, "read", after_copy)
    result = element.click()
    assert methods == complete_methods
    assert deliveries == ["press"]
    assert result.status == "dispatched"
    assert not result.impact.global_input_allowed
    assert [a.route for a in result.impact.attempts] == ["macos.presentedPopupPress.v1"]
    assert [a.dispatch for a in result.impact.attempts] == ["dispatched"]
    assert not result.impact.attempts[0].foreground_requested
    assert result.observation_status == "unavailable"
    assert result.observation_error.code == ("window_closed" if confirmed_closed else "observation_incomplete")
    assert result.window_lifecycle == ("closed" if confirmed_closed else "unknown")


@pytest.mark.parametrize("scenario", ["legacy", "no-change", "returned", "disconnect", "new-driver", "cancel"])
def test_late_foreground_return_after_public_click_observation(monkeypatch, scenario):
    controller, resolve, _, deliveries = _replay_element_click(monkeypatch, "requalified-pointer")
    if scenario != "legacy":
        controller.transport._hello["capabilities"].append("nativePostwriteForegroundReturn")
    child = SimpleNamespace(stdin=SimpleNamespace(close=lambda: None), returncode=0, wait=AsyncMock(return_value=0))
    monkeypatch.setattr(controller.transport, "_child", child)
    element = resolve()
    binding = element._snapshot["binding"]
    stages = []
    published = []
    cancellation = asyncio.CancelledError("Cancelled during post-click read")
    pending = scenario in {"returned", "disconnect", "new-driver", "cancel"}
    transport = controller.transport.request
    down = {"stage": "input", "device": "mouse", "transport": "process",
            "mechanism": "CGEvent.postToPid", "state": "invoked"}
    restore = {"stage": "cleanup", "device": "application", "transport": "activation",
               "mechanism": "NSRunningApplication.activate", "state": "invoked"}
    impact = {"coverage": "complete", "foregroundChanged": "no", "foregroundRestoration": "notNeeded",
              "clipboardRestoration": "notUsed", "effects": [down]}

    async def request(method, params, options):
        if method == "finishForegroundReturn":
            stages.append(method)
            assert params == {"operation": "one-click"}
            if scenario == "disconnect":
                failure = ComputerUseError({"code": "execution_unknown", "effect": "possible", "target": "cleanup",
                                            "detail": "The foreground return reply was lost"})
                failure.scope_cleanup = "unknown"
                raise failure
            return {"impact": {**impact, "foregroundChanged": "yes", "foregroundRestoration": "restored",
                               "effects": [restore]}, "preparation": ["return original foreground"], "cleanup": "complete"}
        result = await transport(method, params, options)
        if method == "execute" and result["dispatch"] == "dispatched":
            stages.append("down")
            return {**result, "impact": impact}
        if method == "finish":
            stages.append("finish")
            assert params == ({"operation": "one-click"} if scenario == "legacy"
                              else {"operation": "one-click", "afterObservation": True})
            if pending:
                return {**result, "foregroundPending": True}
        return result

    async def observe(*_args, **_options):
        stages.append("read")
        if scenario == "cancel":
            raise cancellation
        if scenario in {"returned", "disconnect"}:
            return observation_state({"text": "New appointment form"})
        if scenario == "new-driver":
            controller.transport._generation += 1
        raise FixedWindowUnconfirmed(binding)

    monkeypatch.setattr(controller.transport, "request", request)
    monkeypatch.setattr(controller.interfaces, "read", observe)
    monkeypatch.setattr(events, "_action_handler", lambda receipt: published.append((tuple(stages), receipt)))
    if scenario == "cancel":
        with pytest.raises(asyncio.CancelledError) as stopped:
            element.click()
        assert stopped.value is cancellation
        assert "Action already dispatched: Input dispatched" in stopped.value.__notes__
        result = stopped.value.action_receipt
    elif scenario in {"disconnect", "new-driver"}:
        with pytest.raises(ComputerUseError) as lost:
            element.click()
        assert (lost.value.code, lost.value.scope_cleanup) == ("execution_unknown", "unknown")
        result = lost.value.action_receipt
        observed = lost.value
    else:
        result = element.click()
        observed = result
    if scenario in {"returned", "disconnect"}:
        assert observed.observation_status == "available" and observed.observation.text == "New appointment form"
    elif scenario != "cancel":
        assert observed.observation_error.code == "observation_incomplete"
    assert deliveries == ["pointer", "refreshed-pointer"]
    expected = ["down", "finish", "read"]
    if scenario in {"disconnect", "returned", "cancel"}:
        expected.append("finishForegroundReturn")
    assert stages == expected
    (when_published, event), = published
    assert when_published == tuple(expected if pending else ["down", "finish"])
    assert event["status"] == "dispatched"
    assert result.status == "dispatched"
    refused, sent = result.impact.attempts
    assert refused.dispatch == "notDispatched" and sent.dispatch == "dispatched"
    assert {effect.mechanism for effect in sent.actual.effects} == (
        {down["mechanism"], restore["mechanism"]} if scenario in {"returned", "cancel"} else {down["mechanism"]}
    )
    if scenario in {"returned", "cancel"}:
        assert sent.actual.foreground_changed == "yes" and sent.actual.foreground_restoration == "restored"
        assert tuple(sent.preparation) == ("return original foreground",)
    elif scenario in {"disconnect", "new-driver"}:
        assert sent.actual.foreground_restoration == "unknown" and sent.cleanup == "unknown"


@pytest.mark.parametrize(
    "outcome", ["reselect", "requalified-pointer", "requalified-both", "old-refresh", "replacement-node",
                "cancelled-observation"]
)
def test_public_element_click_reselection_retains_original_native_binding(monkeypatch, outcome):
    """Replay the click replies through native transport without a live application."""
    controller, resolve, methods, deliveries = _replay_element_click(monkeypatch, outcome)
    element = resolve()

    async def no_followup(_pipeline, _request, observed, *_args, **_kwargs):
        return observed

    if outcome == "cancelled-observation":
        complete_methods = ["begin", "inspect", "execute", "inspect", "execute", "finish"]
        cancellation = asyncio.CancelledError("cancelled while observing")

        published = []
        monkeypatch.setattr(events, "_action_handler", published.append)

        async def cancelled_read(*_args, **_kwargs):
            assert len(published) == 1
            assert methods == complete_methods
            raise cancellation

        monkeypatch.setattr(controller.transport, "_child", object())
        monkeypatch.setattr(controller.interfaces, "read", cancelled_read)
        with pytest.raises(asyncio.CancelledError) as cancelled:
            element.click()
        assert methods == complete_methods
        assert deliveries == ["pointer", "press"]
        assert len(published) == 1
        assert cancelled.value is cancellation
        assert cancelled.value.__notes__ == ["Action already dispatched: Input dispatched"]
        return

    monkeypatch.setattr(WriteWithObservation, "observe", no_followup)
    if outcome in {"reselect", "requalified-pointer", "requalified-both"}:
        result = element.click()
        assert result.status == "dispatched"
        assert result.impact.global_input_allowed is False
        assert [attempt.dispatch for attempt in result.impact.attempts] == ["notDispatched", "dispatched"]
        assert not any(attempt.foreground_requested for attempt in result.impact.attempts)
        assert deliveries == ["pointer", "refreshed-pointer" if outcome == "requalified-pointer" else "press"]
        assert methods == ["begin", "inspect", "execute", "inspect", "execute", "finish"]
    else:
        with pytest.raises(ComputerUseError) as failed:
            element.click()
        assert failed.value.effect == "none"
        if outcome == "old-refresh":
            assert "No click delivery" in failed.value.detail
            assert "element pointer geometry changed" in failed.value.detail
        assert deliveries == ["pointer"]
        assert methods == ["begin", "inspect", "execute", "inspect", "finish"]


@pytest.mark.parametrize("stuck", [False, True])
def test_distinct_click_routes_each_refresh_once_before_requested_input(monkeypatch, stuck):
    _, resolve, methods, deliveries = _replay_element_click(
        monkeypatch, "document-refresh-stuck" if stuck else "document-refresh"
    )
    element = resolve()

    async def no_followup(_pipeline, _request, observed, *_args, **_kwargs):
        return observed

    monkeypatch.setattr(WriteWithObservation, "observe", no_followup)
    if stuck:
        with pytest.raises(ComputerUseError, match="AXPress document selection changed") as failed:
            element.click()
        assert failed.value.effect == "none"
    else:
        receipt = element.click()
        assert [step.dispatch for step in receipt.impact.attempts] == ["notDispatched", "notDispatched", "dispatched"]
    assert deliveries == ["pointer", "press", "press"]
    assert methods == ["begin", "inspect", "execute", "inspect", "execute", "inspect", "execute", "finish"]


@pytest.mark.parametrize("fallback", [False, True])
def test_repeated_pointer_change_retires_the_route_within_one_call(monkeypatch, fallback):
    _, resolve, methods, deliveries = _replay_element_click(
        monkeypatch, "repeated-pointer-fallback" if fallback else "repeated-pointer-only"
    )
    element = resolve()

    async def no_followup(_pipeline, _request, observed, *_args, **_kwargs):
        return observed

    monkeypatch.setattr(WriteWithObservation, "observe", no_followup)
    if fallback:
        receipt = element.click()
        assert [step.dispatch for step in receipt.impact.attempts] == ["notDispatched", "notDispatched", "dispatched"]
    else:
        with pytest.raises(ComputerUseError, match="element pointer geometry changed") as failed:
            element.click()
        assert failed.value.effect == "none"
    assert deliveries == ["pointer", "refreshed-pointer"] + (["press"] if fallback else [])
    assert methods.count("begin") == methods.count("finish") == 1
    assert methods.count("inspect") == 3


@pytest.mark.parametrize(
    "mode", ["element-first", "image-first", "elements", "hosted-element-first", "hosted-image-first",
             "hosted-elements", "siblings"],
)
@pytest.mark.parametrize("fixed", [False, True])
def test_app_drag_resolves_element_targets_in_original_window(monkeypatch, mode, fixed):
    controller, state, app, ref, entry, point, _ = _deliver_recovered_pixels(monkeypatch)
    directory = entry.directory
    start = replace(point._binding, node="start", capture=None)
    end = replace(start, node="end")
    if mode == "siblings" or mode.startswith("hosted-"):
        hosted = mode.startswith("hosted-")
        end = Binding(start.session, "other-instance", "other-window", "other-surface", node="end")
        original, = directory["surfaces"]
        sibling = {**original, "instance": end.instance, "window": end.root_window, "surface": end.surface}
        if hosted:
            sibling["nativeWindow"] = False
            sibling["content"] = {"kind": "unknown", "host": start.root_window, "evidence": "nativeWindowID"}
            point._image.shared_pixels = ((end.root_window, start.root_window),)
            if mode == "hosted-element-first":
                piece, = point._image.pieces
                peer = replace(piece, window="another-captured-window", box=(3, 0, 1, 3))
                point._image.pieces = (piece, peer)
        directory = {**directory, "surfaces": [original, sibling]}
    controller.reader.directory.scoped_surfaces.return_value = directory
    adopt(controller, app, directory)
    for index, binding in ((15, start), (16, end)):
        state.refs[str(index)] = {
            "binding": binding,
            "window_identity": WindowIdentity(binding.root_window, binding.surface, binding.instance),
            "source": {"ref": str(index)},
            "container": False,
            "scope_kind": "window",
            "text": None,
            "children": None,
        }
    first = app.element(15, window=ref).target
    last = app.element(16).target
    write = AsyncMock(return_value={"status": "dispatched"})
    monkeypatch.setattr(controller.pipeline.write, "arun", write)
    if mode == "siblings" and fixed:
        with pytest.raises(ComputerUseError) as failure:
            app.drag(first, last, window=ref)
        assert failure.value.code == "stale_target"
        write.assert_not_awaited()
        return
    element = {"element": encode_target(end if mode.startswith("hosted-") else start)}
    pixel = {"x": 1.0, "y": 1.0}
    if mode.endswith("element-first"):
        left, right = last if mode.startswith("hosted-") else first, point
        expected = {"from": element, "to": pixel}
    elif mode.endswith("image-first"):
        left, right = point, last if mode.startswith("hosted-") else first
        expected = {"from": pixel, "to": element}
    else:
        left, right = first, last
        expected = {"from": {"element": encode_target(start)}, "to": {"element": encode_target(end)}}
        monkeypatch.setattr(
            "computer_use.interaction.write.ui.pipeline.input_image",
            lambda *_args, **_kwargs: pytest.fail("Two element endpoints must not require an image"),
        )

    assert app.drag(left, right, window=ref if fixed else None)["status"] == "dispatched"
    write.assert_awaited_once()
    request = write.await_args.args[0]
    assert request.intent.kind == "drag" and request.intent.parameters == expected
    uses_image = mode.endswith(("element-first", "image-first"))
    assert request.target == (point._binding if uses_image else start)
    if fixed or uses_image:
        assert request.owner._window_identity == replace(point._binding, capture=None)
    else:
        assert request.owner is app


@pytest.mark.parametrize("gesture", ["drag", "ordinary-click", "pointer-click", "coordinate-scroll", "retained-scroll"])
@pytest.mark.parametrize("native_failure", [None, "blocked_by_modal", "snapshot_expired"])
def test_omitted_exact_native_root_reaches_the_write_engine(monkeypatch, gesture, native_failure):
    controller, state, app, ref, _, recovered, _ = _deliver_recovered_pixels(monkeypatch)
    write = AsyncMock(return_value={"status": "dispatched", "detail": "sent once", "target": "original window"})
    if native_failure:
        write.side_effect = ComputerUseError({
            "code": native_failure, "effect": "none", "target": "original window", "detail": "native scope rejection",
        })
    monkeypatch.setattr(controller.engine, "execute", write)
    if gesture == "drag":
        call = partial(app.drag, (1, 1), (3, 2), window=ref)
        expected = {"fromX": 1.0, "fromY": 1.0, "toX": 3.0, "toY": 2.0}
    elif gesture == "coordinate-scroll":
        call = partial(app.scroll, "left", at=(1, 1), pages=0.75, window=ref)
        expected = {"x": 1.0, "y": 1.0, "direction": "left", "pages": 0.75}
    elif gesture == "retained-scroll":
        call = partial(app.scroll, "down", at=recovered, pages=0.5)
        expected = {"x": 1.0, "y": 1.0, "direction": "down", "pages": 0.5}
    else:
        call = partial(app.click, at=recovered, window=ref, force_pointer=gesture == "pointer-click")
        expected = {"x": 1.0, "y": 1.0, "button": "left", "count": 1}
        if gesture == "pointer-click":
            expected["pointerOnly"] = True
    if native_failure:
        with pytest.raises(ComputerUseError) as failure:
            call()
        assert failure.value.code == native_failure
    else:
        assert call()["status"] == "dispatched"
    write.assert_awaited_once()
    intent, target = write.await_args.args
    assert target == recovered._binding
    assert intent.kind == gesture.rsplit("-", 1)[-1]
    assert intent.parameters == expected
    assert not state.members
    assert app.point((1, 1), window=ref)._binding == recovered._binding


@pytest.mark.parametrize(
    "options",
    [
        ClickOption(button=button, count=count)
        for button, count in (("left", 2), ("right", 1), ("right", 2), ("middle", 1), ("middle", 2))
    ],
)
@pytest.mark.parametrize("retained", [False, True])
def test_omitted_exact_native_root_preserves_nondefault_click_options(monkeypatch, options, retained):
    controller, state, app, ref, _, point, _ = _deliver_recovered_pixels(monkeypatch)
    write = AsyncMock(return_value={"status": "dispatched", "detail": "sent once", "target": "original window"})
    monkeypatch.setattr(controller.engine, "execute", write)
    result = app.click(options, at=point if retained else (1, 1), window=None if retained else ref)
    assert result["status"] == "dispatched"
    write.assert_awaited_once()
    intent, target = write.await_args.args
    assert target == point._binding
    assert intent.kind == "click"
    assert intent.parameters == {"x": 1.0, "y": 1.0, "button": options.button, "count": options.count}
    assert not state.members


@pytest.mark.parametrize("gesture", ["drag", "click", "scroll"])
@pytest.mark.parametrize("replaced", [False, True])
def test_ended_or_replaced_window_stops_recovered_input_before_write(monkeypatch, gesture, replaced):
    controller, _, app, ref, entry, point, _ = _deliver_recovered_pixels(monkeypatch)
    original, = entry.directory["surfaces"]
    controller.reader.directory.scoped_surfaces.return_value = {
        **entry.directory,
        "surfaces": [{**original, "instance": "replacement"}] if replaced else [],
        "endedWindows": [] if replaced else [original],
    }
    write = AsyncMock()
    monkeypatch.setattr(controller.engine, "execute", write)
    with pytest.raises(ComputerUseError) as failure:
        if gesture == "drag":
            app.drag((1, 1), (3, 2), window=ref)
        elif gesture == "scroll":
            app.scroll("down", at=point, pages=0.5)
        else:
            app.click(at=(1, 1), window=ref)
    assert failure.value.code == "stale_target"
    write.assert_not_awaited()


@pytest.mark.parametrize(
    ("full", "supported", "elapsed", "hard_budget", "lease_remaining", "expected"),
    [
        (True, True, 0, None, 2000, 1850),
        (True, True, 200, None, 2000, 1650),
        (True, True, 650, None, 2000, 1200),
        (True, True, 1000, None, 2000, None),
        (True, True, 200, 650, 2000, 450),
        (True, True, 200, None, 500, 500),
        (True, False, 200, None, 2000, None),
        (False, True, 200, None, 2000, None),
    ],
)
def test_exact_public_tree_sets_bounded_result_row_settling(
    monkeypatch, native_read, full, supported, elapsed, hard_budget, lease_remaining, expected,
):
    pipeline, scope, original, _ = _scenario(monkeypatch, observed=True)
    controller = pipeline.controller
    caps = controller.transport._hello["capabilities"]
    if supported:
        caps.append("nativeResultRowSettling")
    caps.append("nativeFocusedReadV1")
    directory = controller.reader.directory.scoped_surfaces
    item, = directory.return_value["surfaces"]
    directory.return_value = {**directory.return_value, "surfaces": [{**item, "node": "root", "accessibility": True}]}
    ref = controller.interfaces.windows.reference(original.session, scope._instance.selector, scope.identity)
    app = object.__new__(App)
    app._controller, app._instance = controller, scope._instance
    app._anchor, app._window_title = None, None
    controller.register(app, {"selector": "test-app", "_nativeState": AppState(
        "test-app", running=RunningApplication("test-app", "Fixture", original.session),
    )})

    async def run(call):
        with operation_budget(hard_budget) as budget:
            budget._clock = lambda: budget.started + elapsed / 1000
            return await call()

    app._executor = controller._executor = SimpleNamespace(run=lambda call: asyncio.run(run(call)))

    native_timeout = min(lease_remaining, hard_budget - elapsed) if hard_budget is not None else lease_remaining

    @asynccontextmanager
    async def open_read(target, _timeout):
        assert target == replace(original, node="root")
        yield OperationLease("exact-read", target, lambda: native_timeout)

    class InspectReached(BaseException):
        pass

    queries = []

    async def request(method, params, native_budget, **_options):
        assert native_budget == {"timeoutMs": native_timeout}
        assert method == "inspect" and params["target"] == encode_target(replace(original, node="root"))
        queries.append(decode_inspect_query(params["query"]))
        raise InspectReached

    monkeypatch.setattr(controller.port.calls, "open", open_read)
    monkeypatch.setitem(controller.port._operations, "exact-read", (controller.transport.session_identity, original))
    monkeypatch.setattr(controller.transport, "request", request)
    with pytest.raises(InspectReached):
        app.read(full=full, window=ref)

    query, = queries
    assert query["focusedElement"] is True
    if expected is None:
        assert "settleResultRowsMs" not in query
    else:
        assert expected - 1 <= query["settleResultRowsMs"] <= expected


def test_click_refresh_cannot_restart_the_original_call_deadline(monkeypatch):
    from time import monotonic

    from computer_use.native import lifecycle

    controller, resolve, methods, deliveries = _replay_element_click(monkeypatch, "reselect")
    element = resolve()
    offset = 0.0
    monkeypatch.setattr(lifecycle, "time", SimpleNamespace(monotonic=lambda: monotonic() + offset))
    native_request = controller.transport.request

    async def advance_at_empty_receipt(method, params, budget):
        nonlocal offset
        response = await native_request(method, params, budget)
        if method == "execute":
            assert response["dispatch"] == "notDispatched"
            offset = 1000.0
        return response

    monkeypatch.setattr(controller.transport, "request", advance_at_empty_receipt)
    with pytest.raises(ComputerUseError, match="budget exhausted") as failed:
        element.click()
    assert failed.value.effect == "none"
    assert [attempt.dispatch for attempt in failed.value.impact.attempts] == ["notDispatched"]
    assert methods == ["begin", "inspect", "execute", "finish"]
    assert deliveries == ["pointer"]


@pytest.mark.parametrize("pixel_seconds", [29.5, 0.1])
def test_window_family_shares_only_pixel_time_across_distinct_native_members(monkeypatch, pixel_seconds):
    from computer_use.interaction.read.acquisition.images import capture as capture_module

    collect = FixedWindowImagePipeline.arun
    pipeline, scope, expected, _ = _scenario(monkeypatch, observed=True)
    monkeypatch.setattr(FixedWindowImagePipeline, "arun", collect)
    directory = pipeline.controller.reader.directory.scoped_surfaces
    parent, = directory.return_value["surfaces"]
    child = {
        **parent, "window": "child-window", "surface": "child-surface",
        "kind": "dialog", "parent": parent["window"], "parentState": "known", "modal": False,
    }
    directory.return_value = {**directory.return_value, "surfaces": [parent, child]}
    now = 0.0
    calls = []
    trees = []
    monkeypatch.setattr(capture_module, "monotonic", lambda: now)

    @asynccontextmanager
    async def operation(target, remaining):
        yield OperationLease("lease", target, remaining)

    async def tree(target, **_kwargs):
        nonlocal now
        now += 40
        trees.append(target.root_window)

    async def capture(_token, target, _dimension, timeout_ms, **_kwargs):
        nonlocal now
        calls.append((target.root_window, timeout_ms))
        now += pixel_seconds
        raise ComputerUseError({"code": "observation_incomplete", "target": "image", "effect": "none", "detail": "no frame"})

    monkeypatch.setattr(pipeline.controller.port.calls, "operation", operation)
    monkeypatch.setattr(pipeline.controller.port, "capture", capture)
    monkeypatch.setattr(pipeline.controller.reader.reader, "read", tree)
    observation = asyncio.run(pipeline.run(scope, "both", False, None, explicit_read=True))
    assert trees == [expected.root_window, child["window"]]
    assert [target for target, _ in calls] == trees
    assert calls[0][1] > 29000
    available = 30000 - int(pixel_seconds * 1000)
    assert available - 100 <= calls[1][1] <= available + 1
    assert any(gap.component == "image" for gap in observation_data(observation)["gaps"])
