# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Do not capture a proved system status child while reading its parent window."""

import asyncio
import gzip
import json
import time
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_read_fixtures import scalar, snapshot_from_wire
from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.scope import member_target
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.reader import NativeReader
from computer_use.interaction.read.views.collection import CollectionPlan
from computer_use.interaction.read.views.related import RelatedRead
from computer_use.interaction.read.views.source import WindowSource
from computer_use.interaction.read.views.window_collection import collect_window_batch
from computer_use.interaction.read.views.window_parts import ViewRequest, WindowPart
from computer_use.interaction.read.views.window_reader import WindowReader
from computer_use.native import queries
from computer_use.native.contracts import HostPolicy
from computer_use.native.lifecycle import CallLifecycle
from computer_use.native.queries import remaining_observation_budget_ms
from computer_use.native.transport import ConnectionPort
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observed_lookup import scope_key
from computer_use.session.operations import OperationDeadlineExceeded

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


@pytest.mark.parametrize("case", ["feedback", "explicit", "ordinary", "new", "image", "background", "other_root"])
def test_only_automatic_tree_feedback_can_deprioritize_a_previous_indicator(case):
    from computer_use.interaction.read.views.window_collection import previous_indicators

    parent, child = window("A"), window("C", parent="A")
    snapshot = sharing_snapshot(ordinary=case == "ordinary")
    child["node"] = snapshot.roots[0]
    members = {"A": parent, "C": child}
    directory = {
        "platform": "macos", "session": "session", "application": "application",
        "surfaces": [parent, child], "focusedWindow": "A", "rootDiscoveryComplete": True,
    }
    state = SimpleNamespace(directory=directory, lookup_observations={})
    target = member_target(state, child)
    state.lookup_observations[scope_key(target)] = SimpleNamespace(facts=snapshot)
    if case == "other_root":
        child["node"] = "new-root"
    known = (parent,) if case == "new" else (parent, child)
    related = RelatedRead(member_target(state, parent), tuple(map(WindowIdentity.of, known)))
    view = "both" if case == "image" else "tree"
    request = ViewRequest(view, True, None, related, None, case == "explicit", False)
    plan = CollectionPlan("A", view, related, explicit_read=request.explicit_read)
    with queries.foreground_tree() if case != "background" else nullcontext():
        plan.previous_indicators = previous_indicators(state, request, directory, members)
    plan.update(directory, members)
    assert (WindowIdentity.of(child) in plan.order) == (case != "feedback")
    assert not plan.capture_status
    # A later directory can turn a passive sibling into a real result.
    child["modal"] = True
    plan.update(directory, members)
    assert WindowIdentity.of(child) in plan.order


