# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Human intent: a desktop, an application with optional window scope, or a control."""

from __future__ import annotations

import asyncio
import math
import re
import sys
import weakref
from dataclasses import replace as replace_request
from functools import wraps
from typing import Literal
from uuid import uuid4

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.identity import freeze_result
from computer_use.interaction.agent.requests import (
    ActOnElement,
    CloseWindow,
    DiscoverApps,
    DiscoverWindows,
    ObserveDesktop,
    ObserveDrag,
    ObserveElement,
    ObserveText,
    ObserveUI,
    ReopenApplication,
    ResolveElement,
    UIKeyboard,
    UIPointer,
)
from computer_use.interaction.read.presentation.element_details import captured_state
from computer_use.interaction.requests import ComputerInput
from computer_use.native.contracts import Intent
from computer_use.protocol.captures import capture_metadata, discard_visual_text
from computer_use.protocol.primitives import is_exact_type, nonempty
from computer_use.protocol.validation import normalize_key, validate_paste_text, validate_text
from computer_use.session.capture_options import visual_overflow, visual_text_scope
from computer_use.session.events import drag_result_completed
from computer_use.session.observation import LazyObservation, observation_document
from computer_use.session.operations import operation
from computer_use.session.results import displayed_read
from computer_use.skills import compile_skill_directory
from computer_use.types import DragFeedback

from ..visual.index import build_visual_index, visual_frame_id
from ..visual.model import VisualIndex, VisualRef
from ..visual.render import MarkedCopy, render_marks, visual_reference_hint
from . import parameters
from .execution import on_session, session_executor, synchronous
from .handles import handle_created
from .host import global_input_allowed
from .images import window_mapping_unavailable
from .targets import Target, as_target, image_target, retained_window_ref, target_request
from .touch import touch_gesture
from .visual import VisualElement

_DRAG_STATE_TIMEOUT_SECONDS = 2


def observation_state(state=None, *, document=None):
    if document is not None:
        from computer_use.session.observation import lazy_observation

        return lazy_observation(document, (state or {}).get("screenshot"))
    from computer_use.session.observation import CapturedTextDocument, lazy_observation

    return lazy_observation(
        CapturedTextDocument(state["text"]),
        state.get("screenshot"),
        details_document=CapturedTextDocument(state.get("details", state["text"])),
    )


def _text(text, paste=False, *, controller=None):
    try:
        if paste:
            validate_paste_text(text)
        else:
            platform = getattr(getattr(controller, "transport", None), "platform", None)
            windows = platform == "windows" or platform is None and sys.platform == "win32"
            validate_text(text, windows=windows)
            if windows:
                # One Return character per line break, including CRLF. Keep
                # native UTF-16 progress aligned with the bound input payload.
                return text.replace("\r\n", "\r").replace("\n", "\r")
        return text
    except Exception as error:
        raise local_failure(str(error)) from error


def _key(key, controller):
    platform = getattr(controller.transport, "platform", None)
    try:
        macos = platform == "macos" or (platform is None and sys.platform == "darwin")
        windows = platform == "windows" or (platform is None and sys.platform == "win32")
        return normalize_key(key, macos=macos, windows=windows)
    except Exception as error:
        raise local_failure(str(error)) from error


def _window(window):
    if window is not None:
        parameters.reference(window, "window reference")


def _app_type(candidate):
    if candidate is None:
        return App
    if not isinstance(candidate, type) or not issubclass(candidate, App):
        raise TypeError("app_class must be an App subclass")
    return candidate


