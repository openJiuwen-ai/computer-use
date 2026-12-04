# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Synchronous public calls over one persistent, owned asynchronous session."""

from __future__ import annotations

import asyncio
import atexit
import concurrent.futures
import threading
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

from computer_use.errors import ComputerUseError
from computer_use.session.operations import cancellation_scope, computer_name, current_operation_controller, operation

_executor = ContextVar("computer_use_executor", default=None)
_cancellation = ContextVar("computer_use_cancellation", default=None)
_executors = weakref.WeakSet()


class ExecutionCancellation:
    def __init__(self):
        self.cancelled = threading.Event()
        self._tasks = set()
        self._executors = set()
        self._cleanup = []

    def track_executor(self, executor):
        if executor in self._executors:
            return
        self._executors.add(executor)
        if self.cancelled.is_set():
            self._retire_held_drags(executor)

    def _retire_held_drags(self, executor):
        # Retire only an owned input resource. This never admits input after
        # cancellation, reconnects a driver, or bypasses an execution guard.
        if executor.loop is not None and not executor.loop.is_closed():
            self._cleanup.append(asyncio.run_coroutine_threadsafe(executor.retire_held_drags(), executor.loop))

    def track_task(self, task):
        self._tasks.add(task)

    def untrack_task(self, task):
        self._tasks.discard(task)

    async def drain(self):
        while self._tasks or self._cleanup:
            cleanup, self._cleanup = self._cleanup, []
            settled = asyncio.gather(
                *tuple(self._tasks), *(asyncio.wrap_future(item) for item in cleanup), return_exceptions=True,
            )
            # A repeated stop request must not cancel the retirement that is
            # delivering the owned mouse-up through native shutdown.
            while not settled.done():
                try:
                    await asyncio.shield(settled)
                except asyncio.CancelledError:
                    continue
            await settled

    def cancel(self):
        if self.cancelled.is_set():
            return
        self.cancelled.set()
        for task in tuple(self._tasks):
            task.get_loop().call_soon_threadsafe(task.cancel)
        for executor in tuple(self._executors):
            self._retire_held_drags(executor)


@contextmanager
def execution_scope(executor, cancellation=None):
    if cancellation is not None:
        cancellation.track_executor(executor)
    owner = _executor.set(executor)
    cancel = _cancellation.set(cancellation)
    try:
        with cancellation_scope(cancellation.cancelled.is_set if cancellation is not None else None):
            yield
    finally:
        _cancellation.reset(cancel)
        _executor.reset(owner)


def session_executor():
    return _executor.get() or SessionExecutor()


