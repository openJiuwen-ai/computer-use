# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Serialize desktop MCP and optional in-process browser calls under one activity turn."""

import asyncio
import logging
import os
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import uuid4

from anyio import fail_after
from anyio.abc import ObjectSendStream
from computer_use.protocol.primitives import is_exact_type
from computer_use_mcp.browser import TOOL_NAME as BROWSER_TOOL
from computer_use_mcp.browser import project as project_browser
from computer_use_mcp.progress import PROGRESS_HISTORY_LIMIT, interruption_notice, unconfirmed_posts, without_delivery
from mcp import ClientSession, McpError, StdioServerParameters, types
from mcp.client.stdio import get_default_environment, stdio_client
from mcp.types import CallToolResult, TextContent

from .config import McpConfig
from .turn_updates import turn_updates

__all__ = ["HostActivityTurn", "McpConnection", "interruption", "turn_updates"]

logger = logging.getLogger(__name__)
_ACTIVITY_SCOPE = "computer-use-activity-scope"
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


class _RequestStream(ObjectSendStream):
    """Read the MCP-assigned ID at send time without taking ownership of the request."""

    def __init__(self, stream):
        self.stream = stream
        self.task = self.request_id = None

    async def send(self, message):
        if asyncio.current_task() is self.task:
            request = message.message.root
            if isinstance(request, types.JSONRPCRequest) and request.method == "tools/call":
                self.request_id = request.id
        await self.stream.send(message)

    async def aclose(self):
        await self.stream.aclose()


def _interrupted_progress(meta, request_id):
    """Keep old hosts' unknown-completion evidence. Never guess a finished script."""
    record = meta.get("progress")
    if not isinstance(record, dict) or not is_exact_type(record.get("executionId"), int):
        return None
    if record.get("completion") not in ("unknown", "finished"):
        return None
    if "progressRequestId" in meta:
        if not is_exact_type(meta["progressRequestId"], int) or meta["progressRequestId"] != request_id:
            return None
    elif record["completion"] != "unknown":
        return None
    return without_delivery(record)


class _Recoveries:
    """A reset can finish even when the caller never receives the following script."""

    def __init__(self, session):
        self.session = session
        self.records = []
        self.previous_stops = None
        self.omitted = {"count": 0, "dispatchCount": 0, "verifiedCount": 0}

    def matches(self, session, record):
        return self.session is session and (
            not self.records or not record or record.get("sessionId") == self.records[-1].get("sessionId")
        )

    def add(self, record, *, previous_turn):
        if self.records and self.records[-1].get("executionId") == record.get("executionId"):
            return
        if record.get("stopReason") == "user_stopped":
            # One unscoped stop keeps the original warning for this batch.
            self.previous_stops = previous_turn and self.previous_stops is not False
        if len(self.records) == PROGRESS_HISTORY_LIMIT:
            old = self.records.pop(0)
            self.omitted["count"] += 1
            self.omitted.update(unconfirmed_posts(old))
            for key in ("dispatchCount", "verifiedCount"):
                if is_exact_type(old.get(key), int):
                    self.omitted[key] += old[key]
            if old.get("stopReason") == "user_stopped":
                self.omitted["userStopped"] = True
        self.records.append(record)

    def attach(self, result, *, recovered_reset, turn):
        metadata = dict(result.meta or {})
        facts = dict(metadata.get("computer-use") or {})
        old_notice = interruption_notice(facts) if recovered_reset else ""
        if recovered_reset:
            # A reset delivered a prior script's progress, not a new execution.
            facts.pop("progress", None)
            facts.pop("progressRequestId", None)
        facts["interruptedProgress"] = self.records[-1]
        if len(self.records) > 1:
            facts["earlierInterruptedProgress"] = self.records[:-1]
        if self.omitted["count"]:
            facts["omittedInterruptions"] = self.omitted
        historical = turn is not None and self.previous_stops is True
        if historical:
            latest = self.records[-1]
            turn.previous_stop = (latest["sessionId"], latest["executionId"])
        update = {"meta": {**metadata, "computer-use": facts}}
        # A reset can also describe an older stop in this session. Its exact
        # generated suffix must follow the same request as the new metadata.
        if old_notice and result.content:
            tail = result.content[-1]
            if tail.type == "text" and tail.text.endswith(old_notice):
                text = tail.text.removesuffix(old_notice) + interruption_notice(facts, previous_turn=historical)
                update["content"] = [*result.content[:-1], tail.model_copy(update={"text": text})]
        return result.model_copy(update=update)


