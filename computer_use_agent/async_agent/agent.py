"""One conversation with a continuous journal and one device owner per turn."""

from __future__ import annotations

import asyncio
import sys
import threading
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from computer_use.realtime_interface import Runtime

from . import POLICY
from .archive import Archive, failure_details
from .common import client, error, resolve_provider
from .history import DEFAULT_COMPACT_WAIT_TOKENS, History
from .journal import Journal
from .pictures import ScreenFiles
from .providers import capabilities
from .react import Serial
from .stability import SIZE
from .web import WebSession


def create_runtime(scope, *, app=None, title="", factory=None, **options):
    if scope == "desktop" and sys.platform in {"darwin", "win32"}:
        options.update(allow_image_fallback=True, task_pointer=True)
    return (factory or Runtime)(
        "hybrid",
        app=app,
        title=title,
        interval=None,
        action_gap=0.02,
        prefer_diff=True,
        thumbnail_size=SIZE,
        activate_controls=True,
        **options,
    )


@asynccontextmanager
async def opened_runtime(port, cancelled):
    opening = asyncio.create_task(asyncio.to_thread(port.__enter__))
    try:
        await asyncio.shield(opening)
        yield port
    finally:
        cancelled.set()
        await asyncio.gather(opening, return_exceptions=True)
        await asyncio.to_thread(port.close)


async def _run_until_stopped(session, stop):
    if not stop.is_set():
        run = asyncio.create_task(session.run())
        signal = asyncio.create_task(stop.wait())
        try:
            await asyncio.wait((run, signal), return_when=asyncio.FIRST_COMPLETED)
            if run.done() and not (run.cancelled() and stop.is_set()):
                return run.result()
        finally:
            for task in (run, signal):
                if not task.done():
                    task.cancel()
            await asyncio.gather(run, signal, return_exceptions=True)
    session.t.event("user_stop")
    return {"status": "stopped", "issued": session.issued, "elapsed": session.t.now()}