class Computer:
    """Operate the desktop. Read computer.document("compile") to find saved methods or when asked to save one."""

    def __init__(self, *, allow_global_input=True, input_mode="default", app_provider=None):
        """Create a session. app_provider may return an App subclass for a selector or catalogue identifier.

        On macOS and Windows, input_mode="foreground" brings the target window
        forward before App.read() and uses the system mouse and keyboard for App and Element input.
        """
        from .factory import session_controller

        if allow_global_input is not True and allow_global_input is not False:
            raise TypeError("allow_global_input must be a boolean")
        if input_mode not in ("default", "foreground"):
            raise ValueError("input_mode must be 'default' or 'foreground'")
        self._app_provider = app_provider
        self._executor = session_executor()

        def create():
            controller = session_controller(allow_global_input=allow_global_input and global_input_allowed())
            controller.input_mode = input_mode
            # Client construction binds this controller to its owning session executor.
            # pylint: disable-next=protected-access
            controller._executor = self._executor
            self._executor.register(controller)
            return controller

        try:
            self._controller = self._executor.call(create)
        except BaseException:
            self._executor.close_if_owned()
            raise
        self._apps = weakref.WeakValueDictionary()

    @staticmethod
    @displayed_read
    def document(topic: Literal["compile"]) -> str:
        """Print and return the packaged Markdown guide for the given topic."""
        if topic != "compile":
            raise ValueError(f"Unknown SDK document {topic!r}. Available topic: compile")
        return compile_skill_directory().joinpath("SKILL.md").read_text(encoding="utf-8")

    def close(self):
        from .watch import stop_watch

        stop_watch(self._controller)
        self._executor.close_client(self._controller)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    @on_session
    def app(self, selector=None, *, window_title=None, app_class=None):
        """Bind a handle using the explicit App subclass or, for an app selector, the configured provider."""
        if window_title is not None:
            if selector is not None:
                raise local_failure("select either an application or an exact window title")
            try:
                nonempty(window_title, "window_title")
            except ValueError as error:
                raise local_failure(str(error)) from error
            if len(window_title.encode("utf-16-le", errors="surrogatepass")) > 8188:
                raise local_failure("window_title exceeds 4094 UTF-16 units")
            cls = _app_type(app_class)
            return cls(self._controller, {"selector": window_title}, _internal=True, window_title=window_title)
        # Exact types preserve scalar validation and identity contracts.
        # pylint: disable-next=unidiomatic-typecheck
        if type(selector) is int:
            parameters.reference(selector, "application reference")
            scope, key = self._controller.interfaces.application(selector), ("reference", selector)
        elif isinstance(selector, str):
            try:
                nonempty(selector, "selector")
            except Exception as error:
                raise local_failure(str(error)) from error
            scope, key = dict(selector=selector), ("selector", selector)
        else:
            raise local_failure(
                "app expects an integer reference or application selector string",
            )
        if app_class is None and self._app_provider is not None:
            identity = selector if isinstance(selector, str) else scope.get("_identifier")
            if identity:
                app_class = self._app_provider(identity)
        cls = _app_type(app_class)
        key = (*key, cls)
        app = self._apps.get(key)
        # A new lookup may outlive the prior driver or process. Previously
        # returned handles keep their original identity.
        if app is not None and isinstance(selector, str):
            running = self._controller.state(app).running
            if running is not None:
                if running.session != self._controller.transport.session or (
                    selector != running.application
                    and self._controller.interfaces.windows.application_ended(running.session, running.application)
                ):
                    app = None
        if app is None:
            app = cls(self._controller, scope, _internal=True)
            self._apps[key] = app
        return app

    @displayed_read
    @synchronous
    def list_apps(self):
        """Print and return application choices with id, display_name, and is_running fields."""
        return operation(lambda: self._controller.run(DiscoverApps()))

    @displayed_read
    @synchronous
    def list_windows(self, *, app_name):
        """Print and return visible windows on macOS or Windows by display name or exact running-app alias."""
        try:
            nonempty(app_name, "app_name")
        except ValueError as error:
            raise local_failure(str(error)) from error
        return operation(lambda: self._controller.run(DiscoverWindows(app_name)))

    @displayed_read
    @synchronous
    def wait_for_window(self, *, app_name, title=None, timeout_ms=3000):
        """Return the window catalogue once the requested title appears, or the titles change.

        Polls inside this call. timeout_ms ranges from 0 to 10000. A timeout
        returns the last catalogue instead of sleeping for a fixed longer wait.
        """
        try:
            nonempty(app_name, "app_name")
        except ValueError as error:
            raise local_failure(str(error)) from error
        if title is not None:
            try:
                nonempty(title, "title")
            except ValueError as error:
                raise local_failure(str(error)) from error
        if not is_exact_type(timeout_ms, int) or not 0 <= timeout_ms <= 10000:
            raise local_failure("timeout_ms must be an integer from 0 to 10000")

        async def poll():
            deadline = asyncio.get_running_loop().time() + timeout_ms / 1000
            first = None
            while True:
                catalogue = await self._controller.run(DiscoverWindows(app_name))
                titles = tuple(getattr(row, "title", None) for row in getattr(catalogue, "windows", ()) or ())
                if title is not None and any(title in (item or "") for item in titles):
                    return catalogue
                if first is None:
                    first = titles
                elif title is None and titles != first:
                    return catalogue
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    return catalogue
                await asyncio.sleep(min(0.2, remaining))

        return operation(poll)

    @displayed_read
    @synchronous
    def read(self, *, view="both", full=False, visual="never"):
        """Display and return the desktop observation.

        With ``view="tree"``, the observation text shows the same application
        IDs, names and running states as ``list_apps()``. The image and both
        views include a desktop screenshot. Desktop reads accept the same
        ``visual`` modes as ``App.read`` and skip OCR in all three.
        """
        parameters.view(view, full)
        if visual not in ("auto", "always", "never"):
            raise local_failure("visual must be auto, always, or never")
        return operation(lambda: self._controller.run(ObserveDesktop(view, full)))

    @synchronous
    def show_window(self, *, window):
        """Bring this session's exact window forward on macOS or Windows without clicking its contents."""
        parameters.reference(window, "window reference")
        return self._global_input("showWindow", {"window": window})

    @synchronous
    async def _frame_display(self, bounds):
        """Select a display without changing the active stream or reading another AX tree."""
        from .watch import _needs_frame_negotiation

        transport = self._controller.transport
        if _needs_frame_negotiation(transport):
            await transport.connect()
        if "nativeFrameDisplayV1" not in transport.capabilities:
            return None
        params = {"action": "display"}
        if bounds:
            params["bounds"] = list(bounds)
        reply = await transport.request("frameStream", params, {"timeoutMs": 1000})
        return reply["display"]

    @synchronous
    async def _watch_display(self, display, fps):
        from .watch import watch as start_watch

        return await start_watch(self._controller, kind="desktop", display=display, fps=fps)

    @synchronous
    async def watch(self, *, region=None, fps=60):
        """Start a desktop frame stream and return its latest-frame view."""
        from .watch import watch as start_watch

        return await start_watch(self._controller, kind="desktop", region=region, fps=fps)

    @synchronous
    def click(self, options=None, *, at=None, target=None):
        """Click a screen point, or on macOS and Windows expose the target window and click its point or element."""
        if (at is None) == (target is None):
            raise local_failure("click expects exactly one of at or target")
        point = self._input_point(target if target is not None else at)
        return self._global_input("click", parameters.click(options), (point,))

    @synchronous
    def scroll(self, direction, *, at=None, target=None, pages=1):
        parameters.scroll(direction, pages)
        if (at is None) == (target is None):
            raise local_failure("scroll expects exactly one of at or target")
        point = self._input_point(target if target is not None else at)
        return self._global_input("scroll", {"direction": direction, "pages": pages}, (point,))

    @synchronous
    def drag(self, start, end):
        points = self._input_point(start), self._input_point(end)
        if points[0] == points[1]:
            raise local_failure("drag start and end must differ")
        return self._global_input("drag", {}, points)

    @on_session
    def gesture(self, start=None):
        """Plan a touchscreen gesture on this device. Input starts only at perform()."""
        return touch_gesture(self._controller, None, start)

    @synchronous
    async def begin_drag(self, start, *, timeout=30):
        """Hold the left button on a capable desktop driver; timeout is 1..60 seconds."""
        numeric_timeout = not isinstance(timeout, bool) and isinstance(timeout, (int, float))
        if not numeric_timeout or not math.isfinite(timeout) or not 1 <= timeout <= 60:
            raise local_failure("begin_drag timeout must be a finite number from 1 to 60 seconds")
        point = self._input_point(start)
        gesture_id = str(uuid4())
        await self._global_input("drag_begin", {"gestureId": gesture_id, "timeoutMs": int(timeout * 1000)}, (point,))
        self._executor.register_held_drag(self._controller, gesture_id)
        return DragGesture(
            self._controller, gesture_id, self._input_point, self._global_input, _internal=True,
        )

    @synchronous
    def type_text(self, text):
        """Type into the OS's current receiver, without selecting or focusing one."""
        text = _text(text, controller=self._controller)
        return self._global_input("insert", {"text": text})

    @synchronous
    def press_key(self, key):
        return self._global_input("key", {"key": _key(key, self._controller)})

    @synchronous
    def paste(self, text):
        _text(text, paste=True)
        return self._global_input("paste", {"text": text})

    @on_session
    def point(self, at):
        """Retain a point in the last delivered desktop image, including its scale."""
        return image_target(self._controller, None, parameters.point(at))

    def _input_point(self, value):
        return parameters.screen_point(value) if isinstance(value, tuple) else as_target(self._controller, value)

    def _global_input(self, intent, args, points=()):
        return operation(lambda: self._controller.run(ComputerInput(Intent(intent, args, global_input=True), points)))


