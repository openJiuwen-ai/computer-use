# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A queued UI transition uses one native event, not sleeps or repeated old trees."""

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_refresh_fixtures import recorded_snapshot
from computer_use.interaction.query.instances.scope import adopt, member_target
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.content import has_content_progress
from computer_use.interaction.read.views.changes import InputResponse, PostwriteChanges
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.related import RelatedRead
from computer_use.interaction.read.views.window_parts import WindowPart
from computer_use.native.contracts import Binding
from computer_use.native.scopes import FixedWindowUnconfirmed
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import OperationBudget

from regression.test_compat_d34_read_contracts import directory, setup, window
from regression.test_compat_dynamic_observation import parent_result, pixels, tree

pytestmark = pytest.mark.usefixtures("native_read")

STAMP = {"session": "session", "application": "application", "incarnation": "process", "token": "read-epoch"}


def test_click_response_goes_through_the_native_port_without_windows_strict_scope():
    from computer_use.native.contracts import HostPolicy
    from computer_use.native.query.directory import SurfaceReadProfile, surfaces_query
    from computer_use.native.transport import ConnectionPort

    payload = dict(directory(window("A"), window("B")), responseRevision="revision", kind="surfaces")
    connection = SimpleNamespace(
        protocol_version=6, platform="macos", capabilities=("nativeDirectory", "nativeResponseCatalogueV1"),
        session_identity=(1, payload["session"]), request=AsyncMock(return_value=payload),
    )
    port = ConnectionPort(connection, HostPolicy())
    port._operations["read"] = (connection.session_identity, None)
    query = surfaces_query(
        payload["application"], profile=SurfaceReadProfile.RESPONSE, root_window="A", capabilities=port.capabilities,
    )
    result = asyncio.run(port.directory("read", Binding(payload["session"], None, None, None), query, 30000))
    assert result is payload and len(result["surfaces"]) == 2
    assert connection.request.await_args.args[1]["query"] == {
        "kind": "surfaces", "application": payload["application"], "profile": "response", "responseWindow": "A",
    }


def test_only_negotiated_click_catalogues_request_live_content():
    from computer_use.native.query.directory import SurfaceReadProfile, surfaces_query

    ordinary = {"kind": "surfaces", "application": "app"}
    capabilities = ("nativeResponseCatalogueV1", "nativeVisualSurfaceQuery")
    response = SurfaceReadProfile.RESPONSE
    assert surfaces_query("app", profile=response) == ordinary
    assert surfaces_query("app", capabilities=capabilities) == ordinary
    assert surfaces_query("app", profile=response, capabilities=capabilities) == ordinary
    assert surfaces_query("app", profile=response, root_window="A") == ordinary
    assert surfaces_query("app", profile=response, capabilities=capabilities, root_window="A") == dict(
        ordinary, profile="response", responseWindow="A",
    )
    assert surfaces_query("app", profile=SurfaceReadProfile.VISUAL, capabilities=capabilities) == dict(
        ordinary, profile="visual",
    )


@pytest.mark.parametrize("probe", ["empty", "partial", "timeout", "replaced", "ready", "large"])
def test_early_catalogue_cannot_preempt_the_original_read(monkeypatch, probe):
    from computer_use.interaction.read.views import changes

    a, form = window("A"), window("LateDialog", parent="A")
    before, after = directory(a), directory(a, form, focused="LateDialog")
    early = {
        "empty": directory(),
        "partial": directory(a, reasons=("timeout",)),
        "replaced": directory(dict(a, instance="different")),
        "ready": before,
    }.get(probe)
    controller, app, state = setup(before)
    clock, samples = [10.0], []
    monkeypatch.setattr(changes, "monotonic", lambda: clock[0])

    async def wait(remaining):
        clock[0] += remaining

    async def sample(*args, **kwargs):
        samples.append(clock[0])
        if clock[0] >= 10.4:
            assert WindowIdentity.of(state.members["A"]) == WindowIdentity.of(a)
            return after
        if probe == "large":
            pytest.fail("a form already beyond the native comparison budget should be read once at the deadline")
        if probe == "timeout":
            raise TimeoutError("transient directory")
        return dict(early, responseRevision="early")

    monkeypatch.setattr(changes, "sleep", wait)
    monkeypatch.setattr(type(controller.reader.directory), "scoped_surfaces", sample)
    initial = parent_result(state, a, before, before)
    prior = SimpleNamespace(node_count=480) if probe == "large" else initial.tree
    watched = PostwriteChanges(STAMP, prior, response_watched=True, response=InputResponse(10.4))
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=watched)
    pipeline = InterfaceReadPipeline(controller)
    pipeline.collect_resolved = AsyncMock()
    asyncio.run(pipeline.run(app, "tree", False, None, related=related))
    delivered = pipeline.collect_resolved.await_args.args[4]
    assert samples == {"ready": [10.0], "large": [10.4]}.get(probe, [10.0, 10.4])
    assert delivered["surfaces"] == (before if probe == "ready" else after)["surfaces"]


