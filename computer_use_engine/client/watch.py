# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Own independent SDK subscriptions over the native capture service."""

import asyncio
import logging
import os
from contextlib import contextmanager
from contextvars import Context, ContextVar
from dataclasses import dataclass, field

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.frames.ring import FrameRing, FrameValidity, new_ring_name
from computer_use.frames.stream import FrameStream
from computer_use.frames.window import frame_owner, use_window_frames
from computer_use.protocol.primitives import is_exact_type
from computer_use.session.operations import current_operation_budget

_V2 = "nativeFrameStreamV2"
_BURST_SECONDS = 1.0
_IDLE_SECONDS = 3.0
_AUTO_FPS = 24
_capture = ContextVar("computer_use_frame_capture", default=(None, None))
_sampling = ContextVar("computer_use_host_sampling", default=False)


@contextmanager
def host_frame_sampling():
    """The host samples this observation itself. Leave unrelated reads and explicit watch() alone."""
    token = _sampling.set(True)
    try:
        yield
    finally:
        _sampling.reset(token)


@contextmanager
def frame_controller(controller, request=None):
    """Keep the explicit read scope through collection of any companion images."""
    from computer_use.interaction.agent.requests import ObserveUI

    scoped = request if isinstance(request, ObserveUI) and request.window is not None else None
    owner = frame_owner.set(controller)
    token = _capture.set((controller, scoped))
    try:
        yield
    finally:
        _capture.reset(token)
        frame_owner.reset(owner)


def _requested_window(controller, scoped, target):
    """An attached surface can need a still without becoming a continuous target."""
    if scoped is None:
        return True
    try:
        owner = controller.state(scoped.owner).application
        window = controller.interfaces.windows.resolve(scoped.window, target.session, application=owner)
    except ComputerUseError:
        return False
    identity = window.identity
    return (identity.window, identity.surface, identity.instance) == (
        target.root_window, target.surface, target.instance,
    )


def _valid_region(region):
    if not isinstance(region, tuple) or len(region) != 4:
        return False
    if any(not is_exact_type(value, int) for value in region):
        return False
    if any(value < -2147483648 or value > 2147483647 for value in region):
        return False
    width, height = region[2], region[3]
    if width < 1 or height < 1:
        return False
    return width <= 32768 and height <= 32768


def _needs_frame_negotiation(transport):
    # A completed hello may legitimately advertise no streaming features.
    # An optional preview must not reopen that connection to ask again.
    return not transport.capabilities and getattr(transport, "session", None) is None


@dataclass
class _WatchState:
    """Subscriptions and read bursts belong to a single controller."""

    active: dict[FrameStream, "_Subscription"] = field(default_factory=dict)
    reads: dict = field(default_factory=dict)


def _watches(controller):
    state = getattr(controller, "frame_observation", None)
    if state is None:
        state = controller.frame_observation = _WatchState()
    return state


def _attach(transport, name):
    try:
        if getattr(transport, "platform", None) == "macos":
            return FrameRing.open(name, track=False)
        return FrameRing.open(name)
    except (OSError, ValueError):
        raise local_failure("frame memory is unavailable", "observation_unavailable") from None


def _grant(transport, reply):
    try:
        validity = FrameValidity(reply.get("validity"), getattr(transport, "driver_pid", None))
    except (OSError, TypeError, ValueError):
        raise local_failure("frame authorization is unavailable", "stale_target") from None
    if not validity.valid():
        raise local_failure("frame authorization expired", "stale_target")
    return validity


