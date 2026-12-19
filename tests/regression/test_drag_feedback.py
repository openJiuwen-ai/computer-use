"""A move's effect survives observation failure; lifecycle comes from its driver."""

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from computer_use.client import computer as computer_module
from computer_use.client.computer import computer_for_controller
from computer_use.client.factory import session_controller
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.requests import ObserveDrag, ObserveUI
from computer_use.interaction.requests import ComputerInput
from computer_use.native.contracts import HostPolicy
from computer_use.native.transport import ConnectionPort
from computer_use.protocol.drag import decode_drag_state, decode_drag_state_request
from computer_use.session import events, operations
from computer_use.session.results import action_result

from regression.compatibility.global_input_fixtures import PrimitiveConnection
from regression.compatibility.test_public_sync_sdk import Controller, Transport


class StateTransport(Transport):
    session_identity = (0, "first-native-session")

    def __init__(self):
        super().__init__()
        self.queries = []
        self.state = {"state": "holding", "remainingMs": 19900, "timeoutMs": 30000, "endReason": None,
                          "position": {"x": 50, "y": 60}, "sampledAtUptimeMs": 1234.5}
        self.failure = None

    @contextmanager
    def retain_session(self, identity):
        if identity != self.session_identity:
            raise local_failure("native session was replaced", "stale_target")
        yield
        if identity != self.session_identity:
            raise local_failure("native session changed during the call", "stale_target")

    async def drag_state(self, gesture_id):
        self.queries.append(gesture_id)
        if self.failure:
            raise self.failure
        return dict(self.state, gestureId=gesture_id)


class FeedbackController(Controller):
    def __init__(self):
        super().__init__()
        self.transport = StateTransport()
        self.read_failure = None
        self.screenshot = b"fresh-window-image"
        self.expire_on_read = False

    async def run(self, request):
        self.actions.append(request)
        if isinstance(request, ObserveDrag):
            return await self.transport.drag_state(request.gesture_id)
        if isinstance(request, ObserveUI):
            if self.read_failure:
                raise self.read_failure
            if self.expire_on_read:
                self.transport.state.update(state="expired", endReason="expired", remainingMs=0)
            return SimpleNamespace(text="new window observation", screenshot=self.screenshot)
        assert isinstance(request, ComputerInput)
        return action_result({"status": "dispatched", "target": "Computer", "intent": request.intent.kind,
                                  "detail": "Input sent once; business result unconfirmed."})


@pytest.fixture(autouse=True)
def standalone_guard(monkeypatch):
    monkeypatch.setattr(operations, "_guard", None)


def inputs(controller):
    return [r.intent.kind for r in controller.actions if isinstance(r, ComputerInput)]


def test_move_and_observe_returns_new_image_and_native_state_without_releasing(capsys):
    controller = FeedbackController()
    with computer_for_controller(controller) as computer:
        app = computer.app("Editor")
        gesture = computer.begin_drag((10, 20))
        state = gesture.status()
        assert state["remainingMs"] == 19900
        assert capsys.readouterr().out.count("19900") == 1
        feedback = gesture.move_and_observe((50, 60), app=app, window=7)
        output = capsys.readouterr().out
        assert "new window observation" in output and "fresh-window-image" not in output
        assert output.count("19900") == 1
        assert feedback.action.intent == "drag_move"
        assert feedback.observation.screenshot == b"fresh-window-image"
        assert feedback.gesture["remainingMs"] == 19900
        assert feedback.observation_error is None
        assert inputs(controller) == ["drag_begin", "drag_move"]
        assert controller.actions[-2].window == 7
        gesture.move_to((55, 60))
        gesture.release()
    assert inputs(controller) == ["drag_begin", "drag_move", "drag_move", "drag_end"]


def test_observation_time_can_consume_hold_and_does_not_report_still_pressed():
    controller = FeedbackController()
    controller.expire_on_read = True
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        feedback = gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert feedback.gesture["state"] == "expired"
        assert feedback.gesture["remainingMs"] == 0
        assert feedback.action.status == "dispatched"
        assert inputs(controller) == ["drag_begin", "drag_move"]
        gesture.release()


@pytest.mark.parametrize("failure", [
    local_failure("capture permission revoked", "permission_required"),
    local_failure("original connection ended", "stale_target"),
    asyncio.CancelledError("host cancelled during capture"),
])
def test_read_failure_preserves_move_and_original_error_without_replay(failure):
    controller = FeedbackController()
    controller.read_failure = failure
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        with pytest.raises(type(failure)) as caught:
            gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert caught.value is failure
        feedback = caught.value.drag_feedback
        assert feedback.action.intent == "drag_move" and feedback.observation is None
        assert feedback.observation_error is failure
        if isinstance(failure, asyncio.CancelledError):
            assert feedback.gesture is None and controller.transport.queries == []
        else:
            assert feedback.gesture["state"] == "holding"
            assert len(controller.transport.queries) == 1
        assert inputs(controller) == ["drag_begin", "drag_move"]
        gesture.release()