def scenario(monkeypatch, *, view="both", full=False, ordinary=False, incomplete=False, no_parent_pixels=False,
             visual_only=False, rootless=False, modal=False, focused=None, explicit_child=False,
             stale_probe=False, wrong_session=False, missing_parent=False, transition=None,
             probe_delay=0, probe_error=None, refresh_delay=0, native_requests=None, soft_budget=True,
             probe_wait=None, child_pixel_error=None, probe_transition=None, probe_gap=None, wrong_node=False,
             refresh_error=None, visual_failure=None, child_pixel_budgets=None, features=()):
    a, child = window("A"), window("C", parent="A")
    snapshot = sharing_snapshot(ordinary=ordinary, incomplete=incomplete)
    child.update(node=None if rootless else snapshot.roots[0], modal=modal)
    if missing_parent:
        child.update(parent=None, parentState="unknown")
    source_child = {**child, "node": None, "accessibility": False} if visual_only else child
    if visual_failure is not None:
        source_child = {**source_child, "kind": "window", "modal": None, "node": None, "accessibility": False}
    catalog = {"kind": "surfaces", "platform": "macos", "session": "session", "application": "application",
                   "observed": {"id": "directory", "startedAt": 1, "completedAt": 2}, "surfaces": [a, source_child],
                   "focusedWindow": focused, "rootDiscoveryComplete": visual_failure is None,
                   "stopReasons": [], "endedWindows": [],
                   "provider": {"status": "notRequested", "attribute": None, "writeStatus": None}}
    state = SimpleNamespace(directory=catalog, members={w["window"]: w for w in catalog["surfaces"]}, anchor=None)
    ui = SimpleNamespace(_instance=state, _anchor="C" if explicit_child else "A", _strict_window=False)
    port = SimpleNamespace(connection=SimpleNamespace(session_identity=(1, "session")))
    port.calls = CallLifecycle(port)
    capabilities = ("nativeDirectory", "nativeOptionalObservationBudgetV1") if soft_budget else ("nativeDirectory",)
    capabilities += features
    if native_requests is not None:
        async def native_request(method, params, options, **_):
            native_requests.append((method, params, options))
            if method == "begin":
                return {"operation": "probe", "target": params["target"]}
            if method == "inspect":
                if params["query"]["kind"] == "surfaces":
                    await asyncio.sleep(.06)
                    return {**catalog, "surfaces": [a, child]}
                await asyncio.sleep(params.get("observationBudgetMs", 0) / 1000)
                raise ComputerUseError({"code": "observation_incomplete", "effect": "none", "target": "read",
                                        "detail": "optional observation budget exhausted; retain the window's pixels"})
            assert method == "finish"
            return {"cleanup": "complete"}

        connection = SimpleNamespace(
            protocol_version=6, session="session", session_identity=(1, "session"), platform="macos",
            capabilities=capabilities, request=native_request,
        )
        port = ConnectionPort(connection, HostPolicy())
    controller = SimpleNamespace(port=port,
                                 transport=SimpleNamespace(session="session", capabilities=capabilities))
    controller.reader = SimpleNamespace(reader=NativeReader(port))
    calls, remembered = [], []

    def image(item):
        return SimpleNamespace(target=replace(member_target(state, item), node=None, capture="pixels:" + item["window"]),
                               scope_changed=transition is not None)

    async def delayed_query(delay):
        with port.calls.claim(30000) as remaining:
            assert remaining() > 29000  # optional work must not shorten the operation's hard deadline
            wait = probe_wait or asyncio.sleep
            await wait(min(delay, remaining_observation_budget_ms() / 1000 + .002))
            remaining_observation_budget_ms()

    async def member(owner, item, requested, **kwargs):
        calls.append((item["window"], requested, kwargs))
        if item["window"] == "A":
            return WindowPart(member_target(state, a), image=None if no_parent_pixels else image(a))
        target = member_target(state, item)
        if kwargs.get("max_nodes") == 8:
            if probe_transition == "retired":
                port.calls.retired = True
            elif probe_transition == "generation":
                port.connection.session_identity = (2, "session")
            elif probe_transition == "session":
                controller.transport.session = "replacement"
            if native_requests is not None:
                return await WindowReader(controller).member(owner, item, requested, **kwargs)
            if probe_error is not None:
                raise probe_error
            if probe_delay:
                await delayed_query(probe_delay)
            if stale_probe:
                target = replace(target, instance="old-instance")
            if wrong_session:
                target = replace(target, session="old-session")
            if wrong_node:
                target = replace(target, node="old:node")
            return WindowPart(target, tree=snapshot, gaps=(probe_gap,) if probe_gap else ())
        if requested != "tree":
            if child_pixel_budgets is not None:
                with port.calls.claim(30000) as remaining:
                    child_pixel_budgets.append(remaining())
            if child_pixel_error is not None:
                raise child_pixel_error
        return WindowPart(target, tree=snapshot if requested != "image" else None,
                          image=image(item) if requested != "tree" else None)

    async def refresh(*args, **kwargs):
        if probe_transition == "refresh_generation":
            port.connection.session_identity = (2, "session")
        elif probe_transition == "refresh_session":
            controller.transport.session = "replacement"
        if refresh_error is not None:
            raise refresh_error
        if native_requests is not None:
            async with port.calls.open(member_target(state, a), 30000) as lease:
                await port.directory(lease.token, lease.target, {"kind": "surfaces", "application": "application"},
                                     lease.remaining())
        if refresh_delay:
            await delayed_query(refresh_delay)
        upgraded = (
            catalog if visual_failure == "unavailable"
            else {**catalog, "surfaces": [a, child], "rootDiscoveryComplete": True}
        )
        if transition == "modal":
            child["modal"] = True
        elif transition == "focused":
            upgraded["focusedWindow"] = "C"
        elif transition == "parent":
            child.update(parent=None, parentState="unknown", content={"kind": "popup", "host": "A"})
        elif transition == "root":
            child["node"] = "new:root"
        state.directory, state.members = upgraded, {w["window"]: w for w in upgraded["surfaces"]}
        return upgraded

    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.remember",
                        lambda _c, _u, part: remembered.append(part))
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    reader = SimpleNamespace(controller=controller, member=AsyncMock(side_effect=member))
    request = ViewRequest(view, full, None, None, None, True, True)
    batch = asyncio.run(collect_window_batch(reader, ui, request, catalog, None, WindowSource, started=time.monotonic()))
    assert remaining_observation_budget_ms() is None
    return batch, calls, remembered, child