class _Subscription:
    """A native subscription belongs to one session, including across geometry changes."""

    def __init__(self, controller, spec, fps, *, shared):
        self.controller = controller
        self.session = getattr(controller.transport, "session_identity", None)
        self.spec = spec
        self.fps = fps
        self.shared = shared
        self.timed = shared or (
            spec["kind"] == "desktop" and "nativeDesktopFrameQpcV1" in controller.transport.capabilities
        )
        self.subscription = None
        self.validity = None
        self.incarnation = None
        self.ring = None
        self.idle = None
        self.automatic = False

    def check_session(self):
        if self.session != getattr(self.controller.transport, "session_identity", None):
            raise local_failure("the original frame stream session ended", "stale_target")

    def validate(self):
        self.check_session()
        if self.validity is not None and not self.validity.valid():
            raise local_failure("frame authorization expired", "stale_target")

    def detach(self):
        self.ring = None
        if self.validity is not None:
            self.validity.close()

    async def start(self, timeout_ms):
        self.validate()
        transport = self.controller.transport
        name = new_ring_name()
        macos = getattr(transport, "platform", None) == "macos"
        token = "/" + name if macos else name
        params = {"action": "start", "kind": self.spec["kind"], "name": token, "fps": self.fps}
        if not self.shared or not (self.spec["surface"] or self.spec["native"]):
            # Bound streams need neither a caption nor an alternative selector.
            for key in ("selector", "title"):
                if self.spec[key]:
                    params[key] = self.spec[key]
        if self.spec.get("display"):
            params["displayId"] = self.spec["display"]
        if self.spec["region"]:
            params["region"] = dict(zip(("x", "y", "width", "height"), self.spec["region"], strict=True))
        if self.shared:
            if self.spec["surface"]:
                params["surface"] = self.spec["surface"]
            if self.spec["native"]:
                params["pid"], params["windowId"] = self.spec["native"]
            if self.incarnation:
                params["incarnation"] = self.incarnation
        ring = validity = None
        try:
            reply = await transport.request("frameStream", params, {"timeoutMs": timeout_ms})
            self.validate()
            if self.shared:
                if reply.get("subscription") != token or not reply.get("name"):
                    raise local_failure("unexpected frame stream subscription", "observation_unavailable")
                name = reply["name"].lstrip("/")
                if macos:
                    validity = _grant(transport, reply)
            elif self.timed:
                # The desktop-only V1 producer uses the original ring name for a refresh.
                self.subscription = token
            ring = _attach(transport, name)
            renderer = None
            if self.shared:
                from computer_use.frames.output import native_renderer

                self._bind(ring.header(), reply)
                if macos and reply.get("servicePID"):
                    ring.bind_producer(reply["servicePID"])
                renderer = native_renderer(self.controller, token)
                self.validate()
                if validity is not None and not validity.valid():
                    raise local_failure("frame authorization expired", "stale_target")
                self.detach()
                self.validity = validity
                self.subscription = token
                self.ring = ring
            return ring, renderer
        except (Exception, asyncio.CancelledError):
            if validity is not None:
                validity.close()
            if ring is not None:
                ring.close()
            await self.release(token)
            raise

    def _bind(self, header, reply):
        if self.spec["kind"] != header["kind"]:
            raise local_failure("frame stream scope changed", "stale_target")
        native = (header["pid"], header["window_id"])
        if native != (reply.get("pid", 0), reply.get("windowId", 0)):
            raise local_failure("frame owner does not match the confirmed window", "stale_target")
        if self.incarnation is not None and self.incarnation != reply.get("incarnation"):
            raise local_failure("frame stream process changed", "stale_target")
        if self.spec["native"] is not None and native != self.spec["native"]:
            raise local_failure("frame stream target changed", "stale_target")
        if self.spec["surface"] and not all(native):
            raise local_failure("window frame lacks a native target", "stale_target")
        if all(native):
            self.spec["native"] = native
            self.incarnation = reply.get("incarnation")

    def renew(self, previous, deadline):
        """Only a producer's explicit geometry flag permits re-opening the same instance."""
        from computer_use.client.computer import executor_for_controller

        async def resize():
            remaining = int((deadline - asyncio.get_running_loop().time()) * 1000)
            if remaining <= 0:
                raise local_failure("window resize is pending", "observation_unavailable")
            token = self.subscription
            try:
                result = await self.start(remaining)
            except ComputerUseError as error:
                if error.code != "observation_incomplete":
                    raise
                # A resize can race window retirement. Keep the lease for a
                # later exact retry, without returning the old pixels.
                raise local_failure("window resize could not be confirmed", "observation_unavailable") from error
            await self.release(token)
            previous.close()
            return result

        return executor_for_controller(self.controller).run(resize)

    def confirm(self, checkpoint, deadline) -> float | None:
        """Request a sample and return the delay before an optional second attempt."""
        from computer_use.client.computer import executor_for_controller

        async def refresh():
            self.validate()
            remaining = int((deadline - asyncio.get_running_loop().time()) * 1000)
            transport = self.controller.transport
            if remaining < 40 or getattr(transport, "request_in_flight", False):
                return
            params = {"action": "confirm", "subscription": self.subscription, "checkpoint": str(checkpoint)}
            await transport.request("frameStream", params, {"timeoutMs": remaining - 10})

        try:
            executor_for_controller(self.controller).run(refresh)
        except ComputerUseError as error:
            if error.code == "unsupported_operation":
                return None
            if error.code not in ("observation_unavailable", "timeout"):
                raise
        # The Windows V1 desktop worker acknowledges the command before its
        # 120 ms WGC sample completes. Other producers retain a single request.
        if self.timed and not self.shared:
            return 0.120
        return None

    async def release(self, token):
        params = {"action": "stop"}
        if self.shared:
            params["subscription"] = token
        try:
            self.check_session()
            await self.controller.transport.request("frameStream", params, {"timeoutMs": 1000})
        except Exception:
            logging.getLogger(__name__).debug("frame stream stop did not complete", exc_info=True)

    def touch(self, stream, delay=_IDLE_SECONDS):
        if self.idle is not None:
            self.idle.cancel()
        loop = asyncio.get_running_loop()
        ticket = loop.call_later(delay, lambda: loop.create_task(self._expire(stream, ticket)), context=Context())
        self.idle = ticket

    async def _expire(self, stream, ticket):
        if self.idle is not ticket or stream not in _watches(self.controller).active:
            return
        if getattr(self.controller.transport, "request_in_flight", False):
            self.touch(stream, 0.05)
            return
        await self.close(stream)

    async def close(self, stream):
        if self.idle is not None:
            self.idle.cancel()
        active = _watches(self.controller).active
        if active.pop(stream, None) is None:
            return
        stream.mark_closed()
        stream.close_ring()
        if self not in active.values():
            self.detach()
            await self.release(self.subscription)

    def stop(self, stream):
        from computer_use.client.computer import executor_for_controller

        executor = executor_for_controller(self.controller)
        if getattr(executor, "is_owner", False):
            executor.loop.create_task(self.close(stream))
            return
        try:
            executor.run(lambda: self.close(stream))
        except Exception:
            logging.getLogger(__name__).debug("frame stream stop did not complete", exc_info=True)


