# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"Host delivery callbacks; these records do not execute computer operations."

from contextlib import contextmanager
from contextvars import ContextVar

from computer_use.identity import FrozenRecord, WeakIdentityMap

_observation_deliveries = WeakIdentityMap()
_after_receipt = ContextVar("computer_use_after_receipt", default=None)
_read_listener = ContextVar("computer_use_read_listener", default=None)
_action_listeners = ContextVar("computer_use_action_listeners", default=())
_input_check = ContextVar("computer_use_input_check", default=None)


@contextmanager
def listen_to_input_checks(report, check_dispatch):
    """Bind delayed evidence and a pre-dispatch stop check to the originating command."""
    token = _input_check.set((report, check_dispatch))
    try:
        yield
    finally:
        _input_check.reset(token)


def input_check():
    """Capture this at dispatch. A later caller may consume or replace the pending view."""
    check = _input_check.get()
    return check[0] if check else None


def before_input():
    check = _input_check.get()
    if check:
        check[1]()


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


_internal_read = ContextVar("computer_use_internal_read", default=False)


@contextmanager
def internal_read():
    """Keep helper-session snapshots out of the host's model delivery stream."""
    token = _internal_read.set(True)
    try:
        yield
    finally:
        _internal_read.reset(token)


def sdk_delivers_observation():
    """Host renderers commit their own baselines. Helper reads never reach the user."""
    return _observation_handler is None and not _internal_read.get()


def observation_completed(observation):
    if _internal_read.get():
        return
    if _observation_handler is not None:
        origin = _after_receipt.get()
        if origin is not None:
            receipt, shared = origin
            if not observation.get("explicitRead") or shared:
                observation = dict(observation, afterReceipt=receipt, sharedRead=shared)
        _observation_handler({"kind": "observed", "observation": observation})
    else:
        from computer_use.interaction.read.delivery.screenshot import present_sdk_screenshot

        observation_delivered(observation["state"])
        present_sdk_screenshot(observation["state"])


def explicit_observation_completed(observation):
    """Preserve the capture position requested by one explicit read."""
    read_completed("ui.read")
    observation_completed({**observation, "explicitRead": True})


def action_observation_completed(result):
    """Deliver a read-suffix gap without replacing the original result or error."""
    try:
        if _observation_handler:
            _observation_handler({"kind": "action-observation", "result": result})
    except Exception as error:  # noqa: BLE001 - host presentation must preserve the original result
        from computer_use.diagnostics import diagnostic
        from computer_use.errors import ComputerUseError

        failure = isinstance(result, ComputerUseError)

        diagnostic(
            {
                "kind": "action_observation_delivery_failed",
                "status": result.effect if failure else result["status"],
                "observationStatus": result.observation_status if failure else result["observation_status"],
                "errorType": type(error).__name__,
                "detail": "The original action outcome and related observation error remain available to the caller.",
            }
        )


def retired_read(state):
    """Retain text from a failed read without announcing a usable observation."""
    if _observation_handler:
        _observation_handler({"kind": "retired-read", "state": state})


def observations_invalidated(source):
    if _observation_handler:
        _observation_handler({"kind": "invalidate", "source": source})


def observations_before_write(source):
    """Publish earlier captured facts before the next operation can change them.

    Observation delivery is a history of facts, not a cache cleared by a later
    action's failure. A host may buffer reads, but must retain their position
    before this write, including when that write is refused or interrupted.
    """
    if _observation_handler:
        _observation_handler({"kind": "before-write", "source": source})