@pytest.mark.parametrize("cost", [0.125, 0.450])
@pytest.mark.parametrize("attached", [True, False])
@pytest.mark.parametrize("stable", [True, False])
def test_content_before_a_late_popup_reuses_only_stable_content(monkeypatch, cost, attached, stable):
    """No notification accompanies the late window, even when the receipt is already visible."""
    from computer_use.interaction.read.views import changes

    a, form = window("A"), window("Form", parent="A" if attached else None)
    before, after = directory(a), directory(a, form, focused="Form")
    before["appChange"] = STAMP
    before["responseRevision"] = "initial"
    after.update(appChange=STAMP, responseRevision="initial" if stable else "changed")
    controller, app, state = setup(before)
    clock, delays = [10.0], []
    monkeypatch.setattr(changes, "monotonic", lambda: clock[0])

    async def wait(remaining):
        delays.append(remaining)
        clock[0] += remaining

    monkeypatch.setattr(changes, "sleep", wait, raising=False)
    initial = parent_result(state, a, before, before)

    async def captured(*args, **kwargs):
        assert clock[0] == 10
        clock[0] += cost
        return initial

    controller.reader.read = AsyncMock(side_effect=captured)
    pipeline = InterfaceReadPipeline(controller)

    async def capture(_ui, item, view, **kwargs):
        assert view == "tree"
        text = "Late result dialog" if item["window"] == "Form" else "Late embedded warning"
        return WindowPart(member_target(state, item), tree=tree(item, text))

    pipeline.windows.member = AsyncMock(side_effect=capture)

    async def refresh(*args, **kwargs):
        directory_now = after if clock[0] >= 10.35 else before
        adopt(controller, app, directory_now)
        return directory_now

    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    monkeypatch.setattr(changes, "has_content_progress", lambda *_: True)
    # Cold first click: a 440 ms soft target leaves just 220 ms for a
    # serial wait. Here the receipt is already being collected within it.
    budget = SimpleNamespace(target_available_ms=lambda: 440, available_ms=lambda: None)
    monkeypatch.setattr(changes, "current_operation_budget", lambda: budget)
    monkeypatch.setattr(changes, "_can_overlap", lambda _: True)
    response = InputResponse.protected(controller, clock[0])
    watched = PostwriteChanges(STAMP, initial.tree, response_watched=True, response=response)
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=watched)
    result = asyncio.run(pipeline.collect_resolved(app, "tree", False, None, before, None, None, related))
    assert "Late result dialog" in result.text
    assert ("Parent content" if stable else "Late embedded warning") in result.text
    assert ("Parent content" in result.text) == stable
    assert delays == pytest.approx([0.4 - cost] if cost < 0.4 else [])
    assert controller.reader.read.await_count == 1
    windows = [call.args[1]["window"] for call in pipeline.windows.member.await_args_list]
    assert windows == (["Form"] if stable else ["Form", "A"])


