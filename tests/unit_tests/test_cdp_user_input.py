# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the real connection event loop with serialized CDP messages."""

import asyncio
import json
from collections import deque

import pytest
from computer_use_browser.backends.cdp.transport import Connection


class _Socket:
    def __init__(self, events):
        self.events = events
        self.replies = deque()

    async def send(self, raw):
        command = json.loads(raw)
        timestamp = command["params"].get("timestamp", 0.0)
        for name, session, kind, delta in self.events:
            self.replies.append({
                "method": "Runtime.bindingCalled", "sessionId": session,
                "params": {"name": name, "payload": f"{kind}:{round(timestamp * 1000) + delta}"},
            })
        self.replies.append({"id": command["id"], "sessionId": "a", "result": {"echo": timestamp}})

    async def recv(self):
        return json.dumps(self.replies.popleft())


@pytest.mark.parametrize(
    "method,phase,kind",
    [("Input.dispatchMouseEvent", "mousePressed", "pointerdown"), ("Input.dispatchKeyEvent", "keyDown", "keydown")],
)
def test_only_one_matching_event_during_a_real_press_is_ours(method, phase, kind):
    async def run(events, intervened):
        connection = Connection(_Socket(events))
        connection.input_watchers.update({"a": "token", "b": "alt"})
        result = await connection.send(method, {"type": phase}, session="a")
        assert result["echo"] > 0
        assert connection.intervened == intervened
        assert connection.input_epoch == int(bool(intervened))

    own = ("token", "a", kind, 0)
    asyncio.run(run([own], set()))
    asyncio.run(run([own, own], {"a"}))
    asyncio.run(run([("token", "a", kind, -5), own], {"a"}))
    asyncio.run(run([("token", "a", "wheel", 0), own], {"a"}))
    asyncio.run(run([("alt", "b", kind, 0), own], {"b"}))
    asyncio.run(run([("other", "a", kind, 0), own], set()))


def test_page_input_outside_a_press_is_never_ignored():
    async def run():
        connection = Connection(_Socket([("token", "a", "pointerdown", 0)]))
        connection.input_watchers["a"] = "token"
        result = await connection.send("Runtime.getIsolateId", session="a")
        assert result["echo"] == 0
        assert connection.intervened == {"a"}

    asyncio.run(run())


def test_press_timing_is_separate_from_simultaneous_human_input(monkeypatch):
    current = 1798538119.125
    monkeypatch.setattr("computer_use_browser.backends.cdp.transport.time", lambda: current)

    async def run():
        own = ("token", "a", "pointerdown", -6)
        human = ("token", "a", "pointerdown", 96)
        for events, expected in [([own], set()), ([human], {"a"}), ([own, human], {"a"})]:
            connection = Connection(_Socket(events))
            connection.input_watchers["a"] = "token"
            result = await connection.send("Input.dispatchMouseEvent", {"type": "mousePressed"}, session="a")
            assert round((current - result["echo"]) * 1000) == 96
            assert connection.intervened == expected

    asyncio.run(run())


@pytest.mark.parametrize(
    "method,down,up,event",
    [("Input.dispatchMouseEvent", "mousePressed", "mouseReleased", "pointerdown"),
     ("Input.dispatchKeyEvent", "keyDown", "keyUp", "keydown")],
)
def test_late_press_echo_only_matches_once_during_its_own_release(method, down, up, event):
    async def run(phase, extra):
        socket = _Socket([])
        connection = Connection(socket)
        connection.input_watchers["a"] = "token"
        result = await connection.send(method, {"type": down}, session="a")
        stamp = round(result["echo"] * 1000)
        socket.events = [("token", "a", event, stamp)]
        if extra:
            socket.events.append(("token", "a", event, stamp + extra))
        await connection.send(method, {"type": phase}, session="a")
        return connection.intervened

    assert asyncio.run(run(up, 0)) == set()
    assert asyncio.run(run(up, 96)) == {"a"}
    assert asyncio.run(run(up, 1)) == {"a"}
    assert asyncio.run(run("other", 0)) == {"a"}


def test_passive_dom_reader_routes_press_echo_popup_and_real_input_before_command_reply():
    async def run():
        class Socket:
            def __init__(self):
                self.reading = asyncio.Event()
                self.messages = asyncio.Queue()

            async def send(self, raw):
                command = json.loads(raw)
                if command["method"] != "Input.dispatchMouseEvent":
                    return
                stamp = round(command["params"]["timestamp"] * 1000)
                for delta in (0, 96):
                    self.messages.put_nowait({
                        "method": "Runtime.bindingCalled", "sessionId": "a",
                        "params": {"name": "token", "payload": f"pointerdown:{stamp + delta}"},
                    })
                self.messages.put_nowait({
                    "method": "Page.windowOpen", "sessionId": "a",
                    "params": {"userGesture": True, "url": "https://one.example/item"},
                })
                self.messages.put_nowait({"id": command["id"], "sessionId": "a", "result": {"sent": True}})

            async def recv(self):
                self.reading.set()
                return json.dumps(await self.messages.get())

        socket = Socket()
        connection = Connection(socket)
        connection.input_watchers["a"] = "token"
        connection.popup_urls["a"] = None
        waiting = asyncio.create_task(connection.exchange("Runtime.evaluate", {}, "a"))
        await socket.reading.wait()
        async with asyncio.timeout(2):
            result = await connection.send("Input.dispatchMouseEvent", {"type": "mousePressed"}, session="a")
            assert result == {"sent": True}
            assert connection.input_epoch == 1 and connection.intervened == {"a"}
            assert connection.popup_urls["a"] == "https://one.example/item"
            assert not waiting.done()
            socket.messages.put_nowait({"id": 1, "sessionId": "a", "result": {"observed": True}})
            assert await waiting == {"observed": True}

    asyncio.run(run())
