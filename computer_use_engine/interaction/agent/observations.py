# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Own the unconsumed observation of a write within one synchronous host script."""

from __future__ import annotations

import asyncio
from contextlib import ExitStack, asynccontextmanager, contextmanager, nullcontext
from contextvars import Context, ContextVar
from dataclasses import dataclass, replace
from time import monotonic
from typing import TYPE_CHECKING

from computer_use.diagnostics import diagnostic
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.requests import (
    ActOnElement,
    ObserveElement,
    ObserveUI,
    ResolveElement,
    UIKeyboard,
    UIPointer,
)
from computer_use.interaction.query.instances.membership import ancestor, retained_window_node
from computer_use.interaction.query.instances.scope import refresh, sample_directory
from computer_use.native.contracts import Binding
from computer_use.native.queries import write_result_observation
from computer_use.native.query.directory import select_surface
from computer_use.native.scopes import window_binding
from computer_use.session.capture_options import visual_text_scope
from computer_use.session.events import input_check, observation_after_receipt
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import (
    current_operation_budget,
    host_cancelled,
    operation,
    operation_budget,
    release_owned_resource,
)
from computer_use.session.results import PendingObservation

if TYPE_CHECKING:
    from collections.abc import Callable

    from computer_use.interaction.read.views.related import RelatedRead
    from computer_use.interaction.records import UIHandle
    from computer_use.interaction.write.request.local_edit import LocalEdit
    from computer_use.interaction.write.request.model import ObservedAction
    from computer_use.protocol.records import Record


# A worker inherits the registry, never a subsequent tool invocation's pending read.
_script = ContextVar("computer_use_script_observations", default=None)


@contextmanager
def independent_reads():
    """Do not flush or reuse a parent script's deferred observations in a reader."""
    token = _script.set(None)
    try:
        yield
    finally:
        _script.reset(token)


def current_observations(controller):
    script = _script.get()
    if script is None or script.closed:
        return None
    if controller not in script.queues:
        executor = getattr(controller, "_executor", None)
        if executor is None:
            return None
        script.queues[controller] = ScriptObservations(controller, executor, batch=script.batch)
    return script.queues[controller]


