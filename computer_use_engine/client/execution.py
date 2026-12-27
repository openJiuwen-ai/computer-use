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

from computer_use.interaction.agent.observations import finish_observations, observation_scope
from computer_use.session.operations import cancellation_scope, operation

_executor = ContextVar("computer_use_executor", default=None)
_cancellation = ContextVar("computer_use_cancellation", default=None)
_executors = weakref.WeakSet()


class ExecutionCancellation:
    def __init__(self):
        self.cancelled = threading.Event()
        self.interrupted_input = None
        self._tasks = set()
        self._executors = set()
        self._cleanup = []

    def track_executor(self, executor):
        if executor in self._executors:
            return
        self._executors.add(executor)
        if self.cancelled.is_set():
            self._retire_inputs(executor)

    def _retire_inputs(self, executor):
        # Retire only an owned input resource. This never admits input after
        # cancellation, reconnects a driver, or bypasses an execution guard.
        if executor.loop is not None and not executor.loop.is_closed():
            self._cleanup.append(asyncio.run_coroutine_threadsafe(executor.retire_inputs(self), executor.loop))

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
            self._retire_inputs(executor)


@contextmanager
def execution_scope(executor, cancellation=None, *, batch_observations=False):
    if cancellation is not None:
        cancellation.track_executor(executor)
    owner = _executor.set(executor)
    cancel = _cancellation.set(cancellation)
    try:
        with (
            cancellation_scope(cancellation.cancelled.is_set if cancellation is not None else None),
            observation_scope(batch=batch_observations),
        ):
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
        self.point_preview_output = None
        self._held_drags = {}
        self._foreground_returns = {}
        self._resource_cleanup = asyncio.Lock()
        self._early_activity_reports = {}
        _executors.add(self)

    @property
    def is_owner(self):
        try:
            return asyncio.get_running_loop() is self.loop
        except RuntimeError:
            return False

    @property
    def stopping(self):
        return self._closed or self._closing

    def _start(self):
        with self._start_lock:
            if self.stopping:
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
            if self.stopping:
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
                interrupted = getattr(error, "input_failure", None)
                if interrupted is not None and cancellation is not None and cancellation.cancelled.is_set():
                    # The host's trace may replace the exception as the script
                    # unwinds. Keep only this execution's receipt, no traceback.
                    interrupted.impact = getattr(error, "impact", None)
                    interrupted.scope_cleanup = getattr(error, "scope_cleanup", None)
                    cancellation.interrupted_input = interrupted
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
        if self.stopping:
            raise RuntimeError("Computer session is closed")
        transport = getattr(controller, "transport", None)
        if self.preview_targets is not None and hasattr(transport, "configure_preview"):
            transport.preview_targets = self.preview_targets
        self._resources[id(controller)] = controller

    def register_held_drag(self, controller, gesture_id, *, send_input=None):
        transport = controller.transport
        self._held_drags[id(controller)] = (
            controller, gesture_id, transport, getattr(transport, "session_identity", None), send_input,
        )

    def forget_held_drag(self, controller, gesture_id):
        held = self._held_drags.get(id(controller))
        if held is not None and held[1] == gesture_id:
            self._held_drags.pop(id(controller))

    def register_foreground_return(self, queue):
        self._foreground_returns[queue] = _cancellation.get()

    def forget_foreground_return(self, queue):
        self._foreground_returns.pop(queue, None)

    async def _release_foreground_returns(self, *, cancellation=None, shutdown=False):
        # A missing confirmation retires its own generation. Always join the
        # other leases, mouse releases and transports before raising it.
        failure = None
        for queue, owner in tuple(self._foreground_returns.items()):
            if shutdown or owner is cancellation:
                try:
                    await queue.release()
                except (Exception, asyncio.CancelledError) as error:  # noqa: BLE001 - join the other owned leases
                    if failure is None:
                        failure = error
                    else:
                        failure.add_note(str(error))
        return failure

    async def retire_inputs(self, cancellation):
        """Join retained click cleanup and release cancelled mouse holds."""
        failure = await self._release_foreground_returns(cancellation=cancellation)
        async with self._resource_cleanup:
            for key, held in tuple(self._held_drags.items()):
                controller, _, transport, identity, _ = held
                self._held_drags.pop(key, None)
                if (controller.transport is not transport
                        or getattr(transport, "session_identity", None) != identity):
                    continue
                try:
                    transport.close()
                    if hasattr(transport, "wait_closed"):
                        await transport.wait_closed()
                except (Exception, asyncio.CancelledError) as error:  # noqa: BLE001 - close the other held drags
                    if failure is None:
                        failure = error
        if failure is not None:
            raise failure

    async def _release_held_drag(self, controller):
        held = self._held_drags.get(id(controller))
        if held is None:
            return
        _, gesture_id, transport, identity, send_input = held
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
            if send_input is not None:
                await send_input("drag_end", {"gestureId": gesture_id})
            else:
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
            failure = await self._release_foreground_returns(shutdown=True)
            async with self._resource_cleanup:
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
                # A deliberate close ends an App gesture through its original
                # directed route. EOF alone also covers a dead client and must
                # allow the driver to cancel without committing a stray click.
                held = self._held_drags.get(id(controller))
                if self._external or (held is not None and held[4] is not None):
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
            finish_observations(controller, closing=True)
        finally:
            try:
                self.run(release)
            finally:
                self.close_if_owned()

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


def synchronous(function):
    """A public method returns a value, never a coroutine or a Future."""

    @wraps(function)
    def invoke(self, *args, **kwargs):
        async def invoke_method():
            # This decorator implements the handle method on its owning controller.
            # pylint: disable-next=protected-access
            if getattr(self._controller, "_sdk_closed", False):
                raise RuntimeError("Computer session is closed")
            return await function(self, *args, **kwargs)

        # An earlier Computer may own a separate executor. Flush on its
        # owning loop before dispatching the next public call from this thread.
        # pylint: disable=protected-access
        finish_observations(self._controller)
        return self._executor.run(invoke_method)

    return invoke


def on_session(function):
    @wraps(function)
    def invoke(self, *args, **kwargs):
        def call():
            # This decorator implements the handle method on its owning controller.
            # pylint: disable-next=protected-access
            if getattr(self._controller, "_sdk_closed", False):
                raise RuntimeError("Computer session is closed")
            return function(self, *args, **kwargs)

        # Dispatch the decorated handle through its bound executor.
        # pylint: disable-next=protected-access
        return self._executor.call(call)

    return invoke


@atexit.register
def _close_executors():
    for executor in tuple(_executors):
        executor.close_if_owned()
