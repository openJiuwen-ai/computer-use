"""Embed the engine's owned execution session without an internal MCP server."""

from __future__ import annotations

import asyncio
import logging
import sys
import weakref
from contextlib import asynccontextmanager

from mcp.types import CallToolResult

from .backend import worker_environment


class DesktopLane:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.blocker: str | None = None

    @asynccontextmanager
    async def acquire(self):
        async with self.lock:
            if self.blocker:
                raise RuntimeError("Desktop cleanup is unconfirmed: " + self.blocker)
            yield


_LANES = weakref.WeakKeyDictionary()
_LOG = logging.getLogger(__name__)


def desktop_lane() -> DesktopLane:
    loop = asyncio.get_running_loop()
    if loop not in _LANES:
        _LANES[loop] = DesktopLane()
    return _LANES[loop]


class ReplRuntime:
    """One persistent engine session per delegation; the engine owns its worker."""

    def __init__(self, *, session=None):
        self.session = session
        self._banner = None
        self.call_lock = asyncio.Lock()
        self.close_task = None
        self.closing = False
        self.cleanup_error = None

    async def execute(self, code, title=""):
        async with self.call_lock:
            if self.closing or self.cleanup_error:
                raise RuntimeError("The previous REPL was closed; recreate variables in a fresh delegation.")
            try:
                if self.session is None:
                    from computer_use_mcp.session import ExecutionSession

                    if sys.platform == "win32":
                        from computer_use_mcp.windows_banner import DEFAULT_AGENT_DISPLAY_NAME, WindowsExecutionBanner

                        self._banner = WindowsExecutionBanner(DEFAULT_AGENT_DISPLAY_NAME)
                    self.session = ExecutionSession(banner=self._banner, worker_env=worker_environment())
                # No retained-history capability is advertised: reads stay full.
                result = await self.session.execute(code, title=title.strip() or None)
                return CallToolResult.model_validate(result)
            except BaseException:
                # The engine cancels and retires its own worker before returning.
                # Closing this wrapper prevents queued calls from reusing it.
                await asyncio.shield(self.close())
                raise

    async def _close(self):
        try:
            if self.session is not None:
                result = await self.session.close()
                if result.get("isError"):
                    detail = "\n".join(part["text"] for part in result["content"] if part["type"] == "text")
                    raise RuntimeError(detail or "The engine could not confirm native cleanup.")
        except Exception as error:
            self.cleanup_error = str(error) or type(error).__name__
            desktop_lane().blocker = self.cleanup_error
            raise RuntimeError(
                "Native cleanup is unconfirmed; desktop input remains blocked: " + self.cleanup_error
            ) from error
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