async def watch(
    controller, *, kind, selector=None, title=None, region=None, fps=60, window=None,
    surface=None, native=None, require_exact=False, timeout_ms=15000, display=None,
):
    if not is_exact_type(fps, int) or not 1 <= fps <= 60:
        raise local_failure("fps must be an integer from 1 to 60")
    desktop = kind == "desktop"
    if region is not None:
        if not _valid_region(region):
            raise local_failure("region must be (x, y, width, height) in pixels")
        kind = "region"
    transport = controller.transport
    if _needs_frame_negotiation(transport):
        await transport.connect()
    shared = _V2 in transport.capabilities
    if not shared and "nativeFrameStreamV1" not in transport.capabilities:
        raise local_failure("this desktop cannot publish a live frame stream", "unsupported_operation")
    precise = require_exact or window is not None and getattr(transport, "platform", None) == "macos"
    if precise and (not shared or not (surface or native)):
        raise local_failure("driver cannot watch this exact window", "unsupported_operation")
    spec = {
        "kind": kind, "selector": selector, "title": title, "region": region, "window": window,
        "surface": surface, "native": native, "display": display,
    }
    active = _watches(controller).active
    lease = _Subscription(controller, spec, fps, shared=shared)
    if not shared and active:
        # V1 has one unscoped stop command. Identical watches can still have
        # independent cursors. Never replace an explicit watch on an auto-read.
        first, existing = next(iter(active.items()))
        if existing.spec == spec and existing.fps == fps:
            ring = _attach(transport, first.ring_name)
            stream = FrameStream(
                ring, lambda: existing.stop(stream), validate=existing.validate,
                confirm=existing.confirm if existing.timed else None, monotonic=existing.timed,
            )
            active[stream] = existing
            existing.automatic = False
            return stream
        if not existing.automatic:
            raise local_failure("legacy driver already has a different active watch", "unsupported_operation")
        for previous, owned in tuple(active.items()):
            await owned.close(previous)
    # Desktop and cropped desktop use the same shared macOS producer.
    # Never require native confirmations on an untimed legacy stream.
    max_age_ns = None
    if desktop and shared and getattr(transport, "platform", None) == "macos":
        max_age_ns = max(125_000_000, 1_000_000_000 // fps)
    ring, renderer = await lease.start(timeout_ms)
    try:
        stream = FrameStream(
            ring, lambda: lease.stop(stream), renderer=renderer, validate=lease.validate,
            renew=lease.renew if shared and spec["native"] else None,
            confirm=lease.confirm if lease.timed else None, monotonic=lease.timed, max_age_ns=max_age_ns,
        )
    except Exception:
        ring.close()
        lease.detach()
        await lease.release(lease.subscription)
        raise
    active[stream] = lease
    return stream


def stop_watch(controller):
    state = getattr(controller, "frame_observation", None)
    if state is None:
        return
    for stream in tuple(state.active):
        stream.close()


def invalidate_watches(controller):
    """Forget the retiring driver's leases without issuing a stop on its successor."""
    state = getattr(controller, "frame_observation", None)
    if state is None:
        return
    for stream, lease in tuple(state.active.items()):
        if lease.idle is not None:
            lease.idle.cancel()
        stream.invalidate()
        lease.detach()
    state.active.clear()
    state.reads.clear()


def _observation_spec(controller, request):
    """Image observations reuse one live stream. Tree reads keep the existing path."""
    from computer_use.interaction.agent.requests import ObserveDesktop, ObserveUI

    if isinstance(request, ObserveDesktop):
        return {"kind": "desktop", "selector": None, "title": None} if request.view in ("image", "both") else None
    if not isinstance(request, ObserveUI) or request.view not in ("image", "both") or request.menu_path:
        return None
    try:
        state = controller.state(request.owner)
    except Exception:
        logging.getLogger(__name__).debug("live frames skipped an application without a session", exc_info=True)
        return None
    identity = None
    if request.window is not None:
        identity = state.windows.get(str(request.window))
        if identity is None:
            return None
    elif state.selection is not None:
        identity = getattr(state.selection.root, "root_window", None)
    title = None
    if identity is not None:
        for item in (state.directory or {}).get("surfaces", ()):
            if item.get("window") == identity:
                title = item.get("title") or None
                break
        if request.window is not None and not title:
            return None
    return {
        "kind": "window" if title else "app",
        "selector": state.name or state.selector,
        "title": title,
        "window": identity,
    }


def _directory_title(directory, window):
    for item in (directory or {}).get("surfaces", ()):
        if item.get("window") == window:
            return item.get("title") or None
    return None


def _capabilities(controller):
    capabilities = getattr(getattr(controller, "transport", None), "capabilities", ()) or ()
    return capabilities if isinstance(capabilities, frozenset) else frozenset(capabilities)


def _observation_application(controller, request):
    try:
        state = controller.state(request.owner)
    except Exception:
        logging.getLogger(__name__).debug("live frames kept the previous window title", exc_info=True)
        return None
    directory = getattr(state, "directory", None) or {}
    return directory.get("application")


def _window_application(controller, window):
    windows = getattr(getattr(controller, "interfaces", None), "windows", None)
    entries = getattr(windows, "_entries", None) or {}
    for entry in entries.values():
        identity = getattr(entry, "identity", None)
        if identity is not None and identity.window == window:
            return getattr(entry, "application", None)
    return None


async def _current_window_title(controller, application, window, fallback):
    """Read the live window title before a stream start. Cached titles go stale after navigation."""
    reader = getattr(getattr(controller, "reader", None), "directory", None)
    query = getattr(reader, "scoped_surfaces", None)
    if query is None or not application or not window:
        return fallback
    try:
        from computer_use.native.query.directory import SurfaceReadProfile

        directory = await query(
            application, profile=SurfaceReadProfile.VISUAL, capabilities=_capabilities(controller),
        )
    except Exception:
        logging.getLogger(__name__).debug("live frames kept the previous window title", exc_info=True)
        return fallback
    return _directory_title(directory, window) or fallback


async def _fresh_stream_spec(controller, spec, application):
    if spec is None or spec.get("kind") == "desktop" or not spec.get("window"):
        return spec
    title = await _current_window_title(controller, application, spec["window"], spec.get("title"))
    if not title or title == spec.get("title"):
        return spec
    updated = dict(spec)
    updated["title"] = title
    updated["kind"] = "window"
    return updated


def _stream_covers(controller, spec):
    if spec is None:
        return False
    return any(_covers(lease.spec, spec) for lease in _watches(controller).active.values())


def _window_capture_spec(controller, target):
    """Resolve the live-stream selector for a window capture that already has a binding."""
    if target is None or not getattr(target, "root_window", None):
        return None
    windows = getattr(getattr(controller, "interfaces", None), "windows", None)
    entries = getattr(windows, "_entries", None) or {}
    title = None
    selector = None
    for entry in entries.values():
        identity = getattr(entry, "identity", None)
        if identity is None:
            continue
        if identity.window != target.root_window and identity.instance != getattr(target, "instance", None):
            continue
        selector = entry.name or entry.application or selector
        title = _directory_title(entry.directory, target.root_window) or title
        if identity.window == target.root_window:
            break
    if not selector and not title:
        states = getattr(getattr(controller, "bindings", None), "_states", None)
        items = getattr(states, "_items", {}) if states is not None else {}
        for _reference, state in items.values():
            if state is None:
                continue
            directory = getattr(state, "directory", None) or {}
            matched = _directory_title(directory, target.root_window)
            selection = getattr(state, "selection", None)
            selected = getattr(getattr(selection, "root", None), "root_window", None)
            if matched is None and selected != target.root_window:
                continue
            selector = getattr(state, "name", None) or getattr(state, "selector", None) or selector
            title = matched or title
            if matched is not None:
                break
    if not selector and not title:
        return None
    return {
        "kind": "window" if title else "app",
        "selector": selector,
        "title": title,
        "window": target.root_window,
    }


def _covers(current, spec):
    """Keep one running stream when it already captures the same desktop or window."""
    if current.get("region") is not None or spec.get("region") is not None:
        return (
            current["kind"] == spec["kind"]
            and current.get("selector") == spec.get("selector")
            and current.get("title") == spec.get("title")
            and current.get("region") == spec.get("region")
        )
    if current["kind"] == "desktop" or spec["kind"] == "desktop":
        return current["kind"] == spec["kind"] == "desktop"
    if current.get("window") and spec.get("window"):
        return current["window"] == spec["window"]
    if current["selector"] != spec["selector"]:
        return False
    return not current["title"] or not spec["title"] or current["title"] == spec["title"]


async def _ensure_spec(controller, spec, *, application=None):
    active = _watches(controller).active
    if any(not item.automatic or _covers(item.spec, spec) for item in active.values()):
        return
    try:
        # The host owns the continuous preview. Its per-window image reads
        # still collect fresh pixels through capture; starting a second producer
        # here would switch streams for every panel and displace explicit watch().
        transport = controller.transport
        if _needs_frame_negotiation(transport):
            await transport.connect()
        if _V2 in transport.capabilities:
            return
        if spec["kind"] in ("window", "app") and use_window_frames(controller):
            # Foreground exact-window capture owns this stream.
            return
        if (getattr(transport, "platform", None) == "macos"
                and "nativeWindowFrameV1" not in transport.capabilities):
            # A legacy macOS driver can only guess by title.
            return
        preview = getattr(transport, "preview_targets", None)
        if (preview is not None and getattr(preview, "active", True)
                and "nativeWindowPreviewV1" in transport.capabilities):
            return
        stream = await watch(controller, **spec)
        active[stream].automatic = True
    except Exception:
        logging.getLogger(__name__).debug("live observation frames stayed on the existing capture", exc_info=True)
        if application is None or spec is None or not spec.get("window"):
            return
        refreshed = await _fresh_stream_spec(controller, spec, application)
        if refreshed.get("title") == spec.get("title"):
            return
        try:
            stream = await watch(controller, **refreshed)
            active[stream].automatic = True
        except Exception:
            logging.getLogger(__name__).debug("live observation frames stayed on the existing capture", exc_info=True)


def _live_observation_enabled():
    return not _sampling.get() and os.environ.get("COMPUTER_USE_LIVE_OBSERVATION", "1") != "0"


async def ensure_observation_frames(controller, request):
    """Start or reuse the frame stream that matches this image observation.

    A stream that cannot start leaves the original capture path in place.
    """
    if not _live_observation_enabled():
        return
    spec = _observation_spec(controller, request)
    if spec is None or _V2 in getattr(controller.transport, "capabilities", ()):
        return
    application = _observation_application(controller, request) if spec.get("window") else None
    if not _stream_covers(controller, spec):
        spec = await _fresh_stream_spec(controller, spec, application)
    await _ensure_spec(controller, spec, application=application)


async def ensure_action_frames(controller, request):
    """Start the target window stream before input, so the post-write read can reuse a later frame."""
    # An independent click with observe=False has no automatic read to prewarm.
    # Leave existing subscriptions and any later explicit capture alone.
    if not getattr(request, "observe", True) or not _live_observation_enabled():
        return
    target = getattr(request, "target", None)
    if target is None or not getattr(target, "root_window", None):
        snapshot = getattr(request, "snapshot", None)
        target = getattr(snapshot, "binding", None) or getattr(snapshot, "target", None)
    if target is None or not getattr(target, "root_window", None):
        return
    if _V2 in getattr(controller.transport, "capabilities", ()):
        return
    spec = _window_capture_spec(controller, target)
    if spec is None:
        return
    application = _window_application(controller, spec.get("window"))
    if not _stream_covers(controller, spec):
        spec = await _fresh_stream_spec(controller, spec, application)
    await _ensure_spec(controller, spec, application=application)


async def ensure_capture_frames(*, kind, target=None, remaining_ms=None):
    """Start live frames for the capture that is about to run, including post-write reads."""
    if not _live_observation_enabled():
        return
    controller, scoped = _capture.get()
    if controller is None:
        return
    if _V2 in getattr(controller.transport, "capabilities", ()):
        if kind != "window" or target is None or not target.surface:
            return
        if _requested_window(controller, scoped, target):
            await _adaptive_window(controller, target, remaining_ms)
        return
    if kind == "desktop":
        spec = {"kind": "desktop", "selector": None, "title": None}
    elif kind == "window":
        spec = _window_capture_spec(controller, target)
        if spec is None:
            return
        application = _window_application(controller, spec.get("window"))
        if not _stream_covers(controller, spec):
            spec = await _fresh_stream_spec(controller, spec, application)
        await _ensure_spec(controller, spec, application=application)
        return
    else:
        return
    await _ensure_spec(controller, spec)


async def _adaptive_window(controller, target, remaining_ms):
    """Promote frequent pixel requests only, once per external operation."""
    if target.session != controller.transport.session:
        return
    active = _watches(controller).active
    for stream, lease in tuple(active.items()):
        spec = lease.spec
        if spec["surface"] != target.surface or spec["kind"] != "window":
            continue
        if lease.automatic:
            try:
                lease.validate()
            except ComputerUseError:
                await lease.close(stream)
                return
            if not lease.ring.available():
                # Never keep a dead producer alive by renewing its idle timer.
                await lease.close(stream)
                continue
            lease.touch(stream, _IDLE_SECONDS)
        return
    recent = _watches(controller).reads
    now = asyncio.get_running_loop().time()
    for key, (at, _) in tuple(recent.items()):
        if now - at > _BURST_SECONDS:
            del recent[key]
    key = (target.session, target.instance, target.root_window, target.surface)
    budget = current_operation_budget()
    operation = budget.operation_id if budget is not None else object()
    if key not in recent:
        recent[key] = now, operation
        return
    if recent[key][1] == operation:
        return
    # Do not keep attempting a failing start on every image in a read burst.
    del recent[key]
    timeout_ms = 500 if remaining_ms is None else min(500, remaining_ms // 3)
    if timeout_ms < 1:
        return
    try:
        stream = await watch(
            controller, kind="window", surface=target.surface, window=target.root_window,
            fps=_AUTO_FPS, timeout_ms=timeout_ms,
        )
    except Exception:
        logging.getLogger(__name__).debug("automatic frame subscription unavailable", exc_info=True)
        return
    lease = active[stream]
    lease.automatic = True
    lease.touch(stream, _IDLE_SECONDS)
