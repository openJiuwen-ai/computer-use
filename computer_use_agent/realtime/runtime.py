# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Single-connection streaming decisions. Only the sender mutates the provider input buffer."""

import asyncio
import json
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
from math import sqrt

from ..live.vision import Frame
from ..outcome import execution_facts
from .detail import INSPECT, detail_image
from .executor import ToolReply
from .session import FunctionCall, RealtimeSession, Response, ToolSpec, read_response

UPDATE = ToolSpec(
    "update_intent",
    "WAIT for missing speech, EXTEND with new requirements, or REVISE only conflicting pending calls. Call alone.",
    {
        "type": "object",
        "properties": {
            "decision": {"type": "string", "enum": ["WAIT", "EXTEND", "REVISE"]},
            "change": {
                "type": "string",
                "maxLength": 512,
                "description": "Briefly record explicit words heard so far for WAIT, or only the new requirement.",
            },
            "conflicts": {"type": "array", "items": {"type": "string"}, "description": "Pending call IDs to retire."},
        },
        "required": ["decision"],
        "additionalProperties": False,
    },
)
RULES = """
Speech arrives in fragments of one request. Accumulate requirements, including corrections.
While speaking, use computer_use for a clear, fully specified and authorized step even before sentence end.
This includes irreversible actions ONLY with explicit authorization and known parameters. Do not bundle
independently revisable steps in one call. Report any irreversible effect a later correction cannot undo.
Never infer missing parameters or consent. Only during speech, for incomplete intent call update_intent WAIT
with the explicit words heard so far in change. Do not wait for unrelated later details to do a clear step.
When reviewing pending actions, return only update_intent. EXTEND preserves all pending steps.
REVISE names ONLY pending call IDs contradicted by explicit new requirements. Never repeat a completed effect.
After a correction, preserve unrelated requirements and inspect actual effects. Finish only after speech ends.
Window frames may arrive during actions. Use only a post-action observation to verify completion.
"""
SKIPPED = json.dumps({"success": False, "dispatched": False, "error": "Superseded by revised intent."})
LIMITED = json.dumps({"success": False, "dispatched": False, "error": "Action limit reached. Wait for sentence end."})
_AWAIT_FRAME = json.dumps({"dispatched": False, "error": "Check the new screenshot first, then decide again."})
_AWAIT_INPUT = json.dumps({"dispatched": False, "error": "Wait for the pending input before acting."})


class SpeechCuts:
    """Audio time, independent of FIFO fragmentation, upload speed and VAD callback delays."""

    def __init__(self):
        self.voiced = self.quiet = 0

    def append(self, pcm):
        samples = memoryview(pcm).cast("h")
        rms = sqrt(sum(x * x for x in samples) / len(samples))
        if rms >= 328:
            self.voiced += len(samples)
            self.quiet = 0
        else:
            self.quiet += len(samples)
        if self.voiced >= 24000 or (self.voiced >= 3200 and self.quiet >= 4800):
            self.voiced = self.quiet = 0
            return True
        return False


@dataclass(frozen=True)
class Decision:
    index: int
    utterance: int
    partial: bool
    reviewing: bool
    frame: Frame | None
    starts: int
    revision: int
    awaiting_frame: bool = False
    refreshed: bool = False


