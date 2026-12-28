# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read one decision while the single desktop worker consumes committed actions."""

import asyncio
import base64
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, aclosing, asynccontextmanager, nullcontext
from uuid import uuid4

from computer_use.client.execution import ExecutionCancellation, SessionExecutor, execution_scope
from computer_use.diagnostics import local_failure
from computer_use.interaction.read.views.notices import notice_batch, notice_image
from computer_use.protocol.validation import capture_key_normalization
from computer_use.session.events import listen_to_input_checks
from computer_use.session.results import display_read_results
from computer_use.short_commands import Command, CommandSession, Parser, steps

from .connection import interruption, turn_updates
from .ordinary_display import observation_text, read_text
from .ordinary_feedback import control_input, edit_field


def _display(blocks, value):
    if hasattr(value, "screenshot") and hasattr(value, "text"):
        text = observation_text(value)
        notice = notice_image(value)
        if notice:
            text += "\n首图是操作后短暂出现的应用提示，仅供阅读，不可用作点击坐标。"
            if value.screenshot:
                text += "末图是当前操作界面。"
        blocks.append({"type": "text", "text": text})
        for image in (notice, value.screenshot):
            if image:
                data = base64.b64encode(image).decode("ascii")
                blocks.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + data}})
    else:
        blocks.append({"type": "text", "text": read_text(value)})


def _panel_control(text):
    if text in {"BLOCKED", "DONE", "UNVERIFIED"}:
        return True
    return text.startswith("ASK ") and len(text.splitlines()) == 1 and bool(text[4:].strip())


async def _watch(computer, emit):
    """Subscribe only to frame metadata. Explicit reads own the images and their bindings."""
    from computer_use_mcp.preview import window_preview

    previous = None
    try:
        async with window_preview(computer) as preview:
            while True:
                frame = await preview.snapshot(current=True, metadata=True)
                if not frame["available"]:
                    previous = None
                else:
                    identity = frame["generation"], frame["contentVersion"]
                    if identity != previous:
                        emit(
                            "preview_changed",
                            {
                                "generation": identity[0],
                                "sequence": frame["sequence"],
                                "received": time.monotonic(),
                                "same_target": previous is not None and previous[0] == identity[0],
                            },
                        )
                        previous = identity
                await asyncio.sleep(0.125)
    except Exception as exc:  # noqa: BLE001 - a missing optional viewer does not disable SDK reads
        emit("preview_unavailable", {"reason": type(exc).__name__})


class DesktopWorker:
    """Own synchronous SDK calls and their native cancellation/cleanup channel."""

    def __init__(self, executor_factory):
        self.factory = executor_factory
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ordinary-desktop")
        self.owner = SessionExecutor(loop=asyncio.get_running_loop())
        self.session = None
        self.cancel = None
        self._batch = None
        self._scope = None

    def begin(self, notices):
        self.cancel = ExecutionCancellation()
        self._batch = notices

    def _call(self, callback, display):
        # Enter and close on the same single worker. Display callbacks remain
        # local to a step, even when the SDK shares its pending observation.
        if self._batch is not None and self._scope is None:
            self._scope = ExitStack()
            self._scope.enter_context(notice_batch(self._batch.append))
            self._scope.enter_context(execution_scope(self.owner, self.cancel, batch_observations=True))
        scope = nullcontext() if self._scope else execution_scope(self.owner, self.cancel)
        with scope, display_read_results(display):
            if self.session is None:
                self.session = CommandSession(self.factory())
            return callback(self.session)

    async def call(self, callback, display=None):
        future = asyncio.get_running_loop().run_in_executor(
            self.pool, self._call, callback, display or (lambda _: None)
        )
        try:
            return await asyncio.shield(future)
        except asyncio.CancelledError:
            self.cancel.cancel()
            # Let the caller collect an in-flight receipt before propagating cancellation.
            try:
                receipt = await asyncio.shield(future)
                if receipt is None or not isinstance(receipt, dict):
                    raise asyncio.CancelledError
                return receipt
            finally:
                await self.cancel.drain()

    @asynccontextmanager
    async def preview(self, enabled, emit):
        if not enabled:
            yield
            return
        self.cancel = ExecutionCancellation()
        computer = await self.call(lambda session: session.executor.computer, [])
        reader = asyncio.create_task(_watch(computer, emit))
        try:
            yield
        finally:
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)

    def _clear(self, reset):
        scope, self._scope, self._batch = self._scope, None, None
        with scope or nullcontext():
            if self.session:
                if reset:
                    self.session.reset()
                else:
                    self.session.executor.abort_stream()

    async def clear(self, *, reset):
        if self.session or self._batch is not None:
            await asyncio.get_running_loop().run_in_executor(self.pool, self._clear, reset)

    async def close(self):
        try:
            await self.clear(reset=True)
            await self.owner.aclose()
        finally:
            self.pool.shutdown()


