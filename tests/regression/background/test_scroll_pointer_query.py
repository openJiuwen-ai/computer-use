# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Wheel hit qualification for an explicitly addressed macOS web viewport."""

import asyncio
from typing import ClassVar

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.model import (
    AttemptView,
    BoundWrite,
    OperationSpec,
    ResolutionFrame,
    ResolutionInput,
    ResolutionMemory,
)
from computer_use.interaction.write.resolution.passes.resolve_scroll import create as resolve_scroll_stage
from computer_use.interaction.write.resolution.scroll import ScrollPointerQuery, ScrollQuery
from computer_use.interaction.write.routes.policy import RouteKey
from computer_use.native.contracts import Binding, Channel, HostPolicy, Intent, ScrollActuator


class ScrollPort:
    platform = "macos"

    def __init__(self, *, supports_anchor=True, supports_ancestor_anchor=True):
        self.capabilities = set()
        if supports_anchor:
            self.capabilities.add("nativeScrollAnchor")
            if supports_ancestor_anchor:
                self.capabilities.add("nativeScrollAncestorAnchor")
        self.queried = []

    # The transparent receiver overlaps the requested region but has its own
    # parent. Both branches lie inside the same native browser scroll area.
    nodes: ClassVar[dict[str, tuple[str, str | None, str | None]]] = {
        "native-scroll": ("AXScrollArea", None, None),
        "native-bar": ("AXScrollBar", None, "native-scroll"),
        "page-down": ("AXButton", "AXIncrementPage", "native-bar"),
        "web": ("AXWebArea", None, "native-scroll"),
        "body": ("AXGroup", None, "web"),
        "outer": ("AXGroup", "AXLandmarkRegion", "body"),
        "outer-content": ("AXGroup", None, "outer"),
        "inner": ("AXGroup", "AXLandmarkRegion", "outer-content"),
        "inner-content": ("AXGroup", None, "inner"),
        "inner-text": ("AXStaticText", None, "inner-content"),
        "outer-text": ("AXStaticText", None, "outer-content"),
        "body-text": ("AXStaticText", None, "body"),
        "inner-input": ("AXTextField", None, "inner"),
        "inner-button": ("AXButton", None, "inner"),
        "button-label": ("AXStaticText", None, "inner-button"),
        "overlay": ("AXGroup", None, "body"),
        "overlay-content": ("AXGroup", None, "overlay"),
    }

    async def query_nodes(self, operation, binding, fields, limit, depth, remaining):
        token = binding.node
        self.queried.append(token)
        role, subrole, parent = self.nodes[token]
        attributes = {"AXRole": role, "AXEnabled": True}
        if token == "native-bar":
            attributes["AXOrientation"] = "AXVerticalOrientation"
        edges = {"AXParent": [parent] if parent else []}
        if token == "native-scroll":
            edges["AXVerticalScrollBar"] = ["native-bar"]
        if token == "native-bar":
            edges["AXChildren"] = ["page-down"]
        if subrole:
            attributes["AXSubrole"] = subrole
        node = {
            "node": token,
            "requestedFields": fields,
            "values": {field: attributes[field] for field in fields if field in attributes},
            "fieldStatus": {field: {"state": "unsupported"} for field in fields if field not in attributes},
            "actions": {"state": "complete", "items": [{"name": "AXPress"}] if token == "page-down" else []},
        }
        return {
            "session": binding.session,
            "surface": binding.surface,
            "platform": self.platform,
            "roots": [token],
            "observed": {"id": "read-" + token},
            "nodes": [node],
            "relations": [
                {
                    "source": token,
                    "property": key,
                    "state": "complete",
                    "certainty": "confirmed",
                    "targets": targets,
                }
                for key, targets in edges.items()
            ],
        }


def resolve(requested, hit=None, *, supports_anchor=True, supports_ancestor_anchor=True):
    binding = Binding("session", "app", "window", "surface", requested)
    port = ScrollPort(supports_anchor=supports_anchor, supports_ancestor_anchor=supports_ancestor_anchor)
    query = ScrollPointerQuery(port, "scroll", binding, lambda: 1.0)
    return asyncio.run(query.resolve(hit))


