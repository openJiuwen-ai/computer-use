"""One sampler and one serial device writer, shared by all roles."""

from __future__ import annotations

import asyncio
import base64
import json
from dataclasses import dataclass
from time import monotonic_ns

from .commands import CATALOG_OPS, RESULT_OPS, configuration, parse

ACTION_GAP_MS = 50


@dataclass(frozen=True)
class Frame:
    seq: int
    view: object  # Exact SDK object. Never resolve using the sampler's newest frame.
    image: str = ""
    observed_ms: float | None = None  # monotonic ms since the start of this turn


class Observer:
    def __init__(self, port, journal, period=0.18):
        self.port, self.journal, self.period = port, journal, period
        self.lock = asyncio.Lock()
        self.current = None
        self.started = 0

    async def refresh(self):
        # A read already started *before* a receipt cannot serve as its follow-up.
        requested = monotonic_ns()
        async with self.lock:
            if self.current and self.started >= requested:
                return self.current
            start = monotonic_ns()
            view = await self.port.read()
            trace = self.journal.trace
            observed_ms = trace.now()
            timing = getattr(view, "image_timing", None)
            self.started = (timing or {}).get("pairStartedNs", start)
            pic = getattr(view, "picture", None)
            old = self.current
            changed = old is None or view.text != old.view.text
            if old and (pic or old.image):
                changed = view.signature != old.view.signature
            if changed:
                event = self.journal.add("observer", "observation", **json.loads(view.text))
                seq = event.seq
                image = ""
                if pic:
                    if old and old.image and old.view.picture.checksum == pic.checksum:
                        image = old.image
                    else:
                        image = base64.b64encode(pic.encoded).decode("ascii")
                    if archive := getattr(trace, "archive", None):
                        archive.screen(pic.checksum, image)
                    else:
                        trace.log.setdefault("screens", {})[pic.checksum] = image
                    trace.log.setdefault("frame_images", {})[str(seq)] = {
                        "checksum": pic.checksum,
                        "geometry": pic.geometry,
                    }
            else:
                seq, image = old.seq, old.image
            # A new read of unchanged pixels has the same ID but a new clock.
            self.current = Frame(seq, view, image, observed_ms)
            trace.event(
                "capture",
                frame=seq,
                observed_ms=observed_ms,
                changed=changed,
                read_ms=(monotonic_ns() - start) / 1e6,
                image_timing=timing,
            )
            return self.current

    async def run(self):
        while True:
            await asyncio.sleep(max(0, self.period - (monotonic_ns() - self.started) / 1e9))
            await self.refresh()


