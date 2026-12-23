# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Host-owned cancellation, receipts and input with no model or session dependency."""

from dataclasses import replace
from threading import Event, Thread

import pytest
from computer_use.visual.tracking import AmbiguousRows, Candidate, Target, TrackView, Watch, When

from computer_use_agent import feedback
from computer_use_agent.feedback import Feedback, now_ms

SCOPE = ("board", 2)
ITEM = Candidate(key="D17", status="Done", enabled=True, ref=1)
TARGET = Target(key="D17")


@pytest.fixture
def rig(monkeypatch):
    receipts = []
    clock = [now_ms()]

    def advance(ms=50):
        clock[0] += ms

    monkeypatch.setattr(feedback, "now_ms", lambda: clock[0])
    monkeypatch.setattr(feedback, "sleep", lambda seconds: advance(round(seconds * 1000)))

    def read():
        advance()
        return TrackView("board", 2, str(clock[0]), clock[0], (replace(ITEM, ref=clock[0]),))

    def request(**options):
        return {
            "observe": read,
            "watch": Watch.bind(read(), TARGET, timeout_ms=800, when=When(enabled=True)),
            "perform": lambda decision: decision.candidate.ref,
            **options,
        }

    host = Feedback(SCOPE, on_receipt=lambda *args: receipts.append(args))
    return receipts, host, request, read


def test_overlapping_consumers_and_final_status_do_not_trigger_a_second_action(rig):
    receipts, host, request, _ = rig
    sending = Event()
    resume = Event()
    output = []

    def send(decision):
        sending.set()
        resume.wait(timeout=3)
        assert decision.rechecked
        return decision.candidate.ref

    def worker():
        output.append(host.run("one", **request(perform=send)))

    thread = Thread(target=worker)
    thread.start()
    try:
        assert sending.wait(timeout=3)
        assert host.run("one", **request()).reason == "watching"
    finally:
        resume.set()
        thread.join(3)
    item = output[0]
    assert item.state == "pending" and item.result == item.decision.at_ms
    assert host.run("one", **request()).reason == "pending"
    assert receipts == [(item.call_id, "requested", "unknown"), (item.call_id, "returned", "possible")]
    assert not host.resolve("one", "unrelated", effect="confirmed")
    assert host.resolve("one", item.call_id, effect="confirmed")
    assert host.run("one", **request()).reason == "confirmed"
    assert receipts[-1] == (item.call_id, "returned", "confirmed")


def test_timeout_after_input_is_uncertain_and_only_verified_no_effect_can_unlock(rig):
    receipts, host, request, _ = rig

    def send(_):
        raise TimeoutError("response missing")

    with pytest.raises(TimeoutError):
        host.run("op", **request(perform=send))
    last = host.status("op")
    assert receipts[-1] == (last.call_id, "failed", "possible")
    assert host.run("op", **request()).reason == "pending"
    assert host.resolve("op", last.call_id, effect="none")
    another = host.run("op", **request())
    assert another.state == "pending" and another.call_id != last.call_id
    assert not host.resolve("op", last.call_id, effect="none")


def test_invalidation_during_final_read_prevents_input(rig):
    receipts, host, request, read = rig
    calls = []
    paused = Event()
    params = request()
    watch = params["watch"]

    def observe():
        if watch.latest.state == "ready":
            paused.set()
        return read()

    params.update(observe=observe, perform=calls.append, cancelled=paused.is_set)
    result = host.run("one", **params)
    assert result.state == "blocked"
    assert not calls and not receipts


def test_new_frame_does_not_cancel_and_new_geometry_is_used(rig):
    _, _, request, _ = rig
    observations = []
    host = Feedback(scope=SCOPE, on_observation=observations.append)
    args = request()
    item = host.run("one", **args)
    assert item.state == "pending" and item.result == args["watch"].latest.at_ms
    assert [decision.reason for decision in observations] == ["stabilizing", "stable", "verified"]
    assert observations[-1] is item.decision
    assert host.resolve("one", item.call_id, effect="none")
    assert host.run("one", **args).reason == "consumed"


def test_stale_replays_cannot_run_forever_or_click(rig):
    _, host, request, read = rig
    old = read()
    calls = []
    assert host.run("one", **request(observe=lambda: old, perform=calls.append)).reason == "deadline"
    assert not calls


def test_inconsistent_rows_or_receiver_never_dispatch(rig):
    _, host, request, read = rig
    wrong = Watch.bind(replace(read(), generation=5), TARGET)
    assert host.run("one", **request(watch=wrong)).reason == "wrong_window"

    def mixed():
        raise AmbiguousRows("two labels")

    assert host.run("one", **request(observe=mixed)).reason == "ambiguous"
    assert host.run("one", **request(cancelled=lambda: True)).reason == "superseded"