@pytest.mark.parametrize(("requested", "hit"), [("inner", "overlay-content"), ("outer", "inner-content")])
def test_web_region_wheel_rejects_another_receiver(requested, hit):
    assert resolve(requested, hit) is None


@pytest.mark.parametrize(("hit", "expected_hit"), [(None, "inner"), ("inner-content", "inner-content")])
def test_web_region_wheel_keeps_anchor_and_native_region(hit, expected_hit):
    assert resolve("inner", hit).wire() == {
        "relation": "scrollPointer",
        "node": expected_hit,
        "region": "native-scroll",
        "anchor": "inner",
    }


def test_whole_native_scroll_area_can_use_ordinary_web_content():
    assert resolve("native-scroll", "overlay-content").wire() == {
        "relation": "scrollPointer",
        "node": "overlay-content",
        "region": "native-scroll",
    }


def test_page_button_remains_scoped_to_the_native_viewport():
    port = ScrollPort()

    def page_actuator(node):
        binding = Binding("session", "app", "window", "surface", node)
        query = ScrollQuery(port, "scroll", binding, lambda: 1.0)
        return asyncio.run(query.resolve({"direction": "down", "pages": 1}))

    assert page_actuator("inner") is None
    assert page_actuator("inner-text") is None
    assert "native-bar" not in port.queried and "page-down" not in port.queried
    assert page_actuator("native-scroll").wire() == {
        "relation": "scrollPage",
        "node": "page-down",
        "region": "native-scroll",
        "bar": "native-bar",
    }


@pytest.mark.parametrize("changed_viewport", [False, True])
def test_wheel_after_an_unavailable_page_route_keeps_the_original_viewport(monkeypatch, changed_viewport):
    port = ScrollPort(supports_anchor=False)
    port.capabilities.update(("nativeScroll", "nativeElementScroll"))
    if changed_viewport:
        monkeypatch.setattr(
            port,
            "nodes",
            {
                **port.nodes,
                "inner-text": ("AXStaticText", None, "new-scroll"),
                "new-scroll": ("AXScrollArea", None, None),
            },
        )
    target = Binding("session", "app", "window", "surface", "inner-text")
    requested = Intent("scroll", {"direction": "down", "pages": 1})
    rejected_page = RouteKey(
        target,
        "scroll",
        "native_scroll",
        Channel.OBJECT,
        ScrollActuator("page-down", "native-scroll", "native-bar"),
        None,
    )
    bound = BoundWrite(
        OperationSpec(requested, target, (), HostPolicy(allow_global_input=False)), "scroll", lambda: 700
    )
    frame = ResolutionFrame(
        ResolutionInput(bound, AttemptView(unavailable=frozenset({rejected_page})), ResolutionMemory())
    )
    resolve = resolve_scroll_stage(native=port)
    if changed_viewport:
        with pytest.raises(ComputerUseError, match="original scrolling region"):
            asyncio.run(resolve(frame, None))
    else:
        selected = asyncio.run(resolve(frame, None)).scope["actuator"]
        assert selected.wire() == {"relation": "scrollPointer", "node": "native-scroll", "region": "native-scroll"}
        assert "native-bar" not in port.queried


@pytest.mark.parametrize("requested", ["inner", "native-scroll"])
def test_older_driver_keeps_its_wire_shape_for_a_valid_content_hit(requested):
    assert resolve(requested, "inner-content", supports_anchor=False).wire() == {
        "relation": "scrollPointer",
        "node": "inner-content",
        "region": "native-scroll",
    }


@pytest.mark.parametrize(("hit", "expected_node"), [(None, "inner"), ("inner-content", "inner-content")])
def test_passive_web_text_uses_its_nearest_landmark_as_wheel_anchor(hit, expected_node):
    leaf = Binding("session", "app", "window", "surface", "inner-text")
    query = ScrollPointerQuery(ScrollPort(), "scroll", leaf, lambda: 1.0)
    assert asyncio.run(query.resolve(hit)).wire() == {
        "relation": "scrollPointer",
        "node": expected_node,
        "anchor": "inner",
        "region": "native-scroll",
    }
    assert query.root == leaf
    dependencies = {dependency.node: dependency for dependency in query.basis}
    for token in ("inner-text", "inner-content", "inner"):
        assert "AXRole" in dependencies[token].fields
        assert "AXParent" in dependencies[token].relations
    for group in ("inner-content", "inner"):
        assert "AXSubrole" in dependencies[group].fields