@pytest.mark.parametrize(
    "revision,progress,refresh_body",
    [("original", True, False), ("dialog", True, True), (None, True, True), ("original", False, True)],
)
def test_silent_same_window_click_response(monkeypatch, revision, progress, refresh_body):
    """A web dialog can follow an acknowledgement with no new OS window or AX event."""
    from computer_use.interaction.read.views import changes

    a = window("A")
    before = dict(directory(a), appChange=STAMP, responseRevision="original")
    after = dict(before, responseRevision=revision)
    controller, app, state = setup(before)
    clock = [10.0]
    monkeypatch.setattr(changes, "monotonic", lambda: clock[0])

    async def wait(remaining):
        clock[0] += remaining

    monkeypatch.setattr(changes, "sleep", wait)
    initial = parent_result(state, a, before, before)
    controller.reader.read = AsyncMock(return_value=initial)
    pipeline = InterfaceReadPipeline(controller)
    pipeline.windows.member = AsyncMock(return_value=WindowPart(
        member_target(state, a), tree=tree(a, "Late embedded dialog"),
    ))

    async def refresh(*args, **kwargs):
        assert clock[0] >= 10.4
        adopt(controller, app, after)
        return after

    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    monkeypatch.setattr(changes, "has_content_progress", lambda *_: progress)
    watched = PostwriteChanges(STAMP, initial.tree, response_watched=True, response=InputResponse(10.4))
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=watched)
    result = asyncio.run(pipeline.collect_resolved(app, "tree", False, None, before, None, None, related))
    assert ("Late embedded dialog" in result.text) == refresh_body
    assert pipeline.windows.member.await_count == int(refresh_body)
    assert controller.reader.read.await_count == 1


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("retired", [False, True])
def test_speculative_read_failure_preserves_the_late_capture_only_in_the_same_session(monkeypatch, fixed, retired):
    from computer_use.interaction.read.views import changes

    a = window("A")
    before = dict(directory(a), appChange=STAMP, responseRevision="first")
    current = directory(a)
    controller, app, state = setup(before)
    if fixed:
        app._anchor = "A"
        adopt(controller, app, before)
    initial = parent_result(state, a, before, before)
    clock, captures = [10.0], []
    monkeypatch.setattr(changes, "monotonic", lambda: clock[0])

    async def wait(remaining):
        clock[0] += remaining

    async def capture(*args, **kwargs):
        captures.append(clock[0])
        if clock[0] < 10.4:
            controller.port.calls.retired = retired
            raise TimeoutError("transient capture")
        if "overview" in kwargs:
            return initial
        return WindowPart(member_target(state, a), tree=tree(a, "Parent content"))

    async def refresh(*args, **kwargs):
        assert clock[0] >= 10.4
        adopt(controller, app, current)
        return current

    monkeypatch.setattr(changes, "sleep", wait)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    pipeline = InterfaceReadPipeline(controller)
    controller.reader.read = AsyncMock(side_effect=capture)
    pipeline.windows.member = AsyncMock(side_effect=capture)
    watched = PostwriteChanges(STAMP, initial.tree, response_watched=True, response=InputResponse(10.4))
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=watched)
    run = pipeline.collect_resolved(app, "tree", False, None, before, None, None, related)
    if retired:
        with pytest.raises(TimeoutError, match="transient capture"):
            asyncio.run(run)
        assert captures == [10.0]
    else:
        assert "Parent content" in asyncio.run(run).text
        assert captures == [10.0, 10.4]


@pytest.mark.parametrize("gap", ["directory", "body", "partial", "epoch"])
def test_uncertain_click_recheck_keeps_the_best_same_window_content(monkeypatch, gap):
    from computer_use.interaction.read.views import changes

    a = window("A")
    before = dict(directory(a), appChange=STAMP, responseRevision="first")
    current = dict(before)
    controller, app, state = setup(before)
    clock = [10.0]
    monkeypatch.setattr(changes, "monotonic", lambda: clock[0])

    async def wait(remaining):
        clock[0] += remaining

    async def refresh(*args, **kwargs):
        assert clock[0] >= 10.4
        if gap == "directory":
            raise TimeoutError("lost response catalogue")
        adopt(controller, app, current)
        return current

    initial = parent_result(state, a, before, before)
    if gap == "partial":
        from dataclasses import replace

        initial = replace(initial, gaps=(ObservationGap("tree", "observation_incomplete", "late"),))
    elif gap == "epoch":
        current["appChange"] = dict(STAMP, token="later")
    else:
        current.pop("responseRevision")
    monkeypatch.setattr(changes, "sleep", wait)
    monkeypatch.setattr(changes, "has_content_progress", lambda *_: True)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    controller.reader.read = AsyncMock(return_value=initial)
    pipeline = InterfaceReadPipeline(controller)
    pipeline.windows.member = AsyncMock(return_value=WindowPart(
        member_target(state, a), tree=tree(a, "Late embedded dialog"),
    ))
    if gap == "body":
        pipeline.windows.member.side_effect = TimeoutError("late node read failed")
    watched = PostwriteChanges(STAMP, initial.tree, response_watched=True, response=InputResponse(10.4))
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=watched)
    result = asyncio.run(pipeline.collect_resolved(app, "tree", False, None, before, None, None, related))
    assert ("Parent content" if gap == "body" else "Late embedded dialog") in result.text
    if gap in ("directory", "body"):
        assert observation_data(result)["partial"]
    pipeline.windows.member.assert_awaited_once()


