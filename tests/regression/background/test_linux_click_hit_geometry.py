# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run the Linux element click and XTEST sequence with a controlled desktop and provider."""

import time
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest


@pytest.fixture
def click(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "os_adapter/linux/src"))
    from computer_use_linux.contracts.protocol import Failure, Request
    from computer_use_linux.control.click.passes.project_click_offers import project_click_offers
    from computer_use_linux.control.click.pipeline import NativeClickPipeline
    from computer_use_linux.control.native_element_pointer import NativeElementPointer
    from computer_use_linux.runtime.native_operation import NativeOperation
    from computer_use_linux.system.x11 import X11

    target = {"session": "s", "surface": "w", "instance": "i", "rootWindow": "w", "capture": None, "node": "A"}
    deadline = time.monotonic() + 4
    ctx = Request(deadline, Event())
    operation = NativeOperation(
        target,
        deadline,
        {"kind": "click", "parameters": {}},
        writable=True,
        click_contract="v3",
        action_intent_offers=True,
    )
    desktop = X11.__new__(X11)
    desktop.can_input = desktop.allow_global_input = True
    desktop.keys, desktop.buttons = set(), set()
    desktop.xlib = SimpleNamespace(MotionNotify=6, ButtonPress=4, ButtonRelease=5)
    desktop.require_idle_input = lambda: None
    desktop.release = lambda **kwargs: None
    desktop.root = SimpleNamespace(get_geometry=lambda: SimpleNamespace(width=1024, height=768))
    desktop.validate = lambda _: SimpleNamespace(
        mapped=True, override_redirect=False, accessible="root", rect=(0, 0, 400, 300)
    )
    state = SimpleNamespace(
        bounds=SimpleNamespace(x=0, y=0, width=100, height=20),
        bounds_error=None,
        provider_overrides={},
        target_exists=True,
        on_read=lambda: None,
        sibling_bounds=None,
        sibling_contains=lambda point: True,
        receiver_at=None,
        showing=True,
        scroll_calls=[],
        selection_calls=[],
        on_scroll=lambda: True,
        after_inspection=lambda: None,
        receipt=None,
        offer=None,
        allow_global_input=True,
        count=1,
        after_release=lambda: None,
        accessible_at=lambda point: "A",
        window_at=lambda point: "w",
        hover=lambda: None,
        point=None,
        events=[],
        sampled=[],
    )

    def require_window_hit(_window, point):
        if state.window_at(point) != "w":
            raise Failure("Window is covered.", "input_unavailable")

    def send(kind, detail, x, y):
        if kind == desktop.xlib.MotionNotify:
            state.point = (x, y)
            state.events.append(("move", state.point))
            state.hover()
        else:
            name = "down" if kind == desktop.xlib.ButtonPress else "up"
            state.events.append(
                (name, state.window_at(state.point), (state.receiver_at or state.accessible_at)(state.point))
            )
            if name == "up":
                state.after_release()

    desktop.require_hit = require_window_hit
    desktop._event = send
    states = SimpleNamespace(contains=lambda s: state.showing if s == 2 else True)
    ax = SimpleNamespace(
        glib=SimpleNamespace(Error=RuntimeError),
        begin=lambda context: context.check(),
        native_key=lambda obj: obj,
        live=lambda obj: None,
        atspi=SimpleNamespace(
            CoordType=SimpleNamespace(SCREEN=0),
            StateType=SimpleNamespace(VISIBLE=1, SHOWING=2),
            Component=SimpleNamespace(scroll_to=lambda *_: True),
            ScrollType=SimpleNamespace(ANYWHERE=6),
            Selection=SimpleNamespace(select_child=lambda *_: True),
        ),
    )
    backend = SimpleNamespace(ax=ax, desktop=desktop)
    store = SimpleNamespace(
        pins=set(), keep=lambda surface, obj: obj, get=lambda node, surface: SimpleNamespace(obj=node)
    )
    element = NativeElementPointer(backend, store, SimpleNamespace(surfaces={"w": "window"}), None)

    def read(*args):
        state.on_read()
        if not state.target_exists:
            raise Failure("The retained object was destroyed.", "stale_target")
        return "A", states, ["Component"], "push button", True

    def provider_call(interface, method, obj, *args):
        override = state.provider_overrides.get((interface, method, obj))
        if override is not None:
            return override(*args)
        if method == "scroll_to":
            state.scroll_calls.append((obj, args))
            return state.on_scroll()
        if method == "get_extents":
            if obj == "A" and state.bounds_error is not None:
                raise state.bounds_error
            return state.bounds if obj == "A" else state.sibling_bounds
        if method == "contains":
            return state.sibling_contains(args[:2])
        if method == "get_parent":
            return "parent"
        if method == "get_index_in_parent":
            return 0
        if method == "get_child_count":
            return 1 if state.sibling_bounds is None else 2
        if method == "get_child_at_index":
            return ("A", "B")[args[0]]
        if method == "get_state_set":
            return states
        if method == "get_interfaces":
            return ["Component"]
        if method == "get_role_name":
            return "panel"
        if method == "get_accessible_at_point":
            if obj == "root":
                state.sampled.append(args[:2])
                return state.accessible_at(args[:2])
            return obj
        raise AssertionError(method)

    element.target.read = read
    element.target.validate_scope = lambda *args: read()[0]
    element.target.call = provider_call

    def run():
        operation.intent["parameters"]["count"] = state.count
        desktop.allow_global_input = state.allow_global_input
        facts = element.inspect(operation, target, (), ctx)
        (primitive,) = project_click_offers(operation, facts)["primitives"]
        state.offer = primitive["click"]
        state.after_inspection()
        if state.offer["admission"] != "ready" and "background" not in state.offer["preparationOptions"]:
            return primitive["click"]["admission"]
        receipt = NativeClickPipeline(None, None, element).run(
            operation,
            {"kind": "pointer_sequence", "primitiveId": primitive["id"], "target": target, "foreground": False},
            ctx,
        )
        from computer_use.protocol.execution import validate_click_receipt

        validate_click_receipt(receipt["click"], target, receipt["dispatch"], receipt["cleanup"])
        state.receipt = receipt
        return receipt["errorCode"]

    return state, run