@pytest.mark.parametrize(("visual_failure", "ordinary", "expected"), [
    ("recovers", False, [("A", "image"), ("C", "tree")]),
    ("recovers", True, [("A", "image"), ("C", "tree"), ("C", "image")]),
    ("unavailable", True, [("A", "image"), ("C", "image")]),
])
def test_incomplete_visual_catalogue_keeps_captured_parent(monkeypatch, visual_failure, ordinary, expected):
    batch, calls, _, child = scenario(monkeypatch, view="image", visual_failure=visual_failure, ordinary=ordinary)
    assert [call[:2] for call in calls] == expected
    assert batch.parts[0].image is not None
    companion = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert (companion.image is not None) is ordinary
    assert (companion.capture_status is not None) is (not ordinary)


@pytest.mark.parametrize("show_image", [True, False])
def test_missing_ax_child_gets_one_bounded_pixel_read(monkeypatch, show_image):
    remaining = []
    error = None if show_image else TimeoutError("child image ran out of observation time")
    batch, calls, _, child = scenario(
        monkeypatch, view="image", visual_failure="unavailable", ordinary=True,
        child_pixel_error=error, child_pixel_budgets=remaining,
    )
    assert [call[:2] for call in calls] == [("A", "image"), ("C", "image")]
    (budget,) = remaining
    assert 0 < budget <= 600
    assert batch.parts[0].image is not None
    companion = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert (companion.image is not None) is show_image
    if not show_image:
        (gap,) = companion.gaps
        assert gap.component == "image" and gap.code == "observation_incomplete"
        assert "child image ran out of observation time" in gap.detail


def test_incomplete_visual_catalogue_retains_explicit_child_pixels(monkeypatch):
    batch, calls, _, child = scenario(monkeypatch, view="image", visual_failure="unavailable", explicit_child=True)
    assert [call[:2] for call in calls] == [("C", "image")]
    assert batch.parts[0].identity == WindowIdentity.of(child)
    assert batch.parts[0].image is not None


def test_exhausted_optional_child_never_starts_its_blocking_pixel_capture(monkeypatch):
    error = ComputerUseError({"code": "observation_incomplete", "effect": "none", "target": "read",
                              "detail": "optional observation budget exhausted; retain the window's pixels"})
    batch, calls, _, child = scenario(
        monkeypatch, probe_error=error,
        child_pixel_error=AssertionError("optional child pixel capture would block"),
    )
    captured = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert batch.parts[0].image is not None
    assert captured.image is None and captured.capture_status is None
    assert any(gap.component == "image" and gap.code == "observation_incomplete" for gap in captured.gaps)
    assert not any(key == "C" and view != "tree" for key, view, _ in calls)
    batch.plan.update(batch.scope.directory, batch.scope.members)
    assert batch.plan.next() is None
    coverage = {row["window"]: row for row in batch.plan.coverage(batch.scope.directory, batch.parts)}
    assert "image" in coverage["C"]["missing"] and "image" not in coverage["C"]["attempted"]


@pytest.mark.parametrize("transition", ["retired", "generation", "session"])
@pytest.mark.parametrize("failed_probe", [False, True])
def test_optional_probe_does_not_hide_lost_native_generation(monkeypatch, transition, failed_probe):
    error = ComputerUseError({"code": "observation_incomplete", "effect": "none", "target": "read",
                              "detail": "optional observation budget exhausted; retain the window's pixels"})
    with pytest.raises(ComputerUseError):
        scenario(monkeypatch, probe_transition=transition, probe_error=error if failed_probe else None)


@pytest.mark.parametrize("transition", ["refresh_generation", "refresh_session"])
def test_optional_root_enrichment_does_not_hide_session_changes(monkeypatch, transition):
    with pytest.raises(ComputerUseError, match="Native session changed"):
        scenario(monkeypatch, view="image", visual_only=True, probe_transition=transition)


