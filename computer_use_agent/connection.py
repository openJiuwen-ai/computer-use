# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One stdio MCP session, owned and closed by the same asyncio task."""

import asyncio
import logging
import os
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from uuid import uuid4

import anyio
from anyio.abc import ObjectSendStream
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import get_default_environment, stdio_client
from mcp.types import CallToolResult, TextContent

from .config import McpConfig

logger = logging.getLogger(__name__)
_DESKTOP_ENV = (
    "SSH_AUTH_SOCK",
    "DISPLAY",
    "XAUTHORITY",
    "DBUS_SESSION_BUS_ADDRESS",
    "XDG_RUNTIME_DIR",
    "XDG_SESSION_TYPE",
    "WAYLAND_DISPLAY",
    "COMPUTER_USE_PACKAGES_DIR",
    "COMPUTER_USE_MACOS_DRIVER",
    "COMPUTER_USE_MACOS_BACKGROUND_COMPATIBILITY",
)


class HostActivityTurn:
    def __init__(self, binding):
        self.binding = binding
        self.id = str(uuid4())
        self.session = None
        self.cleanup = None
        self.ended = False

    @staticmethod
    def rejected_call():
        return CallToolResult(
            isError=True,
            content=[
                TextContent(
                    type="text", text="Application activity scope has ended. Requested tool call was not dispatched."
                )
            ],
        )

    async def run(self, awaitable):
        token = self.binding.set(self)
        try:
            return await awaitable
        finally:
            self.binding.reset(token)


class _BrowserRequests(ObjectSendStream):
    """Record the on-wire request ID for MCP cancellation, without relying on private SDK counters."""

    def __init__(self, stream):
        self.stream = stream
        self.request_id = None

    async def send(self, item):
        message = item.message.root
        if isinstance(message, types.JSONRPCRequest) and message.method == "tools/call":
            self.request_id = message.id
        await self.stream.send(item)

    async def aclose(self):
        await self.stream.aclose()


