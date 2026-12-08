"""Held drags retain their identity across observations without replaying a press."""

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from computer_use.client.computer import computer_for_controller
from computer_use.client.factory import session_controller
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.requests import ObserveDesktop
from computer_use.interaction.global_input import GlobalInput
from computer_use.interaction.requests import ComputerInput
from computer_use.native.contracts import HostPolicy, Intent
from computer_use.native.transport import ConnectionPort
from computer_use.session import events
from computer_use.session.results import action_result

from regression.compatibility.global_input_fixtures import PrimitiveConnection
from regression.compatibility.test_public_sync_sdk import Controller, Transport


class RecordingTransport(Transport):
    session_identity = (0, "recording-session")

    @contextmanager
    def retain_session(self, identity):
        assert identity == self.session_identity
        yield


class Recording(Controller):
    def __init__(self):
        super().__init__()
        self.transport = RecordingTransport()

    async def run(self, request):
        self.actions.append(request)
        if isinstance(request, ObserveDesktop):
            return SimpleNamespace(text="held preview", screenshot=b"preview")
        assert isinstance(request, ComputerInput)
        return {"status": "dispatched", "intent": request.intent.kind}


def test_public_hold_observe_adjust_release_is_synchronous_and_keeps_one_identity():
    controller = Recording()
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((-200, 80), timeout=45)
        gesture.move_to((100, 80))
        assert computer.read(view="image").screenshot == b"preview"
        gesture.move_to((120, 80))
        receipt = gesture.release()
        assert gesture.release() is receipt
        with pytest.raises(ComputerUseError, match="released"):
            gesture.move_to((130, 80))
    inputs = [request for request in controller.actions if isinstance(request, ComputerInput)]
    assert [request.intent.kind for request in inputs] == ["drag_begin", "drag_move", "drag_move", "drag_end"]
    assert all(request.intent.global_input for request in inputs)
    assert len({request.intent.parameters["gestureId"] for request in inputs}) == 1
    assert inputs[0].intent.parameters["timeoutMs"] == 45000
    assert [request.points for request in inputs] == [((-200, 80),), ((100, 80),), ((120, 80),), ()]
    assert isinstance(controller.actions[2], ObserveDesktop)


@pytest.mark.parametrize("timeout", [True, False, 0, 0.5, 61, float("nan"), float("inf"), "30", None])
def test_bad_timeout_never_presses(timeout):
    controller = Recording()
    with computer_for_controller(controller) as computer, pytest.raises(ComputerUseError, match="timeout"):
        computer.begin_drag((20, 30), timeout=timeout)
    assert controller.actions == []


def test_context_releases_on_body_error_and_separate_gestures_get_separate_ids():
    controller = Recording()
    with computer_for_controller(controller) as computer:
        with pytest.raises(ValueError, match="body failed"), computer.begin_drag((20, 30)) as gesture:
            gesture.move_to((40, 30))
            raise ValueError("body failed")
        with computer.begin_drag((20, 30)):
            pass
    assert [r.intent.kind for r in controller.actions] == ["drag_begin", "drag_move", "drag_end", "drag_begin", "drag_end"]
    assert controller.actions[0].intent.parameters["gestureId"] != controller.actions[3].intent.parameters["gestureId"]


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
@pytest.mark.parametrize("kind", ["drag_begin", "drag_move", "drag_end"])
def test_old_driver_refuses_held_drag_before_any_dispatch(tmp_path, platform, kind):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", platform=platform)
    controller = SimpleNamespace(port=ConnectionPort(connection, HostPolicy()), _action_result=action_result)
    request = ComputerInput(Intent(kind, {"gestureId": "one", "timeoutMs": 30000}, True), ((20, 30),))
    with pytest.raises(ComputerUseError) as caught:
        connection.run(GlobalInput(controller).arun(request))
    assert caught.value.code == "unsupported_operation" and caught.value.effect == "none"
    assert connection.requests == []


@pytest.mark.parametrize(("kind", "points"), [
    ("drag_begin", ((20, 30),)), ("drag_move", ((40, 30),)), ("drag_end", ()),
])
def test_held_drag_uses_normal_native_operation_and_coordinates(tmp_path, kind, points):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", held_drag=True)
    controller = SimpleNamespace(port=ConnectionPort(connection, HostPolicy()), _action_result=action_result)
    parameters = {"gestureId": "one"}
    if kind == "drag_begin":
        parameters["timeoutMs"] = 30000
    request = ComputerInput(Intent(kind, parameters, True), points)
    result = connection.run(GlobalInput(controller).arun(request))
    assert result["status"] == "dispatched"
    assert [method for method, _ in connection.requests] == ["begin", "execute", "finish"]
    wire = connection.requests[0][1]
    assert wire["target"] == {"session": "session", "global": True}
    expected = {**parameters, **({"x": points[0][0], "y": points[0][1]} if points else {})}
    assert wire["intent"] == {"kind": kind, "parameters": expected, "globalInput": True}


def test_native_confirmed_duplicate_release_is_successful_without_dispatch(tmp_path):
    connection = PrimitiveConnection(
        tmp_path / "wire.jsonl", held_drag=True, dispatch="notDispatched", confirmation="confirmed",
    )
    controller = SimpleNamespace(port=ConnectionPort(connection, HostPolicy()), _action_result=action_result)
    result = connection.run(GlobalInput(controller).arun(ComputerInput(Intent("drag_end", {"gestureId": "one"}, True))))
    assert result["status"] == "verified"
    assert result["impact"]["attempts"][0]["dispatch"] == "notDispatched"


