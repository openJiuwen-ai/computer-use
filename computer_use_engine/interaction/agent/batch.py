# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicitly share the final read of independent writes to bound controls."""

from __future__ import annotations

import asyncio
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING

from computer_use.interaction.agent.requests import ActOnElement, ResolveElement, UIKeyboard
from computer_use.interaction.query.instances.membership import retained_window_node
from computer_use.interaction.write.request.model import ObservedAction
from computer_use.native.scopes import window_binding
from computer_use.session.capture_options import visual_text_scope
from computer_use.session.events import observation_after_receipt
from computer_use.session.operations import current_operation_budget, host_cancelled, operation, operation_budget
from computer_use.session.results import result_receipt

if TYPE_CHECKING:
    from computer_use.types import ActionResult


# A copied Context inherits the caller's active stack but does not propagate
# its own changes back. Share just the list of open blocks within one script.
_batches = ContextVar("computer_use_action_batches", default=((), None))


def current_batch(controller):
    stack, _ = _batches.get()
    return stack[-1] if stack and stack[-1].controller is controller else None


def finish_batches(controller, *, closing=False):
    """Finish reads left behind when switching blocks or closing one Computer."""
    _, opened = _batches.get()
    if not opened:
        return
    current = current_batch(controller)
    for batch in tuple(opened):
        if closing:
            if batch.controller is controller:
                batch.finish_read()
        elif batch is not current:
            batch.finish_read()


class ActionBatch:
    """Keep one read continuation. No input, recovery, or cleanup is ever deferred."""

    def __init__(self, controller, app, executor):
        self.controller = controller
        # A worker can receive its reply after block exit. Preserve the exact
        # handle identity without keeping the App alive through a saved result.
        self._app_ref = weakref.ref(app)
        self._executor = executor
        self._pending = self._reading = self._snapshot = self._insert_window = None
        self._step_lock = asyncio.Lock()
        self._running = self._accepted = None
        # pylint: disable-next=protected-access
        self._action_result = controller._action_result
        self._last = None

    @property
    def last_result(self) -> ActionResult | None:
        """Reading the result inside the block also makes this point an observation boundary."""
        if (result := self.finish_read()) is not None:
            return result
        return self._finish_accepted(preview=self._running is not None)

    def _finish_accepted(self, *, preview=False):
        if (outcome := self._accepted) is not None:
            # A receipt callback must not consume a write still being settled.
            # The interrupted call owns any cleanup error and gap notification.
            result = self._action_result(outcome.receipt, observation=outcome, notify_gap=False)
            if preview:
                return result
            self._last = result
            self._accepted = None
        return self._last

    def owns(self, request):
        # A window scope keeps its original App. Another handle can share the
        # window directory without sharing this block's receipts.
        owner = getattr(request, "owner", None)
        app = self._app_ref()
        if app is None or (owner is not app and getattr(owner, "_app", None) is not app):
            return False
        intent = getattr(request, "intent", None)
        return not (getattr(request, "global_input", False) or getattr(intent, "global_input", False))

    def window(self, request):
        if not isinstance(request, ActOnElement) or not self.owns(request):
            return None
        snapshot = request.snapshot
        if snapshot.get("container") or snapshot.get("scope_kind") not in (None, "window"):
            return None
        if request.intent == "click":
            if request.parameters != {"button": "left", "count": 1}:
                return None
        elif request.intent not in ("insert", "replace"):
            return None
        binding = snapshot["binding"]
        return window_binding(binding) if binding.node is not None and binding.root_window is not None else None

    def _retains_number(self, request, window):
        # A published number retrieves its original binding. Only a direct
        # member of this exact window can do so without a membership query.
        # pylint: disable-next=unidiomatic-typecheck
        if not isinstance(request, ResolveElement) or type(request.target) is not int or not self.owns(request):
            return False
        # pylint: disable-next=protected-access
        instance = request.owner._instance
        snapshot = instance.refs.get(str(request.target))
        return (
            snapshot is not None and window_binding(snapshot["binding"]) == window
            and (request.window is None or instance.windows.get(request.window) == window.root_window)
            and retained_window_node(request.owner, snapshot)
        )

    async def _enter(self, request):
        # One batch owns one pending receipt. A request that publishes it
        # also owns the next input and result, even after the read returns.
        # Nested SDK requests inherit the outer operation's budget.
        owner = current_operation_budget()
        if self._running is None or self._running[0] is not owner:
            await self._step_lock.acquire()
            self._running = owner, request

    def _leave(self, request):
        # A cancelled waiter or a nested request never releases the owner.
        if self._running is not None and self._running[1] is request:
            self._running = None
            self._step_lock.release()

    async def before(self, request):
        await self._enter(request)
        # The caller may have caught a prior error after dispatch.
        self._finish_accepted()
        # Reads, name/path queries, other windows and other input kinds keep their original order.
        window = self.window(request)
        if (
            self._pending is not None and window != self._pending[0]
            and not self._retains_number(request, self._pending[0])
        ):
            await self.publish()
        self._snapshot = request.snapshot if window is not None else None
        # App typing depends on the last delivered receiver, so always finish
        # the previous observation before selecting the window and typing.
        self._insert_window = (
            request.window if isinstance(request, UIKeyboard) and self.owns(request)
            and request.method == "type_text" and request.target is None else None
        )

    def includes(self, request):
        if self._insert_window is None:
            return self._snapshot is not None and request.snapshot is self._snapshot
        # An explicit root can still direct input to a delivered child.
        # Only a write to the exact root may lend its read to the next step.
        return (
            self.owns(request) and request.intent.kind == "insert" and request.snapshot is None
            and getattr(request.owner, "_window_ref", None) == self._insert_window
            and getattr(request.owner, "_window_identity", None) == request.target
        )

    def accepted(self, request, receipt):
        if self.owns(request):
            # Retire the previous read before cleanup or host presentation can fail.
            self.supersede()
            self._accepted = ObservedAction(receipt, observation_status="not_requested")

    def observed(self, outcome):
        if self._accepted is not None and self._accepted.receipt is outcome.receipt:
            self._accepted = outcome

    def interrupted(self, request, error):
        # Reopen and directed held input can return a receipt on the exception
        # without passing through the element write pipeline.
        try:
            receipt = getattr(error, "action_receipt", None)
            if self._accepted is None and receipt is not None:
                self.accepted(request, receipt)
        finally:
            self._leave(request)

    def completed(self, request, result):
        # A write with its own immediate read still owns the newest result.
        if result_receipt(result) is not None and self.owns(request):
            self._last = result
            self._accepted = None
            self._snapshot = self._insert_window = None
        self._leave(request)

    def defer(self, target, receipt, observe):
        self._pending = window_binding(target), receipt, observe

    def supersede(self):
        # A subsequent effect in this window will have its own newer observation.
        self._pending = None

    def _other_read(self):
        # Callbacks can re-enter the SDK, including through a copied context.
        # The operation performing this capture must never wait on itself.
        reading = self._reading
        if reading is not None and reading[0] is not current_operation_budget():
            return reading[1]
        return None

    async def _flush(self):
        if (done := self._other_read()) is not None:
            # Only the session loop joins this capture. Cancelling one waiter
            # must not cancel the other callers' observation.
            return await asyncio.shield(done)
        with operation_budget():
            task = asyncio.current_task()
            await self._enter(task)
            try:
                return await self.publish()
            finally:
                self._leave(task)

    async def publish(self):
        if self._pending is None:
            # Another queued caller settled it. Keep this result before
            # the next action can replace it while the worker is resuming.
            return self._finish_accepted()
        _, receipt, observe = self._pending
        # A subsequent explicit read can have installed its OCR options before
        # reaching the controller. They belong to that capture alone.
        with operation_budget() as owner:
            done = asyncio.get_running_loop().create_future()
            self._reading = (owner, done)
            self._pending = None
            try:
                with (
                    self.controller.port.calls.public_call(),
                    observation_after_receipt(receipt),
                    visual_text_scope(False),
                ):
                    outcome = await observe()
                    # This is a second view of the original receipt. Do not publish another action.
                    self._last = self._action_result(receipt, observation=outcome)
                    self._accepted = None
            finally:
                self._reading = None
                # A waiting worker may resume after the next input has already
                # changed _last. Give it the result of this capture.
                done.set_result(self._last)
            return self._last

    def finish_read(self):
        executor = self._executor
        if executor is not None and (self._pending is not None or self._other_read() is not None):
            return executor.run(lambda: operation(self._flush))
        return None