class McpConnection:
    def __init__(self, config: McpConfig, *, stderr=None, browser=False):
        self._browser = browser
        self._requests = None
        self.config, self.stderr = config, stderr
        self.session = None
        self.info = None
        self._task = None
        self._ready = None
        self._stop = asyncio.Event()
        self._lock = asyncio.Lock()
        self._active = None
        self._ending_turns = set()
        self._closed = False
        self._needs_reset = False
        self._turn = ContextVar("computer_use_host_turn", default=None)

    @asynccontextmanager
    async def activity_turn(self):
        existing = self._turn.get()
        if existing is not None:
            yield existing
            return
        turn = HostActivityTurn(self._turn)
        try:
            yield turn
        finally:
            # Child tasks can still hold this turn in their copied ContextVar.
            turn.ended = True
            if turn.session is not None:
                # The connection still owes the original session its end request if the caller stops waiting.
                cleanup = asyncio.create_task(self._end_turn(turn))
                self._ending_turns.add(cleanup)
                cleanup.add_done_callback(self._ending_turns.discard)
                await asyncio.shield(cleanup)

    async def _end_turn(self, turn):
        reason, detail = "cleanupRequestInterrupted", "The cleanup acknowledgement was interrupted."
        try:
            async with self._lock:
                if self.session is turn.session and not self._closed:
                    turn.cleanup = await self._invoke("computer_use", {}, scope={"id": turn.id, "end": True})
                else:
                    reason, detail = "hostSessionEnded", "The original MCP session ended."
        except Exception as error:  # noqa: BLE001 - preserve the turn's business result and report cleanup separately
            reason, detail = "cleanupRequestFailed", str(error)
        finally:
            if turn.cleanup is None:
                turn.cleanup = CallToolResult.model_validate(
                    {
                        "isError": True,
                        "content": [{"type": "text", "text": f"Application activity cleanup is unconfirmed. {detail}"}],
                        "_meta": {"computer-use": {"activityCleanup": [{"cleanup": "unconfirmed", "reason": reason}]}},
                    }
                )
            if turn.cleanup.isError:
                logger.warning("Application activity cleanup was unconfirmed: %s", turn.cleanup.content)

    async def start(self):
        if self._closed:
            raise RuntimeError("Computer Use connection is closed.")
        if self._task is None:
            self._ready = asyncio.get_running_loop().create_future()
            self._task = asyncio.create_task(self._serve())
        await asyncio.shield(self._ready)
        if self._task.done():
            await self._task
            raise RuntimeError("Computer Use connection ended.")

    async def _serve(self):
        desktop_keys = _DESKTOP_ENV
        if os.name == "nt" and not any(key.upper() == "PROGRAMDATA" for key in self.config.env):
            # Windows environment names are case-insensitive. An explicit
            # override owns this key regardless of its spelling.
            desktop_keys += ("ProgramData",)
        # Runtime knobs such as COMPUTER_USE_EXEC_TIMEOUT_MS configure the server
        # process itself, but stdio's default environment only carries OS basics,
        # so an exported knob would never reach the server. Explicit config.env
        # still wins over the inherited value.
        inherited_knobs = {
            key: value for key, value in os.environ.items() if key.startswith("COMPUTER_USE_")
        }
        environment = {
            **get_default_environment(),
            **inherited_knobs,
            **{key: os.environ[key] for key in desktop_keys if key in os.environ},
            **self.config.env,
        }
        params = StdioServerParameters(
            command=self.config.command,
            args=list(self.config.args),
            env=environment,
            cwd=self.config.cwd,
        )
        try:
            async with AsyncExitStack() as stack:
                streams = await stack.enter_async_context(
                    stdio_client(params, **({"errlog": self.stderr} if self.stderr is not None else {}))
                )
                if self._browser:
                    self._requests = _BrowserRequests(streams[1])
                    streams = streams[0], self._requests
                self.session = await stack.enter_async_context(ClientSession(*streams))
                self.info = await self.session.initialize()
                self._ready.set_result(None)
                await self._stop.wait()
        except BaseException as error:
            if not self._ready.done():
                self._ready.set_exception(error)
            elif not isinstance(error, asyncio.CancelledError):
                logger.exception("Computer Use MCP connection ended")
                raise RuntimeError("Computer Use MCP connection ended; previous actions may have executed.") from error
        finally:
            self.session = None

    async def call(self, name, arguments):
        turn = self._turn.get()
        async with self._lock:
            if turn is not None and turn.ended:
                return turn.rejected_call()
            await self.start()
            if self._needs_reset and name != "computer_use_reset":
                reset = await self._invoke("computer_use_reset", {}, turn=turn)
                if reset.isError:
                    return reset
            return await self._invoke(name, arguments, turn=turn)

    async def _invoke(self, name, arguments, *, turn=None, scope=None):
        if turn is not None:
            # Startup or the recovery reset may have outlived the host turn.
            if turn.ended:
                return turn.rejected_call()
            capabilities = getattr(getattr(self.info, "capabilities", None), "experimental", None) or {}
            if name == "computer_use" and capabilities.get("computer-use-activity-scope") == {"version": 1}:
                turn.session = self.session
                scope = {"id": turn.id}
        metadata = {"meta": {"computer-use-activity-scope": scope}} if scope is not None else {}
        if self._requests is not None:
            self._requests.request_id = None
        self._active = asyncio.create_task(self.session.call_tool(name, arguments=arguments, **metadata))
        try:
            result = await self._active
            if name == "computer_use_reset" and not result.isError:
                self._needs_reset = False
            return result
        except asyncio.CancelledError:
            # Cancellation notifications have no cleanup acknowledgement. The
            # reset request joins server cleanup before a later script is sent.
            # Browser actions have an SDK cancellation token and a busy barrier.
            # A Python reset would lose the page and cannot undo a sent action.
            if self._requests is not None and self._requests.request_id is not None:
                await self._cancel_browser(self._requests.request_id)
            self._needs_reset = not self._browser
            raise
        finally:
            self._active = None

    async def _cancel_browser(self, request_id):
        # ClientSession.call_tool cancellation only abandons its response stream.
        # Forward cancellation before releasing the connection lock to the next call.
        notification = types.CancelledNotification(params=types.CancelledNotificationParams(requestId=request_id))
        try:
            with anyio.move_on_after(1, shield=True):
                await self.session.send_notification(types.ClientNotification(root=notification))
                return
        except Exception:  # noqa: BLE001 - a broken transport cannot acknowledge the state of an input
            logger.warning("Browser cancellation delivery failed. The previous action may have executed.")
        self._stop.set()

    async def close(self):
        if self._closed:
            return
        self._closed = True
        await self.cancel_current()
        self._stop.set()
        if self._task is not None:
            try:
                async with asyncio.timeout(10):
                    await asyncio.shield(self._task)
            except TimeoutError:
                self._task.cancel()
                await asyncio.gather(self._task, return_exceptions=True)
            finally:
                if self._ready.done() and not self._ready.cancelled():
                    self._ready.exception()

    async def cancel_current(self):
        active = self._active
        if active is not None:
            active.cancel()
            await asyncio.gather(active, return_exceptions=True)
