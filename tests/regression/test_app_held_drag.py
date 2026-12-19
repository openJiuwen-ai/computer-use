# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window-directed held input keeps its owner, image coordinates and cleanup route."""

import asyncio
import hashlib
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import App
from computer_use.client.app_drag import AppDragScope
from computer_use.client.computer import computer_for_controller
from computer_use.errors import ComputerUseError
from computer_use.interaction.app_drag import APP_DRAG_CAPABILITIES, AppDragInputPipeline
from computer_use.interaction.global_input import GlobalInput
from computer_use.interaction.requests import AppDragInput, ComputerInput
from computer_use.native.contracts import Binding, HostPolicy, Intent
from computer_use.native.transport import ConnectionPort
from computer_use.protocol.drag import decode_drag_state
from computer_use.protocol.execution import decode_begin, decode_unit_command
from computer_use.session import events, operations
from computer_use.session.results import action_result

from regression.background.test_app_drag_points import canvas, drag_view
from regression.compatibility.global_input_fixtures import PrimitiveConnection
from regression.test_drag_feedback import FeedbackController

__all__ = ["drag_view"]


@pytest.fixture(autouse=True)
def standalone(monkeypatch):
    monkeypatch.setattr(operations, "_guard", None)


@pytest.fixture
def app_hold(monkeypatch):
    class Controller(FeedbackController):
        @staticmethod
        @contextmanager
        def claim(_timeout):
            yield lambda: 30000

        def __init__(self):
            super().__init__()
            self.port = SimpleNamespace(
                connect=AsyncMock(), calls=SimpleNamespace(claim=self.claim),
                capabilities=APP_DRAG_CAPABILITIES | {"nativeHeldDragStateV1"},
            )

        async def run(self, request):
            if isinstance(request, AppDragInput):
                self.actions.append(request)
                return action_result({"status": "dispatched", "target": "App", "intent": request.intent.kind, "detail": "directed input sent"})
            return await super().run(request)

    class Scope:
        window = 7
        binding = Binding("s", "app", "window", "surface")

        def __init__(self, controller, app):
            self.controller, self.app = controller, app

        @staticmethod
        def input_point(point):
            return point

        async def send_input(self, kind, options, points=()):
            params = dict(options)
            if points:
                params.update(x=points[0][0], y=points[0][1])
            return await self.controller.run(AppDragInput(self.app, Intent(kind, params), self.binding))

    async def create(controller, app, start, window):
        assert window in (None, 7)
        return Scope(controller, app), start

    monkeypatch.setattr(AppDragScope, "create", create)
    controller = Controller()
    with computer_for_controller(controller) as computer:
        yield computer, controller, computer.app("Editor")


def app_inputs(controller):
    return [request for request in controller.actions if isinstance(request, AppDragInput)]


def test_app_feedback_defaults_to_original_owner_and_release_stays_directed(app_hold):
    _, controller, app = app_hold
    gesture = app.begin_drag((10, 20), window=7, timeout=45)
    feedback = gesture.move_and_observe((50, 60))
    assert feedback.action.intent == "drag_move"
    assert feedback.observation.screenshot == b"fresh-window-image"
    assert feedback.gesture["state"] == "holding"
    assert controller.actions[-2].owner is app and controller.actions[-2].window == 7
    gesture.move_to((55, 60))
    receipt = gesture.release()
    assert gesture.release() is receipt
    inputs = app_inputs(controller)
    assert [r.intent.kind for r in inputs] == ["drag_begin", "drag_move", "drag_move", "drag_end"]
    assert not any(r.intent.global_input for r in inputs)
    assert inputs[0].intent.parameters["timeoutMs"] == 45000
    assert len({r.intent.parameters["gestureId"] for r in inputs}) == 1


def test_app_feedback_hook_retains_directed_scope_and_original_window(app_hold, monkeypatch):
    _, controller, app = app_hold
    published = []
    monkeypatch.setattr(events, "_drag_result_handler", lambda result, **context: published.append((result, context)))
    gesture = app.begin_drag((10, 20), window=7)
    feedback = gesture.move_and_observe((50, 60))
    assert published == [(feedback, {"scope": "app", "window": 7,
                                    "target_space": "app_window_image_pixels", "error": None})]
    assert all(not r.intent.global_input for r in app_inputs(controller))
    gesture.release()