class DragGesture:
    """One bounded global or window-directed left-button pair; observation remains available."""

    def __init__(self, controller=None, gesture_id=None, input_point=None, send_input=None, *,
                 app=None, window=None, _internal=False):
        if not _internal:
            raise TypeError("DragGesture requires Computer.begin_drag() or App.begin_drag()")
        self._controller = controller
        self._executor = executor_for_controller(controller)
        # Computer owns target resolution and input dispatch; the handle owns
        # the held gesture's lifecycle using those bound operations.
        self._input_point = input_point
        self._send_input = send_input
        self._gesture_id = gesture_id
        self._transport = controller.transport
        self._session_identity = self._transport.session_identity
        self._released = False
        self._release_result = None
        self._release_failure = None
        self._app, self._window = app, window

    @synchronous
    async def move_to(self, target):
        """Move with the left button held; target is the pointer endpoint, not object position."""
        return await self._move(target)

    async def _move(self, target):
        if self._released:
            raise local_failure("this drag gesture has already been released")
        with self._retain_session():
            point = self._input_point(target)
            return await self._send_input("drag_move", {"gestureId": self._gesture_id}, (point,))

    @displayed_read
    @synchronous
    async def status(self):
        """Print and return the sampled native state and remaining time of this hold."""
        state = await self._status()
        drag_result_completed(state, scope="app" if self._app is not None else "global", window=self._window)
        return state

    async def _status(self):
        # Bound pipeline setup and native sampling together, on the original
        # connection. A state read never reconnects or renews the gesture.
        async with asyncio.timeout(_DRAG_STATE_TIMEOUT_SECONDS):
            with self._retain_session():
                return await operation(lambda: self._controller.run(ObserveDrag(self._gesture_id)))

    @displayed_read
    @synchronous
    async def move_and_observe(self, target, *, app=None, window=None):
        """Move once, read the app image, then sample native state. Display and return the feedback.

        This does not release or renew the gesture. A failed suffix preserves
        the executed move in ``error.drag_feedback`` and does not replay input.
        """
        if self._app is not None:
            if app is not None and app is not self._app and getattr(app, "_bound_app", None) is not self._app:
                raise local_failure("App drag observation must use its original App", "stale_target")
            if window is not None and window != self._window:
                raise local_failure("App drag observation must use its original window", "stale_target")
            app, window = self._app, self._window
        # These handles share this module's controller binding, not a public accessor.
        # pylint: disable-next=protected-access
        if not isinstance(app, App) or app._controller is not self._controller:
            raise local_failure("drag observation requires an App from this Computer session")
        _window(window)
        action = observation = None
        stage = "move"
        try:
            with self._retain_session():
                action = await self._move(target)
                stage = "observation"
                # Compose on the current executor without re-entering App's public wrapper.
                # pylint: disable-next=protected-access
                observation = await app._read(view="image", window=window)
                stage = "state"
                state = await self._status()
                gap = None if observation.screenshot is not None else local_failure(
                    "The move completed, but the observation contains no image; do not replay the move",
                    "observation_incomplete",
                )
                feedback = DragFeedback(action, observation, state, observation_error=gap)
        except BaseException as error:
            if action is None:
                action = getattr(error, "action_receipt", None)
            state = None
            state_error = error if stage == "state" else None
            # Recover one bounded sample after an ordinary move/read failure.
            # Cancellation must not add another query or delay native cleanup.
            if isinstance(error, Exception) and stage != "state":
                try:
                    state = await self._status()
                except (Exception, asyncio.CancelledError) as recovery_error:  # noqa: BLE001
                    state_error = recovery_error
            error.drag_feedback = DragFeedback(
                action, observation, state,
                observation_error=error if stage == "observation" else None,
                gesture_error=state_error,
            )
            if isinstance(error, ComputerUseError) and action is not None:
                if error.action_receipt is None:
                    error.action_receipt = action
                if stage != "move":
                    # The read suffix failed, but the preceding move remains
                    # part of this public call. Do not report it as effect-free.
                    if error.effect == "none":
                        error.effect = "possible"
                    move_impact = action.get("impact")
                    if move_impact is not None:
                        suffix_impact = error.impact
                        if suffix_impact is None:
                            error.impact = move_impact
                        else:
                            combined = dict(suffix_impact)
                            combined["attempts"] = (*move_impact["attempts"], *suffix_impact["attempts"])
                            if "decisions" in move_impact:
                                combined["decisions"] = (*move_impact["decisions"], *suffix_impact.get("decisions", ()))
                            error.impact = freeze_result(combined)
            self._publish_feedback(error.drag_feedback, target, window, error=error)
            raise
        # Presentation is outside the operation try: a host delivery failure
        # must not replay the move or be misreported as a failed state sample.
        self._publish_feedback(feedback, target, window)
        return feedback

    def _publish_feedback(self, feedback, target, window, *, error=None):
        target_space = "native_screen" if self._app is None and isinstance(target, tuple) else "bound_target"
        if self._app is not None and isinstance(target, tuple):
            target_space = "app_window_image_pixels"
        drag_result_completed(feedback, scope="app" if self._app is not None else "global",
                              window=window, target_space=target_space, error=error)

    @synchronous
    async def release(self):
        """Release once, preserving the original delivery or its uncertainty."""
        if self._release_failure is not None:
            error = ComputerUseError(self._release_failure)
            vars(error).update(self._release_failure)
            raise error
        if not self._released:
            windows = getattr(getattr(self._controller, "port", None), "platform", None) == "windows"
            with self._retain_session():
                try:
                    self._release_result = await self._send_input("drag_end", {"gestureId": self._gesture_id})
                except ComputerUseError as error:
                    # Windows owns cleanup after UP entry. A second drag_end
                    # (including on close) could hide the original outcome
                    # behind an empty receipt. A proven zero remains eligible.
                    attempts = (error.impact or {}).get("attempts", ())
                    if windows and any(
                        not a.get("preparation_only") and a.get("dispatch") in ("unknown", "dispatched", "partial")
                        for a in attempts
                    ):
                        self._release_failure = vars(error).copy()
                        self._released = True
                        self._executor.forget_held_drag(self._controller, self._gesture_id)
                    raise
            self._released = True
            self._executor.forget_held_drag(self._controller, self._gesture_id)
        return self._release_result

    def _retain_session(self):
        if self._controller.transport is not self._transport:
            raise local_failure("this drag gesture's original native connection was replaced", "stale_target")
        # The hold belongs to the driver that pressed the button. The existing
        # connection lease also checks after awaits, without reconnecting it.
        return self._transport.retain_session(self._session_identity)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if self._release_failure is not None:
            return
        try:
            self.release()
        except BaseException as cleanup_error:
            if exc_value is None:
                raise
            exc_value.add_note(f"Drag release also failed: {type(cleanup_error).__name__}: {cleanup_error}")