# Child tasks inherit the caller's cancellation signal even when a provider catches CancelledError.
interruption = ContextVar("computer_use_interruption", default=None)


class HostActivityTurn:
    def __init__(self, binding):
        self.binding = binding
        self.id = str(uuid4())
        self.session = None
        self.cleanup = None
        self.ended = False
        self.stopped = False
        self.previous_stop = None
        self.interruption = interruption.get()

    @property
    def inactive(self):
        return self.ended or (self.interruption is not None and self.interruption.is_set())

    @staticmethod
    def rejected_call(*, stopped=False):
        metadata = {"scriptDispatched": False}
        message = "Application activity scope has ended. Requested tool call was not dispatched."
        if stopped:
            metadata["stopReason"] = "user_stopped"
            message = "The user stopped this request. This script was not sent."
        return CallToolResult(
            isError=True, _meta={"computer-use": metadata}, content=[TextContent(type="text", text=message)],
        )

    async def run(self, awaitable):
        token = self.binding.set(self)
        try:
            return await awaitable
        finally:
            self.binding.reset(token)


@dataclass(frozen=True, eq=False)
class _InterruptedScript:
    """An RPC may time out before or after its originating user turn ends."""

    session: ClientSession
    request_id: int
    turn: HostActivityTurn | None = None