def test_basic_app_begin_does_not_require_feedback_state_capability(app_hold):
    _, controller, app = app_hold
    controller.port.capabilities = APP_DRAG_CAPABILITIES
    gesture = app.begin_drag((10, 20), window=7)
    gesture.move_to((30, 20))
    gesture.release()
    assert [r.intent.kind for r in app_inputs(controller)] == ["drag_begin", "drag_move", "drag_end"]


def test_app_wrapper_keeps_bound_owner_for_begin_and_feedback(app_hold):
    _, controller, app = app_hold

    class Editor(App):
        pass

    wrapped = Editor.from_app(app)
    gesture = wrapped.begin_drag((10, 20), window=7)
    gesture.move_and_observe((30, 20), app=wrapped)
    gesture.release()
    assert all(r.owner is app for r in app_inputs(controller))


@pytest.mark.parametrize("scope", ["app", "window"])
def test_app_gesture_cannot_observe_another_scope_before_moving(app_hold, scope):
    computer, controller, app = app_hold
    gesture = app.begin_drag((10, 20), window=7)
    options = {"app": computer.app("Other")} if scope == "app" else {"window": 8}
    with pytest.raises(ComputerUseError, match="original"):
        gesture.move_and_observe((30, 20), **options)
    assert [r.intent.kind for r in app_inputs(controller)] == ["drag_begin"]
    gesture.release()


def test_normal_close_pairs_once_before_the_transport_closes(app_hold):
    computer, controller, app = app_hold
    app.begin_drag((10, 20), window=7)
    computer.close()
    computer.close()
    assert [r.intent.kind for r in app_inputs(controller)] == ["drag_begin", "drag_end"]
    assert all(not r.intent.global_input for r in app_inputs(controller))


def test_retained_host_cleanup_releases_app_gesture_through_original_directed_dispatcher(app_hold):
    computer, controller, app = app_hold
    app.begin_drag((10, 20), window=7)
    computer._executor.run(lambda: computer._executor._release_held_drag(controller))
    assert [r.intent.kind for r in app_inputs(controller)] == ["drag_begin", "drag_end"]
    assert all(not r.intent.global_input for r in app_inputs(controller))


@pytest.mark.parametrize("dispatch", ["unknown", "dispatched", "notDispatched"])
def test_windows_release_preserves_first_up_even_at_public_close(app_hold, dispatch):
    computer, controller, app = app_hold
    controller.port.platform = "windows"
    gesture = app.begin_drag((10, 20), window=7)
    previous = controller.run
    releases = []

    async def run(request):
        if isinstance(request, AppDragInput) and request.intent.kind == "drag_end":
            releases.append(request)
            if len(releases) == 1:
                failure = ComputerUseError({
                    "code": "execution_unknown", "target": "App.begin_drag", "detail": "original UP acknowledgment",
                    "effect": "none" if dispatch == "notDispatched" else "possible",
                    "impact": {"attempts": [{"route": "app_drag", "dispatch": dispatch, "cleanup": "failed"}]},
                })
                failure.scope_cleanup = "unknown"
                raise failure
        return await previous(request)

    controller.run = run
    with pytest.raises(ComputerUseError, match="original UP"):
        gesture.release()
    if dispatch == "notDispatched":
        gesture.release()
    else:
        with pytest.raises(ComputerUseError, match="original UP") as repeated:
            gesture.release()
        assert repeated.value.impact["attempts"][0]["dispatch"] == dispatch
        assert repeated.value.scope_cleanup == "unknown"
    computer.close()
    assert len(releases) == (2 if dispatch == "notDispatched" else 1)


def test_missing_app_capability_never_creates_or_sends_hold(app_hold):
    _, controller, app = app_hold
    controller.port.capabilities = {"nativeGlobalInput", "nativeHeldDragStateV1"}
    with pytest.raises(ComputerUseError) as caught:
        app.begin_drag((10, 20))
    assert caught.value.code == "unsupported_operation"
    assert controller.actions == []