def _on_bound_app(method):
    """Forward a public App operation to the original handle before executing or displaying it."""

    @wraps(method)
    def invoke(self, *args, **kwargs):
        # This decorator dispatches the base App API on its owning handle.
        # pylint: disable-next=protected-access
        bound = self._bound_app
        if bound is not None:
            return getattr(bound, method.__name__)(*args, **kwargs)
        return method(self, *args, **kwargs)

    return invoke


class App:
    _bound_app = None

    def _receiver_identifier(self, declared):
        """Identify the receiver of a wrapped handle without selecting another instance."""
        # App owns these bindings on every wrapper, including published subclasses.
        # pylint: disable=protected-access
        app = self
        while app._bound_app is not None:
            app = app._bound_app
        controller = app._controller

        async def identify():
            if app._window_title is not None and app._title_window_ref is None:
                from computer_use.interaction.agent.scope import bind_window_title

                await bind_window_title(controller, app)
            state = controller.state(app)
            if app._catalog_identifier:
                return app._catalog_identifier
            if state.selector == declared:
                return declared
            selector = (state.application or state.selector).casefold()
            catalog = await controller.reader.directory.applications()
            matches = set()
            for row in catalog["applications"]:
                identifier = row.get("identifier")
                if not identifier:
                    continue
                names = (row["id"], identifier, row["displayName"], *row.get("aliases", ()))
                if any(name.casefold() == selector for name in names):
                    matches.add(identifier)
            return matches.pop() if len(matches) == 1 else None

        return app._executor.run(lambda: operation(identify))

    @classmethod
    def from_app(cls, app):
        """Use this subclass's methods on the same live App, including its window and observations."""
        if not isinstance(app, App):
            raise TypeError("from_app requires an App handle")
        if isinstance(app, cls):
            return app
        view = object.__new__(cls)
        view._bound_app = app
        return view

    def __init__(self, controller=None, scope=None, *, _internal=False, window_title=None):
        if not _internal:
            raise TypeError("App requires an application binding")
        self._controller = controller
        self._executor = executor_for_controller(controller)
        self._lookup_scopes = ()
        self._menu_only = False
        self._context = None
        self._window_title = window_title
        self._catalog_identifier = scope.get("_identifier")
        self._title_window_ref = None
        self._last_marks = None
        controller.register(self, scope)
        from computer_use.session.interfaces import InstanceState

        running = controller.state(self).running
        self._instance = (
            controller.interfaces.windows.application(running.session, running.application, running.name)
            if running is not None
            else InstanceState(scope["selector"])
        )
        self._anchor, self._image = None, None
        self._visual = None
        self._visual_frame = None
        self._visual_window = None
        handle_created(self, dict(kind="App", controller=controller, selector=scope["selector"]))

    def supports_read_events(self):
        """Whether this session can wait for window accessibility changes."""
        return "nativeReadEvents" in self._controller.port.capabilities

    @_on_bound_app
    def observe(self, *, refresh=5.0):
        """Wait for accessible text in this app's session between script actions."""
        from .observation_feed import observe_app

        return observe_app(self, refresh, self._wait_for_change)

    @synchronous
    async def _wait_for_change(self, stamp, delay_ms):
        from computer_use.interaction.read.views import freshness

        return await freshness.await_changes(self._controller, stamp, delay_ms=delay_ms)

    @_on_bound_app
    @synchronous
    async def watch(self, *, window=None, region=None, fps=60, require_exact=False):
        """Observe this app or one retained window. A fixed window never follows its title."""
        from computer_use.interaction.agent.scope import request_scope

        from .watch import watch as start_watch

        if not isinstance(require_exact, bool):
            raise local_failure("require_exact must be a boolean")
        if require_exact and window is None:
            raise local_failure("an exact watch requires a window reference")
        state = self._controller.state(self)
        title = self._window_title
        surface = identity = native = None
        if window is not None:
            parameters.reference(window, "window reference")
            scope = await request_scope(self._controller, self, window)
            identity = scope.identity.window
            surface = scope.identity.surface
            registry = self._controller.interfaces.windows
            entry = registry.resolve(window, self._controller.transport.session, application=state.application)
            native = registry.native_identity(entry)
            title = next(
                (item["title"] for item in entry.directory["surfaces"] if item["surface"] == surface), None
            )
            if not title and "nativeFrameStreamV2" not in self._controller.transport.capabilities:
                raise local_failure("driver cannot watch an untitled window", "unsupported_operation")
        selector = state.name or state.selector
        kind = "window" if title or window is not None or region is not None else "app"
        return await start_watch(
            self._controller,
            kind=kind,
            selector=selector,
            title=title,
            region=region,
            fps=fps,
            window=identity,
            surface=surface,
            native=native,
            require_exact=require_exact,
        )

    @_on_bound_app
    @synchronous
    def reopen(self):
        """Request a window from this running app or restore its retained Windows window in the background."""
        if self._window_title is not None:
            raise local_failure("reopen requires an application scope")
        return operation(lambda: self._controller.run(ReopenApplication(self)))

    @_on_bound_app
    @synchronous
    def close_window(self, window):
        """Request the selected window's normal close; return any confirmation UI."""
        parameters.reference(window, "window reference")
        return operation(lambda: self._controller.run(CloseWindow(self, window)))

    @_on_bound_app
    @synchronous
    def element(self, target, *, timeout_ms=3000, window=None, fresh=False):
        """Locate a name/path in the latest observation, or explicitly query fresh facts.

        Windows can also resolve the first name or path on a running App
        before its first read. Numbers always retain their original binding.
        Fresh only controls name/path lookup. A bare name that AX cannot find may resolve to an
        exact OCR label from the current visual observation on the same window;
        that handle is pointer-only. Reads and subsequent input still use their
        own rules.
        """
        _window(window)
        if not is_exact_type(timeout_ms, int) or not 0 <= timeout_ms <= 10000:
            raise local_failure("timeout_ms must be an integer in 0-10000")
        # pylint: disable-next=unidiomatic-typecheck
        if type(target) is int:
            parameters.reference(target, "element reference")
        if fresh is not True and fresh is not False:
            raise local_failure("fresh must be a boolean")
        if isinstance(target, VisualRef):
            async def resolve_visual():
                index = self._visual
                if index is None:
                    raise local_failure("visual reference requires a visual observation", "stale_target")
                if self._visual_window != window:
                    raise local_failure(
                        "visual reference belongs to a different window; read that window again",
                        "stale_target",
                    )
                element = index.element(target.ref)
                if element is None:
                    raise local_failure("visual reference is not in the current observation", "stale_target")
                return VisualElement(self._controller, self, element, window=window, _internal=True)

            return resolve_visual()

        async def resolve():
            request = ResolveElement(self, target, timeout_ms, window, fresh)
            try:
                snapshot = await operation(lambda: self._controller.run(request))
            except ComputerUseError as error:
                visual = self._visual_lookup(target, window, fresh, error)
                if visual is not None:
                    return visual
                raise
            return Element(self._controller, self, snapshot, _internal=True)

        return resolve()

    def _visual_lookup(self, target, window, fresh, error):
        """Resolve a bare visible label through the current visual observation.

        Accessibility remains authoritative: this runs only after the AX lookup
        reports no match, for a bare string, on the frame and window that
        produced the visual table. Ambiguous labels require an explicit
        ``VisualRef`` instead of guessing.
        """
        if error.code != "element_not_found":
            return None
        if fresh or not isinstance(target, str):
            return None
        index = self._visual
        if index is None or self._visual_window != window:
            return None
        label = " ".join(target.split())
        # Exact first (Agent S / Tactile: OCR augments grounding names). Casefold only when
        # it still uniquely identifies one row—never guess among near-collisions.
        matches = [item for item in index.elements if item.label == label]
        if not matches:
            folded = label.casefold()
            matches = [item for item in index.elements if item.label.casefold() == folded]
        if not matches:
            return None
        if len(matches) > 1:
            hints = ", ".join(f"v{item.ref} {item.label!r}" for item in matches[:8])
            raise local_failure(
                f"The name matches several visual references ({hints}). Choose the intended number.\n"
                f"{visual_reference_hint(window)}",
                "ambiguous_target",
            )
        return VisualElement(self._controller, self, matches[0], window=window, _internal=True)

    @_on_bound_app
    @displayed_read
    @synchronous
    async def read(self, *, view="tree", full=False, menu_path=None, allow_foreground=None, window=None,
                   visual="never"):
        """Display and return the app or window observation, with optional visual references.

        In foreground mode, macOS and Windows prepare the target by default.
        Pass allow_foreground=False to sample the live interface without launching
        the app or raising a window. In default mode only Windows can opt in with True.
        ``view="tree"`` returns accessibility text only and ignores ``visual``:
        OCR is never requested. OCR applies only to ``view="image"`` or
        ``view="both"``: ``visual="never"`` keeps the image without OCR;
        ``visual="auto"`` on ``both`` checks the tree for gaps before OCR.
        On macOS and Windows each captured window uses its own tree from this observation.
        Other platforms may probe the tree separately.
        Image-only ``auto`` skips OCR because no tree was requested.
        ``visual="always"`` forces OCR.
        Attached references are numbered on a display-only image copy; the
        retained source screenshot stays unmarked for input mapping.
        """
        return await self._read(
            view=view, full=full, menu_path=menu_path, allow_foreground=allow_foreground, window=window, visual=visual,
        )

    async def _read(self, *, view="tree", full=False, menu_path=None, allow_foreground=None, window=None,
                    visual="never"):
        """Share the original read path with composed SDK operations."""
        _window(window)
        parameters.view(view, full, menu_path)
        if allow_foreground is not None and not is_exact_type(allow_foreground, bool):
            raise local_failure("allow_foreground must be a boolean or None")
        if visual not in ("auto", "always", "never"):
            raise local_failure("visual must be auto, always, or never")
        if self._window_title is not None and menu_path is not None:
            raise local_failure("menu_path can expand beyond the exact titled window")
        supported = self._visual_text_supported()
        # A failed or successful new read invalidates references from the prior frame.
        self._visual = None
        self._visual_frame = None
        self._visual_window = None

        async def observe(requested):
            return await operation(
                lambda: self._controller.run(ObserveUI(self, requested, full, menu_path, allow_foreground, window))
            )

        skip_visual = visual == "never" or (visual == "auto" and not supported)
        if view == "tree" or skip_visual:
            with visual_text_scope(False):
                return await observe(view)

        transport = getattr(self._controller, "transport", None)
        platform = getattr(transport, "platform", None)
        mac = platform == "macos" or (not platform and sys.platform == "darwin")
        windows = platform == "windows" or (not platform and sys.platform == "win32")
        automatic = visual == "auto" and view == "both"
        # A readable document cannot establish coverage for a different
        # window. Use this observation's own evidence for each native member.
        # A direct controller without a native transport cannot defer OCR
        # to the collection of each individual window.
        per_window = automatic and (mac or windows) and transport is not None
        collect = supported and visual == "always"
        if automatic and not per_window:
            with visual_text_scope(False):
                probe = await observe("tree")
            collect = self._tree_needs_visual(getattr(probe, "text", "") or "")

        prepared = None

        def prepare(state):
            nonlocal prepared
            prepared = self._visual_observation(
                state, visual=visual, supported=supported, per_window=per_window, window=window
            )
            return prepared

        # Only "both" can defer recognition to the associated tree. An explicit
        # image-only auto read never takes a second photograph to look for AX.
        with visual_text_scope(None if per_window else collect, prepare=prepare):
            result = await observe(view)
            if result is not prepared:
                # A controller can supply a direct observation without a host event.
                result = prepare(result)
        index = getattr(result, "visual", None)
        if index is not None:
            self._visual = index
            self._visual_frame = index.frame_id
            self._visual_window = window
        return result

    def _visual_observation(self, result, *, visual, supported, per_window, window):
        if not hasattr(result, "with_visual"):
            return result
        if not supported:
            index = VisualIndex(
                frame_id="",
                elements=(),
                source="unavailable",
                detail="Visual references require an OCR provider (currently Windows OCR or macOS Vision).",
            )
            return result.with_visual(index, None, window=window)
        screenshot = result.source_screenshot
        if screenshot is None:
            return result
        facts = (capture_metadata(screenshot) or {}).get("visualText") or {}
        # Historical pixels are useful evidence. Their OCR stays with the
        # screenshot, but the App cannot target coordinates in this frame.
        if facts.get("lines") and window_mapping_unavailable(screenshot):
            if visual == "auto":
                return result
            index = VisualIndex(
                frame_id=visual_frame_id(screenshot), elements=(), source=facts["source"],
                truncated=bool(facts["truncated"]) or facts["status"] == "partial",
                detail="Recognition retained. No current window coordinates for this image.",
            )
            return result.with_visual(index, None, window=window)
        # Do not force full tree layout on reads for which no OCR was needed.
        # The source image alone owns the capture ID, score and pixel geometry.
        index = build_visual_index(
            screenshot, frame_id=visual_frame_id(screenshot), document=observation_document(result),
            overflow=visual_overflow(screenshot),
        )
        if index is None:
            if visual == "auto":
                if facts.get("status") != "unavailable":
                    discard_visual_text(screenshot)
                return result
            status = facts.get("status")
            if status == "unavailable":
                detail = facts.get("reason") or "Recognition unavailable. The screenshot can still be used."
            elif facts.get("lines"):
                detail = "Recognition returned no additional visual references for this view."
            elif status in {"complete", "partial"}:
                detail = "Recognition returned no text."
            else:
                detail = "No OCR evidence was supplied. The screenshot can still be used."
            index = VisualIndex(
                frame_id=visual_frame_id(screenshot),
                elements=(),
                source=facts.get("source", "unavailable"),
                truncated=bool(facts.get("truncated")) or status == "partial",
                detail=detail,
            )
        elif visual == "auto" and not per_window and not self._auto_visual(result, index):
            discard_visual_text(screenshot)
            return result
        if not index.elements:
            return result.with_visual(index, None, window=window)
        from computer_use.session.observation import observation_presentation
        from computer_use.session.visual_continuation import script_visual_coordinates

        presentation = observation_presentation(result)
        coordinates = presentation.coordinates if presentation is not None else script_visual_coordinates(screenshot)
        recipe = MarkedCopy.recipe(screenshot, index, coordinates)
        prior = getattr(self, "_last_marks", None)
        marked = prior.copy(recipe) if prior is not None else None
        if marked is None:
            marked = render_marks(screenshot, index, coordinates=coordinates)
        shown = result.with_visual(index, marked, window=window)
        if recipe is not None and marked is not None and isinstance(shown, LazyObservation):
            self._last_marks = MarkedCopy(recipe, marked, shown)
        return shown

    def _visual_text_supported(self):
        """Whether captures on this connection can attach OCR evidence.

        Capabilities are negotiated on the first system call. Before that,
        Windows OCR and macOS Vision are the current providers, so an ordinary
        read does not add a round-trip merely to decide its view. The capture
        layer still requires the negotiated capability before it requests OCR.
        """
        transport = getattr(self._controller, "transport", None)
        if transport is None:
            return True
        capabilities = getattr(transport, "capabilities", frozenset())
        if capabilities:
            return "nativeVisualText" in capabilities
        return sys.platform in ("win32", "darwin")

    @staticmethod
    def _auto_visual(result, index):
        """Attach OCR rows only when the tree still looks incomplete."""
        if not index.elements:
            return False
        return App._tree_needs_visual(getattr(result, "text", "") or "")

    @staticmethod
    def _tree_needs_visual(text):
        """Whether auto should pay for OCR on top of an off-like observation.

        Escalate only from an observed accessibility gap. ``Tree: not requested``
        means the caller chose an image-only view and omitted the tree on purpose
        (OpenAdapt/Tactile-style: OCR is a fallback when structure fails, not when
        structure was never collected), so image+auto stays off-like—do not treat
        zero named rows from an omitted tree as sparse AX.

        A dense sidebar of short chrome names does not prove canvas/body content is
        covered: only document text or several content-like labels skip OCR.
        """
        if "Tree: not requested" in text:
            return False
        if any(marker in text for marker in ("Tree: unavailable", "AX: unavailable")):
            return True
        # Chromium legacy bridge: document shell without usable control names.
        if "Chrome Legacy Window" in text:
            return True
        if "Document text:" in text:
            return False
        # Drawable/document surfaces without extracted Document text still need OCR
        # even when chrome already contributes many named rows.
        if App._content_surface_without_document_text(text):
            return True
        content_rows = App._content_named_rows(text)
        named_rows = App._named_text_rows(text)
        # Body-like labels can stand in for coverage; short nav names cannot.
        if content_rows >= 3:
            return False
        # A dense sidebar of chrome names must not suppress OCR for unnamed canvas text.
        if named_rows >= 8 and content_rows == 0:
            return True
        return named_rows < 8

    _CONTENT_SURFACE_ROLE = re.compile(
        r"^\s*\d+\s+(?:image|canvas|document|aximage)\b",
        re.IGNORECASE | re.MULTILINE,
    )

    @staticmethod
    def _content_surface_without_document_text(text):
        return App._CONTENT_SURFACE_ROLE.search(text) is not None and "Document text:" not in text

    @staticmethod
    def _content_named_rows(text):
        """Named rows that look like body content rather than short chrome/nav."""
        count = 0
        for match in re.finditer(
            r"^\s*\d+\s+(\S+)(?:\s+\([^)]*\))?\s+(\S.*)$", text, re.MULTILINE
        ):
            role, label = match.group(1), match.group(2).strip().strip('"')
            if not label or label.startswith("Value:"):
                continue
            # Window/app titles are chrome, not proof that canvas text is named.
            if role.casefold() in {"window", "application", "axwindow", "axapplication"}:
                continue
            if " " in label or len(label) >= 8:
                count += 1
        return count

    @staticmethod
    def _named_text_rows(text):
        """Count named tree rows without depending on a localized role label.

        Matches ``<index> <role> [(attrs)] <label>`` so Chinese ``文本``, English
        ``text`` / ``Text``, and other localized roles are counted the same way.
        """
        count = 0
        for match in re.finditer(r"^\s*\d+\s+\S+(?:\s+\([^)]*\))?\s+(\S.*)$", text, re.MULTILINE):
            label = match.group(1).strip()
            if label and label != '""' and not label.startswith("Value:"):
                count += 1
        return count

    @_on_bound_app
    @synchronous
    def click(self, options=None, *, at, window=None, force_pointer=False, observe=True):
        """Click an image location or retained element. force_pointer requires an image location.

        Set observe=False to verify the effect separately. A successful click then
        reports observation_status="not_requested". Failure observations are unchanged.
        """
        _window(window)
        if force_pointer is not True and force_pointer is not False:
            raise local_failure("force_pointer must be a boolean")
        if observe is not True and observe is not False:
            raise local_failure("observe must be a boolean")
        click = parameters.click(options)
        if force_pointer:
            click["pointerOnly"] = True
        if isinstance(at, Target):
            return self._point_action(at, "click", click, window=window, observe=observe)
        at = parameters.point(at)
        request = UIPointer(self, "click", (at,), click, window, observe=observe)
        return operation(lambda: self._controller.run(request))

    @_on_bound_app
    @synchronous
    def scroll(self, direction, *, at, pages=1, window=None):
        _window(window)
        parameters.scroll(direction, pages)
        if isinstance(at, Target):
            return self._point_action(at, "scroll", {"direction": direction, "pages": pages}, window=window)
        at = parameters.point(at)
        request = UIPointer(self, "scroll", (at,), {"direction": direction, "pages": pages}, window)
        return operation(lambda: self._controller.run(request))

    @_on_bound_app
    @synchronous
    def drag(self, start, end, *, window=None):
        _window(window)
        if isinstance(start, Element):
            start = as_target(self._controller, start)
        if isinstance(end, Element):
            end = as_target(self._controller, end)
        if isinstance(start, Target) or isinstance(end, Target):
            return self._point_action(start, "drag", {}, window=window, end=end)
        start, end = parameters.point(start), parameters.point(end)
        if start == end:
            raise local_failure("drag start and end must differ")
        return operation(lambda: self._controller.run(UIPointer(self, "drag", (start, end), {}, window)))

    @_on_bound_app
    @synchronous
    def type_text(self, text, *, window=None):
        _window(window)
        text = _text(text, controller=self._controller)
        return operation(lambda: self._controller.run(UIKeyboard(self, "type_text", dict(text=text), window)))

    @_on_bound_app
    @synchronous
    def paste(self, text, *, window=None):
        _window(window)
        _text(text, paste=True)
        return operation(lambda: self._controller.run(UIKeyboard(self, "paste", dict(text=text), window)))

    @_on_bound_app
    @synchronous
    def press_key(self, key, *, window=None, at=None):
        """Send a key, optionally positioning inside a delivered image for a hover-sensitive canvas."""
        _window(window)
        key = _key(key, self._controller)
        if at is not None:
            if isinstance(at, Target):
                return self._point_action(at, "key", {"key": key}, window=window)
            point = parameters.point(at)
            return operation(lambda: self._controller.run(UIPointer(self, "key", (point,), {"key": key}, window)))
        return operation(lambda: self._controller.run(UIKeyboard(self, "press_key", dict(key=key), window)))

    @_on_bound_app
    @on_session
    def gesture(self, start=None):
        """Plan touches using retained elements or pixels of the delivered app image."""
        return touch_gesture(self._controller, self, start)

    @_on_bound_app
    @synchronous
    async def begin_drag(self, start, *, window=None, timeout=30):
        """Hold the original window's drag, using the session's configured input mode."""
        return await self._begin_app_drag(start, window=window, timeout=timeout)

    async def _begin_app_drag(self, start, *, window=None, timeout=30):
        from computer_use.interaction.app_drag import require_app_drag
        from computer_use.interaction.global_input import foreground_enabled

        from .app_drag import AppDragScope

        _window(window)
        if (type(timeout) not in (int, float) or not math.isfinite(timeout) or not 1 <= timeout <= 60):
            raise local_failure("drag timeout must be a finite number from 1 to 60 seconds")
        port = self._controller.port
        with port.calls.claim(30000) as remaining:
            await port.connect(remaining())
        if not foreground_enabled(self._controller):
            require_app_drag(port)
        transport = self._controller.transport
        with transport.retain_session(transport.session_identity):
            scope, point = await AppDragScope.create(self._controller, self, start, window)
            gesture_id = str(uuid4())
            await scope.send_input("drag_begin", {"gestureId": gesture_id, "timeoutMs": int(timeout * 1000)}, (point,))
            self._executor.register_held_drag(self._controller, gesture_id, send_input=scope.send_input)
            return DragGesture(self._controller, gesture_id, scope.input_point, scope.send_input,
                               app=self, window=scope.window, _internal=True)

    @_on_bound_app
    @synchronous
    def point(self, at, *, window=None):
        """Retain a point in this App's or the selected window's delivered image."""
        from computer_use.interaction.agent.scope import request_scope

        _window(window)
        at = parameters.point(at)

        async def retain():
            owner = await request_scope(self._controller, self, window)
            return image_target(self._controller, owner, at)

        return operation(retain)

    def _point_action(self, target, intent, args, *, window=None, end=None, observe=True):
        from computer_use.interaction.agent.scope import request_scope

        async def execute():
            ref = window
            if ref is None and getattr(self, "_window_title", None) is None:
                ref = retained_window_ref(target, end, intent, self._controller, self)
            owner = await request_scope(self._controller, self, ref)
            first, last = target, end
            if intent == "drag":
                # Raw pixels belong to this scope's latest delivered image. Keep
                # retained endpoints on their own images for the same-capture check.
                def drag_point(value):
                    if isinstance(value, Target):
                        return value
                    return image_target(self._controller, owner, parameters.point(value))

                first, last = drag_point(first), drag_point(last)
            request = target_request(self._controller, first, intent, args, owner=owner, end=last)
            if not observe:
                request = replace_request(request, observe=False)
            return await self._controller.run(request)

        return operation(execute)


