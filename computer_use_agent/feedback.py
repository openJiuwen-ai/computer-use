# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind a host's authorized action to one intent and fresh, record-local evidence."""

from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns, sleep
from uuid import uuid4

from computer_use.visual.tracking import AmbiguousRows, Decision, TrackView, Watch


def now_ms() -> int:
    """Capture time and deadlines use the same monotonic clock."""
    return monotonic_ns() // 1_000_000


@dataclass(frozen=True)
class Outcome:
    state: str
    reason: str
    decision: Decision | None = None
    call_id: str = ""
    result: object = None


class Feedback:
    """Share one instance per task. A caller must reuse the operation ID across retries.

    Call run() on a worker, with fresh synchronous reads and a bounded host action.
    A return, cancellation or error after handoff cannot establish the business effect.
    """

    def __init__(
        self,
        scope: tuple[str, int],
        *,
        on_receipt: Callable[[str, str, str], str | None] | None = None,
        on_observation: Callable[[Decision], None] | None = None,
    ):
        """Bind a (window, generation) pair for one task.

        on_observation receives changes of decision reason. Optional on_receipt
        receives (call_id, stage, effect) and returns None or a rejection reason.
        A rejected reservation prevents dispatch. Later failures never unlock a
        possible effect. Both callbacks run synchronously outside the task lock.
        """
        window, generation = scope
        valid_generation = type(generation) is int and generation >= 0
        if not isinstance(window, str) or not window or not valid_generation:
            raise ValueError("Identify the window and nonnegative generation")
        self._scope = window, generation
        self._on_receipt = on_receipt
        self._on_observation = on_observation
        self._lock = Lock()
        self._operations = {}

    def _receipt(self, call_id, stage, effect):
        if self._on_receipt is None:
            return None
        reason = self._on_receipt(call_id, stage, effect)
        if reason is not None and (not isinstance(reason, str) or not reason):
            raise ValueError("Receipt callback must return None or a nonempty rejection reason")
        return reason

    def status(self, operation: str) -> Outcome | None:
        with self._lock:
            return self._operations.get(operation)

    def resolve(self, operation: str, call_id: str, *, effect: str) -> bool:
        """Resolve exactly this attempt from independent evidence. Only none permits a new attempt."""
        if effect not in ("confirmed", "none"):
            raise ValueError("Resolve from evidence of completion or no input")
        with self._lock:
            item = self._operations.get(operation)
            if not item or item.state != "pending" or item.call_id != call_id:
                return False
            self._operations[operation] = Outcome("resolving", effect, item.decision, call_id)
        accepted = False
        try:
            accepted = self._receipt(call_id, "returned", effect) is None
            return accepted
        finally:
            with self._lock:
                if not accepted:
                    self._operations[operation] = item
                elif effect == "none":
                    del self._operations[operation]
                else:
                    self._operations[operation] = Outcome("confirmed", effect, item.decision, call_id)

    def wait_for(
        self,
        *,
        watch: Watch,
        observe: Callable[[], TrackView],
        poll_ms: int = 40,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> Outcome:
        """Observe a postcondition without reserving an input or resolving a receipt."""
        if poll_ms <= 0:
            raise ValueError("Provide a positive poll interval")
        if watch.scope != self._scope:
            return Outcome("blocked", "wrong_window")
        return self._follow(None, watch, observe, None, poll_ms, cancelled)

    def run(
        self,
        operation: str,
        *,
        watch: Watch,
        observe: Callable[[], TrackView],
        perform: Callable[[Decision], object],
        poll_ms: int = 40,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> Outcome:
        """Claim before observing. A duplicate caller cannot dispatch or acquire a second receiver."""
        if not operation or poll_ms <= 0:
            raise ValueError("Provide a logical operation ID and a positive poll interval")
        if watch.scope != self._scope:
            return Outcome("blocked", "wrong_window")
        with self._lock:
            previous = self._operations.get(operation)
            if previous:
                return Outcome("blocked", previous.state, call_id=previous.call_id)
            claim = Outcome("watching", "claimed")
            self._operations[operation] = claim
        try:
            return self._follow(operation, watch, observe, perform, poll_ms, cancelled)
        finally:
            with self._lock:
                if self._operations.get(operation) is claim:
                    del self._operations[operation]

    def _follow(self, operation, watch, observe, perform, poll_ms, cancelled):
        decision = watch.latest
        if decision.rechecked:
            return Outcome("blocked", "consumed", decision)
        reason = None
        while now_ms() < watch.deadline_ms:
            if cancelled():
                return Outcome("blocked", "superseded", decision)
            if decision.reason != reason:
                reason = decision.reason
                if self._on_observation is not None:
                    self._on_observation(decision)
                    if cancelled():
                        return Outcome("blocked", "superseded", decision)
            if decision.state == "handoff":
                return Outcome("handoff", reason, decision)
            if decision.rechecked:
                expiry = min(watch.deadline_ms, decision.at_ms + watch.when.max_gap_ms)
                if operation is None:
                    if now_ms() >= expiry:
                        return Outcome("handoff", "expired", decision)
                    return Outcome("ready", "observed", decision)
                return self._dispatch(operation, decision, perform, cancelled, expiry)
            if decision.state == "wait":
                sleep(min(poll_ms, max(0, watch.deadline_ms - now_ms())) / 1000)
                if cancelled():
                    return Outcome("blocked", "superseded", decision)
                if now_ms() >= watch.deadline_ms:
                    break
            try:
                fresh = observe()
            except AmbiguousRows:
                return Outcome("handoff", "ambiguous", decision)
            if fresh.at_ms > now_ms():
                return Outcome("handoff", "clock_mismatch", decision)
            decision = watch.recheck(decision, fresh) if decision.state == "ready" else watch.update(fresh)
        return Outcome("handoff", "deadline", decision)

    def _dispatch(self, operation, decision, perform, cancelled, deadline):
        call_id = uuid4().hex
        rejection = self._receipt(call_id, "requested", "unknown")
        if rejection:
            return Outcome("blocked", rejection, decision)
        started = False
        try:
            if cancelled() or now_ms() >= deadline:
                return Outcome("blocked", "invalidated", decision)
            started = True
            try:
                result = perform(decision)
            except BaseException as error:
                try:
                    self._finish(operation, decision, call_id, "failed")
                except Exception as receipt_error:
                    raise error from receipt_error
                raise
            rejection = self._finish(operation, decision, call_id, "returned")
            return Outcome("pending", rejection or "verify_effect", decision, call_id, result)
        finally:
            if not started:
                self._receipt(call_id, "blocked", "none")

    def _finish(self, operation, decision, call_id, stage):
        # A receipt callback can synchronously resolve this attempt. Publish
        # pending first and never overwrite the callback's resolution on exit.
        with self._lock:
            self._operations[operation] = Outcome("pending", stage, decision, call_id)
        return self._receipt(call_id, stage, "possible")