class SessionExecutor:
    def __init__(self, loop=None):
        self.loop = loop
        self._external = loop is not None
        self._thread = None
        self._start_lock = threading.Lock()
        self._closed = False
        self._closing = False
        self._tasks = set()
        self._resources = {}
        self.preview_targets = None
        self._held_drags = {}
        self.before_operation = None  # optional host admission, outside the native operation budget
        self._resource_cleanup = asyncio.Lock()
        self._early_activity_reports = {}
        _executors.add(self)

    @property
    def is_owner(self):
        try:
            return asyncio.get_running_loop() is self.loop
        except RuntimeError:
            return False

    def _start(self):
        with self._start_lock:
            if self._closed or self._closing:
                raise RuntimeError("Computer session is closed")
            if self.loop is not None:
                return
            ready = threading.Event()

            def serve():
                self.loop = asyncio.new_event_loop()
                asyncio.set_event_loop(self.loop)
                ready.set()
                try:
                    self.loop.run_forever()
                finally:
                    self.loop.run_until_complete(self.loop.shutdown_asyncgens())
                    self.loop.close()

            self._thread = threading.Thread(target=serve, name="computer-use-session", daemon=True)
            self._thread.start()
            ready.wait()

    def _wait(self, factory):
        self._start()
        cancellation = _cancellation.get()
        if cancellation is not None and cancellation.cancelled.is_set():
            raise asyncio.CancelledError()
        cancellation_error: asyncio.CancelledError | None = None

        async def invoke():
            nonlocal cancellation_error
            if self._closed or self._closing:
                raise RuntimeError("Computer session is closed")
            if cancellation is not None and cancellation.cancelled.is_set():
                raise asyncio.CancelledError()
            task = asyncio.current_task()
            self._tasks.add(task)
            if cancellation is not None:
                cancellation.track_task(task)
            try:
                return await factory()
            except asyncio.CancelledError as error:
                # Future.result() reports a generic cancellation. Preserve any
                # progress the coroutine attached before marking itself cancelled.
                cancellation_error = error
                raise
            finally:
                self._tasks.discard(task)
                if cancellation is not None:
                    cancellation.untrack_task(task)

        future = asyncio.run_coroutine_threadsafe(invoke(), self.loop)
        try:
            return future.result()
        except concurrent.futures.CancelledError:
            if cancellation_error is not None:
                raise cancellation_error from None
            raise asyncio.CancelledError() from None
        except KeyboardInterrupt:
            future.cancel()
            raise

    def run(self, factory):
        if self.is_owner:
            raise RuntimeError(
                "Synchronous SDK calls cannot block their session event loop; run the script in a worker thread"
            )
        return self._wait(factory)

    def call(self, function, *args, **kwargs):
        if self._closed:
            raise RuntimeError("Computer session is closed")
        if self.is_owner:
            return function(*args, **kwargs)

        async def invoke():
            return function(*args, **kwargs)

        return self._wait(invoke)

    def register(self, controller):
        if self._closed or self._closing:
            raise RuntimeError("Computer session is closed")
        # The session executor owns all handles derived from this controller.
        # pylint: disable-next=protected-access
        controller._executor = self
        transport = getattr(controller, "transport", None)
        if self.preview_targets is not None and hasattr(transport, "configure_preview"):
            transport.preview_targets = self.preview_targets
        self._resources[id(controller)] = controller

    def register_held_drag(self, controller, gesture_id):
        transport = controller.transport
        self._held_drags[id(controller)] = (
            controller, gesture_id, transport, getattr(transport, "session_identity", None),
        )

    def forget_held_drag(self, controller, gesture_id):
        held = self._held_drags.get(id(controller))
        if held is not None and held[1] == gesture_id:
            self._held_drags.pop(id(controller))

    async def retire_held_drags(self):
        """Release cancelled holds via the original bounded driver shutdown."""
        async with self._resource_cleanup:
            for key, held in tuple(self._held_drags.items()):
                controller, _, transport, identity = held
                self._held_drags.pop(key, None)
                if (controller.transport is not transport
                        or getattr(transport, "session_identity", None) != identity):
                    continue
                transport.close()
                if hasattr(transport, "wait_closed"):
                    await transport.wait_closed()

    async def _release_held_drag(self, controller):
        held = self._held_drags.get(id(controller))
        if held is None:
            return
        _, gesture_id, transport, identity = held
        if (controller.transport is not transport
                or getattr(transport, "session_identity", None) != identity):
            self.forget_held_drag(controller, gesture_id)
            return
        from computer_use.interaction.requests import ComputerInput
        from computer_use.native.contracts import Intent

        # A normal public close may retain host activity on this connection.
        # End only its owned mouse pair through the ordinary execution spine,
        # under the existing cancellation checks and original generation.
        with transport.retain_session(identity):
            await operation(lambda: controller.run(ComputerInput(
                Intent("drag_end", {"gestureId": gesture_id}, global_input=True), (),
            )))
        self.forget_held_drag(controller, gesture_id)

    @staticmethod
    def _mark_client_closed(controller):
        # SDK handles share this shutdown marker with their session executor.
        # pylint: disable-next=protected-access
        controller._sdk_closed = True

    async def _close_resource(self, controller, *, retain_host_use=False):
        if id(controller) not in self._resources:
            return
        self._mark_client_closed(controller)
        if retain_host_use and getattr(getattr(controller, "port", None), "activity_scopes", ()):
            # The script released its handle. The shared host executor still owns
            # the native uses and closes this transport after their last receipt.
            return
        transport = getattr(controller, "transport", None)
        if hasattr(transport, "close"):
            transport.close()
        if hasattr(transport, "wait_closed"):
            await transport.wait_closed()
        self._held_drags.pop(id(controller), None)
        self._resources.pop(id(controller), None)

    async def _handoff_closed_activity(self, controller):
        port = getattr(controller, "port", None)
        if not getattr(port, "activity_scopes", ()) or not hasattr(port, "compact_activity_scope"):
            return False
        others = [
            item for item in self._resources.values() if item is not controller and getattr(item, "_sdk_closed", False)
        ]
        closed = False
        for scope in tuple(port.activity_scopes):
            groups, complete = await port.compact_activity_scope(scope, ())
            finished = []
            if complete:
                finished.append(controller)
            for other in others:
                previous = getattr(other, "port", None)
                if (
                    not groups
                    or scope not in getattr(previous, "activity_scopes", ())
                    or not hasattr(previous, "compact_activity_scope")
                ):
                    continue
                _, complete = await previous.compact_activity_scope(scope, groups)
                if complete:
                    finished.append(other)
            for owner in finished:
                receipts = self._early_activity_reports.setdefault(scope, [])
                receipts.extend(await owner.port.end_activity_scope(scope))
                if not owner.port.activity_scopes:
                    await self._close_ended_client(owner, receipts)
                    if owner is controller:
                        closed = True
        return closed

    def has_activity_scope(self, scope):
        return scope in self._early_activity_reports or any(
            scope in getattr(getattr(owner, "port", None), "activity_scopes", ())
            for owner in self._resources.values()
        )

    def take_activity_reports(self):
        completed, self._early_activity_reports = self._early_activity_reports, {}
        return {
            scope: {"reports": reports, "retained": self.has_activity_scope(scope)}
            for scope, reports in completed.items()
        }

    async def end_activity_scope(self, scope):
        async with self._resource_cleanup:
            return await self._end_activity_scope(scope)

    async def _end_activity_scope(self, scope):
        calls = []
        for controller in tuple(self._resources.values()):
            end = getattr(getattr(controller, "port", None), "end_activity_scope", None)
            if end is not None:
                calls.append(end(scope))
        results = await asyncio.gather(*calls, return_exceptions=True)
        reports = self._early_activity_reports.pop(scope, [])
        for result in results:
            if isinstance(result, (Exception, asyncio.CancelledError)):
                reports.append({"cleanup": "unconfirmed", "reason": "cleanupRequestFailed", "detail": str(result)})
            elif isinstance(result, BaseException):
                raise result
            else:
                reports.extend(result)
        for controller in tuple(self._resources.values()):
            if getattr(controller, "_sdk_closed", False):
                await self._close_ended_client(controller, reports)
        return reports

    async def _close_ended_client(self, controller, reports):
        identity = getattr(getattr(controller, "transport", None), "session_identity", None)
        try:
            await self._close_resource(controller, retain_host_use=True)
        except (Exception, asyncio.CancelledError) as error:  # noqa: BLE001 - keep other drivers' cleanup receipts
            failure = {"cleanup": "unconfirmed", "reason": "driverCloseUnconfirmed", "detail": str(error)}
            if identity is not None:
                failure.update(driverGeneration=identity[0], driverSession=identity[1])
            reports.append(failure)

    @staticmethod
    async def drain(cancellation):
        await cancellation.drain()

    async def aclose(self):
        if self._closed:
            return
        self._closing = True
        current = asyncio.current_task()
        tasks = [task for task in self._tasks if task is not current]
        for task in tasks:
            if not task.cancelling():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        try:
            async with self._resource_cleanup:
                failure = None
                for controller in tuple(self._resources.values()):
                    try:
                        await self._close_resource(controller)
                    except Exception as error:  # noqa: BLE001 - join the remaining shutdown barriers before reporting
                        if failure is None:
                            failure = error
                if failure is not None:
                    raise failure
            self._closed = True
        finally:
            self._closing = False

    def close_client(self, controller):
        """Close one controller, and shut down the loop if this client owns it."""
        if self._closed:
            return

        async def release():
            async with self._resource_cleanup:
                if self._external:
                    try:
                        await self._release_held_drag(controller)
                    except (Exception, asyncio.CancelledError) as release_error:
                        # An unconfirmed mouse-up cannot leave the connection
                        # alive for host activity. Retire it before reporting.
                        try:
                            await self._close_resource(controller)
                        except (Exception, asyncio.CancelledError) as close_error:
                            release_error.add_note(f"Driver close also failed: {close_error}")
                            raise release_error from close_error
                        raise
                if self._external and not getattr(controller, "_sdk_closed", False):
                    self._mark_client_closed(controller)
                    if await self._handoff_closed_activity(controller):
                        return
                await self._close_resource(controller, retain_host_use=self._external)

        try:
            self.run(release)
        finally:
            self.close_if_owned()

    async def retire_client(self, controller):
        """Release one generation without disposing its executor or other desktops."""
        async with self._resource_cleanup:
            await self._close_resource(controller)

    def close_if_owned(self):
        if not self._external:
            self.close()

    def close(self):
        if self._closed:
            return
        if self.is_owner:
            raise RuntimeError("Synchronous close is unavailable on the session event loop")
        if self.loop is not None and not self.loop.is_closed():
            self.run(self.aclose)
            if not self._external:
                self.loop.call_soon_threadsafe(self.loop.stop)
                self._thread.join()
        self._closed = True