class Element:
    def __init__(self, controller=None, owner=None, snapshot=None, *, _internal=False):
        if not _internal:
            raise TypeError("Element requires an App element binding")
        self._controller, self._owner, self._snapshot = controller, owner, snapshot
        self._executor = executor_for_controller(controller)
        handle_created(self, dict(kind="Element", controller=controller, owner=owner, snapshot=snapshot, query=None))

    def belongs_to(self, app):
        """Check ownership without resolving a new element."""
        return self._owner is app

    def matches_binding(self, binding):
        """Check the original capture before reading an event source."""
        return self._snapshot["binding"] == binding

    def state_in(self, observation):
        """Return this control's reported state in one specific capture, without a new UI read.

        Fields with missing or conflicting evidence are None. An observation
        of a different control cannot be substituted by matching its name.
        """
        return captured_state(observation_document(observation), self._snapshot["binding"])

    def _act(self, intent, args=None):
        return operation(lambda: self._controller.run(ActOnElement(self._owner, self._snapshot, intent, args or {})))

    @property
    @on_session
    def target(self):
        return Element._retain_target(self)

    def _retain_target(self):
        return Target(
            self._controller,
            self._owner,
            self._snapshot["binding"],
            _snapshot=dict(self._snapshot),
            _internal=True,
        )

    @displayed_read
    @synchronous
    def read(self, *, cursor=None, until_text=None, timeout_ms=None):
        """Read this subtree, optionally waiting for a literal in its displayed text.

        A wait samples the same element and publishes only the final observation.
        The caller checks the returned evidence. A timeout can leave the previous
        value visible. Continuations belong to a different, already captured page.
        """
        parameters.cursor(cursor)
        if until_text is not None:
            if not isinstance(until_text, str) or not until_text.strip():
                raise local_failure("until_text must be a nonempty string")
            if cursor is not None:
                raise local_failure("until_text requires a fresh element read without a cursor")
            if timeout_ms is None:
                timeout_ms = 2000
        if timeout_ms is not None and (not is_exact_type(timeout_ms, int) or not 1 <= timeout_ms <= 30000):
            raise local_failure("timeout_ms must be an integer in 1-30000")
        request = ObserveElement(self._owner, self._snapshot, cursor, until_text, timeout_ms)
        return operation(lambda: self._controller.run(request))

    @displayed_read
    @synchronous
    def read_text(self, *, cursor=None, length=4096):
        """Print and return a page of captured text and its continuation cursor."""
        parameters.cursor(cursor)
        # pylint: disable-next=unidiomatic-typecheck
        if type(length) is not int or not 1 <= length <= 16384:
            raise local_failure("length must be an integer in 1-16384 code points")
        return operation(lambda: self._controller.run(ObserveText(self._owner, self._snapshot, cursor, length)))

    @synchronous
    def click(self, options=None, *, observe=True):
        """Click this element. Set observe=False only when verifying the outcome separately."""
        return self._click(parameters.click(options), observe)

    @synchronous
    def activate(self, *, observe=True, pointer_first=False):
        """Activate the original element once, without requiring a physical pointer event.

        In macOS foreground mode a compatible driver prefers a directly offered AXPress.
        With pointer_first=True, prefer a mouse click and reserve AXPress for same-window
        coverage. Older drivers use the pointer. Verify the outcome separately for observe=False.
        """
        from computer_use.interaction.global_input import foreground_enabled

        if pointer_first is not True and pointer_first is not False:
            raise local_failure("pointer_first must be a boolean")
        options = parameters.click(None)
        capability = "nativePointerFirstActivationV1" if pointer_first else "nativeForegroundElementActivationV1"
        if foreground_enabled(self._controller) and capability in self._controller.transport.capabilities:
            options["preferPress"] = not pointer_first
        return self._click(options, observe)

    def _click(self, options, observe):
        if observe is not True and observe is not False:
            raise local_failure("observe must be a boolean")
        request = ActOnElement(self._owner, self._snapshot, "click", options, observe=observe)
        return operation(lambda: self._controller.run(request))

    @synchronous
    def scroll(self, direction, *, pages=1):
        parameters.scroll(direction, pages)
        return self._act("scroll", dict(direction=direction, pages=pages))

    @synchronous
    def select_text(self, text, *, expected_value, observe=True):
        """Select one exact literal in this element's unchanged full value.

        The bound macOS text control must support a numeric AX range. This
        operation neither sends keys nor inserts text. Its confirmation is
        separate from the optional post-action observation.
        """
        if observe is not True and observe is not False:
            raise local_failure("observe must be a boolean")
        if not isinstance(text, str) or not text or not isinstance(expected_value, str):
            raise local_failure("select_text requires a nonempty literal and the full expected text value")
        try:
            expected_value.encode("utf-16-le")
        except UnicodeEncodeError as error:
            raise local_failure("select_text requires a Unicode value") from error
        offset = expected_value.find(text)
        if offset < 0 or offset != expected_value.rfind(text):
            raise local_failure("select_text requires one exact occurrence in the expected value")
        if "nativeTextSelectionV1" not in self._controller.transport.capabilities:
            raise local_failure("This driver cannot select literal text.", "unsupported_operation", "select_text")
        request = ActOnElement(
            self._owner, self._snapshot, "selectText", {"text": text, "expectedValue": expected_value}, observe=observe
        )
        return operation(lambda: self._controller.run(request))

    @synchronous
    def type_text(self, text, *, replace=False):
        text = _text(text, controller=self._controller)
        # pylint: disable-next=unidiomatic-typecheck
        if type(replace) is not bool:
            raise local_failure("replace must be a bool")
        return self._act("replace" if replace else "insert", dict(text=text))

    @synchronous
    def paste(self, text):
        _text(text, paste=True)
        return self._act("paste", dict(text=text))

    @synchronous
    def press_key(self, key):
        return self._act("key", {"key": _key(key, self._controller)})

    @synchronous
    def focus(self):
        return self._act("focus")

    @synchronous
    def open_menu(self):
        return self._act("openMenu")

    @synchronous
    def perform_action(self, action):
        try:
            nonempty(action, "action")
        except Exception as error:
            raise local_failure(str(error)) from error
        return self._act("action", dict(action=action))


def executor_for_controller(controller):
    executor = getattr(controller, "_executor", None)
    if executor is None:
        executor = session_executor()
        # Handle construction shares the controller's existing session executor.
        # pylint: disable-next=protected-access
        controller._executor = executor
        executor.register(controller)
    return executor


def computer_for_controller(controller):
    computer = object.__new__(Computer)
    computer._controller, computer._apps = controller, weakref.WeakValueDictionary()
    # This factory initializes the same private handle state as Computer.__init__.
    # pylint: disable-next=protected-access
    computer._executor, computer._app_provider = executor_for_controller(controller), None
    return computer