@pytest.mark.parametrize(("requested", "hit"), [("inner-text", "overlay-content"), ("outer-text", "inner-content")])
def test_passive_web_text_rejects_foreign_wheel_receiver(requested, hit):
    assert resolve(requested, hit) is None


@pytest.mark.parametrize("requested", ["body-text", "inner-input", "button-label"])
def test_unanchored_text_and_interactive_form_keep_native_scroll_scope(requested):
    assert resolve(requested).wire() == {
        "relation": "scrollPointer",
        "node": "native-scroll",
        "region": "native-scroll",
    }


def test_exact_anchor_only_driver_does_not_receive_ancestor_anchor():
    assert resolve("inner", "inner-content", supports_ancestor_anchor=False).wire() == {
        "relation": "scrollPointer",
        "node": "inner-content",
        "anchor": "inner",
        "region": "native-scroll",
    }
    assert resolve("inner-text", "inner-content", supports_ancestor_anchor=False).wire() == {
        "relation": "scrollPointer",
        "node": "inner-content",
        "region": "native-scroll",
    }


@pytest.mark.parametrize("expiry", ["inspect", "execute"])
@pytest.mark.parametrize("changed_viewport", [False, True])
def test_public_element_page_scroll_recovers_only_into_the_original_viewport(monkeypatch, expiry, changed_viewport):
    from dataclasses import replace
    from types import SimpleNamespace

    from computer_use.client.computer import App
    from computer_use.interaction.query.instances.scope import adopt
    from computer_use.native.scopes import RunningApplication
    from computer_use.native.transport import encode_target
    from computer_use.session.state import AppState

    from regression.background.test_macos_fixed_image_scope import _scenario

    pipeline, scope, window, _ = _scenario(monkeypatch, observed=True)
    controller, state = pipeline.controller, scope._instance
    ref = controller.interfaces.windows.reference(window.session, state.selector, scope.identity)
    app = object.__new__(App)
    app._controller, app._instance = controller, state
    app._executor = SimpleNamespace(run=lambda call: asyncio.run(call()))
    app._anchor, app._window_title = None, None
    controller.register(
        app,
        {
            "selector": state.selector,
            "_nativeState": AppState(
                state.selector,
                running=RunningApplication(state.selector, "Fixture", window.session),
            ),
        },
    )
    entry = controller.interfaces.windows.resolve(ref, window.session, application=state.selector)
    adopt(controller, app, entry.directory)
    binding = replace(window, node="inner-text")
    state.refs["15"] = {
        "binding": binding,
        "window_identity": entry.identity,
        "source": {"ref": "15"},
        "container": False,
        "scope_kind": "window",
        "text": None,
        "children": None,
    }
    controller.transport._hello["capabilities"].extend(
        ["nativeScroll", "nativeElementScroll", "nativeSelectionBasis", "nativeElementPointer"]
    )
    graph = ScrollPort(supports_anchor=False)
    monkeypatch.setattr(controller.port, "query_nodes", graph.query_nodes)
    target = encode_target(binding)
    inspected, executed = [], []

    def expire():
        if changed_viewport:
            monkeypatch.setattr(
                graph,
                "nodes",
                {
                    **graph.nodes,
                    "inner-text": ("AXStaticText", None, "replacement-viewport"),
                    "replacement-viewport": ("AXScrollArea", None, None),
                },
            )

    async def request(method, params, _budget):
        if method == "begin":
            assert params["target"] == target
            assert params["intent"] == {
                "kind": "scroll",
                "parameters": {"direction": "down", "pages": 1},
                "globalInput": False,
            }
            return {"operation": "one-scroll", "target": target}
        assert params["operation"] == "one-scroll"
        if method == "inspect":
            assert params["target"] == target
            query = params["query"]
            actuator = query["actuator"]
            page = actuator["relation"] == "scrollPage"
            inspected.append(actuator["relation"])
            assert actuator["region"] == "native-scroll"
            unsupported = page and expiry == "inspect"
            if unsupported:
                expire()
            return {
                "kind": "inputContext",
                "binding": target,
                "observed": f"observed-{len(inspected)}",
                "targetLabel": "Original row",
                "nativeRole": "AXStaticText",
                "actionsComplete": True,
                "identity": "yes",
                "withinScope": "yes",
                "enabled": "yes",
                "blockedBy": [],
                "primitives": [
                    {
                        "id": "page" if page else "wheel",
                        "unit": "native_scroll" if page else "pointer_sequence",
                        "channel": "object" if page else "pointer",
                        "supported": "no" if unsupported else "yes",
                        "readiness": "yes",
                        "pending": [],
                        "backgroundPreparation": "no",
                        "globalInput": "no",
                    }
                ],
                "within": [],
                "actuator": actuator,
                "basis": query["basis"],
                "input": {
                    "foregroundSurface": None,
                    "keyboardSurface": None,
                    "focusedNode": None,
                    "focusAncestors": [],
                    "editor": None,
                    "editorOwner": None,
                    "selectionKnown": "unknown",
                    "geometryCurrent": "yes",
                    "windowRoute": "yes",
                    "pointerRoute": "yes",
                },
            }
        if method == "finish":
            return {"cleanup": "complete"}
        assert method == "execute", params
        command = params["command"]
        page = command["kind"] == "native_scroll"
        assert command["target"] == target and command["foreground"] is False
        assert params["step"] == len(executed) + 1
        executed.append(command["kind"])
        if page:
            assert expiry == "execute"
            expire()
        return {
            "target": target,
            "dispatch": "notDispatched" if page else "dispatched",
            "detail": "Auxiliary proxy expired" if page else "Wheel dispatched",
            "preparation": [],
            "confirmation": "notRequested" if page else "unavailable",
            "cleanup": "complete",
            "errorCode": "input_unavailable" if page else None,
            "retryReason": "routeUnavailable" if page else None,
            "context": None,
        }

    monkeypatch.setattr(controller.transport, "request", request)
    element = app.element(15, window=ref)
    if changed_viewport:
        with pytest.raises(ComputerUseError, match="original scrolling region"):
            element.scroll("down")
    else:
        assert element.scroll("down")["status"] == "dispatched"
    assert inspected == (["scrollPage"] if changed_viewport else ["scrollPage", "scrollPointer"])
    assert executed == (
        (["native_scroll"] if expiry == "execute" else []) + ([] if changed_viewport else ["pointer_sequence"])
    )