@pytest.mark.parametrize("prior_tree", [True, False])
def test_app_read_joins_late_dialog_without_abandoning_started_screenshots(monkeypatch, prior_tree):
    from dataclasses import replace

    from computer_use.interaction.read.views import changes

    a, child = window("A"), window("Independent")
    before = dict(directory(a), appChange=STAMP, responseRevision="initial")
    after = directory(a, child, focused="Independent")
    controller, app, state = setup(before)
    clock, captured = [10.0], []
    monkeypatch.setattr(changes, "monotonic", lambda: clock[0])

    async def wait(remaining):
        clock[0] += remaining

    async def refresh(*args, **kwargs):
        adopt(controller, app, after)
        return after

    async def capture(_owner, item, view, **kwargs):
        captured.append((item["window"], view, clock[0]))
        return WindowPart(
            member_target(state, item),
            tree=tree(item, item["window"] + " content") if view != "image" else None,
            image=pixels(state, item) if view != "tree" else None,
        )

    initial = parent_result(state, a, before, before)

    async def root(*args, **kwargs):
        if clock[0] < 10.4:
            assert prior_tree
            return initial
        captured.append(("Independent", kwargs["view"], clock[0]))
        return replace(
            parent_result(state, child, after, after), tree=tree(child, "Independent content"),
            image=pixels(state, child),
        )

    monkeypatch.setattr(changes, "sleep", wait)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    controller.reader.read = AsyncMock(side_effect=root)
    pipeline = InterfaceReadPipeline(controller)
    pipeline.windows.member = AsyncMock(side_effect=capture)
    watched = PostwriteChanges(STAMP, initial.tree if prior_tree else None, response_watched=True, response=InputResponse(10.4))
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=watched)
    result = asyncio.run(pipeline.collect_resolved(app, "both", False, None, before, None, None, related))
    assert "Independent content" in result.text
    assert result.screenshot is not None
    assert "Image unavailable" not in result.text
    assert ("Independent", "both", 10.4) in captured
    assert all(stamp == 10.4 for _, _, stamp in captured)
    if prior_tree:
        # New-window discovery does not certify the earlier opener tree.
        assert ("A", "both", 10.4) in captured
        assert "A content" in result.text and "Parent content" not in result.text
    else:
        assert "Parent content" not in result.text


@pytest.mark.parametrize("stable", [True, False])
def test_mouse_response_delivers_one_late_screenshot_with_current_content(monkeypatch, stable):
    from computer_use.interaction.read.views import changes

    a = window("A")
    before = dict(directory(a), appChange=STAMP, responseRevision="first")
    after = dict(before, responseRevision="first" if stable else "other")
    controller, app, state = setup(before)
    clock, captures = [10.0], []
    monkeypatch.setattr(changes, "monotonic", lambda: clock[0])

    async def wait(remaining):
        clock[0] += remaining

    async def refresh(*args, **kwargs):
        adopt(controller, app, after)
        return after

    initial = parent_result(state, a, before, before)

    async def early(*args, **kwargs):
        captures.append((kwargs["view"], clock[0]))
        return initial

    async def late(_owner, item, view, **kwargs):
        captures.append((view, clock[0]))
        updated = tree(item, "Current dialog") if view == "both" else None
        return WindowPart(member_target(state, a), tree=updated, image=pixels(state, item))

    monkeypatch.setattr(changes, "sleep", wait)
    monkeypatch.setattr(changes, "has_content_progress", lambda *_: True)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    controller.reader.read = AsyncMock(side_effect=early)
    pipeline = InterfaceReadPipeline(controller)
    pipeline.windows.member = AsyncMock(side_effect=late)
    watched = PostwriteChanges(STAMP, initial.tree, response_watched=True, response=InputResponse(10.4))
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=watched)
    result = asyncio.run(pipeline.collect_resolved(app, "both", False, None, before, None, None, related))
    assert captures == [("tree", 10.0), ("image" if stable else "both", 10.4)]
    assert ("Parent content" if stable else "Current dialog") in result.text
    assert result.screenshot is not None


