# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Parent-process supervisor: worker lifetime, execution watchdog and journal."""

import asyncio
import logging
import os
import socket
import sys
from contextvars import ContextVar
from copy import deepcopy

from computer_use.native import driver_exec
from computer_use.native.preview import is_preview_event
from computer_use.protocol.primitives import is_exact_type
from computer_use.session.operations import env_milliseconds

from .diagnostics import Journal
from .output import OutputBuffer, is_output
from .progress import USER_STOP_NOTICE, ProgressHistory, cooperative_stop_notice, interruption_notice, without_delivery
from .worker_lifecycle import EXIT_SETTLE_SECONDS, READY_ENV, WorkerLifecycle, WorkerStartupFailure
from .worker_transport import (
    FRAMED_PROTOCOL,
    PIPELINE_TAG_ENV,
    EncodedObservationDiagnostic,
    EncodedPipelineDiagnostic,
    read_message,
    write_message,
)

CLEANUP_TIMEOUT_SECONDS = 5

RESET_NOTICE = "Execution session cleared. Python variables and handles cleared."

_LOG = logging.getLogger(__name__)
clear_tree_baselines = ContextVar("computer_use_clear_tree_baselines", default=False)


def execution_error(message):
    return dict(content=[dict(type="text", text=message)], isError=True)


def unsent_script(message):
    """A rejection before reservation has no execution ID or progress record."""
    return {**execution_error(message), "_meta": {"computer-use": {"scriptDispatched": False}}}


def _blocked_by_reset(result, previous):
    # Reset also exposes historical progress for its own caller. A waiting
    # script can only inherit the interruption that it actually waited for.
    metadata = result.get("_meta", {}).get("computer-use", {})
    reason = result["content"][0]["text"].removesuffix(interruption_notice(metadata))
    blocked = unsent_script(reason + "\nThe current script was not sent.")
    progress = metadata.get("progress") or {}
    matching = previous and all(progress.get(key) == value for key, value in previous.items())
    interrupted = (
        progress.get("completion") == "unknown" or progress.get("stopReason") == "user_stopped"
        or progress.get("replyInterrupted")
    )
    if matching and interrupted:
        facts = blocked["_meta"]["computer-use"]
        facts["interruptedProgress"] = deepcopy(progress)
        blocked["content"][0]["text"] += interruption_notice(facts)
    return blocked


def completed(value):
    future = asyncio.get_running_loop().create_future()
    future.set_result(value)
    return future


def _exec_timeout_ms() -> int:
    """Default stall budget for one code-execution turn.

    45s is comfortable on developer hardware but too tight on a loaded or slow
    desktop VM, where every call would abort the execution worker. Hosts may
    widen it without touching this module.
    """
    return env_milliseconds("COMPUTER_USE_EXEC_TIMEOUT_MS", 45000)