@pytest.mark.parametrize("cover", ["sibling", "window"])
def test_element_click_finds_visible_target_beside_covered_center(click, cover):
    state, run = click
    if cover == "sibling":
        state.accessible_at = lambda p: "A" if p[0] <= 30 else "B"
    else:
        state.window_at = lambda p: "w" if p[0] <= 30 else "other"
    assert run() is None
    assert state.point[0] <= 30
    assert state.events[1:] == [("down", "w", "A"), ("up", "w", "A")]


def test_element_click_keeps_frozen_pixel_when_hover_resizes_and_changes_center(click):
    state, run = click
    state.hover = lambda: setattr(state.bounds, "width", 120)
    assert run() is None
    assert state.events == [("move", (50, 10)), ("down", "w", "A"), ("up", "w", "A")]
    assert state.sampled[-1] == (50, 10)


@pytest.mark.parametrize("change", ["replace_object", "cover_with_sibling", "cover_with_window", "leave_bounds"])
def test_element_click_checks_original_pixel_after_hover_and_never_retargets(click, change):
    state, run = click

    def hover():
        if change == "replace_object":
            state.target_exists = False
        elif change == "cover_with_sibling":
            state.accessible_at = lambda p: "B" if p == (50, 10) else "A"
        elif change == "cover_with_window":
            state.window_at = lambda p: "other" if p == (50, 10) else "w"
        else:
            state.bounds.x = 100

    state.hover = hover
    assert run() is not None
    assert state.events == [("move", (50, 10))]


def test_fully_covered_element_has_no_ready_click(click):
    state, run = click
    state.accessible_at = lambda p: "B"
    assert run() == "insufficientEvidence"
    assert state.events == []
    assert len(state.sampled) <= 9


@pytest.mark.parametrize("bounds", [None, SimpleNamespace(x=0, y=0, width=0, height=20)])
def test_click_offer_preserves_the_actual_missing_or_invalid_geometry_reason(click, bounds):
    state, run = click
    state.bounds = bounds
    assert run() == "insufficientEvidence"
    expected = "no native bounds" if bounds is None else "invalid pointer bounds"
    assert expected in state.offer["reason"]
    assert "input_unavailable" in state.offer["reason"]
    assert state.events == []