@pytest.mark.parametrize("event", [False, True])
@pytest.mark.parametrize("before_key", [None, "before_full", "before_budget"])
def test_queued_new_window_arrives_without_a_second_old_window_read(monkeypatch, event, before_key):
    from dataclasses import replace

    a, form = window("A"), {**window("Form", parent="A"), "modal": True}
    after_tree = recorded_snapshot("after", session="session") if before_key is not None else None
    if after_tree is not None:
        a["node"] = after_tree.roots[0]
    before, after = directory(a), directory(a, form, focused="Form")
    before["appChange"] = STAMP
    controller, app, state = setup(before)
    initial = parent_result(state, a, before, before)
    before_tree = initial.tree
    if before_key is not None:
        before_tree = recorded_snapshot(before_key, session="session")
        initial = replace(initial, tree=after_tree)
    controller.reader.read = AsyncMock(return_value=initial)
    changes = PostwriteChanges({**STAMP, "token": "before-input"}, before_tree)
    wait = AsyncMock(return_value=("AXWindowCreated",) if event else ())
    monkeypatch.setattr(PostwriteChanges, "wait", wait)
    pipeline = InterfaceReadPipeline(controller)
    pipeline.windows.member = AsyncMock(
        return_value=WindowPart(
            member_target(state, form),
            tree=tree(form, "Meeting title"),
        )
    )

    async def recheck(*args, **kwargs):
        adopt(controller, app, after)
        return after

    refresh = AsyncMock(side_effect=recheck)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=changes)
    result = asyncio.run(pipeline.collect_resolved(app, "tree", False, None, before, None, None, related))
    assert controller.reader.read.await_count == 1
    assert wait.await_count == 1
    if event:
        assert "Meeting title" in result.text and result.screenshot is None
        assert pipeline.windows.member.await_count == 1
        assert pipeline.windows.member.call_args.args[1]["window"] == "Form"
        assert pipeline.windows.member.call_args.args[2] == "tree"
        coverage = {item["window"]: item for item in observation_data(result)["window_coverage"]}
        assert coverage["Form"]["included"] == ("tree",)
    else:
        assert ("Parent content" if before_key is None else "Open schedule") in result.text
        pipeline.windows.member.assert_not_awaited()
        refresh.assert_not_awaited()


@pytest.mark.parametrize("reason", ["event", "timeout", "unavailable"])
def test_wait_uses_read_epoch_and_original_budget_with_collection_reserve(monkeypatch, reason):
    a = window("A")
    controller, _app, _state = setup(directory(a))
    budget = OperationBudget(clock=lambda: 100)
    monkeypatch.setattr("computer_use.interaction.read.views.changes.current_operation_budget", lambda: budget)

    @asynccontextmanager
    async def lease(target, remaining):
        assert target is None
        yield SimpleNamespace(token="read", target=Binding("session", None, None, None), remaining=remaining)

    controller.port.calls.operation = lease
    controller.port.app_changes = AsyncMock(
        return_value={
            **STAMP,
            "token": "event-epoch",
            "reason": reason,
            "events": ["AXWindowCreated"] if reason == "event" else [],
        }
    )
    changes = PostwriteChanges({**STAMP, "token": "before-input"})
    result = asyncio.run(
        changes.wait(controller, {"appChange": STAMP}, collection_ms=100, settling_started=monotonic())
    )
    assert result == (("AXWindowCreated",) if reason == "event" else ())
    call = controller.port.app_changes.call_args
    assert call.args[:3] == ("read", Binding("session", None, None, None), "application")
    assert call.kwargs["after"] == "read-epoch"
    assert 0 < call.kwargs["delay_ms"] <= 400
    assert controller.port.calls._remaining is None and not controller.port.calls.busy


@pytest.mark.parametrize("remaining,collection", [(0, 10), (40, 40), (80, 100)])
def test_no_wait_when_original_budget_cannot_reserve_useful_collection(monkeypatch, remaining, collection):
    controller = SimpleNamespace(port=SimpleNamespace(app_changes=AsyncMock()))
    monkeypatch.setattr(
        "computer_use.interaction.read.views.changes.current_operation_budget",
        lambda: SimpleNamespace(target_available_ms=lambda: remaining, operation_id="test"),
    )
    result = asyncio.run(
        PostwriteChanges(STAMP).wait(
            controller, {"appChange": STAMP}, collection_ms=collection, settling_started=monotonic()
        )
    )
    assert result == ()
    controller.port.app_changes.assert_not_awaited()


def test_unlimited_completion_does_not_extend_optional_notification_wait(monkeypatch):
    clock = [100.0]
    budget = OperationBudget(clock=lambda: clock[0])
    clock[0] += 1.1
    assert budget.available_ms() is None and budget.target_available_ms() == 0
    controller = SimpleNamespace(port=SimpleNamespace(app_changes=AsyncMock()))
    monkeypatch.setattr("computer_use.interaction.read.views.changes.current_operation_budget", lambda: budget)
    assert (
        asyncio.run(
            PostwriteChanges(STAMP).wait(
                controller, {"appChange": STAMP}, collection_ms=50, settling_started=monotonic()
            )
        )
        == ()
    )
    controller.port.app_changes.assert_not_awaited()