class McpConnection:
    def __init__(self, config: McpConfig, *, stderr=None, browser=False, browser_worker=None, site_with_desktop=False):
        access = browser_worker.access if browser_worker is not None else None
        combined = access is not None and not browser
        if combined and (not site_with_desktop or not access.interactive):
            raise ValueError("A dedicated site and desktop grant is required.")
        self._site_with_desktop = site_with_desktop
        self._browser_worker = browser_worker
        self._browser = browser
        self.config, self.stderr = config, stderr
        self.session = None
        self.info = None
        self._task = None
        self._ready = None
        self._stop = asyncio.Event()
        self._lock = asyncio.Lock()
        self._active = None
        self._requests = self._interrupted = self._recovered = self._reported_recovery = None
        self._ending_turns = set()
        self._closed = False
        self._needs_reset = False
        self._turn = ContextVar("computer_use_host_turn", default=None)
        self._baseline_clear = None

    def require_full_tree(self):
        """Request a new comparison base without retiring the execution session."""
        self._baseline_clear = object()

    @property
    def turn_stopped(self):
        turn = self._turn.get()
        return turn is not None and turn.stopped

    def previous_turn_stop(self, record):
        turn = self._turn.get()
        return turn is not None and turn.previous_stop == (record.get("sessionId"), record["executionId"])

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
                    meta = {_ACTIVITY_SCOPE: {"id": turn.id, "end": True}}
                    turn.cleanup = await self._invoke("computer_use", {}, meta=meta)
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
        if self._browser and self._browser_worker is not None:
            self.session = self._browser_worker
            return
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
        inherited_knobs = {key: value for key, value in os.environ.items() if key.startswith("COMPUTER_USE_")}
        environment = {
            **get_default_environment(),
            **inherited_knobs,
            **{key: os.environ[key] for key in desktop_keys if key in os.environ},
            **self.config.env,
        }
        environment.pop("COMPUTER_USE_PAGE_INPUT_RECEIPTS", None)
        if self._site_with_desktop:
            environment["COMPUTER_USE_PAGE_INPUT_RECEIPTS"] = "1"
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
                self._requests = _RequestStream(streams[1])
                self.session = await stack.enter_async_context(ClientSession(streams[0], self._requests))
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
            self.session = self._requests = self._interrupted = self._recovered = self._reported_recovery = None

    async def call(self, name, arguments, *, before_dispatch=None, page_check=None):
        turn = self._turn.get()
        async with self._lock:
            if turn is not None and turn.inactive:
                return turn.rejected_call()
            if self._browser_worker is not None:
                if self._closed:
                    raise RuntimeError("Computer Use connection is closed.")
                if name == BROWSER_TOOL:
                    # Keep the grant in memory. Do not start/reset the desktop for a web observation.
                    if self._browser:
                        await self.start()
                    return await self._invoke(name, arguments, turn=turn, before_dispatch=before_dispatch)
                if self._browser:
                    raise ValueError("Only browser_action is available in browser mode.")
            await self.start()
            recovery = self._interrupted
            if recovery and recovery.session is not self.session:
                recovery = self._interrupted = self._reported_recovery = None
                self._needs_reset = False
            request_id = recovery.request_id if recovery else None
            explicit = name == "computer_use_reset"
            if self._needs_reset and not explicit:
                # A host turn can expire while connecting. No reset has
                # been attempted, so keep recovery for the next caller.
                if turn is not None and turn.inactive:
                    return turn.rejected_call()
                meta = {"computer-use-recover-request": request_id} if request_id is not None else None
                reset = await self._invoke("computer_use_reset", {}, turn=turn, meta=meta)
                if reset.isError:
                    notice = TextContent(type="text", text="Recovery reset failed. The current script was not sent.")
                    reset = self._deliver_reset(reset, recovery)
                    metadata = dict(reset.meta or {})
                    metadata["computer-use"] = {**metadata.get("computer-use", {}), "scriptDispatched": False}
                    return reset.model_copy(update={"content": [notice, *reset.content], "meta": metadata})
                # Retrying cleanup must still target that request, without
                # claiming its already reported receipts in a later script.
                if recovery is None or recovery is not self._reported_recovery:
                    self._remember_recovery(reset, recovery)
                self._reported_recovery = None
            extra = {} if page_check is None else {"page_check": page_check}
            result = await self._invoke(name, arguments, turn=turn, before_dispatch=before_dispatch, **extra)
            return self._deliver_reset(result, recovery) if explicit and recovery else self._deliver(result)

    def _deliver_reset(self, reset, recovery):
        # Worker retirement can fail after the server recorded a lost script's
        # input. Its progress belongs to that script even on a failed reset.
        received = self._remember_recovery(reset, recovery)
        if not reset.isError:
            self._reported_recovery = None
        elif received:
            self._reported_recovery = recovery
        return self._deliver(reset, recovered_reset=received)

    def _deliver(self, result, *, recovered_reset=False):
        if self._recovered is not None:
            current = (result.meta or {}).get("computer-use", {}).get("progress")
            if self._recovered.matches(self.session, current):
                result = self._recovered.attach(result, recovered_reset=recovered_reset, turn=self._turn.get())
            self._recovered = None
        return result

    def _remember_recovery(self, reset, recovery):
        request_id = recovery.request_id if recovery else None
        metadata = (getattr(reset, "meta", None) or {}).get("computer-use", {})
        record = _interrupted_progress(metadata, request_id)
        if record is None:
            return False
        if self._recovered is None or not self._recovered.matches(self.session, record):
            self._recovered = _Recoveries(self.session)
        # Older hosts can supply useful progress without proving a request
        # match. Only the originating turn can inherit an authenticated stop.
        matched = recovery is not None and metadata.get("progressRequestId") == request_id
        owner = recovery.turn if matched else None
        previous = owner is not None and owner.ended and bool(record.get("sessionId"))
        self._recovered.add(record, previous_turn=previous)
        if owner is not None and not owner.ended and record.get("stopReason") == "user_stopped":
            owner.stopped = True
        return True

    async def _invoke(self, name, arguments, *, turn=None, meta=None, before_dispatch=None, page_check=None):
        script = name == "computer_use" and "code" in arguments
        web = self._browser or name == BROWSER_TOOL
        capabilities = getattr(getattr(self.info, "capabilities", None), "experimental", None) or {}
        if turn is not None:
            # Startup or the recovery reset may have outlived the host turn.
            if turn.inactive:
                return turn.rejected_call()
            if (script or web) and turn.stopped:
                return turn.rejected_call(stopped=True)
            if name == "computer_use" and capabilities.get(_ACTIVITY_SCOPE) == {"version": 1}:
                meta = {_ACTIVITY_SCOPE: {"id": turn.id}}
        metadata = {"meta": meta} if meta is not None else {}
        # Decide under the connection lock. Other scripts may have run while
        # the route waited for the desktop or for a prior call to finish.
        pending = self._baseline_clear
        negotiated = capabilities.get("computer-use-observation-history") == {"version": 1}
        clear = script and pending is not None and negotiated
        if clear:
            metadata.setdefault("meta", {})["computer-use-clear-baselines"] = True
        session = self.session
        requests = self._requests if script or web else None

        async def send():
            # Startup or a reset can outlive a page check made before acquiring the lock.
            # Query the independent browser worker, never another call on this connection.
            if page_check is not None:
                await page_check()
            if turn is not None and turn.inactive:
                return turn.rejected_call()
            if before_dispatch is not None and not before_dispatch():
                return CallToolResult(
                    isError=True,
                    _meta={"computer-use": {"scriptDispatched": False}},
                    content=[TextContent(type="text", text="Realtime request superseded. No tool input dispatched.")],
                )
            if name == BROWSER_TOOL and self._browser_worker is not None:
                return project_browser(await self._browser_worker.call(arguments))
            if turn is not None and meta is not None and _ACTIVITY_SCOPE in meta:
                turn.session = session
            # An eager task can reach the wire before create_task returns.
            if requests is not None:
                requests.task = asyncio.current_task()
            return await session.call_tool(name, arguments=arguments, **metadata)

        self._active = asyncio.create_task(send())
        try:
            result = await self._active
            if clear and pending is self._baseline_clear and not result.isError:
                self._baseline_clear = None
            if turn is not None and script:
                progress = (result.meta or {}).get("computer-use", {}).get("progress") or {}
                if is_exact_type(progress.get("executionId"), int) and progress.get("stopReason") == "user_stopped":
                    turn.stopped = True
            if name == "computer_use_reset" and not result.isError:
                self._interrupted, self._needs_reset = None, False
            return result
        except (asyncio.CancelledError, TimeoutError, McpError) as error:
            if isinstance(error, McpError) and error.error.code != 408:
                raise
            # ClientSession drops its response waiter on timeout. Notify the
            # original request now, even when the user never calls us again.
            if web:
                # Do not reset desktop state or lose a page after an uncertain browser write.
                if requests is not None and requests.request_id is not None:
                    await self._notify_cancel(session, requests.request_id)
                raise
            self._needs_reset = True
            if requests is not None:
                self._needs_reset = requests.request_id is not None
                if self._needs_reset:
                    # An unread reply may have advanced the host's tree baseline.
                    # The reset and scope cleanup do not deliver those observations.
                    self.require_full_tree()
                    self._interrupted = _InterruptedScript(session, requests.request_id, turn)
                    await self._notify_cancel(session, requests.request_id)
            raise
        finally:
            if requests is not None:
                requests.task = requests.request_id = None
            self._active = None

    @staticmethod
    async def _notify_cancel(session, request_id):
        notice = types.CancelledNotification(params=types.CancelledNotificationParams(requestId=request_id))
        try:
            # An AnyIO cancellation scope cancels every checkpoint. Shield
            # only this bounded notification, never the script request.
            with fail_after(0.25, shield=True):
                await session.send_notification(types.ClientNotification(notice))
        except Exception:
            logger.debug("Cancellation notification could not be delivered.", exc_info=True)

    async def close(self):
        if self._closed:
            return
        self._closed = True
        await self.cancel_current()
        self._stop.set()
        try:
            if self._browser_worker is not None:
                await self._browser_worker.close()
        finally:
            if self._browser and self._browser_worker is not None:
                self.session = None
            await self._finish_service()

    async def _finish_service(self):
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