@pytest.mark.parametrize("timeout", [True, 0, 61, float("nan"), float("inf"), None])
def test_invalid_timeout_has_no_app_input_or_connection(app_hold, timeout):
    _, controller, app = app_hold
    with pytest.raises(ComputerUseError, match="timeout"):
        app.begin_drag((10, 20), timeout=timeout)
    controller.port.connect.assert_not_awaited()
    assert controller.actions == []


@pytest.fixture
def image_scope(drag_view, monkeypatch):
    app, window = drag_view
    controller = app._controller
    controller.port = SimpleNamespace(calls=SimpleNamespace(retired=False))
    controller.state = lambda _owner: SimpleNamespace(running=None)
    controller.adapters = SimpleNamespace(image_delivery_required=lambda: False)
    app._instance.session = None
    app._instance.delivered_image = replace(app._instance.delivered_image,
        digest=hashlib.sha256(app._instance.delivered_image.png).digest())
    window._image = replace(window._image, digest=hashlib.sha256(window._image.png).digest())

    async def request_scope(_controller, _app, ref):
        assert _controller is controller and _app is app and ref == 7
        return window

    monkeypatch.setattr("computer_use.client.app_drag.request_scope", request_scope)
    scope, target = asyncio.run(AppDragScope.create(controller, app, (5, 6), 7))
    return app, window, scope, target


def test_app_scope_new_image_maps_pixels_without_following_apps_other_current_window(image_scope):
    app, window, scope, start = image_scope
    asyncio.run(scope.send_input("drag_begin", {"gestureId": "one", "timeoutMs": 30000}, (start,)))
    original = app._controller.run.await_args.args[0]
    assert dict(original.intent.parameters) == {"gestureId": "one", "timeoutMs": 30000, "x": 10, "y": 12}
    image = canvas("window", "fresh")
    window._image = replace(image, digest=hashlib.sha256(image.png).digest(),
                            delivered_coordinates=replace(image.delivered_coordinates, delivered_size=(80, 40)))
    # App's ordinary current image is a different window, as it was at begin.
    point = scope.input_point((12, 15))
    asyncio.run(scope.send_input("drag_move", {"gestureId": "one"}, (point,)))
    moved = app._controller.run.await_args.args[0]
    assert moved.target.capture == "fresh" and moved.target.root_window == "window"
    assert (moved.intent.parameters["x"], moved.intent.parameters["y"]) == (12, 15)
    # Cleanup does not need a still-valid image or target node.
    window._image.expired = True
    asyncio.run(scope.send_input("drag_end", {"gestureId": "one"}))
    ended = app._controller.run.await_args.args[0]
    assert ended.target.capture is None and ended.target.node is None
    assert ended.target.root_window == "window"


def test_app_scope_rejects_target_from_other_window_before_input(image_scope):
    app, _, scope, _ = image_scope
    other = app.point((5, 6))
    with pytest.raises(ComputerUseError, match="original window"):
        scope.input_point(other)
    app._controller.run.assert_not_awaited()


@pytest.mark.parametrize("kind", ["drag_begin", "drag_move", "drag_end"])
def test_app_native_path_uses_directed_operation_with_global_permission_disabled(tmp_path, kind):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", global_input=False,
                                     extra_capabilities=(*APP_DRAG_CAPABILITIES, "nativeBoundContracts", "desktopCoordination",
                                                         "nativeUnitReadinessV2", "nativeWindowScope", "nativePointer"))
    port = ConnectionPort(connection, HostPolicy(allow_global_input=False))
    controller = SimpleNamespace(port=port, _action_result=action_result)
    target = Binding("session", "app", "window", "surface", capture=None if kind == "drag_end" else "capture")
    params = {"gestureId": "one"}
    if kind != "drag_end":
        params.update(x=20, y=30)
    if kind == "drag_begin":
        params["timeoutMs"] = 30000
    result = connection.run(AppDragInputPipeline(controller).arun(AppDragInput(None, Intent(kind, params), target)))
    assert result.status == "dispatched"
    assert ("session-wide pressed-button state" in result.detail) == (kind == "drag_begin")
    assert ("tracking may end before release" in result.detail) == (kind == "drag_begin")
    assert result.impact["attempts"][0]["declared_global_input"] == "no"
    assert [method for method, _ in connection.requests] == ["begin", "execute", "finish"]
    begin, execute = connection.requests[:2]
    assert begin[1]["intent"].get("globalInput", False) is False
    assert begin[1]["target"]["rootWindow"] == "window"
    assert execute[1]["command"]["kind"] == "app_drag"
    assert execute[1]["command"]["foreground"] is False