def test_click_offer_preserves_provider_geometry_failure_without_claiming_hit_mismatch(click):
    state, run = click
    state.bounds_error = RuntimeError("AT-SPI bounds query failed")
    assert run() == "insufficientEvidence"
    assert "AT-SPI bounds query failed" in state.offer["reason"]
    assert "provider_error" in state.offer["reason"]
    assert "hit_mismatch" not in state.offer["reason"]
    assert state.events == []


def test_click_offer_distinguishes_a_different_hit_from_missing_geometry(click):
    state, run = click
    state.accessible_at = lambda _point: "B"
    assert run() == "insufficientEvidence"
    assert "hit_mismatch" in state.offer["reason"]
    assert "different accessible object" in state.offer["reason"]
    assert "no native bounds" not in state.offer["reason"]
    assert state.events == []


def selected_branch_scene(state):
    """Selection container whose selected page exposes the content to native hit queries."""
    state.selected_page = "page"
    state.accessible_at = lambda _point: "tabs"
    state.receiver_at = lambda _point: "A"
    overrides = state.provider_overrides
    overrides.update({
        ("Accessible", "get_interfaces", "tabs"): lambda: ["Component", "Selection"],
        ("Component", "get_accessible_at_point", "tabs"): lambda *_: None,
        ("Component", "get_accessible_at_point", "page"): lambda *_: "body",
        ("Component", "get_accessible_at_point", "body"): lambda *_: "A",
        ("Component", "get_accessible_at_point", "A"): lambda *_: None,
        ("Component", "get_extents", "page"): lambda *_: SimpleNamespace(x=-1, y=-1, width=-1, height=-1),
        ("Selection", "get_n_selected_children", "tabs"): lambda: 1,
        ("Selection", "get_selected_child", "tabs"): lambda _index: state.selected_page,
        ("Accessible", "get_child_count", "tabs"): lambda: 1,
        ("Accessible", "get_child_count", "body"): lambda: 1,
    })
    for child, parent in (("A", "body"), ("body", "page"), ("page", "tabs"), ("tabs", "root")):
        overrides["Accessible", "get_parent", child] = lambda parent=parent: parent


def test_selected_branch_resumes_native_hit_without_using_invalid_page_bounds(click):
    state, run = click
    selected_branch_scene(state)
    assert run() is None
    assert state.offer["admission"] == "ready"
    assert state.events == [("move", (50, 10)), ("down", "w", "A"), ("up", "w", "A")]


def unselected_page_scene(state):
    """A retained content target is hidden by a different notebook page."""
    selected_branch_scene(state)
    state.showing = False
    state.selected_page = "other-page"
    state.page_order = ["other-page", "page"]
    state.on_scroll = lambda: False  # Scrolling cannot select a notebook page.

    def select(index):
        state.selection_calls.append(("tabs", index))
        state.selected_page = state.page_order[index]
        state.showing = state.selected_page == "page"
        state.bounds.x = 100
        return True

    state.provider_overrides.update({
        ("Accessible", "get_role_name", "page"): lambda: "page tab",
        ("Accessible", "get_role_name", "tabs"): lambda: "page tab list",
        ("Accessible", "get_child_count", "tabs"): lambda: len(state.page_order),
        ("Accessible", "get_index_in_parent", "page"): lambda: state.page_order.index("page"),
        ("Accessible", "get_child_at_index", "tabs"): lambda index: state.page_order[index],
        ("Selection", "is_child_selected", "tabs"): lambda index: state.page_order[index] == state.selected_page,
        ("Selection", "select_child", "tabs"): select,
    })


def test_hidden_page_is_selected_before_clicking_original_content_at_fresh_geometry(click):
    state, run = click
    unselected_page_scene(state)
    assert run() is None
    assert state.offer["preparationOptions"] == ["background"]
    assert state.selection_calls == [("tabs", 1)]
    assert state.scroll_calls == []
    assert state.events == [("move", (150, 10)), ("down", "w", "A"), ("up", "w", "A")]
    preparation = state.receipt["click"]["preparationEvidence"][0]
    assert preparation["dispatch"] == "dispatched" and preparation["wait"] == "satisfied"
    assert "originalTargetPageProgress=confirmed" in preparation["observations"]


