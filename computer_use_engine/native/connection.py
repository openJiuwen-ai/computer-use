# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"One native request at a time; cancellation and uncertain input never replay."

import asyncio
import atexit
import codecs
import json
import logging
import math
import os
import subprocess
import sys
import uuid
from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from computer_use.diagnostics import SDK_VERSION, diagnostic, local_failure
from computer_use.errors import ComputerUseError
from computer_use.frames.ring import FrameRing
from computer_use.native import driver_exec
from computer_use.interaction.read.accessibility.frame import NativeReadFrame
from computer_use.native.preview import get_preview_handler, read_previews
from computer_use.native.windows_process import start_windows_driver
from computer_use.paths import installed_backend_unavailable_reason, native_driver
from computer_use.protocol.captures import capture_metadata
from computer_use.protocol.execution import (
    REQUEST_EFFECTS,
    decode_begin,
    decode_capture_request,
    decode_execution_result,
    decode_finish_request,
    decode_inspect_query,
    decode_observation_preparation_request,
    decode_open_panel_origin,
    decode_open_panel_ticket,
    decode_operation_token,
    decode_point_location_request,
    decode_unit_command,
    lost_reply_effects,
)
from computer_use.protocol.primitives import finite, record, safe_integer, trim
from computer_use.protocol.session import (
    NATIVE_PROTOCOL_VERSION,
    decode_failure,
    decode_hello,
    failure_error,
)
from computer_use.runtime_provenance import startup_provenance

requestCleanupGraceMs, driverTerminationGraceMs = 750, 1000


async def _confirmed_windows_exit(child, watcher):
    """An EOF by itself never retires the owner. Check its original process handle."""
    if watcher is None:
        return False
    if child.returncode is None and child.poll() is None:
        return False
    if not watcher.done():
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)
    child.close_pipes()
    return True


_MAX_FRAME_BYTES = 64 * 1024 * 1024
_OPERATION_DECODERS = {
    "prepareOpenPanel": decode_open_panel_origin,
    "observeOpenPanel": decode_open_panel_ticket,
    "cancelOpenPanel": decode_open_panel_ticket,
    "prepareObservation": decode_observation_preparation_request,
    "reopenApplication": decode_operation_token,
    "finish": decode_finish_request,
    "finishForegroundReturn": decode_operation_token,
}

_LOG = logging.getLogger(__name__)


def _json(value):
    def fallback(value):
        if isinstance(value, Mapping):
            return dict(value)
        raise TypeError(f"Cannot serialize {type(value).__name__}")

    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False, default=fallback) + "\n"


def _now():
    return asyncio.get_running_loop().time() * 1000


def _decode_json_line(line):
    def invalid_constant(value):
        raise ValueError("protocol: invalid JSON constant " + value)

    return json.loads(line.decode("utf-8", errors="strict"), parse_constant=invalid_constant)


def _open_native_envelope(line, decode_response):
    try:
        envelope = decode_response(bytes(line), _MAX_FRAME_BYTES)
    except ValueError:
        # Preserve the JSON decoder's error for malformed wire syntax.
        _decode_json_line(line)
        raise
    if envelope is None:
        # Let the usual envelope checks report a nonobject or missing fields.
        return _decode_json_line(line)
    if "result" in envelope:
        envelope["result"] = NativeReadFrame(envelope["result"])
    return envelope


