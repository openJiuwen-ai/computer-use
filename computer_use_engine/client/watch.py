# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Start one native frame stream and open its local ring."""

import asyncio
import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar

from computer_use.diagnostics import local_failure
from computer_use.frames.ring import FrameRing, new_ring_name
from computer_use.frames.stream import FrameStream
from computer_use.protocol.primitives import is_exact_type

_active = {}
_controller = ContextVar("computer_use_frame_controller", default=None)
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
def frame_controller(controller):
    """Bind the session that image capture should reuse for live frames."""
    token = _controller.set(controller)
    try:
        yield
    finally:
        _controller.reset(token)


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


async def watch(controller, *, kind, selector=None, title=None, region=None, fps=60, window=None):
    if not is_exact_type(fps, int) or not 1 <= fps <= 60:
        raise local_failure("fps must be an integer from 1 to 60")
    if region is not None:
        if not _valid_region(region):
            raise local_failure("region must be (x, y, width, height) in pixels")
        kind = "region"
    transport = controller.transport
    if "nativeFrameStreamV1" not in transport.capabilities:
        await transport.connect()
    if "nativeFrameStreamV1" not in transport.capabilities:
        raise local_failure("this desktop cannot publish a live frame stream", "unsupported_operation")
    previous = _active.pop(id(controller), None)
    if previous is not None:
        await _close_stream(controller, previous["stream"])
    name = new_ring_name()
    # Darwin's shm_open distinguishes "name" and "/name". SharedMemory adds
    # the slash on attach, so give the native producer that exact POSIX name.
    macos = getattr(transport, "platform", None) == "macos"
    native_name = "/" + name if macos else name
    params = {"action": "start", "kind": kind, "name": native_name, "fps": fps}
    if selector:
        params["selector"] = selector
    if title:
        params["title"] = title
    if region is not None:
        params["region"] = {"x": region[0], "y": region[1], "width": region[2], "height": region[3]}
    ring = None
    stream = None
    try:
        await transport.request("frameStream", params, {"timeoutMs": 15000})
        ring = FrameRing.open(name, track=False) if macos else FrameRing.open(name)

        def stop():
            current = _active.get(id(controller))
            if current is not None and current["stream"] is stream:
                _active.pop(id(controller), None)
            _stop_native(controller)

        stream = FrameStream(ring, stop)
        ring = None
        _active[id(controller)] = {
            "stream": stream,
            "kind": kind,
            "selector": selector,
            "title": title,
            "region": region,
            "window": window,
        }
        return stream
    except Exception:
        if stream is not None:
            stream.mark_closed()
            stream.close_ring()
        elif ring is not None:
            ring.close()
        try:
            await transport.request("frameStream", {"action": "stop"}, {"timeoutMs": 5000})
        except Exception:
            logging.getLogger(__name__).debug("frame stream stop after a failed start did not complete", exc_info=True)
        raise


async def _close_stream(controller, stream):
    stream.mark_closed()
    current = _active.get(id(controller))
    if current is not None and current["stream"] is stream:
        _active.pop(id(controller), None)
    try:
        await controller.transport.request("frameStream", {"action": "stop"}, {"timeoutMs": 5000})
    except Exception:
        logging.getLogger(__name__).debug("frame stream stop did not complete", exc_info=True)
    finally:
        stream.close_ring()


def _stop_native(controller):
    async def halt():
        await controller.transport.request("frameStream", {"action": "stop"}, {"timeoutMs": 5000})

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    from computer_use.client.computer import executor_for_controller

    executor = executor_for_controller(controller)
    if loop is not None and getattr(executor, "loop", None) is loop:
        loop.create_task(_halt_native(halt))
        return
    try:
        executor.run(halt)
    except Exception:
        logging.getLogger(__name__).debug("frame stream stop did not complete", exc_info=True)


async def _halt_native(halt):
    try:
        await halt()
    except Exception:
        logging.getLogger(__name__).debug("frame stream stop did not complete", exc_info=True)


def stop_watch(controller):
    current = _active.pop(id(controller), None)
    if current is not None:
        current["stream"].close()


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


async def _ensure_spec(controller, spec):
    current = _active.get(id(controller))
    if current is not None and _covers(current, spec):
        return
    try:
        # The host owns the continuous preview. Its per-window image reads
        # still collect fresh pixels through capture; starting a second producer
        # here would switch streams for every panel and displace explicit watch().
        transport = controller.transport
        preview = getattr(transport, "preview_targets", None)
        if preview is not None and getattr(preview, "active", True):
            if not transport.capabilities:
                await transport.connect()
            if "nativeWindowPreviewV1" in transport.capabilities:
                return
        await watch(
            controller, kind=spec["kind"], selector=spec["selector"], title=spec["title"], window=spec.get("window"),
        )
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
    if spec is None:
        return
    await _ensure_spec(controller, spec)


async def ensure_capture_frames(*, kind, target=None):
    """Start live frames for the capture that is about to run, including post-write reads."""
    if not _live_observation_enabled():
        return
    controller = _controller.get()
    if controller is None:
        return
    if kind == "desktop":
        spec = {"kind": "desktop", "selector": None, "title": None}
    elif kind == "window":
        spec = _window_capture_spec(controller, target)
        if spec is None:
            return
    else:
        return
    await _ensure_spec(controller, spec)
