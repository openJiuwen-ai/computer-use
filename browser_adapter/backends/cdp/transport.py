# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An ordered local CDP connection. No reconnect or replay after a lost reply."""

from __future__ import annotations

import asyncio
import http.client
import json
from time import monotonic, time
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


# Keep the SDK's echo distinct from an actual press during the call. This tags the
# browser event only, without sleeps or changing the SDK's action/budget clock.
_PRESS_OFFSET_MS = 96
_ECHO_TOLERANCE_MS = 16

_PRESS = {
    ("Input.dispatchMouseEvent", "mousePressed"): "pointerdown",
    ("Input.dispatchKeyEvent", "keyDown"): "keydown",
}
_RELEASE = {
    ("Input.dispatchMouseEvent", "mouseReleased"): "pointerdown",
    ("Input.dispatchKeyEvent", "keyUp"): "keydown",
}


def _matches_press(payload, expected):
    """Match one calibrated echo. Scheduling jitter must stay well inside the offset."""
    if not expected or not isinstance(payload, str):
        return False
    kind, _, stamp = payload.partition(":")
    return (kind == expected[0] and 0 < len(stamp) <= 16 and stamp.isascii()
            and stamp.isdecimal() and abs(int(stamp) - expected[1]) <= _ECHO_TOLERANCE_MS)


class Connection:
    """The SDK actor issues one command at a time, including paired input release."""

    def __init__(self, socket):
        self.socket = socket
        self._serial = asyncio.Lock()
        self._reader = asyncio.Lock()
        self._pending = {}
        self._sequence = 0
        self.lost = False
        self.popup_urls: dict[str, str | None] = {}
        self.input_watchers: dict[str, str] = {}
        self._pending_press = None
        self.intervened: set[str] = set()
        self.input_epoch = 0
        self.last_external_input: float | None = None
        self.external_press = None
        self._adopted: set[str] = set()

    @classmethod
    async def open(cls, endpoint: str, target_id: str | None, *, wait_for_permission=False) -> Connection:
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
            open_timeout=45 if target_id or wait_for_permission else 20,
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

    async def close_untouched(self, session: str, target: str):
        """Resuming a task never restores the right to close a user-adopted tab."""
        async with self._serial:
            if session not in self.input_watchers or session in self._adopted:
                return
            # Drain queued input from this renderer, including idle time since the
            # last action. Do not read page content or interleave another command.
            await self._ordered_exchange("Runtime.getIsolateId", None, session)
            if session not in self._adopted:
                await self._ordered_exchange("Target.closeTarget", {"targetId": target}, None)

    async def _request(self, method: str, params: dict | None, session: str | None) -> dict:
        async with self._serial:
            return await self._ordered_exchange(method, params, session)

    async def _ordered_exchange(self, method, params, session):
        # Only the ordered action lane starts or ends an echo window. A DOM
        # observer sharing this connection can also be the first to read it.
        pending, self._pending_press = self._pending_press, None
        press = None
        if session in self.input_watchers and params and method.startswith("Input."):
            command = method, params.get("type")
            press = _PRESS.get(command)
            if press:
                params = {**params, "timestamp": time() - _PRESS_OFFSET_MS / 1000}
                self._pending_press = (session, (press, round(params["timestamp"] * 1000)))
            elif pending and pending[0] == session and pending[1][0] == _RELEASE.get(command):
                self._pending_press = pending
        completed = False
        try:
            result = await self.exchange(method, params, session)
            completed = True
            return result
        finally:
            if not completed or not press:
                self._pending_press = None

    def _observe(self, message):
        source, event = message.get("sessionId"), message.get("params", {})
        if message.get("method") == "Page.windowOpen":
            if source in self.popup_urls and event.get("userGesture") and event.get("url"):
                self.popup_urls[source] = event["url"]
            return
        if message.get("method") != "Runtime.bindingCalled":
            return
        if not event.get("name") or self.input_watchers.get(source) != event["name"]:
            return
        expected = self._pending_press
        if expected and source == expected[0] and _matches_press(event.get("payload"), expected[1]):
            self._pending_press = None
            return
        self.intervened.add(source)
        self._adopted.add(source)
        self.input_epoch += 1
        # Queued input may arrive after model inference. Never infer idleness
        # from a renderer clock or from time in transit.
        self.last_external_input = monotonic()
        self.external_press = (source, event.get("executionContextId"), event.get("payload"))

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
                self._observe(message)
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
