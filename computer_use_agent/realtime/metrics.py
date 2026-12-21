# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local timing and provider usage. No prompts, frames, keys or tool payloads."""

from time import monotonic

from .session import Response


def _ms(start, end):
    if start is None or end is None:
        return None
    return round(1000 * (end - start), 2)


class RealtimeMetrics:
    """One manual turn, including tool continuations. Count model usage as reported."""

    def __init__(self):
        self.started = monotonic()
        self.frames = 0
        self.last_capture = None
        self.committed = None
        self.actions = []
        self.frame_ages = []
        self.responses = 0
        self.outcome = None
        self.corrections = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def frame_sent(self, captured_at: float | None = None):
        self.frames += 1
        self.last_capture = captured_at

    def commit_started(self):
        self.committed = monotonic()

    def tool_started(self):
        now = monotonic()
        self.actions.append(now)
        self.frame_ages.append(_ms(self.last_capture, now))

    def record(self, response: Response):
        self.responses += 1
        if self.input_tokens is not None:
            self.input_tokens = None if response.input_tokens is None else self.input_tokens + response.input_tokens
        if self.output_tokens is not None:
            self.output_tokens = None if response.output_tokens is None else self.output_tokens + response.output_tokens

    def summary(self, *, completed: bool) -> dict:
        return {
            "completed": completed,
            **({"outcome": self.outcome, "corrections": self.corrections} if self.outcome or self.corrections else {}),
            "elapsed_ms": _ms(self.started, monotonic()),
            "frames_sent": self.frames,
            "tool_calls": len(self.actions),
            "first_tool_ms": _ms(self.committed, self.actions[0]) if self.actions else None,
            "tool_intervals_ms": [_ms(a, b) for a, b in zip(self.actions, self.actions[1:])],
            "frame_ages_ms": list(self.frame_ages),
            "responses": self.responses,
            "input_tokens": self.input_tokens if self.responses else None,
            "output_tokens": self.output_tokens if self.responses else None,
        }