@pytest.mark.parametrize("visible", [True, False])
def test_already_selected_page_does_not_repeat_selection(click, visible):
    state, run = click
    unselected_page_scene(state)
    state.selected_page, state.showing = "page", visible

    def scroll():
        state.showing = True
        return True

    state.on_scroll = scroll
    assert run() is None
    assert state.selection_calls == []
    assert state.scroll_calls == ([] if visible else [("A", (6,))])


@pytest.mark.parametrize("change", ["reordered", "became_visible", "object_removed", "page_replaced"])
def test_hidden_page_preparation_refreshes_binding_and_child_index(click, change):
    state, run = click
    unselected_page_scene(state)

    def change_before_preparation():
        if change == "reordered":
            state.page_order.reverse()
        elif change == "became_visible":
            state.selected_page, state.showing = "page", True
        elif change == "object_removed":
            state.target_exists = False
        else:
            state.provider_overrides["Accessible", "get_child_at_index", "tabs"] = lambda index: "replacement"

    state.after_inspection = change_before_preparation
    outcome = run()
    if change in ("object_removed", "page_replaced"):
        assert outcome is not None and state.events == state.selection_calls == []
    else:
        assert outcome is None
        assert state.selection_calls == ([("tabs", 0)] if change == "reordered" else [])
        assert state.events[-2:] == [("down", "w", "A"), ("up", "w", "A")]


@pytest.mark.parametrize("effect", ["target_destroyed", "lost_reply", "no_selection", "rejected", "covered"])
def test_page_preparation_keeps_partial_effects_and_never_replays_or_clicks_replacement(click, effect):
    state, run = click
    unselected_page_scene(state)

    def select(index):
        state.selection_calls.append(("tabs", index))
        if effect == "rejected":
            return False
        if effect == "no_selection":
            return True
        state.selected_page, state.showing = "page", True
        if effect == "target_destroyed":
            state.target_exists = False
        if effect == "lost_reply":
            raise RuntimeError("Selection reply lost after changing the page")
        if effect == "covered":
            state.provider_overrides["Component", "get_accessible_at_point", "body"] = lambda *_: "B"
        return True

    state.provider_overrides["Selection", "select_child", "tabs"] = select
    assert run() is not None
    assert state.selection_calls == [("tabs", 1)]
    assert state.scroll_calls == ([("A", (6,))] if effect in ("no_selection", "rejected") else [])
    assert state.events == []
    assert state.receipt["dispatch"] == "notDispatched"
    evidence = state.receipt["click"]["preparationEvidence"]
    if state.scroll_calls:
        assert len(evidence) == 2
        assert evidence[1]["dispatch"] == "dispatched" and evidence[1]["continuation"] == "observe"
    preparation = evidence[0]
    assert preparation["dispatch"] == ("unknown" if effect == "lost_reply" else "dispatched")
    assert preparation["effect"] == "contentPossible"
    if effect != "covered":
        assert state.receipt["click"]["continuation"]["kind"] == "observe"


def test_page_selection_can_be_followed_by_original_target_scrolling(click):
    state, run = click
    unselected_page_scene(state)

    def select(index):
        state.selection_calls.append(("tabs", index))
        state.selected_page = "page"
        return True

    def scroll():
        assert state.selected_page == "page"
        state.showing = True
        return True

    state.provider_overrides["Selection", "select_child", "tabs"] = select
    state.on_scroll = scroll
    assert run() is None
    assert state.selection_calls == [("tabs", 1)] and state.scroll_calls == [("A", (6,))]
    assert len([p for p in state.receipt["click"]["preparationEvidence"] if p["effect"] == "contentPossible"]) == 2