def test_unresolved_capacity_blocks_delivery(rig):
    _, _, request, _ = rig
    calls = []
    host = Feedback(SCOPE, on_receipt=lambda *_: "pending_limit")
    result = host.run("two", **request(perform=calls.append))
    assert result.reason == "pending_limit" and not calls
    assert host.status("two") is None


def test_wait_for_a_later_application_effect_without_dispatching_new_input(rig):
    receipts, host, _, read = rig
    first = replace(read(), candidates=())
    watch = Watch.bind(first, TARGET, timeout_ms=800, when=When(enabled=True))
    observed = host.wait_for(watch=watch, observe=read)
    assert observed.state == "ready" and observed.decision.rechecked
    assert observed.decision.stable_ms >= 100
    assert not receipts
    assert host.wait_for(watch=watch, observe=read).state == "blocked"


def test_standalone_dispatch_and_resolution_need_no_observers(rig):
    _, _, request, _ = rig
    host = Feedback(SCOPE)
    result = host.run("one", **request())
    assert result.state == "pending"
    assert host.resolve("one", result.call_id, effect="confirmed")
    assert host.status("one").state == "confirmed"


def test_cancel_during_reservation_reports_no_input(rig):
    _, _, request, _ = rig
    receipts, calls = [], []
    cancelled = Event()

    def receive(call_id, stage, effect):
        receipts.append((call_id, stage, effect))
        cancelled.set()

    host = Feedback(SCOPE, on_receipt=receive)
    result = host.run("one", **request(perform=calls.append, cancelled=cancelled.is_set))
    assert result.reason == "invalidated" and not calls
    call_id = receipts[0][0]
    assert receipts == [(call_id, "requested", "unknown"), (call_id, "blocked", "none")]
    assert host.status("one") is None


@pytest.mark.parametrize("fail_action", [True, False])
def test_receipt_exception_after_handoff_cannot_enable_replay_or_hide_action_failure(rig, fail_action):
    _, _, request, _ = rig
    calls = []

    def send(decision):
        calls.append(decision)
        if fail_action:
            raise TimeoutError("no response")

    def receive(call_id, stage, effect):
        if effect == "possible":
            raise RuntimeError("receipt disconnected")

    host = Feedback(SCOPE, on_receipt=receive)
    with pytest.raises(TimeoutError if fail_action else RuntimeError):
        host.run("one", **request(perform=send))
    assert host.run("one", **request(perform=send)).reason == "pending"
    assert len(calls) == 1
    assert host.resolve("one", host.status("one").call_id, effect="confirmed")


def test_rejected_or_interrupted_resolution_keeps_claim_and_callbacks_can_check_status(rig):
    _, _, request, _ = rig
    attempts = iter(["rejected", "exception", None])

    def receive(call_id, stage, effect):
        if effect == "none":
            assert host.status("one").state == "resolving"
            assert not host.resolve("one", call_id, effect="none")
            answer = next(attempts)
            if answer == "exception":
                raise RuntimeError("receipt disconnected")
            return answer

    host = Feedback(SCOPE, on_receipt=receive)
    call_id = host.run("one", **request()).call_id
    assert not host.resolve("one", call_id, effect="none")
    with pytest.raises(RuntimeError, match="receipt disconnected"):
        host.resolve("one", call_id, effect="none")
    assert host.run("one", **request()).reason == "pending"
    assert host.resolve("one", call_id, effect="none")
    assert host.status("one") is None


@pytest.mark.parametrize("stage, resolution", [("returned", "confirmed"), ("failed", "none")])
def test_receipt_can_resolve_the_current_attempt_before_returning(rig, stage, resolution):
    _, _, request, _ = rig
    receipts = []

    def receive(call_id, phase, effect):
        receipts.append((call_id, phase, effect))
        if effect == "possible":
            pending = host.status("one")
            assert (pending.state, pending.reason, pending.call_id) == ("pending", stage, call_id)
            assert host.resolve("one", call_id, effect=resolution)

    def perform(_):
        if stage == "failed":
            raise TimeoutError("response missing")

    host = Feedback(SCOPE, on_receipt=receive)
    if stage == "failed":
        with pytest.raises(TimeoutError, match="response missing"):
            host.run("one", **request(perform=perform))
        assert host.status("one") is None
    else:
        outcome = host.run("one", **request(perform=perform))
        assert host.status("one").state == "confirmed"
        assert host.run("one", **request()).reason == "confirmed"
        assert outcome.call_id == receipts[0][0]

    call_id = receipts[0][0]
    assert receipts == [
        (call_id, "requested", "unknown"),
        (call_id, stage, "possible"),
        (call_id, "returned", resolution),
    ]
