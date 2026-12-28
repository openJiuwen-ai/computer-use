"""Bridge a synchronous desktop to the event loop. Only the foreground can submit inputs."""

import asyncio
import base64
import re
from dataclasses import dataclass

from computer_use.realtime_interface import Observation


@dataclass(frozen=True)
class Frame:
    seq: int
    view: Observation
    image: str
    observed_ms: float


class Device:
    def __init__(self, port, journal, cancelled):
        self.port, self.journal, self.cancelled = port, journal, cancelled
        self.current = None
        self.issued = 0
        self.last_dispatch = None

    async def refresh(self):
        trace = self.journal.trace
        start = trace.now()
        previous = self.current.view if self.current else None
        try:
            view = await asyncio.to_thread(self.port.observe, after=previous)
        except Exception as exc:
            self.journal.add("observer", "observation_error", reason=str(exc))
            raise
        now = trace.now()
        state = view.state()
        missing = not state.get("tree", "").strip() and state.get("accessibility") != "unavailable"
        if not view.image or not view.image.jpeg or missing:
            self.journal.add("observer", "observation_error", reason="Incomplete Hybrid capture")
            raise RuntimeError("Incomplete Hybrid capture")
        for issue in view.issues:
            self.journal.add("observer", "observation_error", reason=issue)
        event = self.journal.add("observer", "observation", **state)
        encoded = base64.b64encode(view.image.jpeg).decode("ascii")
        self.current = Frame(event.seq, view, encoded, now)
        pixels = view.image.frame
        trace.event(
            "capture",
            frame=event.seq,
            observed_ms=now,
            read_ms=round(now - start, 3),
            sdk_frame=view.id,
            confirmed_at=pixels.confirmed_at if pixels else None,
        )

    def _record(self, actor, call, frame, receipt):
        t = self.journal.trace
        if receipt.dispatch_ns is not None and receipt.effect != "none":
            self.issued += 1
            self.last_dispatch = (receipt.dispatch_ns - t.zero) / 1e6
            t.event(
                "dispatch",
                frame=frame.seq,
                call=call,
                request=receipt.request,
                dispatch=self.last_dispatch,
                end=(receipt.finished_ns - t.zero) / 1e6,
                prepare_ms=(receipt.dispatch_ns - receipt.started_ns) / 1e6,
            )
        data = dict(receipt.feedback, call=call, frame=frame.seq, request=receipt.request, status=receipt.status)
        if not receipt.ok:
            data.update(code=receipt.code, reason=receipt.detail, effect=receipt.effect or "unknown")
            if receipt.dispatch_ns is not None and receipt.effect == "none":
                t.event("rejected", frame=frame.seq, call=call, request=receipt.request, code=receipt.code)
        self.journal.add(actor, "receipt", **data)

    async def _wait(self, actor, call, frame, line, ms):
        trace = self.journal.trace
        anchor = frame.observed_ms if self.last_dispatch is None else self.last_dispatch
        remaining = max(0, anchor + ms - trace.now())
        await asyncio.sleep(remaining / 1000)
        self.journal.add(
            actor,
            "receipt",
            call=call,
            frame=frame.seq,
            request=line,
            status="waited",
            requested_ms=ms,
            anchor_ms=anchor,
            remaining_ms=round(remaining, 3),
        )

    async def execute(self, actor, call, frame, lines):
        failed = False
        for line in lines:
            if self.cancelled.is_set():
                raise asyncio.CancelledError
            if failed:
                self.journal.add(
                    actor,
                    "receipt",
                    frame=frame.seq,
                    call=call,
                    request=line,
                    status="not sent",
                    effect="none",
                    reason="Earlier command in this batch failed",
                )
                continue
            match = re.fullmatch(r"wait\s+(?:ms=)?([0-9]+)", line)
            if match:
                await self._wait(actor, call, frame, line, int(match[1]))
                continue
            self.journal.add(actor, "submitted", call=call, request=line, frame=frame.seq)
            task = asyncio.create_task(
                asyncio.to_thread(self.port.execute, line, frame=frame.view, cancel=self.cancelled)
            )
            try:
                receipt = await asyncio.shield(task)
            except asyncio.CancelledError:
                # A submitted call may still have an effect. Retain its real receipt.
                self.cancelled.set()
                self._record(actor, call, frame, await task)
                raise
            self._record(actor, call, frame, receipt)
            failed = not receipt.ok
        await self.refresh()