def test_captured_prior_content_without_an_epoch_never_invents_a_native_wait(monkeypatch):
    a = window("A")
    before = tree(a, "Existing body")
    changes = PostwriteChanges(None, before)
    controller = SimpleNamespace(port=SimpleNamespace(app_changes=AsyncMock()))
    monkeypatch.setattr(
        "computer_use.interaction.read.views.changes.current_operation_budget", lambda: OperationBudget(),
    )
    assert (
        asyncio.run(changes.wait(controller, {"appChange": STAMP}, collection_ms=50, settling_started=monotonic()))
        == ()
    )
    assert changes.before_tree is before and changes.baseline is None
    controller.port.app_changes.assert_not_awaited()


def test_changed_content_and_capture_clocks_are_distinguished():
    a = window("A")
    before, unchanged, changed = tree(a, "Before"), tree(a, "Before"), tree(a, "After")
    assert not has_content_progress(before, unchanged)
    assert has_content_progress(before, changed)


@pytest.mark.parametrize("before_key", ["before_full", "before_budget"])
def test_recorded_live7_coverage_and_anonymous_container_do_not_discharge_event_debt(before_key):
    before, after = recorded_snapshot(before_key), recorded_snapshot("after")
    assert before.node_count == (8 if before_key == "before_full" else 1)
    assert after.node_count == 9
    assert before.interval_ns != after.interval_ns
    target = Binding(after.session, "instance", "window", "surface", after.roots[0])
    part = WindowPart(target, tree=after)
    changes = PostwriteChanges({**STAMP, "session": target.session}, before)
    assert not has_content_progress(before, after)
    assert changes.needs_observation(part)
    assert part.target is target  # Advisory observation never merges or rebinds identity.


@pytest.mark.parametrize("read_key", ["first_read", "last_read"])
def test_recorded_live8_wait_uses_latest_sample_in_the_same_incarnation(monkeypatch, read_key):
    epochs = json.loads((Path(__file__).parents[1] / "fixtures/recorded/live8-app-change-epochs.json").read_text())
    controller, _, _ = setup(directory(window("A")))
    monkeypatch.setattr("computer_use.interaction.read.views.changes.current_operation_budget", OperationBudget)

    @asynccontextmanager
    async def lease(target, remaining):
        yield SimpleNamespace(token="read", target=Binding("session", None, None, None), remaining=remaining)

    controller.port.calls.operation = lease
    controller.port.app_changes = AsyncMock(return_value={**epochs[read_key], "reason": "timeout", "events": []})
    changes = PostwriteChanges(epochs["begin"])
    assert asyncio.run(changes.wait(
        controller, {"appChange": epochs[read_key]}, collection_ms=100, settling_started=monotonic(),
    )) == ()
    controller.port.app_changes.assert_awaited_once()
    assert controller.port.app_changes.call_args.kwargs["after"] == epochs[read_key]["token"]


def test_preparation_only_epoch_does_not_discharge_unconfirmed_requested_input(monkeypatch):
    a = window("A")
    controller, _app, _state = setup(directory(a))
    monkeypatch.setattr(
        "computer_use.interaction.read.views.changes.current_operation_budget",
        lambda: OperationBudget(),
    )

    @asynccontextmanager
    async def lease(target, remaining):
        yield SimpleNamespace(token="read", target=Binding("session", None, None, None), remaining=remaining)

    controller.port.calls.operation = lease
    controller.port.app_changes = AsyncMock(return_value={**STAMP, "reason": "timeout", "events": []})
    changes = PostwriteChanges({**STAMP, "token": "preparation-start"})
    assert (
        asyncio.run(changes.wait(controller, {"appChange": STAMP}, collection_ms=100, settling_started=monotonic()))
        == ()
    )
    controller.port.app_changes.assert_awaited_once()