@pytest.mark.parametrize("selection", ["rejected", "no_progress", "visible_after_rejection"])
def test_unconfirmed_page_selection_keeps_original_target_scroll_and_click_route(click, selection):
    state, run = click
    unselected_page_scene(state)

    def select(index):
        state.selection_calls.append(("tabs", index))
        if selection == "visible_after_rejection":
            state.selected_page, state.showing = "page", True
            state.bounds.x = 100
        return selection == "no_progress"

    def scroll():
        state.selected_page, state.showing = "page", True
        state.bounds.x = 100
        return True

    state.provider_overrides["Selection", "select_child", "tabs"] = select
    state.on_scroll = scroll
    assert run() is None
    assert state.selection_calls == [("tabs", 1)]
    assert state.scroll_calls == ([] if selection == "visible_after_rejection" else [("A", (6,))])
    assert state.events == [("move", (150, 10)), ("down", "w", "A"), ("up", "w", "A")]
    preparation = state.receipt["click"]["preparationEvidence"]
    assert preparation[0]["dispatch"] == "dispatched"
    assert preparation[0]["effect"] == "contentPossible"
    assert preparation[0]["wait"] == ("exhausted" if selection == "no_progress" else "unavailable")
    assert "originalTargetPageProgress=confirmed" not in preparation[0]["observations"]
    assert "originalTargetViewportProgress=confirmed" in preparation[0]["observations"]
    assert preparation[0]["continuation"] == "withinScope"
    if state.scroll_calls:
        assert preparation[1]["dispatch"] == "dispatched" and preparation[1]["wait"] == "satisfied"


def test_rejected_page_selection_rechecks_original_binding_before_scroll(click):
    state, run = click
    unselected_page_scene(state)

    def select(index):
        state.selection_calls.append(("tabs", index))
        state.target_exists = False
        return False

    state.provider_overrides["Selection", "select_child", "tabs"] = select
    assert run() == "stale_target"
    assert state.selection_calls == [("tabs", 1)]
    assert state.scroll_calls == state.events == []
    preparation = state.receipt["click"]["preparationEvidence"][0]
    assert preparation["dispatch"] == "dispatched" and preparation["continuation"] == "observe"


def test_page_selection_waits_for_layout_before_declining_or_scrolling(click):
    state, run = click
    unselected_page_scene(state)
    state.visible_after = float("inf")

    def select(index):
        state.selection_calls.append(("tabs", index))
        state.selected_page = "page"
        state.visible_after = time.monotonic() + 0.02
        return True

    def read():
        if time.monotonic() >= state.visible_after:
            state.showing = True

    state.on_read = read
    state.provider_overrides["Selection", "select_child", "tabs"] = select
    assert run() is None
    assert state.selection_calls == [("tabs", 1)] and state.scroll_calls == []


def test_nested_pages_are_revealed_outermost_first_without_changing_target(click):
    state, run = click
    unselected_page_scene(state)
    state.outer_selected = False

    def select_outer(index):
        state.selection_calls.append(("outer-tabs", index))
        state.outer_selected = True
        return True

    state.provider_overrides.update({
        ("Accessible", "get_parent", "tabs"): lambda: "outer-page",
        ("Accessible", "get_parent", "outer-page"): lambda: "outer-tabs",
        ("Accessible", "get_parent", "outer-tabs"): lambda: "root",
        ("Accessible", "get_role_name", "outer-page"): lambda: "page tab",
        ("Accessible", "get_role_name", "outer-tabs"): lambda: "page tab list",
        ("Accessible", "get_interfaces", "outer-tabs"): lambda: ["Component", "Selection"],
        ("Accessible", "get_child_at_index", "outer-tabs"): lambda _index: "outer-page",
        ("Selection", "is_child_selected", "outer-tabs"): lambda _index: state.outer_selected,
        ("Selection", "select_child", "outer-tabs"): select_outer,
    })
    assert run() is None
    assert state.selection_calls == [("outer-tabs", 0), ("tabs", 1)] and state.scroll_calls == []
    assert state.events[-2:] == [("down", "w", "A"), ("up", "w", "A")]


@pytest.mark.parametrize("unavailable_at", [2, 3])
def test_page_status_loss_before_selection_still_allows_original_scroll(click, unavailable_at):
    state, run = click
    unselected_page_scene(state)
    queries = 0

    def selected(index):
        nonlocal queries
        queries += 1
        if queries == unavailable_at:
            raise RuntimeError("Selection status temporarily unavailable")
        return state.page_order[index] == state.selected_page

    def scroll():
        state.showing, state.selected_page = True, "page"
        return True

    state.on_scroll = scroll
    state.provider_overrides["Selection", "is_child_selected", "tabs"] = selected
    assert run() is None
    assert state.selection_calls == [] and state.scroll_calls == [("A", (6,))]
    assert state.events[-2:] == [("down", "w", "A"), ("up", "w", "A")]