def test_directed_wire_requires_window_scope_and_never_accepts_global_unit_mix():
    target = {"session": "s", "instance": "app", "rootWindow": "w", "surface": "v", "capture": "c", "node": None}
    request = {"mode": "write", "target": target, "intent": {"kind": "drag_begin", "parameters": {}}}
    assert decode_begin(request) == request
    command = {"kind": "app_drag", "primitiveId": "app_drag", "target": target, "foreground": False}
    assert decode_unit_command(command) == command
    for bad_target in ({**target, "instance": None}, {"session": "s", "global": True}):
        with pytest.raises(ValueError):
            decode_unit_command({**command, "target": bad_target})
    with pytest.raises(ValueError):
        decode_begin({**request, "intent": {**request["intent"], "globalInput": True}})


def test_app_begin_rejects_retained_start_outside_requested_window(image_scope):
    app, _, _, _ = image_scope
    other = app.point((5, 6))
    with pytest.raises(ComputerUseError, match="outside the requested window"):
        asyncio.run(AppDragScope.create(app._controller, app, other, 7))
    app._controller.run.assert_not_awaited()


def test_app_move_observation_failure_preserves_directed_effect_without_replaying(app_hold):
    _, controller, app = app_hold
    gesture = app.begin_drag((10, 20), window=7)
    controller.read_failure = RuntimeError("image unavailable")
    with pytest.raises(RuntimeError) as caught:
        gesture.move_and_observe((30, 20))
    assert caught.value.drag_feedback.action.intent == "drag_move"
    assert caught.value.drag_feedback.gesture["state"] == "holding"
    assert [r.intent.kind for r in app_inputs(controller)] == ["drag_begin", "drag_move"]
    gesture.release()


@pytest.mark.parametrize("platform", ["windows", "linux"])
def test_other_platforms_without_directed_capability_fail_before_native_input(tmp_path, platform):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", platform=platform, held_drag=True)
    port = ConnectionPort(connection, HostPolicy())
    controller = SimpleNamespace(port=port, _action_result=action_result)
    request = AppDragInput(None, Intent("drag_begin", {"gestureId": "one", "timeoutMs": 30000}),
                           Binding("session", "app", "window", "surface", capture="capture"))
    with pytest.raises(ComputerUseError) as caught:
        connection.run(AppDragInputPipeline(controller).arun(request))
    assert caught.value.code == "unsupported_operation" and caught.value.effect == "none"
    assert connection.requests == []


def test_takeover_is_a_terminal_directed_drag_without_synthetic_mouse_up():
    from uuid import uuid4

    state = {"gestureId": str(uuid4()), "state": "released", "remainingMs": 0, "timeoutMs": 15000,
             "endReason": "user_takeover", "position": {"x": 10, "y": 3}, "sampledAtUptimeMs": 1234,
             "scope": "app", "releaseDispatch": "notDispatched"}
    assert decode_drag_state(state) == state
    for change in ({"state": "holding"}, {"scope": "global"}, {"releaseDispatch": "dispatched"}):
        with pytest.raises(ValueError):
            decode_drag_state({**state, **change})


def test_native_drag_state_preserves_directed_scope_and_undelivered_release():
    from uuid import uuid4

    state = {"gestureId": str(uuid4()), "state": "released", "remainingMs": 0, "timeoutMs": 30000,
             "endReason": "explicit_release", "position": {"x": 10, "y": 20}, "sampledAtUptimeMs": 1234,
             "scope": "app", "releaseDispatch": "notDispatched"}
    assert decode_drag_state(state) == state
    old = {k: v for k, v in state.items() if k not in ("scope", "releaseDispatch")}
    assert decode_drag_state(old) == old


