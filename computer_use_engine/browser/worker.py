# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Internal asynchronous host for the synchronous BrowserSession, independent of transport."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

from .progress import ObservationProgress
from .schema import READ_FIELDS, action_validator, input_schema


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
        endpoint=None, target_id=None, expected_document=None, expected_origin=None, access=None,
    ):
        self._options = {}
        self.borrowed = endpoint is not None
        grant = (endpoint, target_id, expected_document, expected_origin)
        self.access = access
        if access is not None:
            from computer_use.browser import BrowserAccess

            if not isinstance(access, BrowserAccess):
                raise ValueError("Expected a host-approved BrowserAccess.")
            other_options = headless or executable is not None or chooser_cancel
            if backend != "cdp" or other_options or any(value is not None for value in grant):
                raise ValueError("Browser access requires a dedicated CDP worker.")
            self._options["access"] = access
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
        self.schema = input_schema(
            headless=headless, chooser_cancel=chooser_cancel, borrowed=self.borrowed, access=access,
        )
        self._validator = action_validator(self.schema)
        self.backend = backend
        self.headless = headless
        self.executable = executable
        self.timeout_ms = timeout_ms
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="browser-action")
        self._session = None
        self._progress = ObservationProgress()
        self._invalid_reads = 0
        self._pending = None
        self._cancel = None
        self._closing = None

    async def _control(self, operation, *args):
        if not self._session or self._closing or self._pending:
            return None
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._thread, self._session._site_control, operation, *args)

    async def input_sample(self):
        return await self._control("input_sample")

    async def resume_quiet(self, epoch):
        return await self._control("resume_quiet", epoch)

    async def begin_desktop_input(self, code):
        return await self._control("begin_desktop_input", code)

    async def finish_desktop_input(self, ticket, raw):
        return await self._control("finish_desktop_input", ticket, raw)

    async def input_pending(self) -> bool | None:
        """Only the host may check for a takeover before desktop work. Never create a browser here."""
        if self._pending or self._closing:
            return None
        if not self._session:
            return False
        return await asyncio.get_running_loop().run_in_executor(self._thread, self._session.input_pending)

    async def resume_after_input(self) -> bool:
        """Only the host may resume. This is not part of the model's tool schema."""
        if not self._session or self._closing or self._pending:
            return False
        return await asyncio.get_running_loop().run_in_executor(self._thread, self._session.resume_after_input)

    def _perform(self, action, cancel):
        blocked = self._progress.before(action)
        if blocked is not None:
            return blocked
        if self._session is None:
            from computer_use.browser import BrowserSession

            try:
                self._session = BrowserSession(
                    headless=self.headless, executable=self.executable, backend=self.backend,
                    native=not (self.headless or self.chooser_cancel or self.borrowed or self.access is not None),
                    **self._options,
                )
            except ValueError as error:
                # Only report a grant failure before the session has started. A later
                # exception may follow dispatch and must retain the unknown effect.
                reason = str(error)
                if self.access is not None and reason in ("access_expired", "access_revoked", "access_consumed"):
                    return failure_receipt(reason)
                raise
        receipt = self._session.perform(action, timeout_ms=self.timeout_ms, cancel=cancel)
        return self._progress.record(action, receipt)

    def _finished(self, future):
        if self._pending is future:
            self._pending = self._cancel = None
        if not future.cancelled():
            # The caller may have cancelled after dispatch. Consume any exception without replaying or logging input.
            future.exception()

    async def _invalid_read(self):
        self._invalid_reads += 1
        if self._session is not None and self._invalid_reads >= 3:
            await self.close()
            return self._ended({"status": "blocked", "reason": "invalid_action", "attempts": []})
        if self.access is not None and self.access.interactive:
            return {
                "status": "error", "reason": "invalid_action", "attempts": [], "actionId": uuid4().hex,
                "guidance": "Use only the approved home URL or the latest snapshot and its numbered controls.",
            }
        return {
            "status": "error", "reason": "invalid_action", "attempts": [], "actionId": uuid4().hex,
            "guidance": 'Use only navigate(url), newPage(url), switch(targetId), tabs or {"kind":"snapshot"}. '
                        'Snapshot accepts an optional matching targetId and pagination cursor.',
        }

    async def call(self, action: dict) -> dict:
        """Return the SDK receipt, including any imageBase64, without protocol wrappers."""
        if not self._validator.is_valid(action):
            if self.access is not None:
                return await self._invalid_read()
            return failure_receipt("invalid_action", status="error")
        if self.access is not None:
            if self._closing is not None:
                return self._ended(failure_receipt("session_closed"))
            try:
                self.access.allow(action)
            except ValueError as exc:
                if str(exc) in {"access_expired", "access_revoked", "access_consumed"}:
                    return failure_receipt(str(exc))
                return await self._invalid_read()
            if not self.access.interactive:
                kind = action["kind"]
                allowed = set(READ_FIELDS[kind])
                supplied = action.keys() - {"kind"}
                if supplied - allowed or (kind != "snapshot" and supplied != allowed):
                    return await self._invalid_read()
            self._invalid_reads = 0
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
        if self.access is not None:
            return await self._access_result(receipt)
        return receipt

    async def _access_result(self, receipt):
        # Revocation can race return from the worker thread. Keep dispatch facts, discard page data.
        try:
            self.access.check()
        except ValueError as error:
            attempts = receipt.get("attempts", [])
            sent = any(attempt["dispatch"] != "notDispatched" for attempt in attempts)
            return {
                "actionId": receipt.get("actionId"), "status": "unknown" if sent else "blocked",
                "reason": str(error), "attempts": attempts,
            }
        if self.access.shared_cards is not None:
            await self.close()
            if receipt["status"] != "ok":
                return self._ended(receipt)
            return {**receipt, "terminal": True}
        reason = receipt.get("reason")
        if reason in {"extension_denied", "extension_unavailable"}:
            await self.close()
            return {
                **receipt, "terminal": True,
                "guidance": "Stop. The extension denied access or is not connected. Do not use another profile.",
            }
        if self.access.interactive and reason == "debugging_unavailable":
            await self.close()
            return {
                **receipt, "terminal": True, "guidance": "No approved connection to the existing browser. "
                "Stop and tell the user to check browser remote debugging and connection approval. "
                "Do not open a different profile or ask them to sign in again.",
            }
        if reason in {
            "page_left_scope", "invalid_access_page", "page_not_approved", "session_lost", "debugging_unavailable",
        }:
            await self.close()
            return self._ended(receipt)
        return self._access_guidance(receipt)

    @staticmethod
    def _access_guidance(receipt):
        reason = receipt.get("reason")
        if reason in {"unnamed_link", "unnamed_button"}:
            return {**receipt, "guidance": 'No click sent. Never use an unnamed control. '
                    'For a unique visible title use target {"by":"text","query":"exact title"}.'}
        if reason == "awaiting_navigation_evidence":
            return {**receipt, "guidance": "A prior input was sent. Stop clicking. Check a single "
                    "snapshot for requestedPopupPath or a changed page, then report any blocker."}
        if reason == "target_not_visible" and receipt.get("attempts") and all(
            a.get("dispatch") == "notDispatched" for a in receipt["attempts"]
        ):
            return {**receipt, "guidance": "No click was sent. Do not repeat the same request. "
                    "Check headingLinks in the results, skip optional filters, or report the blocker."}
        if reason == "unchanged_form_submission":
            return {
                **receipt, "guidance": "Same form and filters were already submitted. Inspect the actual "
                "results, try a different visible entry or report the blocker. Do not repeat these steps.",
            }
        if reason == "page_user_intervened":
            return {**receipt, "terminal": True, "guidance": "User took over the task page. Pause."}
        return receipt

    @staticmethod
    def _ended(receipt):
        return {
            **receipt, "terminal": True,
            "guidance": "The approved reading session ended. Do not call tools again. "
                        "Tell the user what could not be read. Ask them to check access in their browser. "
                        "Do not infer that the page was empty or that a particular sign-in failed.",
        }

    async def wait_scene(self, snapshot, *, records=False, final=False, ref=None):
        if self.borrowed or self.access is not None:
            return False
        if self._closing or not self._session:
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
