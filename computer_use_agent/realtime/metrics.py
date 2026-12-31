# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local timing and provider usage. No prompts, frames, keys or tool payloads."""

from collections import Counter, deque
from time import monotonic

from .diagnostics import capture_failure
from .session import Response


def _frame_source(source):
    return source if source in ("live", "fallback", "detail", "static") else "unknown"


def _valid_count(value):
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**53


def _ms(start, end):
    if start is None or end is None:
        return None
    return round(1000 * (end - start), 2)


class RealtimeMetrics:
    """One connection, including tool continuations. Count model usage as reported."""

    def __init__(self):
        self.started = monotonic()
        self.frames = 0
        self._frames_by_source = Counter()
        self._last_source = None
        self._capture_failures = Counter()
        self._vision_requests = deque(maxlen=64)
        self._requests_total = 0
        self._requests_with_frame = 0
        self.last_capture = None
        self.committed = None
        self.actions = []
        self.frame_ages = []
        self.responses = 0
        self.receipt_continuations = self.continuations_with_calls = 0
        self.input_boundaries = 0
        self.outcome = None
        self.corrections = 0
        self.input_tokens = 0
        self.last_input_tokens = None
        self.peak_input_tokens = None
        self.last_video_tokens = None
        self.peak_video_tokens = None
        self.output_tokens = 0
        self.origin = None
        self.timeline = []
        self.audio_ms = 0
        self.diagnostic_id = None
        self.local_queue_full = False
        self.failure_detail = ""
        self.failure_kind = ""
        self.vision_mode = "off"
        self.vision_state = "off"
        self.last_vision_error = None
        self._initial_vision_error = None
        self._recovery_pending = False
        self._vision_recoveries = 0
        self.vision_app = ""
        self.on_vision = None
        self.tool_sent_chars = 0
        self.tool_sent_bytes = 0
        self.tool_image_frames = 0

    def tool_result(self, content, output):
        self.tool_sent_chars += len(content)
        self.tool_sent_bytes += len(output.encode("utf-8"))

    def mark(self, kind, **fields):
        at = monotonic()
        if self.origin is None:
            self.origin = at
        if kind == "response_requested":
            self._request(fields)
        if kind == "response_done" and self.last_video_tokens is not None:
            fields["video_tokens"] = self.last_video_tokens
        self.timeline.append({"event": kind, "ms": _ms(self.origin, at), **fields})

    def _first(self, event):
        return next((row["ms"] for row in self.timeline if row["event"] == event), None)

    def vision_status(self, state, app=""):
        if state != "sent" and (state, app) == (self.vision_state, self.vision_app):
            return
        self.vision_state, self.vision_app = state, app
        recovered = state == "sent" and self._recovery_pending
        if recovered:
            self._recovery_pending = False
            self._vision_recoveries += 1
        if self.on_vision:
            info = {}
            if recovered:
                info["recovered"] = True
            if state == "unavailable" and self.last_vision_error:
                info["reason"] = self.last_vision_error
            elif state == "sent" and self._last_source == "fallback":
                info["source"] = self._last_source
            self.on_vision("vision", state=state, app=app, frames=self.frames, **info)

    def capture_failed(self, stage, error):
        failure = capture_failure(stage, error)
        self._capture_failures[failure] += 1
        self.last_vision_error = failure[2]
        self._recovery_pending = True
        if not self.frames and self._initial_vision_error is None:
            self._initial_vision_error = failure[2]

    def frame_sent(self, captured_at: float | None = None, *, source="live"):
        self.frames += 1
        self._last_source = _frame_source(source)
        self._frames_by_source[self._last_source] += 1
        self.last_capture = captured_at
        if self.vision_mode != "off":
            self.vision_status("sent", self.vision_app)

    def commit_started(self):
        self.committed = monotonic()

    def tool_started(self):
        now = monotonic()
        self.actions.append(now)
        self.frame_ages.append(_ms(self.last_capture, now))

    def _request(self, fields):
        # Snapshot uploads before inference. More frames may arrive before response.done.
        self._requests_total += 1
        previous = self._vision_requests[-1]["frames_sent"] if self._vision_requests else 0
        has_frame = fields.get("has_frame", self.frames > 0) is True
        new_frame = fields.get("new_frame", self.frames > previous) is True
        source = fields.get("frame_source", self._last_source)
        decision = fields.get("decision")
        self._requests_with_frame += int(has_frame)
        self._vision_requests.append(
            {
                "decision": decision if _valid_count(decision) else self._requests_total,
                "frames_sent": self.frames,
                "has_frame": has_frame,
                "new_frame": new_frame,
                "frame_source": _frame_source(source) if has_frame or new_frame else None,
                "video_tokens": None,
                "completed": False,
            }
        )

    def vision_summary(self):
        """Bounded diagnostics with cumulative counts even when the request tail rolls over."""
        return {
            "frames_by_source": dict(self._frames_by_source),
            "vision_requests_total": self._requests_total,
            "requests_with_frame": self._requests_with_frame,
            "vision_requests": [row.copy() for row in self._vision_requests],
            "capture_failures_total": self._capture_failures.total(),
            "initial_vision_error": self._initial_vision_error,
            "vision_recoveries": self._vision_recoveries,
            "capture_failures": [
                {"stage": stage, "exception": exception, "reason": reason, "count": count}
                for (stage, exception, reason), count in self._capture_failures.most_common(16)
            ],
        }

    def record(self, response: Response):
        self.responses += 1
        self.last_input_tokens = response.input_tokens
        if self.last_input_tokens is not None:
            self.peak_input_tokens = max(self.peak_input_tokens or 0, self.last_input_tokens)
        # The provider counts video in each request's context, including earlier frames.
        tokens = response.video_tokens
        self.last_video_tokens = tokens if _valid_count(tokens) else None
        if not self._vision_requests or self._vision_requests[-1]["completed"]:
            # A protocol-only probe can report usage without a runtime request event.
            self._request({})
        self._vision_requests[-1].update(video_tokens=self.last_video_tokens, completed=True)
        if self.last_video_tokens is not None:
            self.peak_video_tokens = max(self.peak_video_tokens or 0, self.last_video_tokens)
        self._add_usage(response)

    def record_boundary(self, response: Response):
        self.input_boundaries += 1
        self._add_usage(response)

    def _add_usage(self, response):
        if self.input_tokens is not None:
            self.input_tokens = None if response.input_tokens is None else self.input_tokens + response.input_tokens
        if self.output_tokens is not None:
            self.output_tokens = None if response.output_tokens is None else self.output_tokens + response.output_tokens

    def summary(self, *, completed: bool) -> dict:
        return {
            "completed": completed,
            **(
                {
                    "tool_sent_chars": self.tool_sent_chars,
                    "tool_sent_bytes": self.tool_sent_bytes,
                    "tool_image_frames": self.tool_image_frames,
                }
                if self.tool_sent_bytes
                else {}
            ),
            **(
                {
                    "timeline": self.timeline,
                    "uploaded_audio_ms": self.audio_ms,
                    "first_dispatch_ms": self._first("dispatch"),
                    "first_effect_ms": self._first("input_receipt"),
                }
                if self.timeline
                else {}
            ),
            **({"outcome": self.outcome, "corrections": self.corrections} if self.outcome or self.corrections else {}),
            "elapsed_ms": _ms(self.started, monotonic()),
            "frames_sent": self.frames,
            **(self.vision_summary() if self.vision_mode != "off" or self._capture_failures else {}),
            "tool_calls": len(self.actions),
            "first_tool_ms": _ms(self.committed, self.actions[0]) if self.actions else None,
            "tool_intervals_ms": [_ms(a, b) for a, b in zip(self.actions, self.actions[1:])],
            "frame_ages_ms": list(self.frame_ages),
            "responses": self.responses,
            **({"input_boundaries": self.input_boundaries} if self.input_boundaries else {}),
            **(
                {
                    "receipt_continuations": self.receipt_continuations,
                    "continuations_with_calls": self.continuations_with_calls,
                }
                if self.receipt_continuations
                else {}
            ),
            "input_tokens": self.input_tokens if self.responses else None,
            "last_input_tokens": self.last_input_tokens,
            "peak_input_tokens": self.peak_input_tokens,
            **(
                {"last_video_tokens": self.last_video_tokens, "peak_video_tokens": self.peak_video_tokens}
                if self.peak_video_tokens is not None
                else {}
            ),
            "output_tokens": self.output_tokens if self.responses else None,
        }
