# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Own the unconsumed observation of a write within one synchronous host script."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from computer_use.diagnostics import diagnostic
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.requests import ActOnElement, ObserveUI, ResolveElement, UIKeyboard, UIPointer
from computer_use.interaction.query.instances.membership import ancestor, retained_window_node
from computer_use.interaction.query.instances.scope import sample_directory
from computer_use.native.contracts import Binding
from computer_use.native.query.directory import select_surface
from computer_use.native.scopes import window_binding
from computer_use.session.capture_options import visual_text_scope
from computer_use.session.events import observation_after_receipt
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import current_operation_budget, host_cancelled, operation, operation_budget
from computer_use.session.results import PendingObservation

if TYPE_CHECKING:
    from collections.abc import Callable

    from computer_use.interaction.read.views.related import RelatedRead
    from computer_use.interaction.records import UIHandle
    from computer_use.protocol.records import Record


# A worker inherits the registry, never a subsequent tool invocation's pending read.
_script = ContextVar("computer_use_script_observations", default=None)


def current_observations(controller):
    script = _script.get()
    if script is None or script.closed:
        return None
    if controller not in script.queues:
        executor = getattr(controller, "_executor", None)
        if executor is None:
            return None
        script.queues[controller] = ScriptObservations(controller, executor)
    return script.queues[controller]


def finish_observations(controller, *, closing=False):
    """Before switching Computers, finish the old one on its own session loop."""
    script = _script.get()
    if script is None or script.closed:
        return
    if closing:
        if queue := script.queues.get(controller):
            queue.finish()
        return
    for owner, queue in tuple(script.queues.items()):
        if owner is not controller:
            queue.finish()


def _app(owner):
    return getattr(owner, "_app", owner)


def _selected_modal(directory, target):
    if not directory or directory.get("session") != target.session:
        return None
    if not any(item.get("modal") is True for item in directory["surfaces"]):
        return None
    try:
        selected = select_surface(directory, target.root_window)
    except ComputerUseError:
        return None
    for item in directory["surfaces"]:
        if (
            item["modal"] is True and item["surface"] == selected.surface
            and item["window"] != target.root_window and ancestor(directory, item["window"], target.root_window)
        ):
            return Binding(target.session, item["instance"], item["window"], item["surface"], None)
    return None


@dataclass
class _Capture:
    app: UIHandle
    session: tuple[int, str]
    receipt: Record
    operation_id: str
    related: RelatedRead
    observe: Callable
    result: PendingObservation

    def covers(self, request):
        """Decide only whether a following request needs this UI before proceeding."""
        if _app(getattr(request, "owner", None)) is not self.app or getattr(request, "global_input", False):
            return False
        window = window_binding(self.related.original)
        # pylint: disable-next=protected-access
        instance = self.app._instance
        ref = getattr(request, "window", None)
        if ref is not None and instance.windows.get(ref) != window.root_window:
            # Escape can be sent to a sheet through its owning document.
            # Reading that same document also establishes the sheet's fate.
            member = instance.members.get(instance.windows.get(ref))
            return (
                isinstance(request, ObserveUI) and request.menu_path is None
                and member is not None and WindowIdentity.of(member) == self.related.context_root
            )
        if isinstance(request, ObserveUI):
            return request.menu_path is None
        if isinstance(request, UIKeyboard):
            if request.target is not None:
                return window_binding(request.target) == window
            context = instance.input_context
            return ref is not None or (
                context is not None and context == self.related.original_window and context.window in instance.observed
            )
        if isinstance(request, UIPointer):
            # A retained point keeps the actual delivered image. Its own
            # input path still revalidates geometry and modal membership.
            image = request.image
            return image is not None and bool(image.pieces) and all(
                window_binding(piece.image.target) == window for piece in image.pieces
            )
        if isinstance(request, ActOnElement):
            snapshot = request.snapshot
            return (
                not snapshot.get("container") and snapshot.get("scope_kind") in (None, "window")
                and window_binding(snapshot["binding"]) == window
            )
        # Only a retained local number is a pure binding lookup. A live search
        # may depend on controls or menus introduced by the previous write.
        # pylint: disable-next=unidiomatic-typecheck
        if isinstance(request, ResolveElement) and type(request.target) is int:
            snapshot = instance.refs.get(str(request.target))
            return (
                snapshot is not None and window_binding(snapshot["binding"]) == window
                and retained_window_node(request.owner, snapshot)
            )
        return False