class Connection:
    def __init__(self, invalidate, driver=None, *, protocol_version=NATIVE_PROTOCOL_VERSION, allow_global_input=True):
        # Exact types preserve scalar validation and identity contracts.
        # pylint: disable-next=unidiomatic-typecheck
        if type(protocol_version) is not int or protocol_version != NATIVE_PROTOCOL_VERSION:
            raise ValueError("Unsupported native protocol version")
        self.protocol_version = protocol_version
        if allow_global_input is not True and allow_global_input is not False:
            raise TypeError("allow_global_input must be a bool")
        self.allow_global_input = allow_global_input
        self.pointer_mode = None
        self.invalidate, self.driver = invalidate, driver
        self._child = self._pending = self._hello = self._handshake = self._retiring = None
        self._buffer: bytearray = bytearray()
        self._requesting = self._waiting_for_exit = False
        self._active_method = self._request_done = None
        self._next_id, self._generation = 1, 0
        self._diagnostic = ""
        self._traces, self._readers = {}, set()
        self._stderr_reader = None
        self._preview_transport = None
        self._child_uses_eof = False
        self._windows_watcher = None
        self._input_guard = None
        self._retained_session = ContextVar("computer_use_retained_native_session", default=None)
        self._picker_windows = None
        self._picker_setup = None

    @property
    def session(self):
        return self._hello["session"] if self._hello is not None else None

    @property
    def platform(self):
        return self._hello["platform"] if self._hello is not None else None

    @property
    def capabilities(self):
        return frozenset(self._hello["capabilities"]) if self._hello is not None else frozenset()

    @property
    def driver_pid(self):
        """The authenticated Launch Services peer or the directly started process."""
        child = self._child
        return child.pid if child is not None else None

    @property
    def session_identity(self):
        "An internal lease cannot migrate across process retirement/reconnect."
        return (self._generation, self.session) if self._hello is not None else None

    @contextmanager
    def retain_session(self, identity):
        """Keep optional follow-up requests on one existing driver generation.

        This task-local scope does not own or reconnect the driver. Ordinary
        reads outside it keep their existing connection behavior.
        """
        previous = self._retained_session.get()
        if identity is None or previous is not None and previous != identity:
            raise local_failure(
                "the original native session is unavailable for this observation",
                "stale_target",
                "connection",
            )
        token = self._retained_session.set(identity)
        try:
            self._check_retained_session()
            yield
        finally:
            self._retained_session.reset(token)

    def _check_retained_session(self):
        expected = self._retained_session.get()
        if expected is not None and (self.session_identity != expected or self._child is None):
            raise local_failure(
                "the original native session ended during the related observation; "
                "no replacement driver was started by this observation",
                "stale_target",
                "connection",
            )

    def _track(self, coroutine):
        task = asyncio.create_task(coroutine)
        self._readers.add(task)
        task.add_done_callback(self._readers.discard)
        return task

    preview_targets = None

    def configure_preview(self, output):
        """One-way display control, independent of the pending input request."""
        if self._child is not None and "nativeWindowPreviewV1" in self.capabilities:
            try:
                self._write({"version": self.protocol_version, "session": self.session, "preview": output})
            except (OSError, RuntimeError):
                _LOG.debug("Preview producer is unavailable.", exc_info=True)

    async def _connect(self, deadline=None):
        self._check_retained_session()
        if self._child is not None:
            return
        if self.driver is None and sys.platform not in ("darwin", "linux", "win32"):
            raise local_failure(
                f"platform {sys.platform} is not implemented",
                "unsupported_operation",
                "connection",
            )
        driver = self.driver if self.driver is not None else native_driver()
        command = driver["command"]
        default_path = Path(command) if self.driver is None else None
        if default_path is not None and not default_path.exists():
            reason = installed_backend_unavailable_reason()
            if reason == "unsupported_platform":
                raise local_failure(
                    "The Computer Use driver is unavailable on this operating system or architecture.",
                    "unsupported_operation",
                    "connection",
                )
            detail = (
                "The Computer Use driver could not be built during installation."
                if reason == "native_build_failed"
                else f"{sys.platform} driver missing"
            )
            raise local_failure(
                detail,
                "execution_failed",
                "connection",
            )
        self._buffer, self._diagnostic, self._next_id = bytearray(), "", 1
        self._traces = {}
        lifetime = 4 if os.environ.get("COMPUTER_USE_LIFETIME_FD") == "4" else -1
        bundle = sys.platform == "darwin" and default_path is not None and default_path.match("*.app/Contents/MacOS/*")
        picker_windows = self._picker_windows
        pointer = "0" if os.environ.get("COMPUTER_USE_POINTER") == "0" else (
            self.pointer_mode if self.allow_global_input else None
        )
        if picker_windows is not None and not bundle:
            raise local_failure(
                "Window picker setup requires the macOS app bundle.", "unsupported_operation", "connection"
            )
        if bundle:
            from computer_use.native.macos_app import start_app

            provenance = startup_provenance(command)
            if picker_windows is not None:
                # A reconnect has neither this process's filter nor consent to show the picker again.
                self._picker_windows = ()
            try:
                async with asyncio.timeout_at(deadline / 1000 if deadline is not None else None):
                    self._child = await start_app(
                        default_path.parents[2], lifetime_fd=lifetime, picker_windows=picker_windows,
                        pointer=pointer,
                    )
            except TimeoutError as error:
                raise local_failure("Jiuwen CUA launch timed out", "execution_failed", "connection") from error
            self._child_uses_eof = True
            self._track_child(self._child, command, provenance)
            return

        windows = sys.platform == "win32"
        # Windows uses native stdio handles. The POSIX 3/4 descriptor bridge
        # and preview pipe are not part of its driver's transport contract.
        preview = get_preview_handler() if not windows else None
        read_fd = write_fd = -1
        if preview is not None:
            read_fd, write_fd = os.pipe()
        provenance = startup_provenance(command)
        release_guard = None
        try:
            env = dict(os.environ)
            if pointer:
                env["COMPUTER_USE_POINTER"] = pointer
            if windows:
                if default_path is not None:
                    from computer_use.windows_guard import _prepare_driver

                    wait = 0.05 if deadline is None else min(0.05, max(0, deadline - _now()) / 20000)
                    release_guard = await _prepare_driver(env, wait)
                env.pop("COMPUTER_USE_PREVIEW_FD", None)
                env.pop("COMPUTER_USE_LIFETIME_FD", None)
                program = [command, *driver.get("args", [])]
                options = dict(creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                env["COMPUTER_USE_PREVIEW_FD"] = "3" if preview is not None else ""
                program = [
                    sys.executable,
                    *driver_exec.interpreter_flags(),
                    driver_exec.__file__,
                    str(write_fd),
                    str(lifetime),
                    command,
                    *driver.get("args", []),
                ]
                options = dict(pass_fds=tuple(fd for fd in (write_fd, lifetime) if fd >= 0))
            start = start_windows_driver if windows else asyncio.create_subprocess_exec
            child = await start(
                *program,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
                **options,
            )
        except BaseException:
            if release_guard is not None:
                release_guard()
            if read_fd >= 0:
                os.close(read_fd)
            raise
        finally:
            if write_fd >= 0:
                os.close(write_fd)
        self._child = child
        self._child_uses_eof = windows
        if preview is not None:
            reader = asyncio.StreamReader()
            transport, _ = await asyncio.get_running_loop().connect_read_pipe(
                lambda: asyncio.StreamReaderProtocol(reader), os.fdopen(read_fd, "rb", buffering=0)
            )
            self._preview_transport = transport
            self._track(read_previews(reader, preview))
        watcher = self._track_child(child, command, provenance)
        if windows:
            self._windows_watcher = watcher
        if release_guard is not None:
            self._input_guard = release_guard
            watcher.add_done_callback(lambda _: release_guard())

    def _bind_guard(self, method, params):
        if self._input_guard is None or "nativeDeferredInputGuardV1" not in self.capabilities:
            return
        child, session = self._child, self.session

        def publish(endpoint):
            if self._child is child and self.session == session:
                self._write({"version": self.protocol_version, "session": session, "inputGuard": endpoint})

        self._input_guard.bind(publish, retry=method == "begin" and params.get("mode") == "write")

    def _track_child(self, child, command, provenance):
        diagnostic(
            dict(
                kind="connection",
                sdkVersion=SDK_VERSION,
                platform=sys.platform,
                globalInputAllowed=self.allow_global_input,
                executable=command,
                pid=child.pid,
                runtime=provenance,
            )
        )
        atexit.register(self._on_exit)
        stdout = self._track(self._read_stdout(child))
        self._stderr_reader = self._track(self._read_stderr(child, self._traces))
        return self._track(self._watch(child, stdout))

    def _on_exit(self):
        child = self._child
        if child is not None and child.returncode is None:
            # EOF lets drivers owned by Windows or Launch Services unwind input.
            try:
                if self._child_uses_eof:
                    child.stdin.close()
                else:
                    child.terminate()
            except ProcessLookupError:
                _LOG.debug("Cancellation could not be delivered to the driver.", exc_info=True)

    async def _read_stdout(self, child):
        try:
            while True:
                data = await child.stdout.read(65536)
                if not data:
                    break
                if self._child is child:
                    self._receive(data)
            # Startup can fail before hello. EOF and the process notification
            # may both precede the last diagnostic on the independent pipe.
            if self._child is child and self._handshake is not None and self._stderr_reader is not None:
                await asyncio.wait((self._stderr_reader,), timeout=requestCleanupGraceMs / 1000)
            if self._child is child:
                self.close(
                    RuntimeError(
                        "driver disconnected"
                        + (" with an incomplete frame" if self._buffer else "")
                        + (": " + trim(self._diagnostic) if self._diagnostic else "")
                    )
                )
        except (OSError, ValueError) as error:
            if self._child is child:
                self.close(error)

    async def _read_stderr(self, child, traces):
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        buffer = ""

        def emit(line, *, partial=False):
            try:
                value = json.loads(line)
            except ValueError:
                value = line
            envelope = value if isinstance(value, dict) else {}
            request_id = envelope.get("requestId")
            event = dict(kind="backend_diagnostic", pid=child.pid, value=envelope.get("message", value))
            setup, message = self._picker_setup, event["value"]
            pending_setup = not partial and self._child is child and setup is not None
            if pending_setup and not setup.done() and isinstance(message, dict):
                if message.get("kind") == "picker_setup" and message.get("status") in ("ready", "failed"):
                    setup.set_result(message)
            if partial:
                event["partial"] = True
            if finite(request_id):
                event["requestId"] = request_id
                if request_id in traces:
                    event["traceId"] = traces[request_id]
            diagnostic(event)

        try:
            while True:
                data = await child.stderr.read(65536)
                if not data:
                    break
                text = decoder.decode(data)
                # Retired drivers still report cleanup. Their buffers/traces
                # stay local and never alter a successor's failure context.
                if self._child is child:
                    self._diagnostic = (self._diagnostic + text)[-4096:]
                buffer += text
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    emit(line)
                if len(buffer) > 65536:
                    emit(buffer, partial=True)
                    buffer = ""
        except (OSError, ValueError):
            _LOG.debug("Cancellation could not be delivered to the driver.", exc_info=True)
        buffer += decoder.decode(b"", final=True)
        if buffer:
            emit(buffer, partial=True)

    async def _watch(self, child, stdout=None):
        code = await child.wait()
        if self._child is child and stdout is not None and self._handshake is not None:
            await asyncio.wait((stdout,), timeout=requestCleanupGraceMs / 1000)
        if self._child is child:
            self.close(
                RuntimeError(f"driver exited ({code})" + (": " + trim(self._diagnostic) if self._diagnostic else ""))
            )

    @property
    def request_in_flight(self):
        return self._requesting

    async def _wait_frame_boundary(self, method, budget):
        """Serialize frame maintenance with native calls inside the caller's original budget."""
        session = self.session_identity
        deadline = _now() + (30000 if budget is None else budget)
        while self._requesting:
            # Preserve rejection of overlapping ordinary requests, as well as
            # the exclusive picker setup before any session can be used.
            if self._active_method is None or "frameStream" not in (method, self._active_method):
                raise local_failure("another system call is in progress")
            if self._request_done is None:
                self._request_done = asyncio.get_running_loop().create_future()
            try:
                async with asyncio.timeout_at(deadline / 1000):
                    await asyncio.shield(self._request_done)
            except TimeoutError:
                raise local_failure("frame request wait timed out before dispatch", "timeout") from None
            if self.session_identity != session:
                raise local_failure("native session changed before dispatch", "stale_target")
        return max(1, math.ceil(deadline - _now()))

    async def request(self, method, params, options=None, *, decode_response=None):
        budget = options.get("timeoutMs") if options is not None else None
        if self._requesting:
            budget = await self._wait_frame_boundary(method, budget)
        self._requesting = True
        self._active_method = method
        try:
            return await self._request(
                method, params, budget, decode_response=decode_response,
                on_cancelled_reply=options.get("onCancelledReply") if options is not None else None,
            )
        finally:
            self._requesting = False
            self._active_method = None
            if self._request_done is not None:
                self._request_done.set_result(None)
                self._request_done = None

    async def connect(self, timeout_ms=30000):
        "Negotiate a session without sending a UI command or inventing a binding."
        return await self.request(None, {}, dict(timeoutMs=timeout_ms))

    async def _prepare_picker(self, windows, timeout):
        connection_started = self._child is not None or self._generation
        if connection_started or self._requesting or self._picker_windows is not None:
            raise local_failure("Prepare window sharing on a fresh Computer before its first request.")
        self._picker_windows = windows
        setup = self._picker_setup = asyncio.get_running_loop().create_future()
        self._requesting = True
        try:
            async with asyncio.timeout(timeout):
                await self._request(None, {}, 30000)
                receipt = await setup
                confirmed = receipt.get("windows")
                exact = [{"windowID": window, "pid": pid} for window, pid in windows]
                count = receipt.get("count")
                ready = receipt.get("status") == "ready" and self._child is not None
                exact_count = isinstance(count, int) and not isinstance(count, bool) and count == len(windows)
                confirmed_windows = ready and exact_count and confirmed == exact
                if not confirmed_windows or any(
                    not isinstance(value, int) or isinstance(value, bool)
                    for item in confirmed for value in item.values()
                ):
                    reason = receipt.get("reason") or "The driver did not confirm every requested window."
                    raise local_failure(str(reason), "execution_failed", "connection")
        except BaseException:
            if self._child is not None:
                self.close()
            raise
        finally:
            self._picker_setup = None
            self._requesting = False

    def _write(self, value):
        if self._child is None or self._child.stdin.is_closing():
            raise RuntimeError("driver input channel closed")
        self._child.stdin.write(_json(value).encode("utf-8"))

    async def _negotiate(self, timeout_ms):
        if self._hello is not None:
            return
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        timer = loop.call_later(
            timeout_ms / 1000, lambda: self.close(RuntimeError("protocol hello timed out; no system command was sent"))
        )
        self._handshake = dict(future=future, timer=timer)
        self._write(
            dict(
                version=self.protocol_version,
                id=0,
                method="hello",
                params=dict(globalInputAllowed=self.allow_global_input),
            )
        )
        # This future belongs to the caller. Cancellation closes the whole
        # connection; only driver retirement is independent cleanup work.
        await future

    async def _request(self, method, params, budget, *, decode_response=None, on_cancelled_reply=None):
        if method is not None and method not in REQUEST_EFFECTS:
            raise local_failure("unsupported native protocol-6 method", "invalid_request", method)
        if self._pending is not None or self._waiting_for_exit:
            raise local_failure("another system call is in progress")
        if method == "begin":
            try:
                params = decode_begin(params)
            except (TypeError, ValueError) as error:
                raise local_failure(str(error), "invalid_request", method) from error
        if method == "inspect":
            try:
                params = {**params, "query": decode_inspect_query(params.get("query"))}
            except (TypeError, ValueError) as error:
                raise local_failure(str(error), "invalid_request", method) from error
        if method == "capture":
            try:
                params = decode_capture_request(params)
            except (TypeError, ValueError) as error:
                raise local_failure(str(error), "invalid_request", method) from error
        if method in _OPERATION_DECODERS:
            try:
                params = _OPERATION_DECODERS[method](params)
            except (TypeError, ValueError) as error:
                raise local_failure(str(error), "invalid_request", method) from error
        if method == "locatePoint":
            try:
                params = decode_point_location_request(params)
            except (TypeError, ValueError) as error:
                raise local_failure(str(error), "invalid_request", method) from error
        if method == "dragState":
            from computer_use.protocol.drag import decode_drag_state_request

            try:
                params = decode_drag_state_request(params)
            except (TypeError, ValueError) as error:
                raise local_failure(str(error), "invalid_request", method) from error
        if method == "execute":
            try:
                params = {**params, "command": decode_unit_command(params.get("command"))}
            except (TypeError, ValueError) as error:
                raise local_failure(str(error), "invalid_request", method) from error
        deadline = _now() + max(
            1,
            min(
                budget if budget is not None else 30000,
                self.driver.get("timeoutMs", 30000) if self.driver is not None else 30000,
            ),
        )

        def remaining():
            value = math.ceil(deadline - _now())
            if value < 1:
                raise local_failure(
                    "request budget exhausted before dispatch; no system command was sent",
                    "execution_failed",
                    "connection",
                )
            return value

        self._check_retained_session()
        if self._retiring is not None:
            self._waiting_for_exit = True
            generation = self._generation
            try:
                try:
                    await asyncio.wait_for(asyncio.shield(self._retiring), remaining() / 1000)
                except TimeoutError:
                    raise local_failure(
                        "previous driver is still stopping",
                        "execution_failed",
                        "connection",
                    ) from None
                if generation != self._generation:
                    raise local_failure(
                        "connection closed before the request started",
                        "execution_failed",
                        "connection",
                    )
            finally:
                self._waiting_for_exit = False
        # Retirement can finish after an await and change the generation. Keep
        # this refusal outside the connect-error close path: it must not retire
        # an unrelated successor that another scope has already established.
        self._check_retained_session()
        try:
            remaining()
            await self._connect(deadline)
            await self._negotiate(remaining())
            self._bind_guard(method, params)
        except asyncio.CancelledError:
            self.close(RuntimeError("connection request cancelled before dispatch"))
            raise
        except Exception as error:
            failure = (
                error
                if isinstance(error, ComputerUseError)
                else ComputerUseError(
                    dict(
                        code="execution_failed",
                        effect="none",
                        target=method or "connection",
                        detail=str(error),
                    ),
                    cause=error,
                )
            )
            self.close(failure)
            if failure is error:
                raise
            raise failure from error
        if method is None:
            remaining()
            return dict(self._hello)
        if not safe_integer(self._next_id):
            error = local_failure("request id space exhausted", "execution_failed", method)
            self.close(error)
            raise error
        capability = (
            "nativeOpenPanelV1"
            if method in ("prepareOpenPanel", "observeOpenPanel", "cancelOpenPanel")
            else "nativeHeldDragStateV1"
            if method == "dragState"
            else "nativePostwriteForegroundReturn"
            if method == "finishForegroundReturn" or method == "finish" and "afterObservation" in params
            else "nativeClosedActivityHandoffV1"
            if method == "compactActivityScope"
            else "nativeAppActivityScopesV1"
            if method == "endActivityScope" or method == "begin" and "activityScope" in params
            else "nativePointLocation"
            if method == "locatePoint"
            else "nativeGlobalInput"
            if method == "begin" and params.get("target", {}).get("global") is True
            else "nativeApplicationContent"
            if method == "inspect" and params.get("query", {}).get("applicationContent") is True
            else "nativeApplicationRoots"
            if method == "inspect" and params.get("query", {}).get("kind") == "roots"
            else "nativeRelationPages"
            if method == "inspect" and "relationPage" in params.get("query", {})
            else "nativeNodePages"
            if method == "inspect" and "childrenPage" in params.get("query", {})
            else "nativeCapturedText"
            if method == "inspect" and params.get("query", {}).get("kind") == "capturedText"
            else "nativeRelations"
            if method == "inspect" and params.get("query", {}).get("kind") == "relation"
            else "nativeCapture"
            if method == "capture"
            else "nativeBackgroundApplicationReopen"
            if method == "reopenApplication"
            else "nativeObservationPreparation"
            if method == "prepareObservation"
            else "nativeOperations"
        )
        if capability is not None and capability not in self._hello["capabilities"]:
            detail = f"backend does not provide {capability} in this desktop session"
            if capability == "nativeGlobalInput" and self._hello["platform"] == "windows":
                detail += ". Rebuild the Windows driver with uv run --no-dev computer-use-build"
            raise local_failure(
                detail,
                "unsupported_operation",
                method,
            )
        if (
            method == "inspect"
            and "followRelations" in params.get("query", {})
            and "nativeFollowRelations" not in self._hello["capabilities"]
        ):
            raise local_failure(
                "backend does not provide nativeFollowRelations",
                "unsupported_operation",
                method,
            )
        if method == "capture" and "nativeCaptureKinds" not in self._hello["capabilities"]:
            raise local_failure(
                "backend does not provide nativeCaptureKinds",
                "unsupported_operation",
                method,
            )
        raw_global = (
            params.get("target", {}).get("global") is True
            or params.get("command", {}).get("kind") == "global_input"
        )
        missing_bound_contracts = (
            True
            if (method == "begin" and params.get("mode") == "write" or method == "execute")
            and "nativeBoundContracts" not in self._hello["capabilities"]
            and not raw_global
            else False
        )
        if missing_bound_contracts:
            raise local_failure(
                "backend does not provide nativeBoundContracts",
                "unsupported_operation",
                method,
            )
        missing_unit_readiness = (
            True
            if (
                method == "begin"
                and params.get("mode") == "write"
                or method == "inspect"
                and params.get("query", {}).get("kind") in ("inputContext", "launch")
            )
            and "nativeUnitReadinessV2" not in self._hello["capabilities"]
            and not raw_global
            else False
        )
        if missing_unit_readiness:
            raise local_failure(
                "backend does not provide nativeUnitReadinessV2",
                "unsupported_operation",
                method,
            )
        if method == "frameStream" and not {"nativeFrameStreamV1", "nativeFrameStreamV2"}.intersection(
            self._hello["capabilities"]
        ):
            raise local_failure(
                "backend does not provide nativeFrameStreamV1",
                "unsupported_operation",
                method,
            )
        missing_launch_support = (
            True
            if (
                method == "begin"
                and params.get("intent", {}).get("kind") == "launch"
                or method == "inspect"
                and params.get("query", {}).get("kind") == "launch"
                or method == "execute"
                and params.get("command", {}).get("kind") == "launch_application"
            )
            and "nativeLaunch" not in self._hello["capabilities"]
            else False
        )
        if missing_launch_support:
            raise local_failure(
                "backend does not provide nativeLaunch",
                "unsupported_operation",
                method,
            )
        # A bound begin asks for the operation's actual units. No input
        # enters the caller's window until an offered primitive is executed.
        # Unbound requests still need the corresponding protocol endpoint.
        if method == "begin" and params.get("mode") == "write" and not raw_global:
            target = params["target"]
            if target.get("surface") is None:
                kind = params["intent"]["kind"]
                if target.get("capture") is not None:
                    required = "nativeDesktopInput"
                elif kind in ("click", "openMenu"):
                    required = "nativeActionIntents"
                elif kind in ("key", "focus") and not (kind == "focus" and "nativeFocusIntentV1" in self.capabilities):
                    required = "nativeKeyboardIntents"
                elif kind in ("insert", "paste"):
                    required = "nativeTextInput"
                else:
                    required = None
                if required and required not in self.capabilities:
                    raise local_failure(f"backend does not provide {required}", "unsupported_operation", method)
        if (
            method == "inspect"
            and params.get("query", {}).get("within")
            and "nativeWindowScope" not in self._hello["capabilities"]
        ):
            raise local_failure(
                "backend does not provide nativeWindowScope",
                "unsupported_operation",
                method,
            )
        missing_native_actuators = (
            True
            if (
                method == "inspect"
                and "actuator" in params.get("query", {})
                and params["query"]["actuator"].get("relation") == "containedEditor"
                and "nativeActuators" not in self._hello["capabilities"]
            )
            else False
        )
        if missing_native_actuators:
            raise local_failure(
                "backend does not provide nativeActuators",
                "unsupported_operation",
                method,
            )
        if (
            method == "inspect"
            and params.get("query", {}).get("actuator", {}).get("relation") == "scrollPage"
            and "nativeScroll" not in self._hello["capabilities"]
        ):
            raise local_failure(
                "backend does not provide nativeScroll",
                "unsupported_operation",
                method,
            )
        if (
            method == "inspect"
            and params.get("query", {}).get("actuator", {}).get("relation") == "scrollPointer"
            and "nativeElementScroll" not in self._hello["capabilities"]
        ):
            raise local_failure(
                "backend does not provide nativeElementScroll",
                "unsupported_operation",
                method,
            )
        if (
            method == "inspect"
            and params.get("query", {}).get("actuator", {}).get("contentPath")
            and "nativeScrollContentPath" not in self._hello["capabilities"]
        ):
            raise local_failure(
                "backend does not provide nativeScrollContentPath",
                "unsupported_operation",
                method,
            )
        if (
            method == "inspect"
            and params.get("query", {}).get("actuator", {}).get("anchor")
            and "nativeScrollAnchor" not in self._hello["capabilities"]
        ):
            raise local_failure(
                "backend does not provide nativeScrollAnchor",
                "unsupported_operation",
                method,
            )
        id__value, trace_id = self._next_id, str(uuid.uuid4())
        self._next_id += 1
        self._traces[id__value] = trace_id
        if len(self._traces) > 1024:
            self._traces.pop(next(iter(self._traces)))
        target_value, timeout_ms_local = (
            self._command_target(method, params),
            min(remaining(), self._hello["maxTimeoutMs"]),
        )
        diagnostic_params = params
        if method in ("observeOpenPanel", "cancelOpenPanel"):
            diagnostic_params = {"ticket": "redacted"}
        if method == "frameStream":
            # No window captions, shared memory names or subscription credentials.
            diagnostic_params = {k: params[k] for k in ("action", "kind", "fps", "format") if k in params}
        if method == "begin" and params.get("intent", {}).get("kind") in ("insert", "replace", "key", "paste"):
            # Diagnostic sinks need the intent kind, never the input text
            # or chord, including legacy and explicitly global operations.
            # Keep the original validated command on the wire.
            diagnostic_params = {**params, "intent": {**params["intent"], "parameters": {"redacted": True}}}
        diagnostic(
            dict(
                kind="command_start",
                traceId=trace_id,
                id=id__value,
                method=method,
                params=diagnostic_params,
                target=target_value,
                timeoutMs=timeout_ms_local,
            )
        )
        loop = asyncio.get_running_loop()
        future = loop.create_future()
        pending = dict(
            id=id__value,
            method=method,
            traceId=trace_id,
            target=target_value,
            future=future,
            cancelSent=False,
            startedAt=_now(),
            lostReply=lost_reply_effects(method, params),
            decodeResponse=decode_response,
            windowFrame=(params["windowFrame"], FrameRing.read_window)
            if method == "capture" and "windowFrame" in params else None,
        )

        def timeout():
            if self._pending is not pending:
                return
            diagnostic(
                dict(
                    kind="request_cancelling",
                    traceId=trace_id,
                    id=id__value,
                    method=method,
                    timeoutMs=timeout_ms_local,
                    cleanupGraceMs=requestCleanupGraceMs,
                )
            )
            grace = max(0, pending["startedAt"] + timeout_ms_local + requestCleanupGraceMs - _now())

            def terminal_timeout():
                if self._pending is pending:
                    self.close(
                        RuntimeError(
                            (
                                f"request timed out after {timeout_ms_local} ms; no terminal response within "
                                f"{requestCleanupGraceMs} ms cleanup grace"
                            )
                        )
                    )

            pending["timer"] = loop.call_later(grace / 1000, terminal_timeout)
            self._cancel_pending(pending)

        pending["timer"] = loop.call_later(timeout_ms_local / 1000, timeout)
        self._pending = pending
        try:
            self._write(
                dict(
                    version=self.protocol_version,
                    session=self._hello["session"],
                    id=id__value,
                    method=method,
                    params=params,
                    timeoutMs=timeout_ms_local,
                )
            )
        except Exception as error:
            self.close(error)
        child = self._child
        drain_input = method == "execute" and "nativeCancelledExecuteReply" in self.capabilities
        try:
            if on_cancelled_reply is None and not drain_input:
                return await future
            try:
                # The cancelled call itself drains the terminal reply below.
                # Wait without cancelling its future or installing a second
                # exception reporter (shield does the latter on Python 3.14).
                if not future.done():
                    await asyncio.wait((future,))
                return future.result()
            except ComputerUseError:
                await self._settle_disconnected_input(pending, timeout_ms_local)
                raise
        except asyncio.CancelledError as interrupted:
            if drain_input:
                try:
                    if self._pending is pending:
                        # A peer with nativeCancelledExecuteReply observes EOF
                        # even during a synchronous check. Its stdout can still
                        # carry this command's terminal evidence.
                        self._cancel_pending(pending)
                        child.stdin.close()
                        await asyncio.wait((future,), timeout=requestCleanupGraceMs / 1000)
                finally:
                    if self._child is child and child is not None:
                        self.close(RuntimeError("host cancelled the request"))
                    if future.done() and not future.cancelled():
                        future.exception()
                raise
            received = on_cancelled_reply is not None and await self._collect_cancelled_reply(
                pending, timeout_ms_local, interrupted, on_cancelled_reply
            )
            if not received and (on_cancelled_reply is None or "retiring" not in pending):
                self.close(RuntimeError("host cancelled the request"))
            raise

    @staticmethod
    def _cleanup_seconds(pending, timeout_ms):
        # Disconnect and cancellation can arrive in either order. Both
        # drain the original request within one cleanup allowance.
        now = _now()
        until = pending.setdefault("cleanupUntil", min(now, pending["startedAt"] + timeout_ms) + requestCleanupGraceMs)
        return max(0, until - now) / 1000

    async def _settle_disconnected_input(self, pending, timeout_ms):
        # Only the retiring driver for this request can settle its last
        # addressed input. Exit itself never confirms a delivery.
        retiring = pending.get("retiring")
        if retiring is not None and not retiring.done():
            await asyncio.wait((retiring,), timeout=self._cleanup_seconds(pending, timeout_ms))

    async def _collect_cancelled_reply(self, pending, timeout_ms, interrupted, receive):
        """Signal cancellation immediately, then drain only this command's terminal receipt."""
        future = pending["future"]
        # The original cancellation crosses the host boundary unchanged.
        # send_native_unit consumes this evidence once, even if there was no reply.
        evidence = vars(interrupted)
        evidence["_terminal_reply"] = None
        try:
            if self._pending is pending:
                self._cancel_pending(pending)
                await asyncio.wait((future,), timeout=self._cleanup_seconds(pending, timeout_ms))
            await self._settle_disconnected_input(pending, timeout_ms)
            if future.done() and not future.cancelled():
                evidence["_terminal_reply"] = receive(future.result())
                return True
        except (Exception, asyncio.CancelledError):  # noqa: BLE001 - only the original cancellation may escape
            # Preserve the original cancellation even on disconnect, invalid
            # evidence or a second cancellation during bounded cleanup.
            _LOG.debug("No usable terminal receipt after cancellation.", exc_info=True)
        if not future.cancel() and not future.cancelled():
            future.exception()
        return False

    def _receive(self, data: bytes) -> None:
        try:
            self._buffer.extend(data)
            if len(self._buffer) > _MAX_FRAME_BYTES:
                raise ValueError("protocol: response frame too large")
            # Earlier chunks contain no terminator. Inspect only the new bytes
            # until a complete line arrives, then decode the retained frame once.
            if b"\n" not in data:
                return
            while b"\n" in self._buffer:
                line, self._buffer = self._buffer.split(b"\n", 1)
                if line.endswith(b"\r"):
                    line = line[:-1]
                if line.startswith(b"\xef\xbb\xbf"):
                    raise ValueError("protocol: BOM is not allowed")

                json_started = _now()
                pending = self._pending
                decode_response = pending.get("decodeResponse") if pending is not None else None
                value = (
                    _open_native_envelope(line, decode_response)
                    if decode_response is not None and self._handshake is None
                    else _decode_json_line(line)
                )
                json_decoded = _now()
                if not isinstance(value, dict):
                    raise ValueError("protocol: expected response object")
                if self._handshake is not None:
                    if self._buffer:
                        raise ValueError("protocol: unsolicited data after hello")
                    self._hello = decode_hello(value, self.allow_global_input, self.protocol_version)
                    if (
                        os.environ.get("COMPUTER_USE_DEMO_FOREGROUND") == "1"
                        and "demoForeground" not in self._hello["capabilities"]
                    ):
                        raise local_failure(
                            "demoForeground is not supported by this native backend",
                            "unsupported_operation",
                            "connection",
                        )
                    handshake, self._handshake = self._handshake, None
                    handshake["timer"].cancel()
                    diagnostic(dict(kind="protocol_hello", version=self.protocol_version, **self._hello))
                    if not handshake["future"].done():
                        handshake["future"].set_result(None)
                    continue
                response = record(value, ["version", "session", "id", "error" if "error" in value else "result"])
                invalid_finite = (
                    True
                    if (
                        not finite(response["version"])
                        or response["version"] != self.protocol_version
                        or self._hello is None
                        or response["session"] != self._hello["session"]
                    )
                    else False
                )
                if invalid_finite:
                    raise ValueError("protocol: response belongs to a different version or session")
                pending = self._pending
                if pending is None or not finite(response["id"]) or response["id"] != pending["id"]:
                    raise ValueError("protocol: unexpected response id")
                if self._buffer:
                    raise ValueError("protocol: unsolicited data after response")
                result = error = failure = None
                if "error" in response:
                    failure = decode_failure(response["error"])
                    error = failure_error(pending["method"], failure)
                elif decode_response is not None:
                    result = response["result"]
                    if not isinstance(result, NativeReadFrame):
                        raise ValueError("protocol: native read did not return an observation frame")
                    result.native.initialize()
                else:
                    result = decode_execution_result(
                        pending["method"], response["result"], retain_observation=True,
                        window_frame=pending.get("windowFrame"),
                    )
                protocol_decoded = _now()
                desktop_capture = (
                    pending["method"] == "capture" and result is not None and result.get("kind") == "desktopCapture"
                )
                summary = {"ticket": "redacted"} if pending["method"] == "prepareOpenPanel" else result
                from computer_use.protocol.observation.adapters.wire import DecodedDriverObservation

                if isinstance(result, DecodedDriverObservation):
                    summary = result.wire.raw
                if pending["method"] == "frameStream" and result is not None:
                    fields = ("kind", "width", "height", "fps", "stopped", "cached", "servicePID", "confirmed")
                    summary = {key: result[key] for key in fields if key in result}
                if desktop_capture and result is not None:
                    summary = {
                        **result,
                        "screenshot": dict(source="desktop", **(capture_metadata(result["screenshot"]) or {}))
                        if result["screenshot"] is not None
                        else None,
                    }
                elif pending["method"] == "capture" and result is not None:
                    summary = {**result, "image": dict(source="window", **(capture_metadata(result["image"]) or {}))}
                diagnostic_started = _now()
                event = dict(
                    kind="command_end",
                    traceId=pending["traceId"],
                    id=pending["id"],
                    method=pending["method"],
                    durationMs=_now() - pending["startedAt"],
                    target=pending["target"],
                    status="error" if error is not None else "ok",
                )
                if error is not None:
                    event.update(error=str(error), failure=failure, stage="backend")
                elif not isinstance(result, NativeReadFrame):
                    event["result"] = summary
                if isinstance(result, NativeReadFrame):
                    diagnostic(event, _native_observation=result)
                else:
                    diagnostic(event)
                diagnostic_elapsed = _now() - diagnostic_started
                diagnostic(
                    dict(
                        kind="command_diagnostic_end",
                        traceId=pending["traceId"],
                        id=pending["id"],
                        method=pending["method"],
                        diagnosticMs=diagnostic_elapsed,
                        jsonDecodeMs=json_decoded - json_started,
                        protocolDecodeMs=protocol_decoded - json_decoded,
                        frameBytes=len(line),
                    )
                )
                pending["timer"].cancel()
                self._pending = None
                # A queued reply can arrive after task.cancel() but before
                # its coroutine resumes to close the connection.
                if not pending["future"].done():
                    if error is not None:
                        pending["future"].set_exception(error)
                    else:
                        pending["future"].set_result(result)
        except Exception as error:
            self.close(error)

    @staticmethod
    def _command_target(method, params):
        return dict(screen="desktop") if method == "capture" and params.get("kind") == "desktop" else None

    def _cancel_pending(self, pending):
        if pending["cancelSent"]:
            return
        pending["cancelSent"] = True
        if self._child is None or self._hello is None:
            return
        try:
            self._write(dict(version=self.protocol_version, session=self._hello["session"], cancel=pending["id"]))
        except Exception:
            _LOG.debug("Cancellation could not be delivered to the driver.", exc_info=True)

    def close(self, error=None):
        if self.preview_targets is not None:
            self.preview_targets.retired(self)
        error = error if error is not None else RuntimeError("connection closed")
        if self._picker_setup is not None and not self._picker_setup.done():
            self._picker_setup.set_result({"status": "failed", "reason": str(error)})
        self._generation += 1
        child_value, pending_value, uses_eof = self._child, self._pending, self._child_uses_eof
        watcher, self._windows_watcher = self._windows_watcher, None
        self._input_guard = None
        stderr_reader = self._stderr_reader if self._picker_windows is not None else None
        self._stderr_reader = None
        if pending_value is not None:
            self._cancel_pending(pending_value)
        self._child = self._hello = None
        handshake, self._handshake = self._handshake, None
        if handshake is not None:
            handshake["timer"].cancel()
            failure = (
                error
                if isinstance(error, ComputerUseError)
                else ComputerUseError(
                    dict(
                        code="execution_failed",
                        target="hello",
                        effect="none",
                        detail=f"{error}; no system command was sent; hello did not complete",
                    ),
                    cause=error,
                )
            )
            if not handshake["future"].done():
                handshake["future"].set_exception(failure)
        self._pending = None
        if pending_value is not None:
            lost_reply, target = pending_value["lostReply"], pending_value["target"] or {}
            failure = ComputerUseError(
                dict(
                    code="execution_unknown" if lost_reply.possible_effect else "execution_failed",
                    effect="possible" if lost_reply.possible_effect else "none",
                    target=target.get("selector", target.get("screen", pending_value["method"])),
                    detail=f"{error}; {lost_reply.detail}; current observation invalidated",
                ),
                cause=error,
                method=pending_value["method"],
            )
            if lost_reply.scope_cleanup_unknown:
                failure.scope_cleanup = "unknown"
            diagnostic(
                dict(
                    kind="command_end",
                    traceId=pending_value["traceId"],
                    id=pending_value["id"],
                    method=pending_value["method"],
                    durationMs=_now() - pending_value["startedAt"],
                    target=pending_value["target"],
                    status="error",
                    stage="connection",
                    error=str(failure),
                    failure={key: getattr(failure, key) for key in ("code", "effect", "target", "detail")},
                )
            )
            pending_value["timer"].cancel()
            if not pending_value["future"].done():
                pending_value["future"].set_exception(failure)
        self._buffer = bytearray()
        atexit.unregister(self._on_exit)
        if self._preview_transport is not None:
            self._preview_transport.close()
            self._preview_transport = None
        if child_value is not None:
            child_value.stdin.close()
            if child_value.returncode is None and not uses_eof:
                try:
                    child_value.terminate()
                except ProcessLookupError:
                    _LOG.debug("Cancellation could not be delivered to the driver.", exc_info=True)

            async def retire():
                loop = asyncio.get_running_loop()
                grace = driverTerminationGraceMs / 1000
                deadline = loop.time() + grace
                try:
                    try:
                        await asyncio.wait_for(child_value.wait(), grace)
                    except TimeoutError:
                        if await _confirmed_windows_exit(child_value, watcher):
                            return
                        if child_value.returncode is None:
                            diagnostic(
                                dict(
                                    kind="driver_forced_exit",
                                    pid=child_value.pid,
                                    terminationGraceMs=driverTerminationGraceMs,
                                )
                            )
                            try:
                                child_value.kill()
                            except ProcessLookupError:
                                _LOG.debug("Cancellation could not be delivered to the driver.", exc_info=True)
                        if watcher is None:
                            await child_value.wait()
                        else:
                            while not watcher.done() and not await _confirmed_windows_exit(child_value, watcher):
                                await asyncio.wait((watcher,), timeout=0.1)
                    else:
                        # Preserve the exact picker's final receipts even if the
                        # app exit is observed before its stderr reaches the host.
                        if stderr_reader is not None:
                            try:
                                await asyncio.wait_for(stderr_reader, max(0, deadline - loop.time()))
                            except TimeoutError:
                                _LOG.debug("Picker diagnostics did not finish before the teardown deadline.")
                finally:
                    if self._retiring is asyncio.current_task():
                        self._retiring = None

            self._retiring = asyncio.create_task(retire())
            if pending_value is not None:
                pending_value["retiring"] = self._retiring

        # A failed observer must neither interrupt process retirement nor
        # replace an action receipt that is already being returned.
        try:
            self.invalidate()
        except (Exception, asyncio.CancelledError):  # noqa: BLE001 - observer failures cannot replace an action receipt
            _LOG.warning("Native session invalidation notification failed.", exc_info=True)

    async def wait_closed(self):
        if self._retiring is not None:
            await asyncio.shield(self._retiring)