@contextmanager
def _bound_call(handle, *, asynchronous):
    # Bind delivery callbacks and cancellation to the controller that owns this handle.
    # pylint: disable-next=protected-access
    controller = handle._controller
    if getattr(controller, "_sdk_closed", False):
        raise RuntimeError("Computer session is closed")
    token = current_operation_controller.set(controller)
    pending = getattr(controller, "_isolated_calls", None)
    task = asyncio.current_task() if asynchronous and pending is not None else None
    if task is not None:
        pending.add(task)
    try:
        yield
    except ComputerUseError as error:
        error.desktop = computer_name(controller)
        raise
    finally:
        if task is not None:
            pending.discard(task)
        current_operation_controller.reset(token)


def synchronous(function):
    """A public method returns a value, never a coroutine or a Future."""

    @wraps(function)
    def invoke(self, *args, **kwargs):
        async def invoke_method():
            with _bound_call(self, asynchronous=True):
                # The decorator runs on the handle's owning executor and controller.
                # pylint: disable=protected-access
                before = getattr(self._executor, "before_operation", None)
                if before is not None:
                    await before(self._controller)
                return await function(self, *args, **kwargs)

        # Dispatch the decorated handle through its bound executor.
        # pylint: disable-next=protected-access
        return self._executor.run(invoke_method)

    return invoke


def on_session(function):
    @wraps(function)
    def invoke(self, *args, **kwargs):
        def call():
            with _bound_call(self, asynchronous=False):
                return function(self, *args, **kwargs)

        # Dispatch the decorated handle through its bound executor.
        # pylint: disable-next=protected-access
        return self._executor.call(call)

    return invoke


@atexit.register
def _close_executors():
    for executor in tuple(_executors):
        executor.close_if_owned()