def test_reconciliation_epoch_cannot_claim_that_an_earlier_capture_covered_input(monkeypatch):
    a = window("A")
    before, reconciled = directory(a), directory(a)
    before["appChange"] = {**STAMP, "token": "input-epoch"}
    reconciled["appChange"] = {**STAMP, "token": "during-capture-epoch"}
    controller, app, state = setup(before)
    initial = parent_result(state, a, before, reconciled)
    controller.reader.read = AsyncMock(return_value=initial)
    changes = PostwriteChanges(before["appChange"], initial.tree)
    wait = AsyncMock(return_value=())
    monkeypatch.setattr(PostwriteChanges, "wait", wait)
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=changes)

    result = asyncio.run(
        InterfaceReadPipeline(controller).collect_resolved(
            app,
            "tree",
            False,
            None,
            before,
            None,
            None,
            related,
        )
    )

    assert "Parent content" in result.text
    assert wait.await_count == 1
    # AppReader's reconciliation is later than its pixels/tree. Wait from the
    # actual collection start, so an event during capture is not silently lost.
    assert wait.call_args.args[1]["appChange"]["token"] == "input-epoch"


def test_missing_original_capture_can_receive_window_created_and_deliver_new_form(monkeypatch):
    a, form = window("A"), window("Form")
    before, missing, after = directory(a), directory(), directory(form, focused="Form")
    before["appChange"] = STAMP
    missing["appChange"] = STAMP
    after["appChange"] = {**STAMP, "token": "new-form-epoch"}
    controller, app, state = setup(before)
    controller.reader.read = AsyncMock(
        side_effect=FixedWindowUnconfirmed(
            member_target(state, a),
            directory=missing,
        )
    )
    budget = OperationBudget(clock=lambda: 100)
    monkeypatch.setattr("computer_use.interaction.read.views.changes.current_operation_budget", lambda: budget)

    @asynccontextmanager
    async def lease(target, remaining):
        assert target is None  # App observation does not borrow the vanished Window's input scope.
        yield SimpleNamespace(token="read", target=Binding("session", None, None, None), remaining=remaining)

    controller.port.calls.operation = lease
    controller.port.app_changes = AsyncMock(
        return_value={
            **STAMP,
            "token": "new-form-epoch",
            "reason": "event",
            "events": ["AXWindowCreated"],
        }
    )
    pipeline = InterfaceReadPipeline(controller)
    pipeline.windows.member = AsyncMock(
        return_value=WindowPart(
            member_target(state, form),
            tree=tree(form, "Meeting title"),
        )
    )

    async def recheck(*args, **kwargs):
        adopt(controller, app, after)
        return after

    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", AsyncMock(side_effect=recheck))
    related = RelatedRead(
        member_target(state, a),
        (WindowIdentity.of(a),),
        changes=PostwriteChanges(STAMP),
    )

    result = asyncio.run(pipeline.collect_resolved(app, "tree", False, None, before, None, None, related))

    controller.reader.read.assert_awaited_once()
    controller.port.app_changes.assert_awaited_once()
    assert pipeline.windows.member.await_count == 1
    assert pipeline.windows.member.call_args.args[1]["window"] == "Form"
    assert pipeline.windows.member.call_args.args[2] == "tree"
    assert "Meeting title" in result.text and result.screenshot is None
    coverage = {item["window"]: item for item in observation_data(result)["window_coverage"]}
    assert coverage["Form"]["included"] == ("tree",)
    assert coverage["A"]["captured"] == ()


def test_later_unconfirmed_popup_keeps_its_capture_and_observes_the_current_parent(monkeypatch):
    from dataclasses import replace

    a, popup = window("A"), window("Popup")
    before, later = directory(a, popup), directory(a)
    controller, app, state = setup(before)
    initial = replace(
        parent_result(state, popup, before, later),
        scope_confirmed=False,
        tree=tree(popup, "Captured hour choices"),
        image=pixels(state, popup),
        gaps=(
            ObservationGap("scope", "observation_incomplete", "Captured scope is unconfirmed in the later directory"),
        ),
    )
    controller.reader.read = AsyncMock(return_value=initial)
    pipeline = InterfaceReadPipeline(controller)
    parent = tree(a, "Current parent content")
    pipeline.windows.member = AsyncMock(return_value=WindowPart(member_target(state, a), tree=parent))
    monkeypatch.setattr(
        "computer_use.interaction.read.views.window_collection.refresh", AsyncMock(return_value=later),
    )
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),))

    result = asyncio.run(pipeline.collect_resolved(app, "both", False, None, before, None, None, related))

    assert "Current parent content" in result.text and result.screenshot is not None
    assert "outside current read scope, tree not expanded" in result.text
    assert "scope is unconfirmed" in result.text
    assert initial.tree.interval_ns == (1, 2)
    assert app._context == "A"
    assert state.directory is later
    controller.reader.read.assert_awaited_once()
    pipeline.windows.member.assert_awaited_once()
    assert pipeline.windows.member.call_args.args[1]["window"] == "A"
    assert pipeline.windows.member.call_args.args[2] == "both"
    metadata = observation_data(result)
    coverage = {item["window"]: item for item in metadata["window_coverage"]}
    assert metadata["partial"] and coverage["Popup"]["lifecycle"] == "unknown"
    assert coverage["Popup"]["captured"] == ("tree", "image")
    assert coverage["Popup"]["included"] == ("image",)
    assert coverage["A"]["included"] == ("tree",)
    assert any(source is initial.tree for _, source in metadata["captured_trees"])
    assert "Window 1:" in result.text  # Captured popup receives its own heading, not the parent's.