@pytest.mark.parametrize("failure", ["permission_required", "connection", "unknown_cleanup", "possible_effect",
                                      "operation_deadline"])
def test_optional_probe_preserves_global_failures_and_hard_timeouts(monkeypatch, failure):
    if failure == "operation_deadline":
        error = OperationDeadlineExceeded("SDK operation deadline exhausted")
    else:
        error = ComputerUseError({
            "code": failure if failure in ("permission_required", "connection") else "observation_incomplete",
            "effect": "possible" if failure == "possible_effect" else "none", "target": "read",
            "detail": "optional observation budget exhausted; retain the window's pixels",
        })
        if failure == "unknown_cleanup":
            error.scope_cleanup = "unknown"
    with pytest.raises(type(error)):
        scenario(monkeypatch, probe_error=error)


@pytest.mark.parametrize("phase", ["probe", "refresh"])
def test_local_probe_timeout_keeps_parent_and_ordinary_child_pixels(monkeypatch, phase):
    error = TimeoutError("local observation component timed out")
    options = {"probe_error": error} if phase == "probe" else {"visual_only": True, "refresh_error": error}
    batch, calls, _, child = scenario(monkeypatch, view="image", ordinary=True, **options)
    captured = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert batch.parts[0].image is not None
    assert captured.image is not None and captured.capture_status is None
    assert not any(gap.component == "image" for gap in captured.gaps)
    assert [(key, view) for key, view, _ in calls].count(("C", "image")) == 1


@pytest.mark.parametrize("transition", ["retired", "generation", "session", "refresh_generation", "refresh_session"])
def test_probe_timeout_does_not_start_pixels_after_native_session_loss(monkeypatch, transition):
    error = TimeoutError("native request timed out")
    options = ({"visual_only": True, "refresh_error": error}
               if transition.startswith("refresh_") else {"probe_error": error})
    with pytest.raises(TimeoutError) as caught:
        scenario(monkeypatch, view="image", probe_transition=transition, **options,
                 child_pixel_error=AssertionError("must not capture after native session loss"))
    assert caught.value is error


@pytest.mark.parametrize("phase", ["probe", "refresh"])
def test_probe_cancellation_does_not_fall_back_to_pixels(monkeypatch, phase):
    error = asyncio.CancelledError("host cancelled observation")
    options = {"probe_error": error} if phase == "probe" else {"visual_only": True, "refresh_error": error}
    with pytest.raises(asyncio.CancelledError) as caught:
        scenario(monkeypatch, view="image", **options,
                 child_pixel_error=AssertionError("must not capture after cancellation"))
    assert caught.value is error


@pytest.mark.parametrize("mismatch", ["stale_probe", "wrong_session", "wrong_node"])
def test_budget_gap_from_another_probe_identity_does_not_defer_current_pixels(monkeypatch, mismatch):
    gap = ObservationGap("tree", "observation_incomplete",
                         "optional observation budget exhausted; retain the window's pixels")
    batch, calls, _, child = scenario(monkeypatch, ordinary=True, probe_gap=gap, **{mismatch: True})
    assert next(part for part in batch.parts if part.identity == WindowIdentity.of(child)).image is not None
    assert calls[-1][0:2] == ("C", "both")


@pytest.mark.parametrize("detail", ["node limit reached", "depth limit reached", "AX content unavailable"])
def test_non_time_collection_gaps_keep_normal_business_pixels(monkeypatch, detail):
    gap = ObservationGap("tree", "observation_incomplete", detail)
    batch, calls, _, child = scenario(monkeypatch, ordinary=True, incomplete=True, probe_gap=gap)
    assert next(part for part in batch.parts if part.identity == WindowIdentity.of(child)).image is not None
    assert calls[-1][0:2] == ("C", "both")


@pytest.mark.parametrize("transition", ["modal", "focused", "parent"])
def test_changed_deferred_child_context_restores_current_pixels(monkeypatch, transition):
    error = ComputerUseError({"code": "observation_incomplete", "effect": "none", "target": "read",
                              "detail": "optional observation budget exhausted; retain the window's pixels"})
    batch, calls, _, child = scenario(monkeypatch, probe_error=error, transition=transition)
    captured = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert captured.image is not None and captured.capture_status is None
    assert not any(gap.component == "image" for gap in captured.gaps)
    assert calls[-1][0:2] == ("C", "both")