def test_missing_page_selection_evidence_preserves_existing_scroll_route(click):
    state, run = click
    unselected_page_scene(state)
    state.provider_overrides["Accessible", "get_role_name", "page"] = lambda: "list item"

    def scroll():
        state.showing, state.selected_page = True, "page"
        return True

    state.on_scroll = scroll
    assert run() is None
    assert state.selection_calls == [] and state.scroll_calls == [("A", (6,))]


def test_denied_xtest_permission_does_not_select_hidden_page(click):
    state, run = click
    unselected_page_scene(state)
    state.allow_global_input = False
    assert run() == "permission_required"
    assert state.selection_calls == state.scroll_calls == state.events == []


@pytest.mark.parametrize("change", ["other_page", "body_hits_other_control", "no_selection_interface"])
def test_coarse_hit_does_not_authorize_a_conflicting_or_unconfirmed_branch(click, change):
    state, run = click
    selected_branch_scene(state)
    if change == "other_page":
        state.selected_page = "other-page"
    elif change == "body_hits_other_control":
        state.provider_overrides["Component", "get_accessible_at_point", "body"] = lambda *_: "B"
    else:
        state.provider_overrides["Accessible", "get_interfaces", "tabs"] = lambda: ["Component"]
    assert run() == "insufficientEvidence"
    assert state.events == []


def test_selected_page_change_after_motion_prevents_button_dispatch(click):
    state, run = click
    selected_branch_scene(state)
    state.hover = lambda: setattr(state, "selected_page", "other-page")
    assert run() is not None
    assert state.offer["admission"] == "ready"
    assert state.events == [("move", (50, 10))]


def test_selected_page_change_during_hit_query_does_not_publish_a_ready_offer(click):
    state, run = click
    selected_branch_scene(state)

    def change_page(*_):
        state.selected_page = "other-page"
        return "A"

    state.provider_overrides["Component", "get_accessible_at_point", "body"] = change_page
    assert run() == "insufficientEvidence"
    assert state.selected_page == "other-page"
    assert state.events == []


def test_selected_branch_covered_after_motion_prevents_button_dispatch(click):
    state, run = click
    selected_branch_scene(state)

    def cover():
        state.provider_overrides["Component", "get_accessible_at_point", "body"] = lambda *_: "B"

    state.hover = cover
    assert run() is not None
    assert state.offer["admission"] == "ready"
    assert state.events == [("move", (50, 10))]


def test_selected_branch_does_not_bypass_an_observed_overlapping_sibling(click):
    state, run = click
    selected_branch_scene(state)
    state.sibling_bounds = state.bounds
    state.provider_overrides["Accessible", "get_child_count", "tabs"] = lambda: 2
    state.provider_overrides["Accessible", "get_child_at_index", "tabs"] = lambda index: ("page", "B")[index]
    assert run() == "insufficientEvidence"
    assert state.events == []


def test_reveal_scrolls_original_offscreen_element_once_and_clicks_new_geometry(click):
    state, run = click
    state.showing = False

    def reveal():
        state.showing = True
        state.bounds.x = 100
        return True

    state.on_scroll = reveal
    assert run() is None
    assert state.offer["preparationOptions"] == ["background"]
    assert state.scroll_calls == [("A", (6,))]
    assert state.events == [("move", (150, 10)), ("down", "w", "A"), ("up", "w", "A")]
    preparation = state.receipt["click"]["preparationEvidence"][0]
    assert preparation["kind"] == "pointerPreparation" and preparation["effect"] == "contentPossible"
    assert "originalTargetViewportProgress=confirmed" in preparation["observations"]