@pytest.mark.parametrize("platform", ["macos", "linux"])
@pytest.mark.parametrize("actions", [
    {"state": "complete", "items": [{"name": "Copy Link Address"}]}, {"state": "unknown", "items": []},
])
@pytest.mark.parametrize("nested", [False, True])
def test_wheel_uses_the_hit_viewport_independently_of_unrelated_actions(monkeypatch, platform, actions, nested):
    port = ScrollPort()
    port.platform = platform
    mac = platform == "macos"
    roles = {"scroll": "AXScrollArea" if mac else "scroll pane", "row": "AXRow" if mac else "table row"}
    parents = {"row": "nested-scroll" if nested else "scroll", "nested-scroll": "scroll", "scroll": None}

    async def query_nodes(_operation, target, fields, _limit, _depth, _timeout):
        node = target.node
        role = roles["row" if node == "row" else "scroll"]
        values = {"AXRole": role, "AXEnabled": True} if mac else {"role": role, "enabled": True}
        return {
            "session": target.session, "surface": target.surface, "platform": platform, "roots": [node],
            "observed": {"id": node},
            "nodes": [{"node": node, "requestedFields": fields, "values": values, "actions": actions,
                       "fieldStatus": {key: {"state": "unsupported"} for key in fields if key not in values}}],
            "relations": [{"source": node, "property": "AXParent" if mac else "parent", "state": "complete",
                           "certainty": "confirmed", "targets": [parents[node]] if parents[node] else []}],
        }

    monkeypatch.setattr(port, "query_nodes", query_nodes)
    target = Binding("session", "instance", "window", "surface", "scroll")
    query = ScrollPointerQuery(port, "operation", target, lambda: 500)
    selected = asyncio.run(query.resolve("row"))
    if nested:
        assert selected is None
    else:
        assert selected.node == "row" and selected.region == "scroll"
        assert all(not dependency.actions for dependency in query.basis)
