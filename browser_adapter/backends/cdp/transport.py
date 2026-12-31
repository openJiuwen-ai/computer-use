# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An ordered local CDP connection. No reconnect or replay after a lost reply."""

from __future__ import annotations

import asyncio
import http.client
import json
from urllib.parse import urlsplit

from ...chrome import check_endpoint
from ...protocols import Rejected


def _browser_url(endpoint: str) -> str:
    """Discover the browser socket on this loopback port without proxies or redirects."""
    address = urlsplit(endpoint)
    client = http.client.HTTPConnection(address.hostname, address.port, timeout=4)
    try:
        client.request("GET", "/json/version")
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Cannot discover the local Chrome browser.")
        socket = json.loads(response.read(65536))["webSocketDebuggerUrl"]
    finally:
        client.close()
    return socket


class Connection:
    """The SDK actor issues one command at a time, including paired input release."""

    def __init__(self, socket):
        self.socket = socket
        self._serial = asyncio.Lock()
        self._reader = asyncio.Lock()
        self._pending = {}
        self._sequence = 0
        self.lost = False

    @classmethod
    async def open(cls, endpoint: str, target_id: str | None) -> Connection:
        from websockets.asyncio.client import connect

        original = urlsplit(endpoint)
        if original.scheme == "http":
            endpoint = await asyncio.to_thread(_browser_url, endpoint)
            check_endpoint(endpoint, target_id)
        address = urlsplit(endpoint)
        browser_path = address.path == "/devtools/browser" or address.path.startswith("/devtools/browser/")
        if address.scheme != "ws" or not browser_path or address.port != original.port:
            raise ValueError("Expected a local Chrome browser WebSocket.")
        # Pin the transport to the original host and port, even on a redirect.
        socket = await connect(
            endpoint,
            host=original.hostname,
            port=original.port,
            proxy=None,
            compression=None,
            # A fresh Chrome can publish its port before it serves the WebSocket.
            # The caller's action deadline and cancellation still bound this single attempt.
            open_timeout=45 if target_id else 20,
            close_timeout=0.5,
            max_size=32 << 20,
        )
        return cls(socket)

    async def close(self):
        self.lost = True
        await self.socket.close()

    async def send(self, method: str, params: dict | None = None, *, session: str | None = None) -> dict:
        if method in {"Runtime.releaseObject", "Target.detachFromTarget"} and asyncio.current_task().cancelling():
            # A finally block can run *after* its caller's deadline fires. Releasing
            # a remote handle must not swallow that cancellation or hang forever.
            # This grace never applies to input (mouse release has its own policy).
            try:
                async with asyncio.timeout(0.1):
                    return await self._request(method, params, session)
            except (TimeoutError, Rejected, RuntimeError):
                return {}
        return await self._request(method, params, session)

    async def _request(self, method: str, params: dict | None, session: str | None) -> dict:
        async with self._serial:
            return await self.exchange(method, params, session)

    async def _receive(self, key):
        # A passive DOM promise may be outstanding alongside one ordered command.
        # Route by both session and id. Cancelled callers leave no pending entry.
        while self._pending[key] is None:
            async with self._reader:
                if self._pending[key] is not None:
                    break
                if self.lost:
                    raise Rejected("session_lost")
                message = json.loads(await self.socket.recv())
                if message.get("method") == "Target.detachedFromTarget":
                    detached = message["params"]["sessionId"]
                    for pending in self._pending:
                        if pending[0] == detached:
                            self._pending[pending] = {"error": {"code": -32001}}
                reply = (message.get("sessionId"), message.get("id"))
                if reply in self._pending:
                    self._pending[reply] = message
        return self._pending[key]

    async def exchange(self, method, params, session):
        from websockets.exceptions import ConnectionClosed

        if self.lost:
            raise Rejected("session_lost")
        self._sequence += 1
        key = (session, self._sequence)
        request = {"id": key[1], "method": method, "params": params or {}}
        if session:
            request["sessionId"] = session
        self._pending[key] = None
        try:
            await self.socket.send(json.dumps(request))
            message = await self._receive(key)
        except (ConnectionClosed, OSError) as exc:
            self.lost = True
            raise Rejected("session_lost") from exc
        finally:
            self._pending.pop(key, None)
        if "error" in message:
            if message["error"]["code"] == -32001:
                raise Rejected("session_lost")
            # Never reflect arbitrary browser error text into a public receipt.
            raise RuntimeError(f"{method} failed.")
        return message["result"]


class Session:
    """A flat Chrome target session, permanently scoped to a single attachment."""

    def __init__(self, connection: Connection, session_id: str):
        self.connection = connection
        self.session_id = session_id

    async def send(self, method: str, params: dict | None = None) -> dict:
        return await self.connection.send(method, params, session=self.session_id)

    async def wait_for_dom(self, params):
        # Only the read-only observer promise bypasses the ordered action lane.
        return await self.connection.exchange("Runtime.evaluate", params, self.session_id)

    async def detach(self):
        await self.connection.send("Target.detachFromTarget", {"sessionId": self.session_id})