class AsyncAgent:
    """Run turns on one asyncio loop. Use send() or stop() while a turn is running."""

    def __init__(
        self,
        *,
        scope: str,
        app: str | None = None,
        title: str = "",
        observation: str = "hybrid",
        provider: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        protocol: str | None = None,
        api_key: str | None = None,
        compact_wait_tokens: int = DEFAULT_COMPACT_WAIT_TOKENS,
        log_dir: str | Path | None = None,
        archive_factory: Callable | None = None,
        on_event: Callable | None = None,
        runtime_factory: Callable | None = None,
    ):
        if scope not in {"window", "desktop"}:
            raise ValueError("Choose window or desktop scope.")
        if scope == "window" and not (app and title):
            raise ValueError("Window scope requires app and title.")
        if scope == "desktop" and (app or title):
            raise ValueError("Use window scope to select an app and title.")
        if observation != "hybrid":
            raise ValueError("Serial requires both the AX tree and a screenshot (hybrid).")
        self._provider = resolve_provider(provider, base_url=base_url, model=model, protocol=protocol)
        self._archive_factory = archive_factory
        self._scope = scope
        self._app, self._title = app, title
        self._cancelled = threading.Event()
        self._api_key = api_key
        self._compact_wait_tokens = compact_wait_tokens
        self._log_dir = Path(log_dir) if log_dir is not None else None
        self._on_event = on_event
        self._runtime = runtime_factory or Runtime
        self._stop = None
        self._session = None
        self.web = WebSession() if scope == "desktop" else None
        self.files = ScreenFiles(self._provider, api_key)
        self.reset()

    def set_reasoning(self, *, high: bool, fast: bool) -> None:
        """Change effort for subsequent turns without rebuilding the journal or the device."""
        self._provider = replace(self._provider, reasoning_modes=(high, fast))

    def reset(self) -> None:
        """Start a new conversation without deleting any previous archives."""
        if self._stop is not None:
            raise RuntimeError("Finish the current turn before resetting.")
        if self.web:
            self.web.reset()
        self.files.reset()
        self.journal = Journal(self._notify)
        self.history = History(self._compact_wait_tokens, files=self.files)
        self.log_path = self._log_dir / uuid4().hex if self._log_dir is not None else None

    async def aclose(self) -> None:
        """After the last turn, drain best-effort cleanup of this conversation's remote screenshots."""
        if self._stop is not None:
            raise RuntimeError("Stop and await the current turn before closing.")
        try:
            if self.web:
                await self.web.close()
        finally:
            await self.files.close()

    @property
    def accepting(self) -> bool:
        return self._session is not None and not self._stop.is_set()

    def send(self, text: str, *, question: bool = False) -> None:
        """Append a user message or question for the next decision in this conversation."""
        if not self.accepting:
            raise RuntimeError("No active turn is accepting input.")
        self._session.user(text, question=question)

    def stop(self) -> None:
        """Revoke pending inputs. Already dispatched SDK calls may finish."""
        if self._stop is not None:
            self._cancelled.set()
            self._stop.set()

    def _notify(self, kind, **data):
        if kind == "closing":
            self._session = None
        elif self._on_event:
            try:
                self._on_event(kind, **data)
            except Exception as exc:  # noqa: BLE001 - a disconnected panel cannot invalidate an SDK receipt
                if self.journal.trace:
                    self.journal.trace.event("notify_error", topic=kind, error=type(exc).__name__)

    async def run(self, goal: str) -> dict:
        """Run one task in this conversation and return its final answer and timings."""
        if self._stop is not None:
            raise RuntimeError("A turn is already running. Use send() to update it.")
        if not goal.strip():
            raise ValueError("Empty message.")
        self._stop = asyncio.Event()
        self._cancelled.clear()
        try:
            async with client(self._provider, self._api_key) as http:
                return await self._turn(http, goal)
        finally:
            self._session = self._stop = self.journal.trace = None

    async def _turn(self, http, goal):
        port = create_runtime(self._scope, app=self._app, title=self._title, factory=self._runtime)
        session = self._session = Serial(
            port,
            http,
            self.journal,
            goal,
            self._cancelled,
            self._notify,
            history=self.history,
            web=self.web,
            scope=self._scope,
            provider=self._provider,
        )
        trace = session.t
        trace.log["policy"] = POLICY
        if self.log_path:
            folder = self.log_path / str(self.journal.turn)
            try:
                self.log_path.mkdir(mode=0o700, parents=True, exist_ok=True)
                folder.mkdir(mode=0o700)
                trace.log.update(platform=sys.platform, conversation=self.log_path.name)
                trace.archive = Archive(folder, trace.log)
            except OSError as exc:
                self._notify("diagnostic_error", error=type(exc).__name__)
        elif self._archive_factory:
            try:
                trace.log["capabilities"] = capabilities(self._provider)
                trace.archive = self._archive_factory(trace.log)
            except Exception as exc:  # noqa: BLE001 - an unavailable diagnostic sink cannot invalidate a turn.
                self._notify("diagnostic_error", error=type(exc).__name__)
        try:
            async with opened_runtime(port, self._cancelled):
                try:
                    result = await _run_until_stopped(session, self._stop)
                    if result["status"] == "stopped":
                        self.journal.add("user", "stopped", issued=session.issued)
                    return result
                finally:
                    self._session = None
        except BaseException as exc:
            result = {"status": "error", "reason": error(exc), "issued": session.issued, "elapsed": trace.now()}
            if trace.archive:
                trace.log["failure"] = failure_details(exc)
            self.journal.add("runtime", "error", **result)
            raise
        finally:
            if hasattr(trace.archive, "runtime") and hasattr(port, "events_since"):
                try:
                    trace.archive.runtime(port.events_since(), trace.zero)
                except Exception as exc:  # noqa: BLE001 - preserve the original result on a logging failure
                    self._notify("diagnostic_error", error=type(exc).__name__)
            if trace.archive:
                try:
                    await trace.archive.close(result)
                except (OSError, TypeError, ValueError) as exc:
                    # Diagnostic storage must not replace the original result or trigger a replay.
                    self._notify("diagnostic_error", error=type(exc).__name__)
