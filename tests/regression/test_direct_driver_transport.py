# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Direct CDP transport must never confuse a late acknowledgement with a new command."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from computer_use_browser.backends.cdp import transport
from computer_use_browser.protocols import Rejected

pytest.importorskip("websockets", minversion="15")


def test_cancelled_request_never_replayed_and_late_reply_is_ignored():
    async def exercise():
        socket = AsyncMock()
        incoming = asyncio.Queue()
        socket.recv = incoming.get
        session = transport.Session(transport.Connection(socket), "tab")
        press = asyncio.create_task(session.send("Input.dispatchMouseEvent", {"type": "mousePressed"}))
        await asyncio.sleep(0)
        press.cancel()
        with pytest.raises(asyncio.CancelledError):
            await press
        for reply in [
            {"method": "Page.loadEventFired", "sessionId": "tab"},
            {"id": 1, "sessionId": "tab", "result": {"stale": True}},
            {"id": 2, "sessionId": "other", "result": {"wrongTab": True}},
            {"id": 2, "sessionId": "tab", "result": {"release": True}},
        ]:
            incoming.put_nowait(json.dumps(reply))
        assert await session.send("Input.dispatchMouseEvent", {"type": "mouseReleased"}) == {"release": True}
        sent = [json.loads(call.args[0]) for call in socket.send.await_args_list]
        assert [cmd["params"]["type"] for cmd in sent] == ["mousePressed", "mouseReleased"]
        assert [cmd["id"] for cmd in sent] == [1, 2]

    asyncio.run(exercise())


def test_closed_socket_is_terminal():
    async def exercise():
        socket = AsyncMock()
        socket.recv.side_effect = ConnectionResetError()
        connection = transport.Connection(socket)
        for _ in range(2):
            with pytest.raises(Rejected, match="session_lost"):
                await connection.send("Page.getFrameTree")
        socket.send.assert_awaited_once()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "url",
    [
        "ws://remote.invalid:9222/devtools/browser/fake",
        "ws://127.0.0.1:9223/devtools/browser/other",
        "ws://127.0.0.1:9222/devtools/page/wrong",
    ],
)
def test_discovery_cannot_change_socket_scope(monkeypatch, url):
    monkeypatch.setattr(transport, "_browser_url", lambda _: url)
    with pytest.raises(ValueError):
        asyncio.run(transport.Connection.open("http://127.0.0.1:9222", "target"))


def test_missing_object_cleanup_reply_cannot_override_cancellation():
    async def exercise():
        socket = AsyncMock()
        socket.recv = asyncio.Queue().get
        session = transport.Session(transport.Connection(socket), "tab")

        async def read():
            try:
                await session.send("Runtime.callFunctionOn")
            finally:
                await session.send("Runtime.releaseObject", {"objectId": "observation"})

        task = asyncio.create_task(read())
        await asyncio.sleep(0)
        task.cancel()
        done, _ = await asyncio.wait([task], timeout=0.7)
        if not done:
            task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert done, "waiting for cleanup discarded the operation deadline"
        assert socket.send.await_count == 2

    asyncio.run(exercise())