class RealtimeRuntime:
    """One media producer per source, one sender, one outstanding decision, one Harness consumer."""

    def __init__(self, session: RealtimeSession, metrics, vision, speech, status, text, *, execute, trace=None):
        self.session = session
        self.metrics, self.vision, self.speech = metrics, vision, speech
        self.trace = trace
        self.status, self.text, self.execute = status, text, execute
        self.commands = asyncio.Queue(maxsize=64)
        self.decisions = asyncio.Queue(maxsize=1)
        self.pending = {}
        self.retired = set()
        self.seen = set()
        self.speaking = self.busy = self.dirty = self.idle = False
        self.utterance = self.index = self.revision = self.starts = 0
        self.last_answer = 0
        self.changes = deque(maxlen=16)
        self.review_skipped = False
        self.prompted = False
        self._checked_end = False
        self.dispatched = set()
        self.hint = ""
        self._details = 0
        self.reference = None
        self._sample_lock = asyncio.Lock()
        self._latest = None
        self._committed_frame = None
        self._pcm_pending = self._frame_pending = False
        self._phrase_end = None
        self._after_input = {}
        self._review_receipts = False
        self._continue_receipts = getattr(session, "continue_receipts", None) if execute else None
        self._next_frame = None
        self._receipt_pending = False
        self._receipt_inflight = False
        self._decision_phase = None
        self._waiting_input = False
        self._response_read = asyncio.Event()
        self._awaiting_first = vision is not None
        self._tasks = set()
        self._group = self.reader = self.cuts = None

    def _spawn(self, operation):
        task = self._group.create_task(operation)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @asynccontextmanager
    async def running(self, audio, image):
        try:
            async with asyncio.TaskGroup() as group:
                self._group = group
                self.reader = self.session.start_reader(group, self._output_started)
                self._tasks.add(self.reader)
                self._spawn(self._sender())
                self._spawn(self._input(audio, image))
                try:
                    yield
                finally:
                    self.metrics.audio_ms = self.session.audio_bytes / 32
                    for task in self._tasks:
                        task.cancel()
        except ExceptionGroup as errors:
            # Expose transport failures through the redacted CLI/UI boundary.
            raise errors.exceptions[0] from None
        finally:
            if self.vision:
                self.vision.discard()

    async def _input(self, audio, image):
        if audio is not None:
            first = True
            async for chunk in audio:
                if first:
                    self.metrics.mark("speech_start")
                    await self.commands.put(("start", None))
                    if self.vision:
                        self._spawn(self._initial(image))
                    elif image:
                        await self.commands.put(("image", image))
                    first = False
                for i in range(0, len(chunk), 3200):
                    end = i + 3200
                    await self.commands.put(("audio", chunk[i:end]))
            if first:
                raise ValueError("No audio received")
        else:
            self.metrics.mark("typed")
            await self._initial(image)
        await self._end_phrase()
        if self.speech:
            while True:
                kind, data = await self.speech.media.get()
                if kind == "end":
                    await self._end_phrase()
                else:
                    await self.commands.put((kind, True if kind == "start" else data))

    async def _end_phrase(self):
        # A provider clear discards the whole buffer. Keep the next phrase
        # in the bounded capture queue until the completed one is committed.
        boundary = asyncio.Event()
        await self.commands.put(("end", boundary))
        await boundary.wait()

    async def _initial(self, image):
        if image:
            await self.commands.put(("image", image))
        if self.vision:
            await self._sample(force=True)
            if self.vision.continuous:
                self._spawn(self._watch())

    async def _watch(self):
        while True:
            await asyncio.sleep(self.vision.sampler.interval)
            if not self.idle:
                await self._sample()

    async def _sample(self, *, force=False, after_tool=False):
        async with self._sample_lock:
            if after_tool:
                frame = await self.vision.sample_final(force=force)
            else:
                frame = await self.vision.sampler.sample(force=force)
            if frame is None and force:
                await self.commands.put(("no_frame", after_tool))
            if frame is not None:
                # A slow connection keeps at most one unsent periodic sample.
                if after_tool:
                    await self.commands.put(("final_frame", frame))
                elif force:
                    await self.commands.put(("frame", frame))
                else:
                    schedule = self._latest is None
                    self._latest = frame
                    if schedule:
                        await self.commands.put(("frame", None))

    def _withdrawn(self, cut):
        return cut.partial and self.speech is not None and cut.starts in self.speech.withdrawn

    def _output_started(self):
        if not self._waiting_input:
            self.metrics.mark("output_started")

    async def _receive(self, decision):
        fragments = []

        def output(delta):
            if self.trace:
                fragments.append(delta)
            if not decision.awaiting_frame and not decision.refreshed:
                self.text(delta)

        reply = await read_response(self.session, output, self.metrics.record, self.seen)
        if decision.awaiting_frame:
            self.metrics.receipt_continuations += 1
            self.metrics.continuations_with_calls += int(bool(reply.calls))
        if self.trace:
            usage = {}
            if reply.input_tokens is not None and reply.output_tokens is not None:
                usage["tokens"] = reply.input_tokens + reply.output_tokens
            self.trace.response(decision.index, "".join(fragments), reply.calls, **usage)
        self.metrics.mark("response_done", decision=decision.index, input_tokens=reply.input_tokens)
        # Invalidate before yielding to a slow sender. The same event loop owns
        # this set and the final synchronous check under the MCP connection lock.
        if not self.execute and reply.calls:
            raise RuntimeError("Tool request in observation mode")
        control, conflicts = (None, ()) if self._withdrawn(decision) else self._control(reply.calls)
        if control and not self.session.supports_incremental:
            raise RuntimeError("Unexpected intent update")
        if control == "REVISE":
            self.retired.update(k for k in conflicts if k in self.pending and k not in self.dispatched)
            self.metrics.mark(
                "revision", retired=len(self.retired), in_flight=len(self.dispatched.intersection(conflicts))
            )
            self.status("replanning")
            if self.dispatched.intersection(conflicts):
                self.text("已发出的操作可能已经生效，改口无法撤回这些操作。")
        if control in ("EXTEND", "REVISE"):
            self.revision += 1
            fields = reply.calls[0].arguments
            self.changes.append((self.revision, {"decision": control, "change": fields.get("change", "")}))
        # Release the sole response consumer before putting a reply into a possibly full sender queue.
        self._response_read.set()
        await self.commands.put(("reply", (decision, reply)))

    @staticmethod
    def _control(calls):
        if len(calls) != 1 or calls[0].name != UPDATE.name:
            return None, ()
        args = calls[0].arguments
        decision, keys = args.get("decision"), args.get("conflicts", [])
        if set(args) - {"decision", "conflicts", "change"} or decision not in ("WAIT", "EXTEND", "REVISE"):
            return None, ()
        if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
            return None, ()
        change = args.get("change", "")
        if not isinstance(change, str) or len(change) > 512:
            return None, ()
        if keys and decision != "REVISE":
            return None, ()
        return decision, keys

    async def _deliver(self, key, output, *, desktop=False):
        if self.trace and not desktop:
            self.trace.receipt(key, output)
        if not self.session.supports_incremental:
            # This adapter orders images after the results and commits speech at sentence end.
            await self.session.send_tool_result(key, output)
            return
        # On Qwen a tool result inserted into a non-empty media buffer can
        # hide the entire next input, even frames sent AFTER that result.
        if self._pcm_pending:
            # Let the next request consume speech exactly once. The sender
            # flushes the receipts immediately after response.create, before
            # the next append. Only a review may precede a desktop receipt.
            self._after_input[key] = output
            self._review_receipts |= desktop
            return
        restore = None
        if self._frame_pending:
            # Only synthetic padding and intermediate images are buffered.
            # A dispatched tool already has a fresh final capture scheduled.
            await self.session.clear_media()
            if self.vision:
                self.vision.discard(self.vision.reference)
            self._frame_pending = False
            if self.vision and key not in self.dispatched:
                restore = self.vision.reference
        await self._send_receipt(key, output)
        if restore is not None:
            await self._stream_frame(restore.jpeg, frame=restore)

    async def _send_receipt(self, key, output):
        await self.session.send_tool_result(key, output)
        self._receipt_pending = self._continue_receipts is not None

    async def _before_media(self):
        if self._receipt_inflight or self._receipt_pending:
            await self._response_read.wait()
        if not self._receipt_pending:
            return
        # No desktop decision is due here (e.g. follow-up speech or an outstanding
        # crop). Complete the old turn once. It cannot act on input it hasn't seen.
        self._receipt_pending = False
        self._waiting_input = True
        try:
            await self._continue_receipts()
            reply = await read_response(self.session, lambda _: None, self.metrics.record_boundary, self.seen)
            for call in reply.calls:
                await self.session.send_tool_result(call.call_id, _AWAIT_INPUT)
        finally:
            self._waiting_input = False

    async def _flush_receipts(self):
        for key, output in self._after_input.items():
            await self._send_receipt(key, output)
        self._after_input.clear()
        self._review_receipts = False

    def _forget_frame(self):
        if self._next_frame is not None:
            self.vision.discard(self._next_frame)
            self._next_frame = None
            self.vision.reference = None
            self.vision.final_observed = False

    async def _stream_frame(self, jpeg, *, frame=None, final=False, detail=None):
        # Some adapters stage frames until the next decision. Staging a frame
        # can update the candidate reference but cannot prove delivery.
        captured = frame.captured_at if frame is not None else None
        source = frame.origin if frame is not None else "static"

        def sent():
            if frame is not None and detail is None:
                self.vision.sent(frame)
            self.metrics.frame_sent(captured, source="detail" if detail is not None else source)
            if final:
                self.metrics.tool_image_frames += 1
            if detail is not None:
                self.metrics.mark("detail", decision=detail, frame=self.metrics.frames)
            elif source != "static":
                self.metrics.mark("frame", frame=self.metrics.frames)

        try:
            await self._before_media()
            await self.session.stream_frame(jpeg, on_sent=sent)
        except (Exception, asyncio.CancelledError):
            if frame is not None and detail is None:
                self.vision.discard(frame)
            raise
        self._frame_pending = True
        if frame is None or detail is not None:
            return
        if self.metrics.vision_mode != "auto" or self.vision.current(frame):
            self.vision.reference = frame

    async def _sender(self):
        while True:
            kind, data = await self.commands.get()
            if kind == "start":
                self._checked_end = False
                if self.idle:
                    self._details = 0
                    if self.vision and not self.vision.continuous:
                        self._awaiting_first = True
                        self._spawn(self._sample(force=True))
                self.idle = False
                self.utterance += 1
                self.starts += int(data is not None)
                self.speaking = True
                self.prompted = False
                self.cuts = SpeechCuts()
                if self.utterance > 1:
                    self.metrics.mark("speech_start")
            elif kind == "audio":
                await self._before_media()
                await self.session.push_audio(data)
                self._pcm_pending = True
                if self.session.supports_incremental and self.cuts.append(data):
                    self.prompted = False
                    self.metrics.mark("cut", utterance=self.utterance)
                    self.dirty = True
            elif kind == "end":
                if self._pcm_pending:
                    self._phrase_end = data
                elif data is not None:
                    data.set()
                self.speaking = False
                self.dirty = True
                self.metrics.mark("end", utterance=self.utterance)
            elif kind == "abort":
                self.speaking = False
                await self.session.clear_media()
                if self.vision:
                    self.vision.discard(self.vision.reference)
                self._pcm_pending = self._frame_pending = False
                await self._flush_receipts()
                # Clearing the utterance also discards its buffered images.
                # Restore only the latest uncommitted frame, never withdrawn speech.
                frame = self.vision.reference if self.vision else None
                if frame is not None and frame is not self._committed_frame:
                    await self._stream_frame(frame.jpeg, frame=frame)
                self.dirty = True
                self.hint = "Current unfinished phrase was withdrawn. Verify any prior effects before continuing."
            elif kind == "no_frame":
                self._awaiting_first = False
                if data:
                    self._forget_frame()
            elif kind in ("frame", "final_frame"):
                frame = data
                if frame is None:
                    frame, self._latest = self._latest, None
                if self.metrics.vision_mode == "auto" and not self.vision.current(frame):
                    continue
                waiting_for_capture = self._receipt_pending and bool(self.pending)
                if kind == "frame" and (self._next_frame is not None or waiting_for_capture):
                    # A periodic sample cannot overtake the post-action observation.
                    if (
                        not self.pending
                        and self._next_frame is not None
                        and frame.captured_at > self._next_frame.captured_at
                    ):
                        self._next_frame = frame
                    else:
                        self.vision.discard(frame)
                    continue
                self._awaiting_first = False
                if kind == "final_frame":
                    self._next_frame = None
                    self.vision.final_observed = True
                    # Only reuse pixels already committed to a decision. A change
                    # uploaded during an action may still be in the input buffer.
                    prior = self._committed_frame
                    if prior is not None and self.vision.reference is prior and frame.same_image(prior):
                        self.vision.sent(prior)
                        continue
                    if self._receipt_pending and not self._pcm_pending:
                        # Keep the newest observation for the whole batch. Let the
                        # normal decision use the SDK readback before opening a media turn.
                        self.vision.final_observed = False
                        self._next_frame = frame
                        continue
                await self._stream_frame(frame.jpeg, frame=frame, final=kind == "final_frame")
            elif kind == "image":
                await self._stream_frame(data)
            elif kind == "reply":
                self.busy = False
                await self._accept(*data)
            elif kind == "receipt":
                await self._deliver(*data, desktop=True)
            elif kind == "complete":
                if data in self.dispatched:
                    self._details = 0
                self._remove(data)
                if not self.pending:
                    self.dirty = True
            elif kind == "limit":
                cut = self.pending[data[0].call_id]
                for call in data:
                    await self._deliver(call.call_id, LIMITED)
                    self._remove(call.call_id)
                # An intervening cut or end may already have started a review.
                # Otherwise wait for fresh input instead of retrying the action.
                if self.index != cut.index:
                    self.dirty = True
            elif kind == "results":
                results, ack = data
                for key, output in results.items():
                    await self._deliver(key, output)
                    self._remove(key)
                if ack is None:
                    self.dirty = True
                elif not ack.done():
                    self._forget_frame()
                    self.idle = self.last_answer == self.starts
                    if not self.idle and results and not self.speaking:
                        # An entire follow-up can arrive as Harness closes the
                        # previous finish call. Its review still needs an ACT turn.
                        self.dirty = True
                    ack.set_result(None)
            elif kind == "hint":
                self.hint = data
                self.dirty = True

            if not self.session.supports_incremental and (self.speaking or self.pending):
                continue
            if self.dirty and not self.busy and not self._awaiting_first:
                await self._decide()

    def _remove(self, key):
        self.pending.pop(key, None)
        self.retired.discard(key)
        self.dispatched.discard(key)

    async def _decide(self, *, refreshed=False):
        self.index += 1
        self.busy = True
        self.dirty = False
        reviewing = bool(self.pending) or self._review_receipts
        awaiting_frame = self._next_frame is not None and not reviewing
        phase = (self.speaking, reviewing)
        # A changed speech phase or a correction needs the normal phase-specific
        # tools and instructions. Otherwise continue in the existing session as-is.
        resume = awaiting_frame and phase == self._decision_phase and not self.hint and not self.review_skipped
        self._decision_phase = phase
        cut = Decision(
            self.index,
            self.utterance,
            self.speaking,
            reviewing,
            self.vision.reference if self.vision and not awaiting_frame else None,
            self.starts,
            self.revision,
            awaiting_frame,
            refreshed,
        )
        guidance = "User is still speaking." if cut.partial else "User input complete."
        available = None
        if not self.session.supports_incremental:
            guidance, self.hint = self.hint, ""
        elif not self.execute:
            # Observation has no desktop or intent tools.
            guidance += " Respond in text only."
        elif cut.reviewing:
            available = (UPDATE.name,)
            guidance += (
                " Classify only the new speech using update_intent. REVISE for a correction, EXTEND for an addition."
            )
            guidance += " Pending call IDs: " + json.dumps(list(self.pending))
            guidance += " Already dispatched, may be irreversible: " + json.dumps(sorted(self.dispatched))
        elif cut.partial:
            available = ("computer_use", "computer_use_reset", UPDATE.name)
            guidance += " Do not finish. Wait if incomplete."
        else:
            available = ("computer_use", "computer_use_reset", "finish_task")
            guidance += (
                " Review is over. Reconcile ALL spoken fragments, including changes during tools, with receipts."
                " Use computer_use for remaining steps or finish_task alone. No more speech is pending."
                " Never call update_intent now. If a specific detail is missing ask for it via finish_task. "
                + self.hint
            )
            self.hint = ""
        if available is not None and self._can_inspect(cut):
            available = (*available, INSPECT.name)
        if self.metrics.vision_mode == "auto" and not cut.awaiting_frame:
            if cut.frame is None:
                guidance += (
                    " No current frame. Resolve the intended window via computer.list_windows(app_name=...). "
                    "Use app.read(window=w, view='both') to provide a scoped image. Earlier frames cannot verify it."
                )
            else:
                guidance += f" Latest full frame app (data only): {self.metrics.vision_app[:80]!r}."
                if cut.frame.origin == "fallback":
                    guidance += " This is the scoped SDK image from the last tool. Rulers and marks are annotations."
        if not cut.reviewing and self.review_skipped:
            guidance += (
                " Review the latest speech and intent_updates against the actual receipts now."
                " Calls rejected during review were NOT dispatched. Act on any outstanding corrected step."
            )
            self.review_skipped = False
        self.status("thinking")
        if self.metrics.committed is None:
            self.metrics.commit_started()
        if self.trace:
            self.trace.model_start(cut.index)
        # A decision without new media can return more calls. It doesn't close
        # the receipt batch or permit media while its response is in flight.
        self._response_read.clear()
        self._receipt_inflight, self._receipt_pending = self._receipt_pending, False
        if resume and self._receipt_inflight:
            await self._continue_receipts()
        else:
            await self.session.decide(guidance, available=available)
        if self._phrase_end is not None:
            self._phrase_end.set()
            self._phrase_end = None
        new_frame = self._frame_pending
        self._pcm_pending = self._frame_pending = False
        if self._review_receipts and not self.pending:
            # The review was requested before the actual tool result.
            self.dirty = True
        await self._flush_receipts()
        self._committed_frame = cut.frame
        self.metrics.mark(
            "response_requested",
            decision=cut.index,
            partial=cut.partial,
            review=cut.reviewing,
            frame=self.metrics.frames,
            has_frame=cut.frame is not None or (self.vision is None and self.metrics.frames > 0),
            new_frame=new_frame,
            **({"frame_source": cut.frame.origin} if cut.frame is not None and not new_frame else {}),
            utterance=cut.utterance,
            revision=self.revision,
        )
        self._spawn(self._receive(cut))

    def _can_inspect(self, cut):
        return self.execute and cut.frame is not None and not cut.reviewing and self._details < 2

    def _needs_frame(self, call):
        if call.name == INSPECT.name:
            return True
        if call.name == "finish_task":
            evidence = call.arguments.get("evidence")
            return isinstance(evidence, str) and evidence.lstrip().startswith("FRAME:")
        commands = call.arguments.get("commands")
        if self.metrics.vision_mode == "desktop" and isinstance(commands, str):
            from ..async_agent.commands import read_action
            from ..async_agent.replies import output_lines

            for line in output_lines(commands):
                try:
                    if isinstance(read_action(line, None).get("ref"), dict):
                        return True
                except (ValueError, TypeError, IndexError, RecursionError):
                    continue  # Let normal command validation report malformed input.
        return False

    async def _inspect(self, cut, calls):
        self._details += 1
        jpeg = None
        if len(calls) == 1 and self.vision.reference is cut.frame:
            jpeg = await asyncio.to_thread(detail_image, cut.frame, calls[0].arguments)
        if jpeg and not self._withdrawn(cut):
            result = {"success": True, "view": "Last image is a crop of the prior full frame. No new observation."}
            await self._deliver(calls[0].call_id, json.dumps(result))
            await self._stream_frame(jpeg, frame=cut.frame, detail=cut.index)
        else:
            error = "Invalid or mixed request, or the frame changed. Check the latest full frame."
            refusal = json.dumps({"success": False, "dispatched": False, "error": error})
            for call in calls:
                await self._deliver(call.call_id, refusal)
        self.dirty = True

    async def _accept(self, cut, reply):
        calls = reply.calls
        if self._withdrawn(cut):
            for call in calls:
                await self._deliver(call.call_id, SKIPPED)
            return
        if cut.awaiting_frame and (not calls or any(self._needs_frame(call) for call in calls)):
            # A request for pixels is not a failed decision. Don't dispatch
            # coordinates or verify an effect against the pre-action frame.
            frame, self._next_frame = self._next_frame, None
            for call in calls:
                await self._deliver(call.call_id, _AWAIT_FRAME)
            # This is already the completed continuation. Don't recursively ask
            # the provider to decide about the same, still unsent image.
            self._receipt_pending = False
            if frame is not None and self.vision.current(frame):
                await self._stream_frame(frame.jpeg, frame=frame, final=True)
                self.vision.final_observed = True
                await self._decide(refreshed=True)
            else:
                self.dirty = True
            return
        partial = cut.partial or self.speaking or cut.utterance != self.utterance or self.dirty
        if self.speech and self.speech.starts != cut.starts:
            partial = True
        needs_decision = cut.refreshed and not calls
        if needs_decision and not partial and not cut.reviewing:
            # Qwen sometimes narrates the new image. Request a decision once
            # on that same input, then defer to the usual correction budget.
            self.hint = "Check the latest received image. Use computer_use for the next step or finish_task alone."
            self.dirty = True
            return
        if any(c.name == INSPECT.name for c in calls) and not cut.reviewing and self.execute:
            if self._can_inspect(cut):
                await self._inspect(cut, calls)
                return
            # Count an ignored tool restriction against the normal correction
            # allowance. Never dispatch an action bundled with a zoom.
            error = "Zoom unavailable. It needs a shared window and is limited to two attempts between tools."
            refusal = json.dumps({"success": False, "dispatched": False, "error": error})
            for call in calls:
                await self._deliver(call.call_id, refusal)
            reply = Response()
            calls = ()
        if any(c.name == UPDATE.name for c in calls):
            decision, conflicts = self._control(calls)
            if partial or cut.reviewing:
                receipt = {"accepted": bool(decision)}
                if decision == "REVISE":
                    receipt["retired"] = sorted(self.retired.intersection(conflicts))
                    receipt["already_dispatched"] = sorted(self.dispatched.intersection(conflicts))
                for call in calls:
                    await self._deliver(call.call_id, json.dumps(receipt))
                if decision in ("EXTEND", "REVISE") and not cut.reviewing and not self.prompted:
                    self.prompted = True
                    self.dirty = True
                if not self.dirty:
                    self.status("listening")
                return
            if decision == "WAIT":
                # Qwen may repeat a partial WAIT even after the available
                # functions have changed. Reconcile once, without replaying PCM.
                if not self._checked_end and self.execute:
                    self._checked_end = True
                    self.hint = (
                        "The user finished speaking. Combine all prior fragments and actual receipts. "
                        "Execute outstanding authorized steps now. If blocked, say exactly what is missing."
                    )
                    await self._deliver(
                        calls[0].call_id,
                        json.dumps({"accepted": False, "speech_complete": True, "instruction": self.hint}),
                    )
                    self.dirty = True
                    return
                # No more PCM in this utterance. Keep the panel's normal follow-up
                # window without charging a correction or desktop action.
                fields = {"status": "needs_input", "message": "请补充还缺少的信息。"}
                reply = Response((FunctionCall(calls[0].call_id, "finish_task", fields),))
            else:
                for call in calls:
                    await self._deliver(call.call_id, json.dumps({"accepted": bool(decision)}))
                if decision and not self.prompted:
                    self.prompted = True
                    self.hint = "Intent updated. Now act or request missing information."
                    self.dirty = True
                    return
                reply = Response()
            calls = reply.calls
        terminal = not calls or any(c.name == "finish_task" for c in calls)
        if cut.reviewing or (partial and terminal):
            # An inadmissible response is not evidence that the user changed goals.
            if cut.reviewing and calls:
                self.review_skipped = True
            reason = "review_only" if cut.reviewing else "speech_in_progress"
            refusal = json.dumps(
                {
                    "success": False,
                    "dispatched": False,
                    "reason": reason,
                    "instruction": "Review only until the actual tool result."
                    if cut.reviewing
                    else "The user is still speaking.",
                }
            )
            for call in calls:
                await self._deliver(call.call_id, refusal)
            if not self.dirty:
                self.status("listening")
            return
        self.last_answer = cut.starts
        self.reference = cut.frame
        self.pending.update((call.call_id, cut) for call in calls)
        await self.decisions.put(reply)

    async def next_decision(self):
        return await self.decisions.get()

    def allowed(self, call_id):
        cut = self.pending.get(call_id)
        if cut is None or self._withdrawn(cut):
            return False
        return not self.reader.done() and call_id not in self.retired

    async def defer_limit(self, calls):
        if not calls or not self.pending[calls[0].call_id].partial:
            return False
        await self.commands.put(("limit", calls))
        return True

    def before_dispatch(self, key):
        if not self.allowed(key):
            return False
        self.dispatched.add(key)
        if self.trace:
            self.trace.tool_start(key)
        self.metrics.mark("dispatch", decision=self.pending[key].index, revision=self.revision)
        return True

    async def result(self, call, reply: ToolReply):
        key = call.call_id
        output = reply.content
        # Only local evidence can account for a write omitted by the compact provider payload.
        facts = execution_facts(reply.local if call.name == "computer_use" else {})
        progress = facts.progress
        sent = key in self.dispatched
        if sent:
            self.status("tool_finished")
        self.metrics.mark(
            "tool_returned",
            decision=self.pending[key].index,
            dispatched=sent and not facts.not_sent,
            completion=progress.get("completion"),
            effect=facts.failure.get("effect"),
            receipts=progress.get("receiptCount") or len(facts.receipts),
        )
        if sent and facts.has_input and not facts.not_sent:
            self.metrics.mark("input_receipt")
        # Preserve the actual result and attach only changes since this call's
        # decision. Model-derived text remains data, never session instructions.
        updates = [change for version, change in self.changes if version > self.pending[key].revision]
        if updates and sent:
            output = json.dumps({**json.loads(output), "intent_updates": updates}, ensure_ascii=False)
            self.review_skipped = True
        # Record the local result before the media sender queues or defers delivery.
        if self.trace:
            self.trace.receipt(key, output)
        await self.commands.put(("receipt", (key, output)))
        if self.vision and sent:
            # The call remains pending until the post-result image is queued.
            await self._sample(force=True, after_tool=True)
        await self.commands.put(("complete", key))

    async def submit_results(self, results):
        await self.commands.put(("results", (results, None)))

    async def reprompt(self, instruction):
        await self.commands.put(("hint", instruction))

    async def settle(self, results):
        ack = asyncio.get_running_loop().create_future()
        await self.commands.put(("results", (results, ack)))
        await ack
        return self.speech and self.speech.starts > self.last_answer