def finish_observations(controller, *, closing=False):
    """Before switching Computers, finish the old one on its own session loop."""
    script = _script.get()
    if script is None or script.closed:
        return
    if closing:
        queue = script.queues.get(controller)
        if queue:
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
        if item["modal"] is not True or item["surface"] != selected.surface:
            continue
        if item["window"] != target.root_window and ancestor(directory, item["window"], target.root_window):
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
    outcome: ObservedAction | None = None
    edit: LocalEdit | None = None
    check: Callable | None = None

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
        if self.edit is not None and isinstance(request, ObserveElement):
            return (
                request.cursor is None and request.until_text is not None
                and request.snapshot["binding"] == self.edit.target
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


@dataclass
class _ProtectedInput:
    capture: _Capture
    finish: Callable
    timer: asyncio.Task


class ScriptObservations:
    """Serialize each input, its protected response and its one pending capture."""

    def __init__(self, controller, executor, *, batch=False):
        self.controller = controller
        self.executor = executor
        self._batch = batch
        self.pending = None
        self._modal = None
        self._detached = False
        self._lock = asyncio.Lock()
        self._running = None
        self._response: _ProtectedInput | None = None

    def protect(self, result, complete):
        """Keep this write's native monitor through its read or until its idle deadline."""
        pending = self.pending
        response = pending.related.changes.response

        async def finish(primary=None):
            response.presentation = False
            try:
                with release_owned_resource():
                    return await complete(pending.outcome, primary)
            except ComputerUseError as error:
                # The monitor belongs to the original write, even when the next
                # SDK call is the one that joins its return. Hand the failure
                # to that batch once, without charging it to the next action
                # or losing the entire batch when its scope closes.
                if pending.check is None:
                    raise
                pending.check("failed", f"输入后的前台恢复失败，保留原派发结果。{error}")
                return None
            finally:
                result.seal_impact()
                self.executor.forget_foreground_return(self)

        async def on_idle():
            # A script may be computing or sleeping. Do not keep the desktop
            # leased until its next SDK call. An in-flight collection instead
            # joins the same cleanup in its own finally block.
            await asyncio.sleep(max(0, response.release_at - monotonic()))
            async with self._lock:
                await finish()

        self.executor.register_foreground_return(self)
        self._response = _ProtectedInput(pending, finish, asyncio.create_task(on_idle()))
        result.on_impact(pending.receipt, self._inspect_impact)

    async def release(self):
        """Cancellation and shutdown may release the input, never start a read."""
        async with self._lock:
            await self._finish_response(cancelled=True)

    async def _finish_response(self, primary=None, *, cancelled=False, directory=None):
        guard = self._response
        if guard is None:
            return
        timer = guard.timer
        if timer.done():
            self._response = None
            timer.result()
            return
        # Only the holder of _lock may enter finish. The timer can be
        # waiting for its deadline or the lock, never inside the RPC here.
        timer.cancel()
        try:
            if not cancelled and not host_cancelled():
                capture = guard.capture
                response = capture.related.changes.response
                if response.presentation and capture.outcome is None and primary is None:
                    try:
                        if directory is None:
                            directory = await sample_directory(self.controller, capture.app)
                        await response.check_presentation(self.controller, capture.related, directory)
                    except (ComputerUseError, TimeoutError) as error:
                        diagnostic({"kind": "foreground_observation_fallback", "reason": type(error).__name__})
                await response.settle(without_capture=capture.outcome is None and primary is None)
        finally:
            # Keep the lease paired even if a second stop reaches our caller.
            task = asyncio.create_task(guard.finish(primary))
            try:
                stop = None
                while not task.done():
                    try:
                        await asyncio.shield(task)
                    except asyncio.CancelledError as error:
                        stop = error
                delta = task.result()
                if stop is not None:
                    raise stop
            finally:
                self._response = None
        return delta

    def _inspect_impact(self, result):
        async def resolve():
            with operation_budget():
                async with self._serialized():
                    if self.pending is not None and result is self.pending.result:
                        await self._finish_response()

        if self._response is not None and not self.executor.is_owner:
            self.executor.run(resolve)

    def _visual_receiver(self):
        """An implicit key may belong to a dialog opened by the previous command."""
        return (
            self.pending is not None and self.pending.receipt.get("intent") in ("click", "openMenu", "action", "key")
            and self.controller.port.platform == "windows"
            and "nativeVisualResponseV1" in self.controller.port.capabilities
        )

    def receiver_scope(self):
        """Use the native rendering interval for the one live receiver sample."""
        return write_result_observation() if self._visual_receiver() else nullcontext()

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
            if self._response is not None and self._response.timer.done():
                await self._finish_response()
            pending = self.pending
            if pending is not None and (
                pending.session != self.controller.transport.session_identity or not pending.covers(request)
            ):
                explicit_window = (
                    isinstance(request, ObserveUI) and request.window is not None and request.menu_path is None
                )
                if self._batch and explicit_window and pending.session == self.controller.transport.session_identity:
                    # An explicitly addressed new window needs its own live
                    # read. A private view of the previous window cannot supply
                    # that binding, or become the new window's input context.
                    await self._finish_response()
                    self.supersede()
                else:
                    await self.publish()
            # An implicit key resolves its live receiver before the
            # first input claim. All other writes must join the prior owner now.
            shared_key = (
                pending is not None and self._response is not None and self._response.capture is pending
                and isinstance(request, UIKeyboard) and request.target is None and not request.global_input
                and (
                    self._visual_receiver()
                    or request.window is not None and pending.related.changes.response.presentation
                )
            )
            # A screenshot also needs protection. The read pipeline defers
            # its pixels to the usual boundary under this same writer.
            if not shared_key and not isinstance(request, ObserveUI):
                await self._finish_response()
            primary = None
            try:
                yield
            except BaseException as error:
                primary = error
                if self._detached and isinstance(error, Exception):
                    await self.publish()
                raise
            finally:
                try:
                    if self._response is not None and (self._detached or self._response.capture is pending):
                        await self._finish_response(primary)
                finally:
                    if self._detached:
                        self.supersede()

    async def refresh_receiver(self, ui, directory):
        """Publish when necessary and return the live evidence for choosing a keyboard receiver."""
        pending = self.pending
        if pending is None and self._modal is None:
            return False, directory
        optional = directory is None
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
                await self._finish_response(cancelled=True)
                return False, None
        if self._response is not None:
            delta = await self._finish_response(directory=directory)
            if delta is None or not delta.unchanged:
                # Restitution may have moved keyboard focus. Do not use the
                # earlier sample as authority across an actual or unknown effect.
                if optional:
                    return await self.refresh_receiver(ui, None)
                directory = await refresh(self.controller, ui)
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
        independent = related is None or related.window_family_only or request.intent.global_input
        if (
            independent or _app(request.owner) is not pending.app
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

    def defer(self, request, session, receipt, related, observe, *, edit=None):
        if self.pending is not None:
            # A verified no-op did not consume the preceding input. Both
            # results can reference the same UI, with distinct receipts.
            return self.pending.result
        result = PendingObservation(self.finish)
        self.pending = _Capture(
            _app(request.owner), session, receipt, current_operation_budget().operation_id, related, observe, result,
            edit=edit, check=input_check(),
        )
        return result

    def supersede(self):
        if self.pending is not None:
            if self.pending.check is not None:
                self.pending.check("superseded")
            self.pending.result.settle()
            self.pending = None

    def _settle(self, pending, outcome):
        # The original public result retains the receipt. Only its UI fields
        # resolve here. This must never emit a second action event.
        pending.outcome = outcome
        result = self.controller.adapters.action_result(pending.receipt, observation=outcome)
        pending.result.settle(result)
        self.pending = None
        if pending.check is not None:
            pending.check("observed" if outcome.observation is not None else "unconfirmed", outcome.observation_status)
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
        primary = None
        try:
            if self._response is not None and self._response.timer.done():
                await self._finish_response()
            with (
                self.controller.port.calls.public_call(),
                observation_after_receipt(pending.receipt),
                visual_text_scope(False),
            ):
                outcome = await pending.observe()
                self._settle(pending, outcome)
                return outcome
        except BaseException as error:
            primary = error
            raise
        finally:
            if pending is self.pending:
                self.supersede()
            await self._finish_response(primary)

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
        if self.pending is None or self.executor.is_owner or self.executor.stopping:
            return
        if host_cancelled() or (self._running is not None and self._running is current_operation_budget()):
            return
        if current_observations(self.controller) is not self:
            return
        self.executor.run(lambda: operation(lambda: self._flush(result)))

    def close(self):
        if not self._detached:
            try:
                if self._response is not None and not self.executor.is_owner and not self.executor.stopping:
                    # The public executor rejects work once stopped. This joins
                    # only the original release, with no new input or reads.
                    Context().run(self.executor.run, self.release)
            finally:
                self.supersede()


class _Script:
    def __init__(self, *, batch=False):
        self.batch = batch
        self._token = None
        self.queues = {}
        self.closed = False

    def __enter__(self):
        self._token = _script.set(self)
        return self

    def __exit__(self, exc_type, primary, traceback):
        try:
            self.close()
        except Exception as failure:
            if primary is None:
                raise
            primary.add_note(f"Could not return the foreground after the last dispatched input: {failure}")
        finally:
            _script.reset(self._token)

    def finish(self, *, leaving=False):
        for queue in tuple(self.queues.values()):
            queue.finish(leaving=leaving)

    def close(self):
        self.closed = True
        with ExitStack() as cleanup:
            for queue in self.queues.values():
                cleanup.callback(queue.close)
            self.queues.clear()


@contextmanager
def observation_scope(*, batch=False):
    """Limit outstanding reads to this script, including copied worker contexts."""
    previous = _script.get()
    if previous is not None:
        previous.finish()
    with _Script(batch=batch) as script:
        if batch:
            # A short-command batch owns its final read. Still close all input
            # resources, but never start a redundant capture after that read.
            yield
            return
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