def test_deferred_window_number_does_not_reuse_an_old_lifetime(monkeypatch):
    error = ComputerUseError({"code": "observation_incomplete", "effect": "none", "target": "read",
                              "detail": "optional observation budget exhausted; retain the window's pixels"})
    batch, _, _, child = scenario(monkeypatch, probe_error=error)
    replacement = {**child, "instance": "replacement", "surface": "replacement-surface"}
    directory = {**batch.scope.directory, "surfaces": [batch.scope.members["A"], replacement]}
    batch.plan.update(directory, {"A": batch.scope.members["A"], "C": replacement})
    identity, view, _ = batch.plan.next()
    assert identity == WindowIdentity.of(replacement) and view == "both"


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
    rows = batch.plan.coverage(batch.scope.directory, batch.parts, included_images=("A",), included_trees=(identity,))
    coverage = {row["window"]: row for row in rows}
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


@pytest.mark.parametrize("transition", ["modal", "focused", "parent", "root"])
def test_changed_companion_context_restores_current_window_pixels(monkeypatch, transition):
    batch, calls, _, child = scenario(monkeypatch, transition=transition)
    captured = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert captured.image is not None
    assert captured.capture_status is None
    assert calls[-1][0:2] == ("C", "both")
    assert "image" in batch.plan.requested[WindowIdentity.of(child)]


@pytest.mark.parametrize("rootless_refresh", [False, True])
def test_optional_classification_has_short_budget_and_keeps_parent_pixels(monkeypatch, rootless_refresh):
    clock = SimpleNamespace(now=0.0)
    waits = []
    # Replace only the soft-budget module's clock. Event-loop scheduling and
    # the ordinary operation deadline continue using the real monotonic clock.
    monkeypatch.setattr(queries, "time", SimpleNamespace(monotonic=lambda: clock.now))

    async def advance_probe_clock(delay):
        waits.append(delay)
        assert remaining_observation_budget_ms() == 100
        clock.now = .090
        assert 0 < remaining_observation_budget_ms() <= 11
        clock.now = delay
        with pytest.raises(TimeoutError, match="Optional observation collection budget exhausted"):
            remaining_observation_budget_ms()
        # delayed_query checks the soft budget again; this must not turn
        # optional classification into a new child pixel request.

    batch, calls, _, child = scenario(
        monkeypatch, view="image", ordinary=True, visual_only=rootless_refresh,
        probe_delay=0 if rootless_refresh else .160, refresh_delay=.160 if rootless_refresh else 0,
        probe_wait=advance_probe_clock,
        child_pixel_error=AssertionError("optional child pixel capture would block"),
    )
    assert waits == pytest.approx([.102])
    captured = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert batch.parts[0].image is not None and captured.image is None and captured.capture_status is None
    assert any(gap.component == "image" and gap.code == "observation_incomplete" for gap in captured.gaps)
    assert not any(key == "C" and view == "image" for key, view, _ in calls)


def test_optional_classification_preserves_user_cancellation(monkeypatch):
    with pytest.raises(asyncio.CancelledError, match="user cancelled"):
        scenario(monkeypatch, view="image", probe_error=asyncio.CancelledError("user cancelled"))


def test_optional_probe_budget_reaches_native_query_and_finishes_its_lease(monkeypatch):
    native_requests = []
    batch, _, _, child = scenario(monkeypatch, view="image", native_requests=native_requests,
                                  child_pixel_error=AssertionError("optional child pixel capture would block"))
    assert [method for method, _, _ in native_requests] == ["begin", "inspect", "finish"]
    begin, query, finish = native_requests
    assert 0 < query[1]["observationBudgetMs"] <= 100
    assert 1000 < query[2]["timeoutMs"] <= begin[2]["timeoutMs"]
    assert query[1]["query"]["kind"] == "nodes"
    assert finish[2]["timeoutMs"] == 1000  # cleanup retains its ordinary independent grace
    captured = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert batch.parts[0].image is not None and captured.image is None and captured.capture_status is None
    assert any(gap.component == "image" for gap in captured.gaps)


