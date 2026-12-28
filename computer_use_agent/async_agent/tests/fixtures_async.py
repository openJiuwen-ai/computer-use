"""Offline Hybrid frames and Chat Completions streams. No credentials, SDK or desktop."""

import json
import time
from io import BytesIO

import httpx
from computer_use.realtime_interface import Observation, Receipt, Screenshot, parse
from PIL import Image

from computer_use_agent.async_agent.common import pack


def stream(text, *, reason="", tokens=100, finish="stop"):
    choices = []
    if reason:
        choices.append({"delta": {"reasoning_content": reason}})
    choices.append({"delta": {"content": text}, "finish_reason": finish})
    chunks = [{"choices": [row]} for row in choices]
    chunks.append({"choices": [], "usage": {"prompt_tokens": tokens, "prompt_tokens_details": {"cached_tokens": 24}}})
    return response(chunks)


def response(chunks):
    return httpx.Response(200, content="".join(f"data: {pack(c)}\n\n" for c in chunks) + "data: [DONE]\n\n")


class Screen:
    def __init__(self):
        self.sent = []
        self.frames = []
        self.closed = False
        image = BytesIO()
        Image.new("RGB", (64, 32), "grey").save(image, "JPEG")
        self.image = Screenshot(image.getvalue(), 64, 32, None)
        self.tree = "0 window Test\n2 button West"

    def __enter__(self):
        return self

    def close(self):
        self.closed = True

    def observe(self, *, after):
        if after is not (self.frames[-1] if self.frames else None):
            raise AssertionError("Observation must follow the latest frame")
        n = len(self.frames) + 1
        now = time.monotonic_ns()
        frame = Observation(n, now, now, self.tree, self.image, (), self, None, None, json.dumps({"tree": self.tree}))
        self.frames.append(frame)
        return frame

    def execute(self, request, *, frame, cancel):
        if frame is not self.frames[-1]:
            raise AssertionError("Action must use the decision frame")
        t = time.monotonic_ns()
        try:
            parse(request)
        except ValueError as exc:
            return Receipt(request, frame.id, t, None, t, "error", str(exc), code="syntax", effect="none")
        if cancel.is_set():
            raise AssertionError("Input already cancelled")
        self.sent.append(request)
        return Receipt(request, frame.id, t, t, t, "dispatched", "")