def test_state_failure_preserves_the_completed_image_and_move():
    controller = FeedbackController()
    controller.transport.failure = local_failure("state connection lost", "stale_target")
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        with pytest.raises(ComputerUseError) as caught:
            gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        feedback = caught.value.drag_feedback
        assert feedback.action.status == "dispatched"
        assert feedback.observation.screenshot == b"fresh-window-image"
        assert feedback.gesture is None and feedback.gesture_error is caught.value
        assert inputs(controller) == ["drag_begin", "drag_move"]
        gesture.release()


@pytest.mark.parametrize("stage", ["observation", "state"])
@pytest.mark.parametrize("suffix_has_impact", [False, True])
def test_suffix_error_reports_completed_move_effect_and_preserves_both_impacts(monkeypatch, stage, suffix_has_impact):
    controller = FeedbackController()
    failure = local_failure("original read suffix failed", "permission_required", "Editor")
    cause = RuntimeError("original native cause")
    failure.__cause__ = cause
    move_impact = {"global_input_allowed": True, "decisions": (
        {"stage": "move", "address": "bound", "reason": "submitted"},
    ), "attempts": (
        {"route": "drag_move", "dispatch": "dispatched", "cleanup": "complete", "actual": None},
    )}
    suffix_impact = {"global_input_allowed": True, "decisions": (
        {"stage": "read", "address": "bound", "reason": "permission_required"},
    ), "attempts": (
        {"route": "read", "dispatch": "notDispatched", "cleanup": "complete", "actual": None},
    )} if suffix_has_impact else None
    failure.impact = suffix_impact
    if stage == "observation":
        controller.read_failure = failure
    else:
        controller.transport.failure = failure
    original_run = controller.run

    async def with_move_impact(request):
        result = await original_run(request)
        if isinstance(request, ComputerInput) and request.intent.kind == "drag_move":
            return action_result({**result, "impact": move_impact})
        return result

    monkeypatch.setattr(controller, "run", with_move_impact)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        with pytest.raises(ComputerUseError) as caught:
            gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert caught.value is failure and failure.__cause__ is cause
        assert failure.code == "permission_required" and failure.target == "Editor"
        assert failure.effect == "possible" and "Effect: none" not in str(failure)
        assert failure.action_receipt is failure.drag_feedback.action
        assert failure.action_receipt.impact == move_impact
        expected = (*move_impact["attempts"], *((suffix_impact or {}).get("attempts", ())))
        assert failure.impact["attempts"] == expected
        assert failure.impact["decisions"] == (*move_impact["decisions"], *((suffix_impact or {}).get("decisions", ())))
        assert failure.action_receipt.impact["attempts"] == move_impact["attempts"]
        assert inputs(controller) == ["drag_begin", "drag_move"]
        gesture.release()


def test_image_gap_is_explicit_and_does_not_erase_an_executed_move():
    controller = FeedbackController()
    controller.screenshot = None
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        feedback = gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert feedback.observation_error.code == "observation_incomplete"
        assert feedback.action.status == "dispatched"
        assert feedback.gesture["state"] == "holding"
        assert inputs(controller) == ["drag_begin", "drag_move"]
        gesture.release()


def test_status_queries_original_driver_even_after_python_explicit_release():
    controller = FeedbackController()
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        receipt = gesture.release()
        controller.transport.state.update(state="released", endReason="explicit_release", remainingMs=0)
        state = gesture.status()
        assert state["state"] == "released" and state["endReason"] == "explicit_release"
        assert gesture.release() is receipt
        assert inputs(controller) == ["drag_begin", "drag_end"]


def test_status_rejects_replaced_connection_without_querying_or_reconnecting():
    controller = FeedbackController()
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        old = controller.transport
        controller.transport = StateTransport()
        with pytest.raises(ComputerUseError, match="replaced"):
            gesture.status()
        assert old.queries == controller.transport.queries == []
        controller.transport = old
        gesture.release()


@pytest.mark.parametrize("bad_app,bad_window", [(True, None), (False, -1)])
def test_invalid_observation_scope_is_rejected_before_the_move(bad_app, bad_window):
    controller = FeedbackController()
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        app = object() if bad_app else computer.app("Editor")
        with pytest.raises(ComputerUseError):
            gesture.move_and_observe((50, 60), app=app, window=bad_window)
        assert inputs(controller) == ["drag_begin"]
        gesture.release()


def test_old_driver_cannot_invent_a_status_or_send_a_new_input(tmp_path):
    connection = PrimitiveConnection(tmp_path / "wire.jsonl", held_drag=True)
    port = ConnectionPort(connection, HostPolicy())
    with pytest.raises(ComputerUseError) as caught:
        connection.run(port.drag_state(str(uuid4())))
    assert caught.value.code == "unsupported_operation"
    assert connection.requests == []