def test_optional_directory_and_nodes_share_soft_budget_without_shortening_rpc(monkeypatch):
    requests = []
    batch, _, _, child = scenario(monkeypatch, view="image", visual_only=True, native_requests=requests,
                                  child_pixel_error=AssertionError("optional child pixel capture would block"))
    reads = [(params, options) for method, params, options in requests if method == "inspect"]
    assert [params["query"]["kind"] for params, _ in reads] == ["surfaces", "nodes"]
    assert 0 < reads[1][0]["observationBudgetMs"] < reads[0][0]["observationBudgetMs"] - 30
    assert all(options["timeoutMs"] > 1000 for _, options in reads)
    assert next(part for part in batch.parts if part.identity == WindowIdentity.of(child)).image is None
    assert batch.parts[0].image is not None


@pytest.mark.parametrize("ordinary", [False, True])
def test_older_driver_keeps_its_existing_classification_and_pixel_capabilities(monkeypatch, ordinary):
    batch, calls, _, child = scenario(monkeypatch, view="image", soft_budget=False, ordinary=ordinary)
    expected = [("A", "image"), ("C", "tree")] + ([("C", "image")] if ordinary else [])
    assert [(key, view) for key, view, _ in calls] == expected
    captured = next(part for part in batch.parts if part.identity == WindowIdentity.of(child))
    assert (captured.image is not None) is ordinary


def test_older_driver_receives_no_optional_budget_field_or_short_hard_deadline(monkeypatch):
    requests = []
    batch, _, _, child = scenario(monkeypatch, view="image", soft_budget=False, native_requests=requests)
    assert all("observationBudgetMs" not in params for _, params, _ in requests)
    assert all(options["timeoutMs"] > 1000 for method, _, options in requests if method != "finish")
    assert next(part for part in batch.parts if part.identity == WindowIdentity.of(child)).image is None


@pytest.mark.parametrize("full", [False, True])
def test_foreground_indicator_carries_the_relations_needed_for_name_lookup(monkeypatch, full):
    requests = []
    features = ("nativeFollowRelations", "nativeForegroundTreeV1", "nativeFocusedReadV1", "nativeQueryActionProfile")
    with queries.foreground_tree():
        scenario(monkeypatch, view="both", full=full, native_requests=requests, features=features)
        assert queries.reading_foreground_tree.get()
    query, = [params["query"] for method, params, _ in requests if method == "inspect"]
    # A child sharing control without these relations forces a live search
    # across the entire parent window even for a name in the delivered tree.
    assert {"AXVisibleRows", "AXVisibleCells", "AXRows"} <= set(query.get("followRelations", ()))
    assert "AXIdentifier" in query["fields"]
    assert not query.get("visibleOnly")
    assert query.get("actionDetail") != "none"


def test_foreground_image_probe_keeps_evidence_to_distinguish_an_indicator_from_a_regular_dialog(monkeypatch):
    from computer_use.interaction.read.views.capture_companions import SHARING_CONTROL_FIELDS
    from computer_use.native.queries import foreground_tree

    with foreground_tree():
        batch, calls, _, child = scenario(monkeypatch, view="image", full=True)
    assert calls[-1][2]["fields"] == list(SHARING_CONTROL_FIELDS)
    assert next(part for part in batch.parts if part.identity == WindowIdentity.of(child)).capture_status


@pytest.mark.parametrize("ordinary", [True, False])
def test_foreground_unconfirmed_probe_can_recover_before_the_app_changes(monkeypatch, ordinary):
    from computer_use.interaction.read.acquisition.facts import tree_cache
    from computer_use.interaction.read.acquisition.facts.model import CollectedFacts

    key = tree_cache.CacheKey(
        "session", "unchanged", 1, "instance:C", "C", "surface:C", sharing_snapshot().roots[0], (), 8, 2, "window", "",
    )
    other = key._replace(surface="surface:A")
    try:
        for entry in (key, other):
            tree_cache.store(entry, CollectedFacts(profile="first", reply="capture"))
        with queries.foreground_tree():
            _, calls, _, _ = scenario(monkeypatch, view="both", full=True, ordinary=ordinary)
        assert (tree_cache.lookup(key, "next") is None) == ordinary
        assert tree_cache.lookup(other, "next") is not None
        assert any(window == "C" and view != "tree" for window, view, _ in calls) == ordinary
    finally:
        tree_cache.clear()
