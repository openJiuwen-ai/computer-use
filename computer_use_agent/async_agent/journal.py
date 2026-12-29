"""The event loop is the sole journal writer. A cut is an inclusive sequence number."""

from __future__ import annotations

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

    def __init__(self, notify=None):
        self._notify = notify
        self._start = time.monotonic_ns()
        self._events: list[Event] = []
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
        # Keep large observations, private provider data and model internals off the UI channel.
        if self._notify and kind in {"request", "response", "fact", "submitted", "receipt", "observation_error"}:
            self._notify(kind, actor=actor, **event.value)
        return event

    def model_progress(self, actor, phase):
        # Status only. Do not change the transcript or the sequence used for decisions.
        if self._notify:
            self._notify("model_progress", actor=actor, phase=phase)

    def answer_delta(self, actor, call, text):
        if text and self._notify:
            self._notify("answer_delta", actor=actor, call=call, text=text)

    def events(self, through, after=0):
        if not 0 <= after <= through <= self.cut:
            raise ValueError("Invalid journal interval")
        return self._events[after:through]