class ExecutionSession:
    def __init__(
        self, timeout_ms=None, on_preview=None, demo_foreground=False, *, allow_global_input=True, input_mode="default"
    ):
        if allow_global_input is not True and allow_global_input is not False:
            raise TypeError("allow_global_input must be a boolean")
        if timeout_ms is None:
            timeout_ms = _exec_timeout_ms()
        if not is_exact_type(timeout_ms, int) or timeout_ms < 1:
            raise ValueError("timeout_ms must be a positive integer")
        self.allow_global_input = allow_global_input
        self.input_mode = input_mode
        self.demo_foreground = demo_foreground
        self.timeout_ms, self.on_preview = timeout_ms, on_preview
        self.preview_stream = None
        self._child = self._pending = self._retiring = self._resetting = self._exited = None
        self._writer = self._reader = None
        self._closed = self._starting = False
        self._start_task = None
        self._current_call = None
        self._current_scope = None
        self._activity_ends = {}
        self._activity_workers = {}
        self._completed_activity = {}
        self._worker = None
        self._generation = 0
        self._next_id = 1
        self._history = ProgressHistory()
        self._request = None
        self._journal = Journal(allow_global_input=allow_global_input)
        self._tasks = set()

    @property
    def _last_progress(self):
        return self._history.latest

    def read_progress(self, *, execution_id=None, session_id=None):
        """Read retained evidence without starting, stopping or querying a worker."""
        result = self._history.read(execution_id=execution_id, session_id=session_id)
        pending, progress = self._pending, result["progress"]
        stopped = pending and pending["userStopped"]
        if stopped and progress and progress["executionId"] == pending["id"]:
            progress["stopReason"] = "user_stopped"
        return result

    def _track(self, coroutine):
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def end_activity_scope(self, scope):
        end = self._activity_ends.get(scope)
        if end is None:
            end = self._track(self._end_activity_scope(scope))
            self._activity_ends[scope] = end
        # A waiter can disconnect even after this method returns, while MCP
        # sends the response. Preserve the original receipt for that scope.
        if isinstance(end, asyncio.Task):
            return await asyncio.shield(end)
        return end

    async def _end_activity_scope(self, scope):
        while self._current_call is not None and not self._current_call.done() and (
            self._current_scope == scope or self._generation in self._activity_workers.get(scope, ())
        ):
            await asyncio.gather(asyncio.shield(self._current_call), return_exceptions=True)
        generations = self._activity_workers.pop(scope, set())
        result = {"content": [], "_meta": {"computer-use": {"activityCleanup": []}}}
        worker_available = not self._closed and self._worker is not None and not self._worker.failed
        if self._generation in generations and worker_available:
            current = self._generation
            generations.remove(current)
            result = await self.execute(None, activity_scope=scope)
            meta = result.setdefault("_meta", {}).setdefault("computer-use", {})
            if "activityCleanup" not in meta:
                # An interrupted end can return only worker progress. Preserve that
                # progress alongside the missing acknowledgement from its original generation.
                meta["activityCleanup"] = [
                    {"workerGeneration": current, "cleanup": "unconfirmed", "reason": "workerCleanupUnconfirmed"}
                ]
                result["isError"] = True
        if generations:
            lost = [
                {"workerGeneration": generation, "cleanup": "unconfirmed", "reason": "workerSessionEnded"}
                for generation in sorted(generations)
            ]
            reports = result.setdefault("_meta", {}).setdefault("computer-use", {}).setdefault("activityCleanup", [])
            reports[:0] = lost
            result["isError"] = True
            result["content"].append({
                "type": "text", "text": "A prior worker ended; its application activity cleanup is unconfirmed.",
            })
        prior_reports = self._completed_activity.pop(scope, [])
        if prior_reports:
            result["_meta"]["computer-use"]["activityCleanup"][:0] = prior_reports
            if any(report.get("cleanup") == "unconfirmed" for report in prior_reports):
                result["isError"] = True
                result["content"].append({
                    "type": "text", "text": "A closed driver's application activity cleanup is unconfirmed.",
                })
        self._journal.record({
            "kind": "application_activity_end",
            "cleanup": result.get("_meta", {}).get("computer-use", {}).get("activityCleanup"),
            "isError": bool(result.get("isError")),
        })
        self._activity_ends[scope] = result
        return result

    def execute(self, code, signal=None, title=None, on_progress=None, *, activity_scope=None, request_id=None):
        """Reserve execution before scheduling, including when not yet awaited."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:

            async def deferred():
                return await self.execute(
                    code, signal, title, on_progress, activity_scope=activity_scope, request_id=request_id
                )

            return deferred()
        reject = unsent_script if code is not None else execution_error
        if code is not None and activity_scope in self._activity_ends:
            return completed(reject("Application activity scope has ended."))
        if self._closed:
            return completed(reject("Execution session is closed."))
        if self._resetting is not None:
            current = self._history.current
            return self._track(self._after_reset(
                self._resetting, current.identity if current else None,
                code, signal, title, on_progress, activity_scope, request_id,
            ))
        if self._retiring is not None:
            return completed(reject("Native cleanup: pending. Code execution: not started."))
        if self._pending is not None or self._starting:
            return completed(reject("Another call is running. This call's code execution: not started."))
        if signal is not None and signal.is_set():
            return completed(reject("Call cancelled before execution."))
        self._starting = True
        generation = self._generation
        starting = self._track(self._start())
        self._start_task = starting

        execution_id = self._next_id
        self._next_id += 1
        if code is not None:
            self._history.start(execution_id, generation)
            # Only a reserved script can claim a progress record. Rejected
            # calls and activity cleanup have no script execution of their own.
            self._request = (
                (request_id, self._history.session_id, execution_id) if is_exact_type(request_id, int) else None
            )
        execution = self._track(
            self._execute(starting, generation, execution_id, code, signal, title, on_progress, activity_scope)
        )
        self._current_call = execution
        self._current_scope = activity_scope

        def finished(task):
            if self._current_call is task:
                self._current_call = self._current_scope = None
            # Cancellation before the coroutine's first step cannot enter its
            # try/finally. Retire the already reserved startup in that case too.
            if task.cancelled() and generation == self._generation and self._start_task is starting:
                self.reset("Call cancelled.")

        execution.add_done_callback(finished)
        return execution

    async def _after_reset(self, resetting, previous, code, signal, title, on_progress, activity_scope, request_id):
        result = await asyncio.shield(resetting)
        if result.get("isError"):
            return result if code is None else _blocked_by_reset(result, previous)
        return await self.execute(
            code, signal, title, on_progress, activity_scope=activity_scope, request_id=request_id
        )

    async def _execute(self, starting, generation, id_, code, signal, title, on_progress, activity_scope):
        def not_started(reason):
            result = execution_error(reason)
            meta = self._journal.metadata()
            if code is not None:
                if generation == self._generation and self._history.current is not None:
                    self._history.finish("not_started", failed=True)
                meta.update(self.read_progress(session_id=self._history.session_id, execution_id=id_))
                meta["executionId"] = id_
            result["_meta"] = {"computer-use": meta}
            return result

        startup_cancel = None
        if signal is not None:

            async def cancel_startup():
                await signal.wait()
                self.reset("Call cancelled before code was sent.")

            startup_cancel = self._track(cancel_startup())
        try:
            await asyncio.shield(starting)
            worker = self._worker
            if generation == self._generation and worker is not None:
                worker_unavailable = worker.failed or self._writer is None or self._writer.is_closing()
                if worker_unavailable:
                    worker.failed = True
                    await worker.settle(min(EXIT_SETTLE_SECONDS, worker.remaining()))
                    raise WorkerStartupFailure(worker.failure("The worker channel closed before this call was sent."))
        except asyncio.CancelledError:
            if generation == self._generation and self._start_task is starting:
                await asyncio.shield(self.reset("Call cancelled."))
            raise
        except Exception as error:
            worker = self._worker
            reason = (
                str(error)
                if isinstance(error, WorkerStartupFailure)
                else worker.failure(f"Cannot start worker ({type(error).__name__}).")
                if worker is not None
                else f"Execution worker startup failed ({type(error).__name__}). This call's code was not sent."
            )
            if generation == self._generation:
                reset = await self.reset(reason)
            else:
                reset = await asyncio.shield(self._resetting) if self._resetting is not None else None
            return not_started(
                reason + ("\n" + reset["content"][0]["text"] if reset is not None and reset.get("isError") else "")
            )
        finally:
            if startup_cancel is not None:
                startup_cancel.cancel()
            if self._start_task is starting:
                self._start_task = None
                self._starting = False
        if generation != self._generation or self._closed:
            reset = await asyncio.shield(self._resetting) if self._resetting is not None else None
            reason = (
                "Call cancelled before code was sent. "
                if signal is not None and signal.is_set()
                else "Execution was reset before code was sent. "
            )
            return not_started(
                reason
                + "Code execution: not started."
                + ("\n" + reset["content"][0]["text"] if reset is not None and reset.get("isError") else "")
            )
        if signal is not None and signal.is_set():
            return not_started("Call cancelled before execution.")
        if code is not None:
            self._journal.record(dict(kind="execution_start", executionId=id_, title=title, code=code))
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        pending = dict(
            id=id_,
            activityEnd=code is None,
            activityScope=activity_scope,
            workerGeneration=generation,
            title=title,
            startedAt=loop.time(),
            output=OutputBuffer(),
            evidence=self._history.current,
            experienceCalls={},
            future=future,
            timer=None,
            cancel=None,
            sent=False,
            userStopped=False,
            waitAllowance=60.0,
            deadline=loop.time() + self.timeout_ms / 1000,
        )

        # A script can wait while a worker thread is inside a native call.
        # Keep the script's allowance separate from every in-flight trace.
        script_deadline = pending["deadline"]
        wait_deadline = 0.0
        command_deadlines = {}

        def stalled():
            self.reset(f"Execution exceeded {self.timeout_ms} ms without native command progress.")

        def schedule():
            if pending["userStopped"] or self._resetting is not None:
                return
            deadline = min(script_deadline, min(command_deadlines.values(), default=script_deadline))
            if pending["timer"] is not None:
                pending["timer"].cancel()
            pending["deadline"] = deadline
            pending["timer"] = loop.call_at(deadline, stalled)

        def account_wait(seconds):
            nonlocal script_deadline, wait_deadline
            # One bounded allowance per invocation. A sleep cannot impersonate command progress.
            if type(seconds) not in (int, float) or not 0 < seconds <= 60:
                return
            extra = min(seconds, pending["waitAllowance"])
            if extra:
                pending["waitAllowance"] -= extra
                script_deadline += extra
                wait_deadline = script_deadline
                schedule()

        def progress(event=None):
            nonlocal script_deadline
            deadline = loop.time() + self.timeout_ms / 1000
            script_deadline = max(deadline, wait_deadline)
            trace = event.get("traceId") if event is not None else None
            if isinstance(trace, str):
                if event["kind"] == "command_start":
                    command_deadlines[trace] = deadline
                else:
                    command_deadlines.pop(trace, None)
            schedule()
            try:
                if on_progress is not None:
                    result = on_progress()
                    if hasattr(result, "__await__"):
                        self._track(result)
            except Exception:
                _LOG.debug("Worker cleanup or notification did not complete.", exc_info=True)

        def cleanup():
            if pending["timer"] is not None:
                pending["timer"].cancel()
            if pending["cancel"] is not None:
                pending["cancel"].cancel()

        pending.update(progress=progress, cleanup=cleanup, account_wait=account_wait)
        schedule()
        self._pending = pending
        if signal is not None:

            async def cancel():
                await signal.wait()
                if self._pending is pending:
                    self.reset("Call cancelled.", cancel_running=True)

            pending["cancel"] = self._track(cancel())
        try:
            try:
                # A write may partially dispatch before raising. Preserve unknown
                # effects on send failure; never replay the request automatically.
                pending["sent"] = True
                if activity_scope is not None and code is not None:
                    # A lost worker might have started using the application before
                    # its reply. A completed script can establish that no use remains.
                    self._activity_workers.setdefault(activity_scope, set()).add(generation)
                write_message(
                    self._writer,
                    dict(
                        code=code,
                        executionId=id_,
                        **({"clearBaselines": True} if clear_tree_baselines.get() else {}),
                        **({"activityScope": activity_scope} if activity_scope is not None else {}),
                    ),
                )
                await self._writer.drain()
            except Exception as error:
                self.reset(f"Cannot send code: {error}")
            return await asyncio.shield(future)
        except asyncio.CancelledError:
            # Cancellation while draining an already-written request has the
            # same unknown effects and retirement barrier as awaiting its result.
            # Once the worker result is committed, a later call may own the worker.
            if self._pending is pending:
                await asyncio.shield(self.reset("Call cancelled.", cancel_running=True))
            raise

    def _stop_by_user(self, execution_id):
        pending = self._pending
        if self._resetting is not None or pending is None:
            return
        if pending["id"] != execution_id or pending["userStopped"]:
            return
        pending["userStopped"] = True
        pending["timer"].cancel()
        loop = asyncio.get_running_loop()
        pending["deadline"] = loop.time() + CLEANUP_TIMEOUT_SECONDS
        pending["timer"] = loop.call_at(pending["deadline"], self.reset, "Worker did not settle after Esc.")
        try:
            write_message(self._writer, {"cancelExecutionId": execution_id})
        except (OSError, RuntimeError):
            self.reset("Lost worker connection while stopping execution.")

    def configure_preview(self, output):
        if self._writer is not None and not self._writer.is_closing():
            try:
                write_message(self._writer, {"previewOutput": output})
            except (RuntimeError, OSError):
                _LOG.debug("Preview producer disconnected.", exc_info=True)

    def _select_preview(self, target, application=False):
        if self.preview_stream is not None:
            try:
                self.preview_stream.select(target, application)
            except Exception:  # noqa: BLE001 - viewer callbacks do not own execution receipts
                _LOG.debug("Window preview selection failed.", exc_info=True)

    async def _start(self):
        if self._child is not None:
            if self._worker is not None and self._worker.failed:
                worker = self._worker
                await worker.settle()
                raise WorkerStartupFailure(worker.failure("The worker channel closed."))
            return
        worker = WorkerLifecycle(self._generation, self.timeout_ms / 1000, self._track, self._journal.record)
        self._worker = worker
        env = dict(
            os.environ,
            COMPUTER_USE_WINDOW_PREVIEW="1" if self.preview_stream is not None else "",
            COMPUTER_USE_REMOTE_PREVIEW="1" if self.on_preview is not None else "",
            COMPUTER_USE_DEMO_FOREGROUND="1" if self.demo_foreground else "0",
            COMPUTER_USE_LIFETIME_FD="4",
            COMPUTER_USE_WORKER_PROTOCOL=FRAMED_PROTOCOL,
            **{READY_ENV: "1", PIPELINE_TAG_ENV: "1"},
        )
        worker_args = ("--allow-global-input" if self.allow_global_input else "--no-allow-global-input",)
        if self.input_mode != "default":
            worker_args += ("--input-mode", self.input_mode)
        if os.name == "nt":
            from .windows_input import GUARD_ENV, WorkerGuards
            from .windows_worker import WorkerInterpreterOutsideJob, start_windows_worker

            guards = WorkerGuards()
            env[GUARD_ENV] = "1"

            def spawned(child, job, listener):
                self._child = child
                worker.attach(child)

                async def exited():
                    try:
                        await worker.exited
                        await job.wait_empty()
                    finally:
                        job.close()
                        try:
                            await guards.close()
                        finally:
                            await listener.wait_closed()

                self._exited = self._track(exited())

            try:
                child, self._reader, self._writer, job, listener = await start_windows_worker(
                    env,
                    module_args=worker_args,
                    stderr=asyncio.subprocess.PIPE,
                    on_spawned=spawned,
                    timeout=worker.remaining(),
                )
            except Exception as error:
                await worker.settle(min(EXIT_SETTLE_SECONDS, worker.remaining()))
                worker.stop_startup()
                # Only a typed launcher refusal admits its fixed safe reason.
                # Unknown exceptions may carry code, credentials or provider
                # values in __str__; retain their type, never their body.
                detail = (
                    f"{WorkerInterpreterOutsideJob.code}: {WorkerInterpreterOutsideJob.detail}"
                    if isinstance(error, WorkerInterpreterOutsideJob)
                    else f"The worker could not connect ({type(error).__name__})."
                )
                raise WorkerStartupFailure(worker.failure(detail)) from None

            self._track(self._receive(child, self._reader, worker, guards))
            await self._wait_ready(worker)
            return
        parent_value, child_socket = socket.socketpair()
        life_read, life_write = os.pipe()
        try:
            child = await asyncio.create_subprocess_exec(
                sys.executable,
                *driver_exec.interpreter_flags(),
                driver_exec.__file__,
                str(child_socket.fileno()),
                str(life_write),
                sys.executable,
                *driver_exec.interpreter_flags(),
                "-m",
                "computer_use_mcp.runtime",
                *worker_args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
                pass_fds=(child_socket.fileno(), life_write),
                env=env,
            )
        except BaseException:
            parent_value.close()
            os.close(life_read)
            raise
        finally:
            child_socket.close()
            os.close(life_write)
        self._child = child
        worker.attach(child)
        parent_value.setblocking(False)
        self._reader, self._writer = await asyncio.open_connection(sock=parent_value, limit=12 * 1024 * 1024)
        lifetime = asyncio.StreamReader()
        transport, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(lifetime), os.fdopen(life_read, "rb", buffering=0)
        )

        async def exited():
            try:
                await worker.exited
                while await lifetime.read(65536):
                    pass
            finally:
                transport.close()

        self._exited = self._track(exited())
        self._track(self._receive(child, self._reader, worker))
        await self._wait_ready(worker)

    async def _wait_ready(self, worker):
        if worker.generation != self._generation:
            return
        try:
            ready = await asyncio.wait_for(asyncio.shield(worker.ready), worker.remaining())
        except TimeoutError:
            worker.failed = True
            raise WorkerStartupFailure(worker.failure("Timed out waiting for worker readiness.")) from None
        if not ready and worker.generation == self._generation:
            raise WorkerStartupFailure(worker.failure())

    async def _receive(self, child, reader, worker, guards=None):
        pipeline_lines = {}
        error = None
        try:
            while True:
                message = await read_message(reader, encoded_pipeline=True, pipeline_lines=pipeline_lines)
                if message is None:
                    break
                if self._child is not child:
                    continue
                if isinstance(message, EncodedPipelineDiagnostic):
                    self._journal.record_pipeline(message.line, message.byte_count)
                    continue
                if isinstance(message, EncodedObservationDiagnostic):
                    self._journal.record_observation(message.header_json, message.result_json)
                    if self._pending is not None and message.event["executionId"] == self._pending["id"]:
                        self._pending["progress"](message.event)
                    continue
                if not isinstance(message, dict):
                    raise ValueError("Execution process returned invalid output.")
                if message.get("ready") is True:
                    worker.mark_ready()
                elif guards is not None and ("reserveInputGuard" in message or "releaseInputGuard" in message):
                    writer = self._writer
                    guards.handle(message, lambda response, stream=writer: write_message(stream, response))
                elif "previewTarget" in message:
                    target = message["previewTarget"]
                    if target is None or isinstance(target, str):
                        self._select_preview(target, message.get("applicationPreview") is True)
                elif "preview" in message:
                    if is_preview_event(message["preview"]):
                        try:
                            if self.on_preview is not None:
                                self.on_preview(message["preview"])
                        except Exception:
                            _LOG.debug("Worker cleanup or notification did not complete.", exc_info=True)
                elif "diagnostic" in message:
                    event = message["diagnostic"]
                    if isinstance(event, dict):
                        self._journal.record({**event, "executionId": message.get("executionId")})
                        pending = self._pending
                        if pending is not None and message.get("executionId") == pending["id"]:
                            kind = event.get("kind")
                            if pending["evidence"] is not None:
                                pending["evidence"].record_event(event)
                            if kind in ("command_start", "command_end"):
                                pending["progress"](event)
                            elif kind == "script_wait":
                                pending["account_wait"](event.get("seconds"))
                            elif kind == "experience_call":
                                pending["experienceCalls"][event["index"]] = event["call"]
                elif "pinRead" in message:
                    pending = self._pending
                    if pending is not None and message.get("executionId") == pending["id"]:
                        pending["output"].pin_read(message["pinRead"])
                elif "output" in message or "receipt" in message:
                    pending = self._pending
                    if pending is None or message.get("executionId") != pending["id"]:
                        continue
                    receipt = message.get("receipt")
                    if isinstance(receipt, dict) and pending["evidence"] is not None:
                        pending["evidence"].record_receipt(receipt)
                    # Omitted receipts and admitted reprints both update the
                    # interruption notice. Only original receipts count as input.
                    if isinstance(message.get("receiptNotice"), str):
                        pending["receiptNotice"] = message["receiptNotice"]
                    if "output" not in message:
                        continue
                    if not is_output(message["output"]):
                        raise ValueError("Execution process returned invalid output.")
                    block = message["output"]
                    self._journal.record(
                        dict(
                            kind="output",
                            executionId=pending["id"],
                            content=dict(type="image", mimeType=block["mimeType"])
                            if block["type"] == "image"
                            else block,
                        )
                    )
                    if message.get("readResult") is True:
                        pending["output"].append_read(block["text"])
                    else:
                        # This stream is only an interruption fallback. It may merge receipts
                        # with extra newlines where the final reply interleaves observations.
                        # Keep a bounded prefix and continue receiving receipts and the reply.
                        if not pending.get("streamLimit"):
                            pending["streamLimit"] = pending["output"].append_if_fits(
                                block, message.get("mergeText") is True, stdout=message.get("stdout") is True
                            )
                else:
                    execution_id = message.pop("executionId", None)
                    if self._pending is None or execution_id != self._pending["id"]:
                        continue
                    if not isinstance(message.get("content"), list) or any(
                        not is_output(block) for block in message["content"]
                    ):
                        raise ValueError("Execution process returned invalid output.")
                    draining = self._pending.get("draining")
                    if draining is not None:
                        # Reset owns this reply. Acknowledge the terminal state but
                        # never publish observations into the next worker generation.
                        draining.set_result(message)
                        return
                    self._finish(message)
        except Exception as failure:
            error = failure
        if self._child is not child:
            return
        worker.failed = True
        pending = self._pending
        sent = pending is not None and pending["sent"]
        deadline = pending["deadline"] if pending is not None else worker.deadline
        remaining = max(0, deadline - asyncio.get_running_loop().time())
        await worker.settle(
            min(EXIT_SETTLE_SECONDS, remaining) if not worker.started or pending else EXIT_SETTLE_SECONDS
        )
        if self._child is not child:
            return
        detail = f"Worker communication failed ({type(error).__name__})." if error is not None else None
        reason = worker.failure(detail, sent=sent, include_dispatch=False)
        self._journal.record(
            dict(
                kind="worker_failure",
                workerGeneration=worker.generation,
                workerPid=child.pid,
                phase="startup" if not worker.started else "execution" if sent else "idle",
                returncode=child.returncode,
                reason=reason,
            )
        )
        worker.stop_startup()
        if worker.started:
            self.reset(reason)

    @staticmethod
    def _stopped_output(result, streamed, meta, *, message=USER_STOP_NOTICE):
        """Keep Esc visible without exceeding the same budget as other diagnostics."""
        receipts = meta.get("stopReceipts")
        if receipts:
            message += "\n" + receipts
        notice = {"type": "text", "text": message}
        if OutputBuffer().admits(notice, *result["content"]):
            result["content"].insert(0, notice)
            for key in ("observationBlocks", "observationContext"):
                if key in meta:
                    meta[key] = [{**mark, "index": mark["index"] + 1} for mark in meta[key]]
            return
        # Only the matching stream has trustworthy stdout spans. Reordering
        # or superseding observations can change the worker's final layout.
        output = streamed
        if result["content"] != output.content:
            output = OutputBuffer()
            for block in result["content"]:
                output.append(block)
        marks = meta.get("observationBlocks", ())
        original = {mark["index"]: result["content"][mark["index"]]["text"] for mark in marks}
        if output.append_terminal_diagnostic(message):
            meta["terminalSuffixChars"] = len(message)
        else:
            output.reclaim_stdout_for_diagnostic(message)
            previous = meta.get("terminalDiagnostic")
            meta["terminalDiagnostic"] = f"{message}\n{previous}" if previous else message
        result["content"] = output.content.copy()
        meta["observationBlocks"] = [
            mark for mark in marks if output.content[mark["index"]]["text"] == original[mark["index"]]
        ]
        if "observationContext" in meta:
            retained = {mark["index"] for mark in meta["observationBlocks"]}
            meta["observationContext"] = [row for row in meta["observationContext"] if row["index"] in retained]

    def _finish(self, result, *, interrupted=False):
        pending, self._pending = self._pending, None
        if pending is None:
            return
        no_longer_held = []
        for scope, completion in result.pop("completedActivity", {}).items():
            self._completed_activity.setdefault(scope, []).extend(completion["reports"])
            if not completion["retained"]:
                no_longer_held.append(scope)
        pending_scope = pending.get("activityScope")
        if result.pop("activityRetained", None) is False and pending_scope:
            no_longer_held.append(pending_scope)
        for scope in no_longer_held:
            generations = self._activity_workers.get(scope)
            if generations:
                generations.discard(pending["workerGeneration"])
                if not generations:
                    self._activity_workers.pop(scope, None)
        if pending.get("activityEnd"):
            pending["cleanup"]()
            if not pending["future"].done():
                pending["future"].set_result(result)
            return
        worker_meta = result.get("_meta", {}).get("computer-use", {})
        if interrupted:
            # Streamed text was never acknowledged as an observation. A
            # tree-like print must not fall through to legacy history trimming.
            worker_meta["observationBlocks"] = []
            worker_meta.pop("observationContext", None)
        elif pending["userStopped"]:
            # Esc may rewrite the final block and its diagnostic.
            worker_meta.pop("terminalSuffixChars", None)
            worker_meta.pop("captureNotices", None)
            self._stopped_output(
                result, pending["output"], worker_meta,
                message=cooperative_stop_notice(pending["evidence"].snapshot()),
            )
            result["isError"] = True
        duration = (asyncio.get_running_loop().time() - pending["startedAt"]) * 1000
        self._journal.record(
            dict(
                kind="execution_end",
                executionId=pending["id"],
                durationMs=duration,
                isError=result.get("isError", False),
                content=[
                    dict(type="image", mimeType=block["mimeType"], bytes=len(block["data"]) * 3 // 4)
                    if block["type"] == "image"
                    else block
                    for block in result["content"]
                ],
            )
        )
        completion = "finished"
        terminal = result
        if interrupted:
            draining = pending.get("draining")
            if draining is not None and draining.done():
                terminal = draining.result()
            else:
                completion = "unknown" if pending["sent"] else "not_started"
        else:
            pending["evidence"].link_delivered(result["content"], worker_meta.get("observationBlocks", ()))
        progress = self._history.finish(
            completion, stopped=pending["userStopped"], interrupted=interrupted,
            failed=terminal.get("isError"), failure=terminal.get("_meta", {}).get("computer-use", {}).get("failure"),
        )
        calls = [
            {**call, "status": "unknown"} if call["status"] == "running" else call
            for call in pending["experienceCalls"].values()
        ]
        diagnostic_fields = (
            "receipts", "failure", "dragResults", "verification", "terminalDiagnostic", "terminalSuffixChars",
            "captureNotices", "captureFloor", "observationBlocks", "observationContext",
        )
        result["_meta"] = {
            **result.get("_meta", {}),
            "computer-use": {
                **self._journal.metadata(),
                # Detailed diagnostics belong to this result. Recovery retains a short progress record.
                **{key: worker_meta.get(key) for key in diagnostic_fields if key in worker_meta},
                **({"experienceCalls": calls} if calls else {}),
                "executionId": pending["id"],
                "durationMs": duration,
                "progress": progress,
                **({"title": pending["title"]} if pending["title"] else {}),
            },
        }
        # A later script error leaves earlier captures in this worker.
        # Interrupted streams and Esc can instead replace or reorder blocks.
        if not interrupted and not pending["userStopped"]:
            # The worker cannot attach this via stdout or result metadata. Match
            # only the current command's native trace and its completed receipt.
            evidence = pending["evidence"]
            if (not result.get("isError") and evidence.page_click is not None
                    and evidence.step_count == evidence.receipt_count == 1):
                click = evidence.page_click.evidence()
                if click is not None:
                    result["_meta"]["computer-use"]["pageClick"] = click
            if not result.get("isError") and "observedWindow" in worker_meta:
                for field in ("observedWindow", "observedImage"):
                    if field in worker_meta:
                        result["_meta"]["computer-use"][field] = worker_meta[field]
            if not result.get("isError") and worker_meta.get("readback"):
                result["_meta"]["computer-use"]["readback"] = worker_meta["readback"]
            omitted = worker_meta.get("omittedObservationBlocks")
            if omitted:
                result["_meta"]["computer-use"]["omittedObservationBlocks"] = omitted
        pending["cleanup"]()
        if not pending["future"].done():
            pending["future"].set_result(result)

    def _cancel_write(self, pending):
        """Give an active SDK write a bounded chance to release its input and report it."""
        if pending is None or not pending["sent"]:
            return None
        if pending["evidence"] is None or not pending["evidence"].writing:
            return None
        if self._writer is None or self._child is None or self._child.returncode is not None:
            return None
        # Esc already sent the stop. A concurrent RPC cancellation still
        # needs the same write's release and terminal evidence.
        if not pending["userStopped"]:
            try:
                write_message(self._writer, {"cancelExecutionId": pending["id"]})
            except (OSError, RuntimeError):
                return None
        pending["draining"] = asyncio.get_running_loop().create_future()
        return pending["draining"]

    def _terminate_worker(self):
        child, self._child = self._child, None
        if child is not None and child.returncode is None:
            try:
                child.kill()
            except ProcessLookupError:
                _LOG.debug("Worker cleanup or notification did not complete.", exc_info=True)
        if self._writer is not None:
            self._writer.close()
            self._writer = None
        self._reader = None

    def reset(self, reason="Execution reset requested.", *, recover_request=None, cancel_running=False):
        # A late automatic reset must not discard a different script's state.
        if recover_request is not None and (not self._request or self._request[0] != recover_request):
            return completed({"content": []})
        if self._resetting is not None:
            return asyncio.shield(self._resetting)
        # Once code was sent, resetting Python state cannot prove how far that
        # code ran. Keep that execution fact alongside any streamed receipts.
        pending = self._pending
        draining = self._cancel_write(pending) if cancel_running or recover_request is not None else None
        self._select_preview(None)
        if pending is None and self._history.current is not None:
            # Startup was reserved, but no bytes of this request reached the worker.
            self._history.finish("not_started", failed=True)
        self._generation += 1
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.stop_startup()
        starting = self._start_task
        if draining is None:
            self._terminate_worker()
        earlier = self._retiring if self._retiring is not None else self._exited
        self._exited = None
        if pending is not None:
            pending["cleanup"]()

        async def retire():
            if draining is not None:
                # This wait uses part of the existing reset timeout. Preserve
                # the normal hard retirement barrier for an unresponsive task.
                await asyncio.wait((draining,), timeout=min(0.75, CLEANUP_TIMEOUT_SECONDS / 2))
            if starting is not None:
                try:
                    await asyncio.shield(starting)
                except Exception:
                    _LOG.debug("Worker cleanup or notification did not complete.", exc_info=True)
                if self._start_task is starting:
                    self._start_task = None
                    self._starting = False
            # Process creation yields in Python. A reset during that yield must
            # retire the newly created worker before admitting any later call.
            late_worker, self._worker = self._worker, None
            if late_worker is not None:
                late_worker.stop_startup()
            self._terminate_worker()
            exited, self._exited = self._exited, None
            if earlier is not None:
                await asyncio.shield(earlier)
            if exited is not None and exited is not earlier:
                await asyncio.shield(exited)
            if worker is not None and worker.exited is not None:
                await asyncio.shield(worker.exited)
            if late_worker is not None and late_worker.exited is not None and late_worker is not worker:
                await asyncio.shield(late_worker.exited)

        retired = self._track(retire())
        self._retiring = retired

        async def reset():
            failure = None
            try:
                if retired is not None:
                    await asyncio.wait_for(asyncio.shield(retired), CLEANUP_TIMEOUT_SECONDS)
            except TimeoutError:
                failure = "Native cleanup: pending. Capture stop: unknown."
            except Exception as error:
                failure = str(error)
            if retired is None or retired.done():
                if self._retiring is retired:
                    self._retiring = None
            elif retired is not None:

                def clear(_):
                    if self._retiring is retired:
                        self._retiring = None

                retired.add_done_callback(clear)
            evidence = pending["evidence"] if pending is not None else None
            dispatch = None
            if pending is not None:
                if draining is not None and draining.done():
                    dispatch = "Code dispatch: sent. Worker finished. Reply interrupted."
                elif pending["sent"]:
                    dispatch = "Code dispatch: sent. Completion: unknown."
                else:
                    dispatch = "Code dispatch: not sent."
            parts = (
                USER_STOP_NOTICE if pending is not None and pending["userStopped"] else "",
                reason, dispatch, evidence.pending_notice() if evidence is not None else "",
                pending.get("receiptNotice") if pending is not None else "",
                failure if failure is not None else RESET_NOTICE,
            )
            message = "\n".join(part for part in parts if part)
            result = execution_error(message)
            if pending is not None:
                output = pending["output"]
                metadata = {}
                result["content"] = output.final_content(message, metadata=metadata)
                if "terminalDiagnostic" not in metadata:
                    metadata["terminalSuffixChars"] = len(message)
                result["_meta"] = {"computer-use": metadata}
            self._journal.record(dict(kind="execution_reset", reason=reason, complete=failure is None))
            self._finish(result, interrupted=True)
            if failure is not None:
                reply = execution_error(failure)
            else:
                try:
                    if self.on_preview is not None:
                        self.on_preview(dict(kind="reset"))
                except Exception:
                    _LOG.debug("Worker cleanup or notification did not complete.", exc_info=True)
                reply = dict(
                    content=[
                        dict(
                            type="text",
                            text=(
                                "Execution session reset. Python variables, App/Element handles and "
                                "observations cleared. Capture streams stopped."
                            )
                            + (" Preview reset requested." if self.on_preview is not None else ""),
                        )
                    ]
                )
            if self._last_progress is not None:
                metadata = self.read_progress()
                for key in ("progress", "interruptedProgress"):
                    if key in metadata:
                        metadata[key] = without_delivery(metadata[key])
                if self._request:
                    request_id, session_id, execution_id = self._request
                    record = metadata["progress"]
                    if (session_id, execution_id) == (record["sessionId"], record["executionId"]):
                        metadata["progressRequestId"] = request_id
                reply["_meta"] = {"computer-use": metadata}
                reply["content"][0]["text"] += interruption_notice(metadata)
            return reply

        task = asyncio.create_task(reset())
        self._resetting = task

        def clear(_):
            if self._resetting is task:
                self._resetting = None

        task.add_done_callback(clear)
        # A disconnected caller may stop waiting. The session still owns
        # worker retirement and the completion receipt for the interrupted call.
        return asyncio.shield(task)

    def close(self):
        self._closed = True
        return self.reset("MCP connection closed.")