@pytest.mark.parametrize("change", ["became_visible", "object_removed"])
def test_offscreen_offer_rechecks_original_object_before_scrolling(click, change):
    state, run = click
    state.showing = False
    state.after_inspection = (
        (lambda: setattr(state, "showing", True))
        if change == "became_visible"
        else (lambda: setattr(state, "target_exists", False))
    )
    outcome = run()
    assert state.offer["preparationOptions"] == ["background"]
    assert state.scroll_calls == []
    if change == "object_removed":
        assert outcome == "stale_target" and state.events == []
    else:
        assert outcome is None and state.events[1:] == [("down", "w", "A"), ("up", "w", "A")]


@pytest.mark.parametrize("after_scroll", ["no_progress", "lost_reply", "covered_by_sibling"])
def test_unconfirmed_reveal_never_becomes_a_click_or_repeated_scroll(click, after_scroll):
    state, run = click
    state.showing = False

    def reveal():
        if after_scroll == "lost_reply":
            raise RuntimeError("Provider reply lost")
        if after_scroll == "covered_by_sibling":
            state.showing = True
            state.accessible_at = lambda _p: "B"
        return True

    state.on_scroll = reveal
    assert run() is not None
    assert state.scroll_calls == [("A", (6,))]
    assert state.events == []
    assert state.receipt["dispatch"] == "notDispatched"
    evidence = state.receipt["click"]["preparationEvidence"][0]
    assert evidence["dispatch"] == ("unknown" if after_scroll == "lost_reply" else "dispatched")
    if after_scroll == "covered_by_sibling":
        assert state.receipt["click"]["continuation"]["kind"] == "reselectWithinScope"
        assert "originalTargetViewportProgress=confirmed" in evidence["observations"]
    else:
        assert state.receipt["click"]["continuation"]["kind"] == "observe"
        assert "originalTargetViewportProgress=confirmed" not in evidence["observations"]


def test_denied_xtest_permission_cannot_scroll_a_background_element(click):
    state, run = click
    state.showing = state.allow_global_input = False
    assert run() == "permission_required"
    assert state.scroll_calls == state.events == []


def test_double_click_does_not_deliver_second_pair_to_new_receiver(click):
    state, run = click
    state.count = 2
    state.after_release = lambda: setattr(state, "accessible_at", lambda p: "B" if p == state.point else "A")
    assert run() is not None
    assert state.events == [("move", (50, 10)), ("down", "w", "A"), ("up", "w", "A")]
    assert state.receipt["dispatch"] == "partial"
    assert state.receipt["click"]["continuation"]["kind"] == "observe"


def test_unavailable_center_hit_preserves_other_verified_pixels(click):
    from computer_use_linux.contracts.protocol import Failure

    state, run = click

    def accessible_at(point):
        if point == (50, 10):
            raise Failure("The child under the center could not be queried.", "observation_incomplete")
        return "A"

    state.accessible_at = accessible_at
    assert run() is None
    assert state.events[1:] == [("down", "w", "A"), ("up", "w", "A")]


@pytest.mark.parametrize("covered_width", [65, 100])
def test_first_reported_hit_does_not_authorize_overlapping_sibling(click, covered_width):
    state, run = click
    state.sibling_bounds = SimpleNamespace(x=100 - covered_width, y=0, width=covered_width, height=20)
    state.receiver_at = lambda p: "B" if p[0] >= state.sibling_bounds.x else "A"
    outcome = run()
    if covered_width == 100:
        assert outcome == "insufficientEvidence" and state.events == []
    else:
        assert outcome is None
        assert state.events[1:] == [("down", "w", "A"), ("up", "w", "A")]


def test_sibling_bounds_do_not_block_a_point_outside_its_native_shape(click):
    state, run = click
    state.sibling_bounds = state.bounds
    state.sibling_contains = lambda point: point != (50, 10)
    assert run() is None
    assert state.events == [("move", (50, 10)), ("down", "w", "A"), ("up", "w", "A")]


def test_missing_shape_does_not_remove_an_observed_competing_area(click):
    state, run = click
    state.sibling_bounds = SimpleNamespace(x=35, y=0, width=65, height=20)

    def unknown_shape(point):
        raise RuntimeError("No provider shape")

    state.sibling_contains = unknown_shape
    state.receiver_at = lambda point: "B" if point[0] >= 35 else "A"
    assert run() is None
    assert state.events[1:] == [("down", "w", "A"), ("up", "w", "A")]
