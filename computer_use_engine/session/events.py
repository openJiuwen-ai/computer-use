# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"Host delivery callbacks; these records do not execute computer operations."

from contextlib import contextmanager
from contextvars import ContextVar

from computer_use.identity import FrozenRecord, WeakIdentityMap

_observation_deliveries = WeakIdentityMap()
_after_receipt = ContextVar("computer_use_after_receipt", default=None)
_tree_delivery = ContextVar("computer_use_tree_delivery", default=None)
_read_listener = ContextVar("computer_use_read_listener", default=None)
_action_listeners = ContextVar("computer_use_action_listeners", default=())


def input_dispatched(receipt) -> bool:
    """A verified value can follow a real edit or an already satisfied request."""
    if receipt["status"] == "dispatched":
        return True
    attempts = (receipt.get("impact") or {}).get("attempts", ())
    return any(step.get("dispatch") == "dispatched" and not step.get("preparation_only") for step in attempts)


@contextmanager
def listen_to_actions(listener):
    """Observe the receipts of this invocation, including SDK work on its owning loop."""
    token = _action_listeners.set((*_action_listeners.get(), listener))
    try:
        yield
    finally:
        _action_listeners.reset(token)


@contextmanager
def listen_to_reads(listener):
    """Observe completed reads in this execution, including calls dispatched onto its SDK loop."""
    token = _read_listener.set(listener)
    try:
        yield
    finally:
        _read_listener.reset(token)


def read_completed(kind):
    listener = _read_listener.get()
    if listener is not None:
        listener(kind)


def register_observation_delivery(observation, callback):
    """Retain one commitment callback until this exact observation is delivered."""
    _observation_deliveries.set(observation, callback)


def observation_delivered(observation):
    """Commit only a publication actually returned to the SDK or host caller."""
    callback = _observation_deliveries.get(observation)
    if callback is not None:
        _observation_deliveries.delete(observation)
        callback()


# Private variables hold mutable session state.
# pylint: disable-next=invalid-name
_action_handler = None


def set_action_handler(handler):
    global _action_handler
    _action_handler = handler


def action_completed(receipt):
    listeners = _action_listeners.get()
    if _action_handler:
        listeners = (_action_handler, *listeners)
    first_error = None
    for deliver in listeners:
        try:
            deliver(receipt)
        except Exception as error:  # noqa: BLE001 - deliver the action to every host before reporting a callback error
            if first_error is None:
                first_error = error
    if first_error is not None:
        raise RuntimeError(
            f"Action completed, but its receipt could not be displayed: {first_error}"
            f"\nEffect: {receipt['target']}: {receipt['detail']}"
        ) from first_error


def publish_cancelled_action(error, receipt):
    """Deliver the accepted step when cancellation interrupted native scope cleanup."""
    if receipt.get("scope_cleanup") != "unknown":
        receipt = FrozenRecord({**receipt, "scope_cleanup": "unknown"})
    error.action_receipt = receipt
    error.scope_cleanup = "unknown"
    error.add_note(f"Action already {receipt['status']}: {receipt['detail']}")
    error.add_note("Scope cleanup: unknown.")
    try:
        action_completed(receipt)
    except BaseException:  # noqa: BLE001 - a host callback must preserve the original cancellation
        error.add_note("Action receipt could not be published.")


# pylint: disable-next=invalid-name
_observation_handler = None

# Separate from observation delivery: existing hosts need not understand drag
# result records. Opting in adds presentation only, never a computer operation.
_drag_result_handler = None


def set_drag_result_handler(handler):
    global _drag_result_handler
    _drag_result_handler = handler


def drag_result_completed(result, *, error=None, **context):
    """Publish a sampled result without replacing its original operation failure."""
    if _drag_result_handler is None:
        return
    try:
        _drag_result_handler(result, error=error, **context)
    except BaseException as failure:  # Preserve original cancellation/failure and its partial result.
        if error is not None:
            error.add_note(f"Drag result presentation failed: {type(failure).__name__}.")
            return
        from computer_use.types import DragFeedback

        if isinstance(result, DragFeedback):
            failure.drag_feedback = result
        raise


def set_observation_handler(handler):
    global _observation_handler
    _observation_handler = handler


@contextmanager
def observation_after_receipt(receipt, *, shared=False):
    """Carry the exact original action identity across a deferred read boundary."""
    token = _after_receipt.set((receipt, shared))
    try:
        yield
    finally:
        _after_receipt.reset(token)


def observation_completed(observation):
    if _observation_handler:
        origin = _after_receipt.get()
        if origin is not None:
            receipt, shared = origin
            if not observation.get("explicitRead") or shared:
                observation = dict(observation, afterReceipt=receipt, sharedRead=shared)
        _observation_handler(dict(kind="observed", observation=observation))
    else:
        from computer_use.interaction.read.delivery.screenshot import present_sdk_screenshot

        observation_delivered(observation["state"])
        present_sdk_screenshot(observation["state"])


@contextmanager
def final_tree_delivery():
    """Deliver only the successful final tree of one composed read.

    Intermediate samples never commit input references. Cancellation, timeout and
    ambiguity discard the pending delivery. Other tasks, non-tree events and
    reads shared with a previous input retain their ordinary handlers.
    """
    slot = []
    token = _tree_delivery.set(slot)
    try:
        yield
    finally:
        _tree_delivery.reset(token)
    if slot:
        observation_completed(slot[0])


def explicit_observation_completed(observation):
    """Preserve the capture position requested by one explicit read."""
    read_completed("ui.read")
    event = {**observation, "explicitRead": True}
    slot = _tree_delivery.get()
    # A previous write can own this explicit read too. Deliver inside its
    # receipt context before a later sample can replace the evidence.
    if slot is None or _after_receipt.get() is not None:
        observation_completed(event)
        return
    # The native publisher identifies the receiver ("window"), not the
    # requested App.read mode ("tree"). Never defer a delivered image.
    if observation["view"] == "window" and observation["state"].screenshot is None:
        slot[:] = [event]
    else:
        observation_completed(event)


def action_observation_completed(result):
    """Deliver a read-suffix gap without replacing the original result or error."""
    try:
        if _observation_handler:
            _observation_handler(dict(kind="action-observation", result=result))
    except Exception as error:
        from computer_use.diagnostics import diagnostic
        from computer_use.errors import ComputerUseError

        failure = isinstance(result, ComputerUseError)

        diagnostic(
            dict(
                kind="action_observation_delivery_failed",
                status=result.effect if failure else result["status"],
                observationStatus=result.observation_status if failure else result["observation_status"],
                errorType=type(error).__name__,
                detail="The original action outcome and related observation error remain available to the caller.",
            )
        )


def retired_read(state):
    """Retain text from a failed read without announcing a usable observation."""
    if _observation_handler:
        _observation_handler({"kind": "retired-read", "state": state})


def observations_invalidated(source):
    if _observation_handler:
        _observation_handler(dict(kind="invalidate", source=source))


def observations_before_write(source):
    """Publish earlier captured facts before the next operation can change them.

    Observation delivery is a history of facts, not a cache cleared by a later
    action's failure. A host may buffer reads, but must retain their position
    before this write, including when that write is refused or interrupted.
    """
    if _observation_handler:
        _observation_handler({"kind": "before-write", "source": source})
