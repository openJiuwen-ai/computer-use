"""The event loop is the sole journal writer. A cut is an inclusive sequence number."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass

from .common import pack


@dataclass(frozen=True, slots=True)
class Event:
    seq: int
    turn: int
    ms: float
    actor: str
    kind: str
    data: str

    @property
    def value(self):
        return json.loads(self.data)

    def public(self):
        return {
            "seq": self.seq,
            "turn": self.turn,
            "actor": self.actor,
            "kind": self.kind,
            "ms": self.ms,
            "data": self.value,
        }


class Journal:
    """Conversation lifetime. Only public data enters this append-only sequence."""

    def __init__(self):
        self._start = time.monotonic_ns()
        self._events: list[Event] = []
        self._changed = asyncio.Event()
        self.turn = 0
        self.trace = None

    @property
    def cut(self):
        return len(self._events)

    def begin(self, trace):
        self.turn += 1
        self.trace = trace
        trace.log.update(turn=self.turn, prior_cut=self.cut, journal=[])
        return self.cut

    def add(self, actor, kind, **data):
        event = Event(
            self.cut + 1,
            self.turn,
            (time.monotonic_ns() - self._start) / 1e6,
            actor,
            kind,
            pack(data),
        )
        self._events.append(event)
        if self.trace is not None:
            self.trace.log["journal"].append(event.public())
            self.trace.event("published", seq=event.seq, actor=actor, topic=kind)
        self._changed.set()
        self._changed = asyncio.Event()
        return event

    def get(self, seq, through):
        if type(seq) is not int or not 1 <= seq <= through <= self.cut:
            raise ValueError("No such event in the decision's visible prefix")
        return self._events[seq - 1]

    def events(self, through, after=0):
        if not 0 <= after <= through <= self.cut:
            raise ValueError("Invalid journal interval")
        return self._events[after:through]

    async def wait(self, after, kinds):
        """Registration and the prefix check run without an intervening await."""
        while True:
            end = self.cut
            for event in self.events(end, after):
                if event.kind in kinds:
                    return event
            after = end
            await self._changed.wait()