def test_state_wire_contract_and_query_do_not_accept_invented_lifecycle():
    request = {"gestureId": str(uuid4())}
    assert decode_drag_state_request(request) == request
    held = dict(request, state="holding", remainingMs=0, timeoutMs=30000, endReason=None,
                position={"x": -200.5, "y": 30}, sampledAtUptimeMs=1234.0)
    assert decode_drag_state(held) == held  # Deadline alone cannot claim a mouse-up.
    unknown = dict(request, state="unknown", remainingMs=None, timeoutMs=None, endReason=None,
                   position=None, sampledAtUptimeMs=1234.0)
    assert decode_drag_state(unknown) == unknown
    for invalid in [dict(held, endReason="expired"), dict(unknown, remainingMs=0),
                    dict(held, state="expired"), dict(held, remainingMs=30001),
                    dict(held, remainingMs=True), dict(held, sampledAtUptimeMs=float("nan"))]:
        with pytest.raises(ValueError):
            decode_drag_state(invalid)
    with pytest.raises(ValueError):
        decode_drag_state_request({"gestureId": "not-a-uuid"})


def test_status_reaches_native_port_through_real_session_pipeline(tmp_path, monkeypatch):
    """A public status call must reach the production read route, not a test controller dispatch."""
    connection = PrimitiveConnection(tmp_path / "pipeline-wire.jsonl", held_drag=True)
    port = ConnectionPort(connection, HostPolicy())
    controller = session_controller(port)
    monkeypatch.setattr(events, "_action_handler", None)
    samples = []
    state = {"state": "holding", "remainingMs": 14237, "timeoutMs": 30000,
             "endReason": None, "position": {"x": 20, "y": 30}, "sampledAtUptimeMs": 5321.0}

    async def sample(gesture_id, timeout_ms=2000):
        samples.append((gesture_id, timeout_ms, connection.session_identity))
        return {"gestureId": gesture_id, **state}

    # Stub only the NativePort query: SessionController, SessionPipeline,
    # read-route selection and AgentDispatch all remain the production code.
    monkeypatch.setattr(port, "drag_state", sample)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((20, 30))
        identity = connection.session_identity
        begin_requests = connection.requests
        first = gesture.status()
        assert first["remainingMs"] == 14237
        assert first["state"] == "holding"
        assert connection.requests == begin_requests  # A state query sends no new mouse input.
        gesture.release()
        state.update(state="released", endReason="explicit_release", remainingMs=0)
        end_requests = connection.requests
        last = gesture.status()
        assert last["state"] == "released"
        assert last["gestureId"] == first["gestureId"]
        assert connection.requests == end_requests
        assert [entry[0] for entry in samples] == [first["gestureId"], first["gestureId"]]
        assert all(0 < timeout <= 2000 and session == identity for _, timeout, session in samples)
    assert [params["intent"]["kind"] for method, params in end_requests if method == "begin"] == [
        "drag_begin", "drag_end",
    ]


def test_move_failure_retains_its_existing_action_receipt_and_does_not_replay(monkeypatch):
    controller = FeedbackController()
    receipt = {"status": "dispatched", "intent": "drag_move", "target": "Computer",
               "detail": "Native move dispatched before result delivery failed."}
    failure = ComputerUseError({"code": "observation_incomplete", "effect": "partial",
                               "target": "Computer", "detail": "Move result delivery failed"})
    failure.action_receipt = receipt
    original_run = controller.run

    async def fail_after_move(request):
        if isinstance(request, ComputerInput) and request.intent.kind == "drag_move":
            controller.actions.append(request)
            raise failure
        return await original_run(request)

    monkeypatch.setattr(controller, "run", fail_after_move)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        with pytest.raises(ComputerUseError) as caught:
            gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert caught.value is failure
        assert failure.drag_feedback.action is receipt
        assert failure.action_receipt is receipt
        assert failure.effect == "partial"
        assert failure.drag_feedback.observation is None
        assert failure.drag_feedback.gesture["state"] == "holding"
        assert inputs(controller) == ["drag_begin", "drag_move"]
        assert not any(isinstance(request, ObserveUI) for request in controller.actions)
        assert len(controller.transport.queries) == 1
        gesture.release()
    assert inputs(controller) == ["drag_begin", "drag_move", "drag_end"]


