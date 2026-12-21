"""Embed the engine's owned execution session without an internal MCP server."""

from __future__ import annotations

import asyncio
import logging
import sys
import weakref
from contextlib import asynccontextmanager
from uuid import uuid4

from mcp.types import CallToolResult, TextContent

from .backend import ROOT, _runtime_path, worker_environment
from .sdk import sdk_module


class DesktopLane:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.retiring = weakref.WeakKeyDictionary()

    @property
    def blocker(self):
        # A timeout reports progress at one instant. Recheck the owning worker
        # before admitting new desktop input, including input from another chat.
        return next((detail for s, detail in self.retiring.items() if s.cleanup_pending), None)

    def track(self, session, detail):
        if session.cleanup_pending:
            self.retiring[session] = detail

    @asynccontextmanager
    async def acquire(self):
        async with self.lock:
            detail = self.blocker
            if detail:
                raise RuntimeError("Desktop cleanup is unconfirmed: " + detail)
            yield


_LANES = weakref.WeakKeyDictionary()
_LOG = logging.getLogger(__name__)


def desktop_lane() -> DesktopLane:
    loop = asyncio.get_running_loop()
    if loop not in _LANES:
        _LANES[loop] = DesktopLane()
    return _LANES[loop]


class ReplRuntime:
    """One persistent engine session per conversation; the engine owns its worker."""

    def __init__(self, *, session=None):
        self.session = session
        self.scope = None
        self.preview = None
        self._banner = None
        self.call_lock = asyncio.Lock()
        self.close_task = None
        self.closing = False
        self.cleanup_error = None

    async def execute(self, code, title=""):
        async with self.call_lock:
            if self.closing or self.cleanup_error:
                raise RuntimeError("The previous REPL was closed; recreate variables in a fresh turn.")
            try:
                if self.session is None:
                    session = sdk_module("computer_use_mcp.session")

                    if sys.platform == "win32":
                        banner = sdk_module("computer_use_mcp.windows_banner")
                        self._banner = banner.WindowsExecutionBanner(banner.DEFAULT_AGENT_DISPLAY_NAME)
                    runtime = await asyncio.to_thread(_runtime_path, ROOT)
                    environment = await asyncio.to_thread(worker_environment, runtime)
                    self.session = session.ExecutionSession(
                        banner=self._banner,
                        worker_env=environment,
                        worker_script=str(runtime / "worker.py") if runtime else None,
                    )
                if self.preview:
                    await self.preview.start(self.session)
                if self.scope is None:
                    # NativeApplicationUse requires a UUID. Host turn IDs are opaque.
                    self.scope = str(uuid4())
                # No retained-history capability is advertised: reads stay full.
                result = await self.session.execute(code, title=title.strip() or None, activity_scope=self.scope)
                return CallToolResult.model_validate(result)
            except BaseException:
                # The engine cancels and retires its own worker before returning.
                # Closing this wrapper prevents queued calls from reusing it.
                await asyncio.shield(self.close())
                raise

    async def finish_turn(self):
        """Release visible activity while retaining the conversation's Python namespace."""
        async with self.call_lock:
            if self.closing or self.session is None:
                return
            try:
                if self.scope is not None:
                    result = await self.session.end_activity_scope(self.scope)
                    if result.get("isError"):
                        _LOG.warning("Application activity cleanup was not confirmed")
            finally:
                self.scope = None
                if self._banner is not None:
                    self._banner.reset()
                await self._stop_preview()

    async def _stop_preview(self):
        if self.preview:
            try:
                await self.preview.close()
            except Exception:  # noqa: BLE001 - a viewer failure must not prevent worker shutdown.
                _LOG.warning("Could not close the desktop preview", exc_info=True)
            if self.session is not None:
                self.session.preview_stream = None

    async def reset(self):
        async with self.call_lock:
            if self.closing:
                raise RuntimeError("This turn has finished.")
            if self.session is None:
                return CallToolResult(content=[TextContent(type="text", text="Python session is already empty.")])
            response = CallToolResult.model_validate(await self.session.reset())
            if response.isError:
                desktop_lane().track(self.session, "The previous desktop worker is still exiting.")
            await self._stop_preview()
            return response

    async def _close(self):
        try:
            await self._stop_preview()
            if self.session is not None:
                result = await self.session.close()
                if result.get("isError"):
                    detail = "\n".join(part["text"] for part in result["content"] if part["type"] == "text")
                    desktop_lane().track(self.session, detail)
                    raise RuntimeError(detail or "The engine could not confirm native cleanup.")
        except Exception as error:
            self.cleanup_error = str(error) or type(error).__name__
            raise RuntimeError("Native cleanup is unconfirmed: " + self.cleanup_error) from error
        finally:
            if self._banner is not None:
                try:
                    await self._banner.close()
                except (OSError, RuntimeError, ValueError):
                    _LOG.exception("Could not close the desktop progress banner")

    @staticmethod
    def _observe_cleanup(task):
        if not task.cancelled():
            error = task.exception()
            if error is not None:
                _LOG.error("Desktop cleanup failed", exc_info=error)

    def start_close(self):
        """Retain the one cleanup task for both synchronous and async callers."""
        self.closing = True
        if self.close_task is None:
            loop = asyncio.get_running_loop()
            self.close_task = loop.create_task(self._close(), name="cua-repl-cleanup")
            self.close_task.add_done_callback(self._observe_cleanup)
        return self.close_task

    async def close(self):
        await asyncio.shield(self.start_close())