@pytest.mark.parametrize("delivery", ["handler", "result"])
@pytest.mark.parametrize("error_type", [RuntimeError, asyncio.CancelledError])
def test_started_drag_retires_if_its_handle_cannot_be_delivered(tmp_path, monkeypatch, delivery, error_type):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", held_drag=True)
    controller = session_controller(ConnectionPort(connection, HostPolicy()))

    def fail_delivery(*_args, **_kwargs):
        raise error_type("receipt delivery failed")

    monkeypatch.setattr(events, "_action_handler", fail_delivery if delivery == "handler" else None)
    if delivery == "result":
        monkeypatch.setattr(controller, "_action_result", fail_delivery)
    with computer_for_controller(controller) as computer:
        with pytest.raises(error_type, match="receipt delivery failed") as caught:
            computer.begin_drag((20, 30))
        assert [method for method, _ in connection.requests] == ["begin", "execute", "finish"]
        # Native begin/finish succeeded. Retiring this driver releases the
        # hold whose public handle was never returned.
        assert connection.session_identity is None
        assert caught.value.action_receipt["intent"] == "drag_begin"
        assert caught.value.action_receipt["status"] == "dispatched"


def test_native_admission_refusal_keeps_the_existing_hold_registered(tmp_path, monkeypatch):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", held_drag=True)
    controller = session_controller(ConnectionPort(connection, HostPolicy()))
    monkeypatch.setattr(events, "_action_handler", None)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((20, 30))
        identity = connection.session_identity
        native_begin = controller.port.begin

        async def reject_begin(*_args):
            raise ComputerUseError({
                "code": "invalid_request", "effect": "none", "target": "Computer",
                "detail": "a held drag owns the desktop",
            })

        # Production NativeDragSession rejects a second begin at admission;
        # exercise the public boundary's handling of that no-effect refusal.
        monkeypatch.setattr(controller.port, "begin", reject_begin)
        with pytest.raises(ComputerUseError, match="held drag owns"):
            computer.begin_drag((40, 30))
        assert connection.session_identity == identity
        monkeypatch.setattr(controller.port, "begin", native_begin)
        gesture.release()
    begins = [params for method, params in connection.requests if method == "begin"]
    assert [params["intent"]["kind"] for params in begins] == ["drag_begin", "drag_end"]
    assert begins[0]["intent"]["parameters"]["gestureId"] == begins[1]["intent"]["parameters"]["gestureId"]


@pytest.mark.parametrize("method", ["move_to", "release"])
@pytest.mark.parametrize("replacement", ["none", "connection", "gesture"])
def test_old_gesture_cannot_reconnect_or_use_a_replacement_session(tmp_path, monkeypatch, method, replacement):
    connection = PrimitiveConnection(
        tmp_path / "wire.jsonl", held_drag=True, extra_capabilities=("nativeGlobalInput:click",),
    )
    controller = session_controller(ConnectionPort(connection, HostPolicy()))
    monkeypatch.setattr(events, "_action_handler", None)
    with computer_for_controller(controller) as computer:
        old_gesture = computer.begin_drag((20, 30))
        controller._executor.run(connection.aclose)
        new_gesture = None
        if replacement == "connection":
            computer.click(at=(40, 30))
        elif replacement == "gesture":
            new_gesture = computer.begin_drag((40, 30))
        identity, requests = connection.session_identity, connection.requests
        error = None
        try:
            if method == "move_to":
                old_gesture.move_to((80, 30))
            else:
                old_gesture.release()
        except ComputerUseError as caught:
            error = caught
        assert connection.session_identity == identity, "an old gesture must not start a replacement driver"
        assert connection.requests == requests, "an old gesture must not send input to a replacement session"
        assert error is not None and error.code == "stale_target"
        if new_gesture is not None:
            assert controller._executor._held_drags[id(controller)][1] == new_gesture._gesture_id
            new_gesture.move_to((60, 30))
            new_gesture.release()


def test_confirmed_release_remains_idempotent_after_connection_retirement(tmp_path, monkeypatch):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", held_drag=True)
    controller = session_controller(ConnectionPort(connection, HostPolicy()))
    monkeypatch.setattr(events, "_action_handler", None)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((20, 30))
        receipt = gesture.release()
        controller._executor.run(connection.aclose)
        requests = connection.requests
        assert gesture.release() is receipt
        assert connection.session_identity is None
        assert connection.requests == requests


def test_release_failure_does_not_hide_original_error(monkeypatch):
    controller = Recording()
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((20, 30))

        def fail_release():
            raise RuntimeError("release failed")

        monkeypatch.setattr(gesture, "release", fail_release)
        original = ValueError("original effect")
        with pytest.raises(ValueError) as caught, gesture:
            raise original
        assert caught.value is original
        assert "release failed" in original.__notes__[0]


def test_held_drag_intent_keeps_its_explicit_input_scope():
    assert not Intent("drag_begin", {"gestureId": "one"}).global_input
    assert Intent("drag_begin", {"gestureId": "one"}, global_input=True).global_input


@pytest.mark.parametrize("kinds", [("drag_begin",), ("drag_begin", "drag_move"), ("drag_begin", "drag_end")])
def test_begin_requires_a_complete_gesture_capability_before_press(tmp_path, kinds):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", held_drag=kinds)
    controller = SimpleNamespace(port=ConnectionPort(connection, HostPolicy()), _action_result=action_result)
    request = ComputerInput(Intent("drag_begin", {"gestureId": "one", "timeoutMs": 30000}, True), ((20, 30),))
    with pytest.raises(ComputerUseError) as caught:
        connection.run(GlobalInput(controller).arun(request))
    assert caught.value.code == "unsupported_operation" and caught.value.effect == "none"
    assert connection.requests == []