@contextmanager
def action_batch(controller, app, executor):
    with batch_scope(ActionBatch(controller, app, executor)) as batch:
        yield batch


@contextmanager
def batch_scope(batch=None):
    """Bound deferred reads to a block, or to one host script when no block is supplied."""
    parent, previous = _batches.get()
    for pending in tuple(previous or ()):
        pending.finish_read()
    opened = {} if batch is None or previous is None else previous
    if batch is not None:
        opened[batch] = parent
    _batches.set(((*parent, batch) if batch is not None else (), opened))

    def owned():
        return [
            item for item, ancestors in tuple(opened.items())
            if batch is None or item is batch or batch in ancestors
        ]

    def finish():
        for item in owned():
            item.finish_read()

    try:
        yield batch
    except (Exception, GeneratorExit) as primary:
        # A normal generator close ends the block before the script boundary.
        # A close in a cancellation handler must leave the original stop intact.
        if isinstance(primary, GeneratorExit) and (
            host_cancelled() or isinstance(primary.__context__, (asyncio.CancelledError, KeyboardInterrupt))
        ):
            raise
        try:
            finish()
        except Exception as failure:  # noqa: BLE001 - an optional read cannot replace the original error
            primary.add_note(f"Could not read after the last dispatched action: {failure}")
        except BaseException as stop:
            # Do not turn cancellation into a catchable script or SDK error.
            raise stop from primary
        raise
    else:
        finish()
    finally:
        # A generator can suspend inside a block and resume in a later script.
        # Settle its read in the originating execution and retire the whole
        # suspended stack, without ever resetting another context's token.
        active, registry = _batches.get()
        if registry is opened and (batch is None or batch in active):
            _batches.set((parent, previous))
        for item in owned():
            opened.pop(item, None)
            item.supersede()
            item.controller = item._executor = item._snapshot = item._insert_window = None