class Actions:
    """A whole model batch holds the writer. Handovers happen between batches."""

    def __init__(self, port, journal, observer, stop):
        self.port, self.journal, self.observer, self.stop = (
            port,
            journal,
            observer,
            stop,
        )
        self.cfg = configuration(port.scope, observation=getattr(port, "observation", "ax"))
        self.lock = asyncio.Lock()
        self.issued = 0
        self._ready_ns = 0

    async def _one(self, actor, call, frame, raw, command, gap_wait_ms):
        t = self.journal.trace
        op = command["op"]
        data = {"call": call, "frame": frame.seq, "request": raw, "command": command}
        if op == "wait":
            requested = command.get("ms", 1000)
            began = t.now()
            # Never rebase on a background frame or on the end of decoding.
            observed = frame.observed_ms if actor == "fast" else None
            anchor = began if observed is None else observed
            remaining = max(0, anchor + requested - began)
            if remaining:
                await asyncio.sleep(remaining / 1000)
            return dict(
                data,
                status="waited",
                requested_ms=requested,
                anchor_ms=anchor,
                started_ms=began,
                remaining_ms=round(remaining, 3),
                slept_ms=round(t.now() - began, 3),
            )
        if op in CATALOG_OPS:
            return dict(data, status="read", result=await self.port.lookup(command))
        if op not in (
            "click",
            "double",
            "scroll",
            "key",
            "type",
            "open",
            "focus_window",
        ):
            raise ValueError("Expected a device command")
        target = frame.view.locate(command["ref"]) if "ref" in command else None
        if target:
            data.update(
                target={
                    "label": target.label,
                    "role": target.role,
                    "point": target.point,
                }
            )
        self.journal.add(actor, "submitted", **data)

        def gate():
            return not self.stop.is_set()

        try:
            if op == "open" and "window" in command:
                reply, begin, end = await self.port.show_observed(command, frame.view, gate)
            else:
                reply, begin, end = await self.port.issue(command, target, gate, None)
        except Exception as error:  # noqa: BLE001 - pass all SDK failures back as evidence
            return dict(
                data,
                status="error",
                reason=str(error) or type(error).__name__,
                code=getattr(error, "code", type(error).__name__),
                effect=getattr(error, "effect", "unknown"),
                activation=getattr(error, "activation", None),
            )
        finally:
            # One physical writer for both roles. Start the gap after the
            # SDK returns, including a failed call with an uncertain effect.
            self._ready_ns = monotonic_ns() + ACTION_GAP_MS * 1_000_000
        self.issued += 1
        t.event(
            "dispatch",
            call=call,
            command=command,
            frame=frame.seq,
            dispatch=(begin - t.zero) / 1e6,
            end=(end - t.zero) / 1e6,
            gap_wait_ms=gap_wait_ms,
        )
        result = dict(data, **reply)
        if reply["status"] not in ("dispatched", "verified"):
            result.setdefault("effect", "unknown")
            result.setdefault("reason", reply.get("observation_error") or reply["status"])
        return result

    async def execute(self, actor, call, frame, lines, product=""):
        """Consume complete lines while the network producer can still be decoding."""
        results = []
        failed = False
        async with self.lock:
            async for raw in lines:
                if self.stop.is_set():
                    raise asyncio.CancelledError
                if failed:
                    row = {
                        "request": raw,
                        "call": call,
                        "frame": frame.seq,
                        "status": "not sent",
                        "reason": "Earlier command in this batch failed",
                        "effect": "none",
                    }
                    self.journal.add(actor, "receipt", **row)
                    results.append(row)
                    continue
                try:
                    cmd = parse(raw, self.cfg)
                    commands = [cmd]
                    if cmd["op"] in RESULT_OPS:
                        if not product:
                            raise ValueError("No exact text supplied in this assignment")
                        commands = [{"op": "type", "text": product, "via": "paste"}]
                        if cmd["op"] == "OVERWRITE_WITH_RESULT":
                            commands.insert(0, {"op": "key", "key": "cmd+a"})
                    for command in commands:
                        if self.stop.is_set():
                            raise asyncio.CancelledError
                        # Only top up unused time. Keep the delay cancellable
                        # before shielding any in-flight device operation.
                        gap_wait_ms = 0
                        if command["op"] != "wait" and command["op"] not in CATALOG_OPS:
                            start = monotonic_ns()
                            if start < self._ready_ns:
                                await asyncio.sleep((self._ready_ns - start) / 1e9)
                                if self.stop.is_set():
                                    raise asyncio.CancelledError
                                gap_wait_ms = round((monotonic_ns() - start) / 1e6, 3)
                        # A running SDK call can still complete on user stop. Preserve
                        # its actual receipt without initiating any additional input.
                        pending = asyncio.create_task(self._one(actor, call, frame, raw, command, gap_wait_ms))
                        try:
                            row = await pending if command["op"] == "wait" else await asyncio.shield(pending)
                        except asyncio.CancelledError:
                            if command["op"] == "wait":
                                raise
                            row = await pending
                            self.journal.add(actor, "receipt", **row)
                            raise
                        self.journal.add(actor, "receipt", **row)
                        results.append(row)
                        if row["status"] not in (
                            "read",
                            "waited",
                            "dispatched",
                            "verified",
                        ):
                            failed = True
                            break
                except Exception as error:  # noqa: BLE001 - parsing, lookup or target resolution
                    row = {
                        "request": raw,
                        "call": call,
                        "frame": frame.seq,
                        "status": "error",
                        "reason": str(error) or type(error).__name__,
                        "effect": "none",
                    }
                    self.journal.add(actor, "receipt", **row)
                    results.append(row)
                    failed = True
            if results and not self.stop.is_set():
                latest = self.observer.current
                if not (
                    actor == "fast"
                    and latest
                    and latest.observed_ms is not None
                    and all(
                        r["status"] == "waited" and latest.observed_ms >= r["anchor_ms"] + r["requested_ms"]
                        for r in results
                    )
                ):
                    await self.observer.refresh()
        return results