class ScriptObservations:
    """Serialize the read decision with each input. Input and cleanup always run synchronously."""

    def __init__(self, controller, executor):
        self.controller = controller
        self.executor = executor
        self.pending = None
        self._modal = None
        self._detached = False
        self._lock = asyncio.Lock()
        self._running = None

    @asynccontextmanager
    async def _serialized(self):
        owner = current_operation_budget()
        if self._running is owner:
            yield
            return
        async with self._lock:
            self._running = owner
            try:
                yield
            finally:
                self._running = None

    @asynccontextmanager
    async def step(self, request):
        async with self._serialized():
            pending = self.pending
            if pending is not None and (
                pending.session != self.controller.transport.session_identity or not pending.covers(request)
            ):
                await self.publish()
            try:
                yield
            except Exception:
                if self._detached:
                    await self.publish()
                raise
            finally:
                if self._detached:
                    self.supersede()

    async def refresh_receiver(self, ui, directory):
        """Publish when necessary and return the live evidence for choosing a keyboard receiver."""
        pending = self.pending
        if pending is None and self._modal is None:
            return False, directory
        if directory is None:
            # Bound native keys do not require an AX catalogue. An optional
            # sample may reveal a new child but cannot revoke that route.
            session = self.controller.transport.session_identity
            try:
                directory = await sample_directory(self.controller, ui)
            except (ComputerUseError, TimeoutError) as error:
                if (
                    self.controller.port.calls.retired or session != self.controller.transport.session_identity
                    or getattr(error, "scope_cleanup", None) is not None
                ):
                    raise
                current_operation_budget().checkpoint()
                return False, None
        if pending is not None:
            original = pending.related.original.root_window
            if pending.related.new_surfaces(directory) or any(
                item["window"] != original
                and (item["modal"] is True or item["window"] == directory.get("focusedWindow"))
                and ancestor(directory, item["window"], original)
                for item in directory["surfaces"]
            ):
                await self.publish()
                return True, None
        return False, directory

    def modal_receiver(self, ui, target, directory):
        """Continue into a captured sheet before MCP delivers its reply.

        Both the action observation and the current directory must select the
        same sheet. A focus change alone cannot select another document.
        """
        if self._modal is None or getattr(ui, "_strict_window", False) or directory is None:
            return target
        app, session, original, child = self._modal
        if _app(ui) is not app or target != original or session != self.controller.transport.session_identity:
            return target
        return child if child == _selected_modal(directory, target) else target

    async def prepare_write(self, request, related):
        """Use the resolved target, including any receiver selected by keyboard preparation."""
        pending = self.pending
        if pending is None:
            return related
        if (
            related is None or related.window_family_only or request.intent.global_input
            or _app(request.owner) is not pending.app
            or window_binding(related.original) != window_binding(pending.related.original)
        ):
            await self.publish()
            return related
        # A later directory refresh can already contain the popup that caused it.
        # Retain first-window evidence and the latest input's own change watcher.
        return replace(
            related, known_windows=pending.related.known_windows,
            checked=pending.related.checked if related.original == pending.related.original else None,
        )

    def defer(self, request, session, receipt, related, observe):
        if self.pending is not None:
            # A verified no-op did not consume the preceding input. Both
            # results can reference the same UI, with distinct receipts.
            return self.pending.result
        result = PendingObservation(self.finish)
        self.pending = _Capture(
            _app(request.owner), session, receipt, current_operation_budget().operation_id, related, observe, result,
        )
        return result

    def supersede(self):
        if self.pending is not None:
            self.pending.result.settle()
            self.pending = None

    def _settle(self, pending, outcome):
        # The original public result retains the receipt. Only its UI fields
        # resolve here. This must never emit a second action event.
        result = self.controller.adapters.action_result(pending.receipt, observation=outcome)
        pending.result.settle(result)
        self.pending = None
        data = observation_data(outcome.observation) or {}
        original = window_binding(pending.related.original)
        child = _selected_modal(data.get("directory"), original)
        self._modal = None
        if child is not None and any(
            item.get("included") and item.get("window") == child.root_window
            and item.get("instance") == child.instance and item.get("surface") == child.surface
            for item in data.get("window_coverage", ())
        ):
            self._modal = (pending.app, pending.session, original, child)
        diagnostic({
            "kind": "sdk_observation_end", "operationId": pending.operation_id,
            "observationStatus": outcome.observation_status,
        })

    async def publish(self):
        pending = self.pending
        if pending is None or host_cancelled():
            return
        try:
            with (
                self.controller.port.calls.public_call(),
                observation_after_receipt(pending.receipt),
                visual_text_scope(False),
            ):
                outcome = await pending.observe()
                self._settle(pending, outcome)
                return outcome
        finally:
            if pending is self.pending:
                self.supersede()

    async def read(self, owner, request, read):
        """Join the explicit read before acquisition, preserving its options and errors."""
        pending = self.pending
        options = {"explicit_read": True, "explicit_window": request.window is not None}
        args = (owner, request.view, request.full, request.menu_path, request.allow_foreground)
        if pending is None:
            return await read(*args, **options)
        with observation_after_receipt(pending.receipt, shared=True):
            extras = []
            try:
                observed = await read(*args, related=pending.related, on_related=extras.append, **options)
            except Exception as primary:
                # The automatic projection may already have been delivered
                # before presentation of the explicit view failed. Keep it.
                if extras:
                    try:
                        self._settle(pending, await pending.observe(observed=extras[0]))
                    except Exception as failure:  # noqa: BLE001 - preserve the explicit read failure
                        self.supersede()
                        primary.add_note(f"Could not attach the captured observation: {failure}")
                raise
            self._settle(pending, await pending.observe(observed=extras[0] if extras else observed))
            return observed

    async def _flush(self, result):
        with operation_budget():
            async with self._serialized():
                if self.pending is not None and (result is None or result is self.pending.result):
                    await self.publish()

    def finish(self, result=None, *, leaving=False):
        if leaving and self._running is not None:
            # The worker can depend on the script returning. Only the
            # in-flight operation can still settle its prefix in this case.
            self._detached = True
            return
        # A listener may inspect the same receipt on the session loop or in
        # a copied callback context. Never let it wait for its own capture.
        if (
            self.pending is None or self.executor.is_owner or host_cancelled()
            or self._running is not None and self._running is current_operation_budget()
            or current_observations(self.controller) is not self
        ):
            return
        self.executor.run(lambda: operation(lambda: self._flush(result)))

    def close(self):
        if not self._detached:
            self.supersede()


class _Script:
    def __init__(self):
        self.queues = {}
        self.closed = False

    def finish(self, *, leaving=False):
        for queue in tuple(self.queues.values()):
            queue.finish(leaving=leaving)

    def close(self):
        self.closed = True
        for queue in tuple(self.queues.values()):
            queue.close()
        self.queues.clear()


@contextmanager
def observation_scope():
    """Limit outstanding reads to this script, including copied worker contexts."""
    previous = _script.get()
    if previous is not None:
        previous.finish()
    script = _Script()
    token = _script.set(script)
    try:
        yield
    except Exception as primary:
        try:
            script.finish(leaving=True)
        except Exception as failure:  # noqa: BLE001 - keep the original script failure
            primary.add_note(f"Could not read after the last dispatched action: {failure}")
        except BaseException as stop:
            raise stop from primary
        raise
    else:
        script.finish(leaving=True)
    finally:
        script.close()
        _script.reset(token)
