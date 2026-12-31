# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Internal asynchronous host for the synchronous BrowserSession, independent of transport."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

from .progress import ObservationProgress
from .schema import action_validator, input_schema


def failure_receipt(reason, *, status="blocked", action_id=None):
    return {"actionId": action_id or uuid4().hex, "status": status, "reason": reason, "attempts": []}


def observation_parts(receipt):
    """Separate the base64 PNG from the model-visible fields without mutating the SDK receipt."""
    fields = dict(receipt)
    image = fields.pop("imageBase64", None)
    if fields.get("coordinateSpace") == "image_only":
        fields["guidance"] = (
            "Use visible details now. Clipped only means part of the image is outside the crop. "
            "Do not request the same picture again. Check other requested items using controls."
        )
    elif fields.get("reason") == "input_changed":
        fields.setdefault(
            "guidance",
            "Do not repeat this input. Check the current field before proceeding. "
            "Typing edits a web field and cannot invoke a system shortcut.",
        )
    elif fields.get("reason") == "image_obscured":
        fields["guidance"] = (
            "Stop inspecting this obscured image. Keep earlier observations, verify other controls "
            "with locate and return any unresolved questions to the user. Do not repeat a snapshot loop."
        )
    return fields, image or ""


class BrowserWorker:
    """Serialize SDK ownership and close on one worker thread, with no Python execution tools."""

    def __init__(
        self, *, headless=False, executable=None, timeout_ms=15000, backend="playwright", chooser_cancel=False,
        endpoint=None, target_id=None, expected_document=None, expected_origin=None,
    ):
        self._options = {}
        self.borrowed = endpoint is not None
        grant = (endpoint, target_id, expected_document, expected_origin)
        if any(v is not None for v in grant):
            if backend != "cdp" or not all(isinstance(v, str) and v for v in grant):
                raise ValueError("An existing page requires a complete host-supplied CDP grant.")
            self._options.update(endpoint=endpoint, target_id=target_id,
                                 expected_document=expected_document, expected_origin=expected_origin)
        self.chooser_cancel = chooser_cancel
        if chooser_cancel:
            if headless or backend != "cdp":
                raise ValueError("Chooser cancellation needs headed CDP.")
            self._options.update(chooser_cancel=True)
        self.schema = input_schema(headless=headless, chooser_cancel=chooser_cancel, borrowed=self.borrowed)
        self._validator = action_validator(self.schema)
        self.backend = backend
        self.headless = headless
        self.executable = executable
        self.timeout_ms = timeout_ms
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="browser-action")
        self._session = None
        self._progress = ObservationProgress()
        self._pending = None
        self._cancel = None
        self._closing = None

    def _perform(self, action, cancel):
        if self._session is None:
            from computer_use.browser import BrowserSession

            self._session = BrowserSession(
                headless=self.headless, executable=self.executable, backend=self.backend,
                native=not (self.headless or self.chooser_cancel or self.borrowed), **self._options,
            )
        receipt = self._session.perform(action, timeout_ms=self.timeout_ms, cancel=cancel)
        return self._progress.record(action, receipt)

    def _finished(self, future):
        if self._pending is future:
            self._pending = self._cancel = None
        if not future.cancelled():
            # The caller may have cancelled after dispatch. Consume any exception without replaying or logging input.
            future.exception()

    async def call(self, action: dict) -> dict:
        """Return the SDK receipt, including any imageBase64, without protocol wrappers."""
        if not self._validator.is_valid(action):
            return failure_receipt("invalid_action", status="error")
        action_id = action.get("actionId")
        if self._closing is not None:
            return failure_receipt("session_closed", action_id=action_id)
        if self._pending is not None and not self._pending.done():
            return failure_receipt("session_busy", action_id=action_id)
        self._cancel = cancel = Event()
        self._pending = asyncio.get_running_loop().run_in_executor(self._thread, self._perform, action, cancel)
        self._pending.add_done_callback(self._finished)
        try:
            receipt = await asyncio.shield(self._pending)
        except asyncio.CancelledError:
            cancel.set()
            raise
        except Exception:  # noqa: BLE001 - exceptions can contain secrets or follow a dispatch.
            return failure_receipt("browser_worker_failed", status="unknown", action_id=action_id)
        return receipt

    async def wait_scene(self, snapshot, *, records=False, final=False, ref=None):
        if self._closing or self.borrowed or not self._session:
            return False
        future = self._session.subscribe_scene(snapshot, records, final, ref)
        return await asyncio.wrap_future(future) if future is not None else False

    async def drain(self):
        """Wait for an interrupted action before handing control back to the desktop."""
        if self._pending is not None:
            await asyncio.gather(asyncio.shield(self._pending), return_exceptions=True)

    def _close(self):
        if self._session is not None:
            self._session.close()

    async def close(self):
        if self._closing is None:
            if self._cancel is not None:
                self._cancel.set()
            self._closing = asyncio.get_running_loop().run_in_executor(self._thread, self._close)
            self._thread.shutdown(wait=False)
        await asyncio.shield(self._closing)