def test_unchanged_final_tree_does_not_wait_again_after_click_already_observed_a_response(monkeypatch):
    # Two toggles can restore the initial UI exactly. The protected click
    # already received a value change. Its earlier tree is not an undo signal.
    a = window("A")
    before = {**directory(a), "appChange": STAMP}
    controller, app, state = setup(before)
    initial = parent_result(state, a, before, before)
    controller.reader.read = AsyncMock(return_value=initial)
    changes = PostwriteChanges({**STAMP, "token": "before-input"}, initial.tree, response_watched=True)
    wait = AsyncMock(return_value=())
    monkeypatch.setattr(PostwriteChanges, "_wait_after", wait)
    related = RelatedRead(member_target(state, a), (WindowIdentity.of(a),), changes=changes)
    result = asyncio.run(InterfaceReadPipeline(controller).collect_resolved(
        app, "tree", False, None, before, None, None, related, explicit_read=True,
    ))
    assert result.text
    controller.reader.read.assert_awaited_once()
    wait.assert_not_awaited()


def test_destroyed_sheet_does_not_wait_again_for_its_former_contents(monkeypatch):
    parent, sheet = window("A"), {**window("Save", parent="A"), "modal": True}
    before = directory(parent, sheet, focused="Save")
    after = directory(parent, ended=[sheet], focused="A")
    controller, app, state = setup(before)
    initial = parent_result(state, sheet, before, before)
    controller.reader.read = AsyncMock(return_value=initial)
    wait = AsyncMock(side_effect=[("AXUIElementDestroyed",), ()])
    monkeypatch.setattr(PostwriteChanges, "wait", wait)
    pipeline = InterfaceReadPipeline(controller)

    async def member(_ui, item, _view, **_kwargs):
        return WindowPart(member_target(state, item), tree=tree(item, "Document"))

    async def recheck(*args, **kwargs):
        adopt(controller, app, after)
        return after

    pipeline.windows.member = AsyncMock(side_effect=member)
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", recheck)
    related = RelatedRead(
        member_target(state, sheet), tuple(map(WindowIdentity.of, before["surfaces"])),
        context_root=WindowIdentity.of(parent), changes=PostwriteChanges(STAMP, initial.tree),
    )
    observed = asyncio.run(pipeline.collect_resolved(app, "tree", True, None, before, None, None, related))
    assert wait.await_count == 1
    assert "Document" in observed.text


@pytest.mark.parametrize("captured", [False, True])
def test_expired_sheet_without_captured_content_does_not_emit_an_empty_automatic_view(captured):
    from computer_use.interaction.read.views.collection import CollectionPlan
    from computer_use.interaction.read.views.window_parts import CollectedWindowScope, WindowBatch

    parent, sheet = window("A"), {**window("Save", parent="A"), "modal": True}
    latest = directory(parent, ended=[sheet], focused="A")
    _, _, state = setup(latest)
    root, child = map(WindowIdentity.of, (parent, sheet))
    related = RelatedRead(member_target(state, sheet), (root, child), context_root=root)
    required = {key: frozenset({"tree"}) for key in (root, child)}
    plan = CollectionPlan("A", "tree", related, requested=required, order=(root,), explicit_read=True)
    parts = [
        WindowPart(member_target(state, parent), tree=tree(parent, "Document")),
        WindowPart(member_target(state, sheet), tree=tree(sheet, "Save As") if captured else None),
    ]
    scope = CollectedWindowScope(latest, {"A": parent}, "A", None)
    batch = WindowBatch(scope, plan, parts, [], None)
    extra = batch.separate_related({"A": parent})

    assert [item.identity for item in batch.parts] == [root]
    if captured:
        assert extra.parts[0].tree is parts[1].tree
    else:
        assert extra is None
    assert batch.scope.directory["endedWindows"][0]["window"] == "Save"