def test_app_default_window_binds_observed_start_once(image_scope, monkeypatch):
    app, window, _, _ = image_scope
    app._instance.delivered_image = window._image
    app._instance.directory = {"application": "app"}
    app._controller.interfaces.windows.reference = lambda session, application, identity: (
        7 if (session, application, identity.window) == ("s", "app", "window") else None
    )

    async def resolve(_controller, _app, ref):
        assert _controller is app._controller and _app is app
        return app if ref is None else window

    monkeypatch.setattr("computer_use.client.app_drag.request_scope", resolve)
    scope, start = asyncio.run(AppDragScope.create(app._controller, app, (5, 6), None))
    assert scope.window == 7 and scope.owner is window
    app._instance.delivered_image = canvas("other", "other-capture")
    asyncio.run(scope.send_input("drag_move", {"gestureId": "one"}, (scope.input_point((12, 15)),)))
    assert app._controller.run.await_args.args[0].target.root_window == "window"
    assert scope.input_point(start) is start


def test_app_element_locator_keeps_node_without_inventing_image_coordinates(image_scope):
    from computer_use.client.targets import Target

    app, window, scope, _ = image_scope
    binding = Binding("s", "app", "window", "window", node="knob")
    target = Target(app._controller, window, binding, _snapshot={"binding": binding}, _internal=True)
    asyncio.run(scope.send_input("drag_move", {"gestureId": "one"}, (scope.input_point(target),)))
    request = app._controller.run.await_args.args[0]
    assert request.target == binding
    assert dict(request.intent.parameters) == {"gestureId": "one"}


def test_app_held_move_can_use_transparent_pixels_inside_pressed_window(image_scope):
    app, window, scope, _ = image_scope
    image = canvas("window", "transparent", transparent_pixel=(24, 30))
    window._image = replace(image, digest=hashlib.sha256(image.png).digest())
    point = scope.input_point((12, 15))
    asyncio.run(scope.send_input("drag_move", {"gestureId": "one"}, (point,)))
    request = app._controller.run.await_args.args[0]
    assert request.target.capture == "transparent"
    assert (request.intent.parameters["x"], request.intent.parameters["y"]) == (24, 30)
    with pytest.raises(ComputerUseError, match="visible window pixels"):
        asyncio.run(AppDragScope.create(app._controller, app, (12, 15), 7))


