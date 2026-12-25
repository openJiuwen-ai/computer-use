"""In-memory device and SSE fixtures."""

import asyncio
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

import httpx
from PIL import Image

from computer_use_agent.async_agent.common import pack
from computer_use_agent.async_agent.sdk import Target, View, stamp
from computer_use_agent.async_agent.vision import encode, illustrated


def view(selected="East"):
    targets = {
        i: Target(i, "Button", (name,), ((i - 1) * 85, 8, 75, 30), True, False, False, ())
        for i, name in enumerate(("East", "West"), 1)
    }
    return View(pack({"tree": selected}), targets, (0, 0, 280, 80), 1, 1, 2, True)


class Local:
    scope, revision, write = "window", "local", True

    def __init__(self):
        self.revoked = threading.Event()
        self.sent = []
        self.selected = "None"
        self.first = asyncio.Event()
        self.buttons = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.revoked.set()

    def use_common_projection(self, ordered):
        pass

    async def bind_buttons(self, first):
        return 2

    async def read(self):
        snapshot = view(self.selected)
        if getattr(self, "sdk_tree", False):
            raw = f"0 window Notes\n\t1 button East | 2 button West\n\t3 text {self.selected}\n"
            return replace(snapshot, text=pack({"app": "Local", "title": "Notes", "tree": raw}))
        return snapshot

    async def same_window(self):
        return True

    async def issue(self, cmd, target, gate, started):
        assert gate() and not self.revoked.is_set()
        begin = time.perf_counter_ns()
        self.selected = target.label[0]
        self.sent.append(self.selected)
        self.first.set()
        return {"status": "dispatched", "semantic": True}, begin, time.perf_counter_ns()


def response(fn=None, text=""):
    chunks = [{"reasoning_content": "PRIVATE-SENTINEL"}]
    if fn:
        name, args = fn
        chunks.extend(
            [
                {
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "index": 0,
                            "type": "function",
                            "function": {"name": name, "arguments": args[:5]},
                        }
                    ]
                },
                {"tool_calls": [{"index": 0, "function": {"arguments": args[5:]}}]},
            ]
        )
    else:
        chunks.append({"content": text})
    lines = [{"delta": d, "finish_reason": None} for d in chunks]
    lines.append({"delta": {}, "finish_reason": "tool_calls" if fn else "stop"})
    return httpx.Response(
        200,
        content="".join("data: " + pack({"choices": [c]}) + "\n\n" for c in lines) + "data: [DONE]\n\n",
    )


def stream(text):
    chunk = {"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]}
    return httpx.Response(200, content="data: " + pack(chunk) + "\n\ndata: [DONE]\n\n")


def frame(x=0):
    return SimpleNamespace(origin=(x, 0), scale=(2, 2), screen_point=lambda u, v: (x + u / 2, v / 2))


class Screen(Local):
    scope = "desktop"

    def __init__(self, color):
        super().__init__()
        self.first_image = encode(Image.new("RGB", (80, 40), "white"), frame(10))
        self.next_image = encode(Image.new("RGB", (80, 40), color), frame(10))

    async def read(self):
        picture = self.next_image if self.sent else self.first_image
        return illustrated(None, picture, stamp(), {})

    async def issue(self, cmd, target, gate, started):
        begin = stamp()
        self.sent.append(target.point)
        return {"status": "dispatched"}, begin, stamp()


class Window:
    scope = "window"
    observation = "hybrid"

    def __init__(self, visible="white", future="red"):
        self.visible = visible
        self.future = future
        self.sent = []

    async def read(self):
        pic = encode(Image.new("RGB", (64, 48), self.visible), object(), window=True)
        view = View(pack({"tree": "0 window Test"}), {}, (0, 0, 64, 48), 1, 1, 0)
        return illustrated(view, pic, stamp(), {})

    async def issue(self, cmd, target, gate, started):
        self.sent.append(target)
        return {"status": "dispatched"}, stamp(), stamp()


def tool(name, **args):
    return response((name, pack(args)))