def test_failed_move_recovers_expired_state_without_replaying_or_observing(monkeypatch):
    controller = FeedbackController()
    failure = local_failure("gesture expired before this move", "stale_target")
    original_run = controller.run

    async def expired_move(request):
        if isinstance(request, ComputerInput) and request.intent.kind == "drag_move":
            controller.actions.append(request)
            controller.transport.state.update(state="expired", endReason="expired", remainingMs=0)
            raise failure
        return await original_run(request)

    monkeypatch.setattr(controller, "run", expired_move)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        with pytest.raises(ComputerUseError) as caught:
            gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert caught.value is failure
        assert failure.drag_feedback.gesture["state"] == "expired"
        assert failure.drag_feedback.action is None
        assert failure.effect == "none" and failure.impact is None
        assert failure.drag_feedback.observation is None
        assert len(controller.transport.queries) == 1
        assert inputs(controller) == ["drag_begin", "drag_move"]
        gesture.release()


@pytest.mark.parametrize("replaced", [False, True])
def test_feedback_preserves_original_error_when_state_recovery_is_unavailable(replaced):
    controller = FeedbackController()
    failure = local_failure("capture failed", "observation_incomplete")
    controller.read_failure = failure
    original = controller.transport
    state_failure = local_failure("original state unavailable", "stale_target")
    original.failure = state_failure
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        if replaced:
            controller.transport = StateTransport()
        with pytest.raises(ComputerUseError) as caught:
            gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        feedback = caught.value.drag_feedback
        assert feedback.gesture is None and feedback.gesture_error is not None
        if replaced:
            assert original.queries == controller.transport.queries == []
            assert inputs(controller) == ["drag_begin"]
        else:
            assert caught.value is failure
            assert feedback.observation_error is failure
            assert feedback.gesture_error is state_failure
            assert len(original.queries) == 1
            assert inputs(controller) == ["drag_begin", "drag_move"]
        controller.transport = original
        gesture.release()


def test_state_recovery_is_bounded_and_preserves_the_original_failure(monkeypatch):
    controller = FeedbackController()
    failure = local_failure("capture failed first", "observation_incomplete")
    controller.read_failure = failure
    completed = []

    async def blocked_state(gesture_id):
        controller.transport.queries.append(gesture_id)
        try:
            await asyncio.sleep(10)
        finally:
            completed.append(True)

    monkeypatch.setattr(controller.transport, "drag_state", blocked_state)
    monkeypatch.setattr(computer_module, "_DRAG_STATE_TIMEOUT_SECONDS", 0.02, raising=False)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        with pytest.raises(ComputerUseError) as caught:
            gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert caught.value is failure
        assert isinstance(failure.drag_feedback.gesture_error, TimeoutError)
        assert failure.drag_feedback.action.status == "dispatched"
        assert failure.drag_feedback.gesture is None
        assert completed == [True] and len(controller.transport.queries) == 1
        gesture.release()


def test_feedback_hook_is_opt_in_and_does_not_change_observation_handler_contract(monkeypatch):
    controller = FeedbackController()
    legacy_observations, published = [], []
    monkeypatch.setattr(events, "_observation_handler", legacy_observations.append)
    monkeypatch.setattr(events, "_drag_result_handler", None)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        first = gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert first.gesture["state"] == "holding"
        assert legacy_observations == []
        monkeypatch.setattr(events, "_drag_result_handler", lambda value, **context: published.append((value, context)))
        second = gesture.move_and_observe((55, 60), app=computer.app("Editor"))
        assert published[0][0] is second and published[0][1]["scope"] == "global"
        state = gesture.status()
        assert published[1][0] is state
        assert len(controller.transport.queries) == 3
        assert legacy_observations == []
        gesture.release()


def test_host_callback_failure_retains_original_partial_result(monkeypatch):
    controller = FeedbackController()
    failure = local_failure("ORIGINAL capture failure", "permission_required")
    controller.read_failure = failure

    def unavailable(_result, **_context):
        raise RuntimeError("host output unavailable")

    monkeypatch.setattr(events, "_drag_result_handler", unavailable)
    with computer_for_controller(controller) as computer:
        gesture = computer.begin_drag((10, 20))
        with pytest.raises(ComputerUseError) as caught:
            gesture.move_and_observe((50, 60), app=computer.app("Editor"))
        assert caught.value is failure
        assert failure.drag_feedback.action.intent == "drag_move"
        assert failure.drag_feedback.observation_error is failure
        assert any("presentation failed" in note for note in failure.__notes__)
        assert len(controller.transport.queries) == 1
        gesture.release()


def test_basic_global_begin_does_not_require_feedback_state_capability(tmp_path):
    connection = PrimitiveConnection(tmp_path / "basic-hold.jsonl", held_drag=True)
    with computer_for_controller(session_controller(ConnectionPort(connection, HostPolicy()))) as computer:
        gesture = computer.begin_drag((20, 30))
        gesture.move_to((40, 30))
        gesture.release()
    assert [params["intent"]["kind"] for method, params in connection.requests if method == "begin"] == [
        "drag_begin", "drag_move", "drag_end",
    ]