@pytest.mark.parametrize("dispatch,confirmation,status", [
    pytest.param("dispatched", "unavailable", "dispatched", id="recipient_alive"),
    pytest.param("notDispatched", "confirmed", "verified", id="recipient_exited"),
])
def test_app_release_preserves_dispatch_effects_and_terminal_state(tmp_path, monkeypatch, dispatch, confirmation, status):
    """Exercise App release through the same synthetic driver as global input."""
    capabilities = (*APP_DRAG_CAPABILITIES, "nativeBoundContracts", "desktopCoordination",
                    "nativeUnitReadinessV2", "nativeWindowScope", "nativeHeldDragStateV1")
    effects = [] if dispatch == "notDispatched" else [{
        "stage": "cleanup", "device": "mouse", "transport": "process",
        "mechanism": "CGEvent.postToPid", "state": "invoked",
    }]
    impact = {"coverage": "complete", "effects": effects, "foregroundChanged": "no",
              "clipboardRestoration": "notUsed", "foregroundRestoration": "notUsed", "omittedEffects": 0}
    gesture_id = "00000000-0000-4000-8000-000000000001"
    terminal = {"scope": "app", "releaseDispatch": dispatch, "state": "released", "remainingMs": 0,
                "timeoutMs": 30000, "endReason": "explicit_release", "position": {"x": 348, "y": 253},
                "sampledAtUptimeMs": 1234}
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", global_input=False,
                                     extra_capabilities=capabilities, dispatch=dispatch, confirmation=confirmation,
                                     impact=impact, drag_state=terminal)
    port = ConnectionPort(connection, HostPolicy(allow_global_input=False))
    execute = port.execute_app_drag
    steps = []

    async def record_step(*args):
        step = await execute(*args)
        steps.append(step)
        return step

    monkeypatch.setattr(port, "execute_app_drag", record_step)
    controller = SimpleNamespace(port=port, _action_result=action_result)
    request = AppDragInput(None, Intent("drag_end", {"gestureId": gesture_id}),
                           Binding("session", "app", "window", "surface"))

    async def release_and_sample():
        result = await AppDragInputPipeline(controller).arun(request)
        return result, await port.drag_state(gesture_id)

    result, state = connection.run(release_and_sample())
    step, = steps
    assert step.confirmation.value == confirmation
    assert step.error_code is None and step.retry_reason is None
    assert result.status == status
    attempt = result.impact["attempts"][0]
    assert attempt["dispatch"] == dispatch and attempt["cleanup"] == "complete"
    assert attempt["route"] == "app_drag" and attempt["declared_global_input"] == "no"
    actual = attempt["actual"]
    assert actual["coverage"] == "complete" and actual["omitted_effects"] == 0
    assert actual["foreground_changed"] == "no"
    assert [dict(effect) for effect in actual["effects"]] == effects
    assert state == {**terminal, "gestureId": gesture_id}
    records = connection.requests
    assert [method for method, _ in records] == ["begin", "execute", "finish", "dragState"]
    begin = decode_begin(records[0][1])
    assert begin["intent"]["kind"] == "drag_end" and not begin["intent"]["globalInput"]
    assert begin["target"]["capture"] is None and begin["target"]["node"] is None
    command = decode_unit_command(records[1][1]["command"])
    assert command["kind"] == "app_drag" and not command["foreground"]
    assert command["target"] == begin["target"]


@pytest.mark.parametrize("directed", [True, False], ids=["app", "computer"])
@pytest.mark.parametrize("dispatch,release,expected", [
    ("notDispatched", "invoked", "possible"),
    ("notDispatched", "possible", "possible"),
    ("notDispatched", "notInvoked", "none"),
    ("notDispatched", None, "none"),
    ("partial", "invoked", "partial"),
])
def test_rejected_move_keeps_the_effect_of_releasing_an_earlier_press(tmp_path, directed, dispatch, release, expected):
    capabilities = (*APP_DRAG_CAPABILITIES, "nativeBoundContracts", "desktopCoordination",
                    "nativeUnitReadinessV2", "nativeWindowScope", "nativePointer")
    effects = [] if release is None else [{
        "stage": "cleanup", "device": "mouse", "transport": "process" if directed else "globalHID",
        "mechanism": "release", "state": release,
    }]
    impact = {"coverage": "complete", "effects": effects, "foregroundChanged": "no",
              "clipboardRestoration": "notUsed", "foregroundRestoration": "notUsed", "omittedEffects": 0}
    connection = PrimitiveConnection(
        tmp_path / "wire.jsonl", dispatch=dispatch, impact=impact, held_drag=not directed,
        global_input=not directed, extra_capabilities=capabilities if directed else (),
    )
    port = ConnectionPort(connection, HostPolicy(allow_global_input=not directed))
    controller = SimpleNamespace(port=port, _action_result=action_result)
    if directed:
        scope = Binding("session", "app", "window", "surface", capture="capture")
        request = AppDragInput(None, Intent("drag_move", {"gestureId": "one", "x": 20, "y": 30}), scope)
        run = AppDragInputPipeline(controller).arun(request)
    else:
        request = ComputerInput(Intent("drag_move", {"gestureId": "one"}, True), ((20, 30),))
        run = GlobalInput(controller).arun(request)
    with pytest.raises(ComputerUseError) as caught:
        connection.run(run)
    assert caught.value.effect == expected
    attempt, = caught.value.impact["attempts"]
    assert attempt["dispatch"] == dispatch
    assert list(attempt["actual"]["effects"]) == effects
    assert [name for name, _ in connection.requests] == ["begin", "execute", "finish"]