class _CommandError(ValueError):
    """A recoverable response error. Provider exceptions must never become command feedback."""


class Decision:
    """A queue is private to one completion. No generator or model retry can replay it."""

    def __init__(self, agent, *, start_batch=None, after_dispatch=False, progress=None, reviewed=None):
        self.agent = agent
        self.after_dispatch = after_dispatch
        self.progress = progress
        self.reviewed = reviewed
        self.repeat_review = None
        self.scroll_skipped = False
        self.first_command = None
        self.failure_deferred = False
        self.syntax_error = False
        self._invalid_tail = False
        self._attempted_end = None
        self.parser = Parser()
        self.worker = agent.worker
        self.queue = asyncio.Queue(maxsize=8)
        self.receipts = []
        self.saved_text = {}
        self.actions = []
        self.field = None
        self.blocks = []
        self.reads = []
        self.notices = []
        self.failed_index = None
        self._stop = threading.Event()
        self._closed = False
        self._producer = None
        self.start_batch = start_batch
        self.output = []
        self.end = None
        self.control = None
        self.error = None
        self.changed = False
        self.tokens = None
        self.usage = {}
        self.trace = agent.trace
        self._reasoning = [] if getattr(self.trace, "reasoning_filter", None) else None
        self.number = self.trace.round + 1 if self.trace else 0
        self._trace_task = self.trace.task if self.trace else None
        self._origin = self.trace.origin if self.trace else None

    def _check_result(self, index, state, detail=""):
        """Only a definite, step-bound failure can stop further inputs."""
        if not self._closed and state == "failed" and self.failed_index is None:
            self.failed_index = index
            self.error = detail or "输入检查确认失败。"
            if self._producer is not None and not self._producer.done():
                self._producer.cancel()
            if self.queue.empty():
                self.queue.put_nowait(None)
        if self.trace:
            self.trace.record(
                "input_check",
                number=self.number,
                task=self._trace_task,
                index=index,
                state=state,
                detail=detail,
                late=self._closed,
                atMs=(time.perf_counter() - self._origin) * 1000,
            )

    def _before_input(self):
        if self._stop.is_set():
            raise local_failure("An earlier input failed. This input was not dispatched.", "execution_failed")

    @property
    def syntax_only(self):
        """An automatic refresh can follow a parse error without any requested step running."""
        return self.syntax_error and all(row.get("automatic") for row in self.receipts)

    @property
    def history_output(self):
        """Keep the raw model output in the trace, only accepted command text in context."""
        if self.syntax_only or (self.error and not self.receipts):
            return ""
        stopped_early = self.error or self.repeat_review or self.scroll_skipped
        output = "".join(self.output)
        if self.failure_deferred or (stopped_early and self._attempted_end is not None):
            output = output.lstrip()[: self._attempted_end or 0].rstrip()
        elif self._invalid_tail:
            output = output.lstrip()[: self.parser.prefix_end].rstrip()
        elif self.parser.recovered:
            return self.parser.recovered
        return self.parser.history_text(output)

    def mark(self, phase, op=None, **extra):
        self.agent.emit("short_command", {"phase": phase, "at_ns": time.monotonic_ns(), "op": op, **extra})

    def _trace_response(self, *, partial):
        usage = {"tokens": self.tokens} if self.tokens is not None else {}
        if self._reasoning:
            # Join before redaction so a credential split across deltas cannot leak.
            usage.update(reasoning="".join(self._reasoning), partial=partial)
        self.trace.response(self.number, "".join(self.output), (), **usage)

    async def _read(self, messages):
        self.mark("generation_start")
        if self.trace:
            self.trace.model_start(self.number)
            if self.trace.log:
                self.trace.record("model_input", number=self.number, messages=tuple(messages))
        parser = self.parser
        pending = []
        control_line = None
        finish_reason = None

        def parsed(commands):
            try:
                yield from commands
            except ValueError as exc:
                self._invalid_tail = True
                raise _CommandError(str(exc)) from exc

        async def ready(commands):
            for command in parsed(commands):
                self.mark("ready", command.op)
                if self.trace:
                    if parser.recovered:
                        self.trace.record("format_recovered", number=self.number, name=command.op)
                    elif parser.repaired_text is command:
                        self.trace.record(
                            "format_recovered", number=self.number, name=command.op, reason="text_control"
                        )
                    if fix := parser.normalization:
                        self.trace.record(
                            "command_normalized",
                            number=self.number,
                            name=command.op,
                            source=fix.source,
                            normalized=fix.normalized,
                            reason=fix.reason,
                        )
                    self.trace.record("command_ready", number=self.number, name=command.op, end=command.end)
                # Capture the parser's offset now. Generation can be several
                # commands ahead by the time the consumer learns of a failure.
                item = command, parser.prefix_end if command.end == "|" else None
                if self.agent.buffered:
                    pending.append(item)
                else:
                    await self.queue.put(item)

        try:
            stream = self.agent.model.stream(messages=messages, tools=[])
            async with aclosing(stream) as chunks:
                async for chunk in chunks:
                    if self._reasoning is not None:
                        piece = getattr(chunk, "reasoning_content", None)
                        if isinstance(piece, str) and piece:
                            self._reasoning.append(piece)
                    # A usage-only final chunk can follow the actual stop marker.
                    reason = getattr(chunk, "finish_reason", None)
                    if reason and (reason != "null" or finish_reason is None):
                        finish_reason = reason
                    usage = getattr(chunk, "usage_metadata", None)
                    if isinstance(usage, dict):
                        self.tokens = usage.get("total_tokens") or self.tokens
                    if self.trace and self.trace.log and usage:
                        for key in (
                            "input_tokens",
                            "output_tokens",
                            "total_tokens",
                            "cache_read_tokens",
                            "cache_creation_input_tokens",
                            "prompt_tokens",
                            "completion_tokens",
                        ):
                            count = usage.get(key) if isinstance(usage, dict) else getattr(usage, key, None)
                            if isinstance(count, int):
                                self.usage[key] = count
                    delta = getattr(chunk, "content", None)
                    if not isinstance(delta, str) or not delta:
                        continue
                    if self.trace and not self.output:
                        self.trace.record("first_delta", number=self.number)
                    self.mark("delta", text=delta)
                    self.output.append(delta)
                    if control_line is None and delta.strip():
                        control_line = delta.lstrip()[0].isupper()
                    if not control_line:
                        await ready(parser.feed(delta))
            self.mark("generation_end")
            partial = finish_reason not in (None, "stop", "end_turn", "stop_sequence")
            if self.trace:
                self._trace_response(partial=partial)
            if partial:
                raise _CommandError("Model output was interrupted. Check prior receipts before continuing.")
            text = "".join(self.output).strip()
            waiting = self.agent.speech and text == "WAIT"
            if waiting or (self.agent.panel and _panel_control(text)):
                self.control = text
            else:
                if control_line:
                    # An uppercase opening may also be narration. Only examine it
                    # after a clean stop has ruled out an actual panel control.
                    await ready(parser.feed(text))
                await ready(parser.finish())
            for command in pending:
                await self.queue.put(command)
        except Exception as exc:  # noqa: BLE001 - keep the prefix and expose transport/protocol errors
            await self.queue.put(exc)
        await self.queue.put(None)

    async def _current(self):
        updates = turn_updates.get()
        if updates:
            await updates.wait_ready()
            self.changed = updates.changed
        stopped = interruption.get()
        if self.worker.cancel.cancelled.is_set() or (stopped and stopped.is_set()):
            raise asyncio.CancelledError
        return not self.changed

    async def _step(self, step, *, automatic=False):
        # A hosted batch waits for the framework tool before its first SDK call.
        # Recheck the speech revision and cancellation after that boundary.
        if self.start_batch is not None:
            await self.start_batch(step.op)
            self.start_batch = None
        if not await self._current():
            return False
        if self.agent.pause:
            paused = await self.agent.pause.wait(self.agent.emit)
            if paused:
                self.error = self.error or paused
            if paused or not await self._current():
                return False
        if not automatic and self._stop.is_set():
            return False
        if self.trace:
            key = uuid4().hex
            block_start = len(self.blocks)
            arguments = {"target": str(step.target), "end": step.end}
            if step.scope:
                arguments["scope"] = str(step.scope)
            self.trace.call(self.number, key, step.op, arguments)
            self.trace.tool_start(key)

        def display(value):
            if not automatic and step.op in ("read", "apps", "windows", "observe"):
                self.reads.append((step, len(self.blocks)))
            _display(self.blocks, value)
            if step.op == "observe":
                self.field = edit_field(self.actions, value)

        loop = asyncio.get_running_loop()

        key_changes = None

        def execute(session):
            nonlocal key_changes
            index = session.index + 1

            def report(state, detail=""):
                # An SDK coroutine may be about to send input in this very
                # loop turn. Close the gate before scheduling bookkeeping.
                if state == "failed" and not self._closed:
                    self._stop.set()
                if not loop.is_closed():
                    loop.call_soon_threadsafe(self._check_result, index, state, detail)

            with listen_to_input_checks(report, self._before_input):
                if not automatic and self._stop.is_set():
                    return session.failure(step.op, local_failure("Skipped after an earlier failed check."))
                if step.op == "key" and self.trace and self.trace.log:
                    with capture_key_normalization() as key_changes:
                        return session.execute(step)
                return session.execute(step)

        started = time.monotonic()
        self.agent.emit("tool_call", {"name": step.op, "arguments": {"title": step.op}})
        self.mark("sdk_start", step.op)
        try:
            receipt = await self.worker.call(execute, display)
        except asyncio.CancelledError as error:
            cause = self.worker.cancel.interrupted_input or getattr(error, "input_failure", None)
            receipt = {"op": step.op, "ok": False, "effect": "possible"}
            if self.worker.session and cause is not None:
                receipt = self.worker.session.failure(step.op, cause)
            self.receipts.append(receipt)
            if self.trace:
                self.trace.receipt(key, receipt, "error")
            self.agent.emit(
                "tool_cancelled", {"name": step.op, "error": "已停止，操作可能已派发。", "receipt": receipt}
            )
            raise
        finally:
            self.mark("sdk_end", step.op)
            for source, normalized, changes in key_changes or ():
                self.trace.record(
                    "command_normalized",
                    number=self.number,
                    callId=key,
                    name=step.op,
                    source=source,
                    normalized=normalized,
                    reason="key_spelling",
                    changes=changes,
                )
            if self.trace and len(self.blocks) > block_start:
                self.trace.record(
                    "observation", number=self.number, callId=key, name=step.op, blocks=self.blocks[block_start:]
                )
        if self.agent.pause:
            intent = {
                "type": "insert",
                "type_part": "insert",
                "fill": "replace",
                "double": "click",
                "right": "click",
            }.get(step.op, step.op)
            self.agent.pause.record_input(started, time.monotonic(), {"receipts": [dict(receipt, intent=intent)]})
        if automatic:
            receipt["automatic"] = True
        self.receipts.append(receipt)
        if self.trace:
            self.trace.receipt(key, receipt, "result" if receipt["ok"] else "error")
        result = {
            "isError": not receipt["ok"],
            "_meta": {"computer-use": {"receipts": [receipt]}},
            "content": [{"type": "text", "text": json.dumps(receipt, ensure_ascii=False, default=str)}],
        }
        self.agent.emit("tool_result", {"name": step.op, "result": result})
        if self.worker.cancel.cancelled.is_set():
            raise asyncio.CancelledError
        if not receipt["ok"]:
            self.error = self.error or receipt["error"]
            return False
        if "saved" in receipt and step.op in {"memo", "read"}:
            # A later read can overwrite a memo. Never expose an undisplayed read as a note.
            self.saved_text[receipt["saved"]] = step.value if step.op == "memo" else None
        if not automatic and receipt.get("status") == "dispatched":
            self.actions.append(control_input(step))
        return self.failed_index is None

    async def _consume(self):
        initial_view = True
        while not self._stop.is_set() and (item := await self.queue.get()) is not None:
            if self._stop.is_set():
                return
            if isinstance(item, Exception):
                if not isinstance(item, _CommandError):
                    raise item
                # A queued parse error only governs feedback if earlier SDK
                # operations completed and the consumer actually reached it.
                self.syntax_error = self._invalid_tail
                self.error = str(item)
                return
            command, end_offset = item
            self.end = command.end
            if command.op in ("answer", "finish"):
                self.control = command.value
                continue
            if initial_view and command.op != "memo" and self.progress:
                # Task-local saves leave the starting screen and the need for review intact.
                initial_view = False
                self.first_command = command
                if self.progress.failures.repeats(command, self.agent.view):
                    self.failure_deferred = True
                    await self._step(Command("observe", end="observe"), automatic=True)
                    return
                repeat = self.progress.take_repeat(command, self.agent.view, self.reviewed)
                if repeat or self.progress.scroll.repeats(control_input(command)):
                    if await self._current():
                        self.repeat_review = repeat
                        self.scroll_skipped = not repeat
                    return
            self._attempted_end = end_offset
            for step in steps(command):
                if not await self._step(step):
                    return
            if (
                command.end == "observe"
                and not self.receipts[-1].get("observed")
                and not await self._step(Command("observe", end="observe"), automatic=True)
            ):
                return
        await self._current()

    @property
    def desktop_receipts(self):
        """Match desktop input to its observation independently of task-local saves."""
        return [row for row in self.receipts if row["op"] != "memo"]

    def observed_dispatch(self):
        """A dispatched input can still be settling when its first observation arrives."""
        rows = self.desktop_receipts
        if self.error or len(rows) < 2:
            return False
        action, view = rows[-2:]
        if action["op"] == "type_end" and len(rows) > 2:
            action = rows[-3]
        return view["op"] == "observe" and view.get("observed") and action.get("status") == "dispatched"

    def _needs_failure_view(self):
        """Input preparation can change focus even if the requested input never dispatched."""
        if not self.error or self.changed:
            return False
        if not self.receipts:
            return self.syntax_error and self.after_dispatch
        last = self.receipts[-1]
        if last["op"] == "observe" or last.get("observed"):
            return False
        # A local catalogue error should keep the numbering that its correction refers to.
        return any(
            row["op"] not in ("apps", "windows", "observe", "read", "wait") and row.get("target") != "catalogue"
            for row in self.desktop_receipts
        )

    async def run(self, messages):
        self.worker.begin(self.notices)
        producer = self._producer = asyncio.create_task(self._read(messages))
        consumer = asyncio.create_task(self._consume())
        try:
            done, _ = await asyncio.wait((producer, consumer), return_when=asyncio.FIRST_COMPLETED)
            if producer in done and not (producer.cancelled() and self.failed_index is not None):
                await producer
            await consumer
            if self._needs_failure_view():
                # Stop the model immediately. Reuse the normal read and tracing path, never the queued suffix.
                if not producer.cancelling():
                    producer.cancel()
                original = self.error
                try:
                    await self._step(Command("observe", end="observe"), automatic=True)
                finally:
                    self.error = original
        finally:
            for task in (producer, consumer):
                if not task.done() and not task.cancelling():
                    task.cancel()
            await asyncio.gather(producer, consumer, return_exceptions=True)
            try:
                await self.worker.clear(reset=False)
            finally:
                self._closed = True
                self._producer = None
            if self.trace and self.trace.round < self.number:
                self._trace_response(partial=True)
            if self.trace:
                self.trace.record(
                    "round_end",
                    number=self.number,
                    end=self.end,
                    error=self.error,
                    superseded=self.changed,
                    blocks=len(self.blocks),
                    usage=self.usage,
                    interrupted=producer.cancelled() or consumer.cancelled(),
                )
