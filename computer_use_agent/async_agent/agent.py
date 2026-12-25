"""One conversation with a continuous journal and one device owner per turn."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from . import DEFAULT_FAST_EFFORT, FAST_EFFORTS, HISTORY_IMAGES, OBSERVATIONS, POLICY
from .archive import Archive
from .common import client, error
from .journal import Journal
from .runtime import Runtime
from .sdk import Device


async def _run_until_stopped(session, stop):
    if not stop.is_set():
        run = asyncio.create_task(session.run())
        signal = asyncio.create_task(stop.wait())
        try:
            await asyncio.wait((run, signal), return_when=asyncio.FIRST_COMPLETED)
            if run.done():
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
        fast_protocol: str | None = None,
        fast_effort: str = DEFAULT_FAST_EFFORT,
        api_key: str | None = None,
        log_dir: str | Path | None = None,
        on_event: Callable | None = None,
    ):
        if scope not in {"window", "desktop"}:
            raise ValueError("Choose window or desktop scope.")
        if scope == "window" and not (app and title):
            raise ValueError("Window scope requires app and title.")
        if scope == "desktop" and (app or title):
            raise ValueError("Use window scope to select an app and title.")
        if observation not in OBSERVATIONS or fast_effort not in FAST_EFFORTS:
            raise ValueError("Invalid observation or Fast effort.")
        if fast_protocol is not None and (
            observation != "hybrid" or fast_protocol not in (*HISTORY_IMAGES, "chat-text", "image-first")
        ):
            raise ValueError("Select a supported Fast protocol with hybrid observation.")
        self._device = {"scope": scope, "app": app, "title": title, "observation": observation}
        self._model = {"fast_effort": fast_effort, "fast_protocol": fast_protocol}
        self._api_key = api_key
        self._log_dir = Path(log_dir) if log_dir is not None else None
        self._on_event = on_event
        self._stop = None
        self._session = None
        self.reset()

    def reset(self) -> None:
        """Start a new conversation without deleting any previous archives."""
        if self._stop is not None:
            raise RuntimeError("Finish the current turn before resetting.")
        self.journal = Journal()
        self.log_path = self._log_dir / uuid4().hex if self._log_dir is not None else None

    @property
    def accepting(self) -> bool:
        return self._session is not None and not self._stop.is_set()

    def send(self, text: str, *, question: bool = False) -> None:
        """Update the task, or ask a concurrent read-only question."""
        if not self.accepting:
            raise RuntimeError("No active turn is accepting input.")
        self._session.user(text, question=question)

    def stop(self) -> None:
        """Revoke pending inputs. Already dispatched SDK calls may finish."""
        if self._stop is not None:
            self._stop.set()

    def _notify(self, kind, **data):
        if kind == "closing":
            self._session = None
        elif self._on_event:
            self._on_event(kind, **data)

    async def run(self, goal: str) -> dict:
        """Run one task in this conversation and return its final answer and timings."""
        if self._stop is not None:
            raise RuntimeError("A turn is already running. Use send() to update it.")
        if not goal.strip():
            raise ValueError("Empty message.")
        self._stop = asyncio.Event()
        try:
            async with client(self._api_key) as http:
                return await self._turn(http, goal)
        finally:
            self._session = self._stop = self.journal.trace = None

    async def _turn(self, http, goal):
        folder = None
        if self.log_path:
            folder = self.log_path / str(self.journal.turn + 1)
            folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        port = Device(**self._device)
        session = self._session = Runtime(port, http, self.journal, goal, self._stop, self._notify, **self._model)
        trace = session.t
        trace.log["policy"] = POLICY
        if folder:
            trace.archive = Archive(folder, trace.log)
        try:
            async with port:
                trace.log["acquisition"] = port.acquisition
                result = await _run_until_stopped(session, self._stop)
                if result["status"] == "stopped":
                    self.journal.add("user", "stopped", issued=session.issued)
                return result
        except BaseException as exc:
            result = {"status": "error", "reason": error(exc), "issued": session.issued, "elapsed": trace.now()}
            self.journal.add("runtime", "error", **result)
            raise
        finally:
            self._session = None
            if folder:
                await trace.archive.close(result)
