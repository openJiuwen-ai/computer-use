# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Bind browser evidence to the directed App image and pointer paths."""

import asyncio
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageChops, ImageFilter

from computer_use.client.computer import computer_for_controller
from computer_use.client.execution import execution_scope, session_executor
from computer_use.diagnostics import local_failure
from computer_use.interaction.agent.requests import ObserveUI, UIPointer
from computer_use.interaction.write.routes.native_unit.dispatch import before_native_send
from computer_use.session.events import listen_to_actions
from computer_use.session.operations import current_operation_budget
from computer_use.visual.rulers import MARGINS


class Blocked(Exception):
    """A pre-input guard found insufficient evidence."""


@dataclass(frozen=True)
class Frame:
    identity: dict
    binding: tuple
    app: object
    png: bytes


class BrowserDesktop:
    """Run browser work and directed native input on the same desktop session."""

    def __init__(self):
        from computer_use.client.factory import session_controller

        self._executor = session_executor()

        def create():
            # The existing handle factory registers this controller on the active executor.
            with execution_scope(self._executor):
                controller = session_controller(allow_global_input=False)
                return controller, computer_for_controller(controller)

        try:
            self._controller, self._desktop = self._executor.call(create)
        except BaseException:
            self._executor.close_if_owned()
            raise

    @property
    def panel_controller(self):
        return self._controller

    def close(self):
        self._desktop.close()

    def app(self, selector):
        return self._desktop.app(selector)

    def run_on_session(self, operation):
        return self._executor.run(operation)

    def subscribe(self, operation):
        """Attach a cancellable read to the existing Chromium loop, outside the input lane."""
        return asyncio.run_coroutine_threadsafe(operation, self._executor.loop)

    def submit(self, request):
        return self._controller.run(request)

    async def focused_window(self, identity):
        controller = self._controller
        if not identity.get("visible") or not identity.get("focused"):
            raise Blocked("tab_not_foreground")
        if not all(identity.get(key) for key in ("pid", "windowId", "contextId", "targetId", "documentId", "bounds")):
            raise Blocked("incomplete_identity")
        catalogue = await controller.interfaces.list_windows("Google Chrome", focused_process=identity["pid"])
        # A cold AX connection may time out before the app publishes its focused
        # window. Retry empty reads only, never an input or a disputed binding.
        for delay in (0.12, 0.25, 0.4):
            if catalogue.windows:
                break
            await asyncio.sleep(delay)
            catalogue = await controller.interfaces.list_windows("Google Chrome", focused_process=identity["pid"])
        if len(catalogue.windows) != 1 or catalogue.windows[0].app_is_foreground is not True:
            raise Blocked("window_not_foreground")
        window = catalogue.windows[0]
        return controller.transport.session_identity, window.app_id, window.window_ref


async def capture(computer: BrowserDesktop, adapter, expected=None):
    identity = await adapter.identity()
    if expected is not None and identity != expected:
        raise Blocked("page_changed")
    binding = await computer.focused_window(identity)
    app = computer.app(binding[1])
    observation = await computer.submit(ObserveUI(app, "image", False, None, window=binding[2]))
    if not observation.screenshot:
        raise Blocked("image_unavailable")
    if await computer.focused_window(identity) != binding or await adapter.identity() != identity:
        raise Blocked("page_changed")
    return Frame(identity, binding, app, bytes(observation.screenshot))


def _point(value):
    if not isinstance(value, dict) or any(type(value.get(k)) is not int for k in ("x", "y")):
        raise Blocked("invalid_point")
    return value["x"], value["y"]


def _check_pixels(previous, current, points):
    with Image.open(BytesIO(previous.png)) as old, Image.open(BytesIO(current.png)) as new:
        if old.size != new.size:
            raise Blocked("window_resized")
        for x, y in points:
            if not (0 <= x < new.width and 0 <= y < new.height):
                raise Blocked("point_outside_image")
            box = (x - 8, y - 8, x + 9, y + 9)
            if old.crop(box).tobytes() != new.crop(box).tobytes():
                raise Blocked("target_pixels_changed")


def _check_viewport(frame, viewport_png, points):
    """Check a local patch against the web content, excluding Chrome UI and SDK rulers.

    Mac Chrome's normal content area is bottom-aligned. A side panel, zoom
    or docking layout with no supported mapping is ambiguous. Color-managed
    display pixels and CSS rasterization can differ by several intensity levels.
    """
    with Image.open(BytesIO(frame.png)) as window, Image.open(BytesIO(viewport_png)) as view:
        width, height = window.width - MARGINS[0], window.height - MARGINS[1]
        bounds = frame.identity["bounds"]
        if abs(view.width - bounds["width"]) > 1 or view.height > bounds["height"]:
            raise Blocked("unsupported_viewport_geometry")
        h = round(view.height * width / view.width)
        if h > height or abs(width / height - bounds["width"] / bounds["height"]) > 0.01:
            raise Blocked("unsupported_viewport_geometry")
        top = height - h
        if (width, h) != view.size:
            view = view.resize((width, h), Image.Resampling.LANCZOS)
        for x, y in points:
            if not (0 <= x < width and top <= y < height):
                raise Blocked("point_outside_web_content")
            left, right = max(0, x - 16), min(width, x + 16)
            start, end = max(top, y - 16), min(height, y + 16)
            visible = window.crop((left, start, right, end)).convert("RGB")
            expected = view.crop((left, start - top, right, end - top)).convert("RGB")
            blur = ImageFilter.GaussianBlur(1)
            r, g, b = ImageChops.difference(visible.filter(blur), expected.filter(blur)).split()
            delta = ImageChops.lighter(ImageChops.lighter(r, g), b)
            if sum(delta.histogram()[40:]) > 0.12 * delta.width * delta.height:
                raise Blocked("web_content_obscured")


async def dispatch(computer, adapter, previous, kind, source, destination, attempt):
    points = (_point(source),)
    options = {"button": "left", "count": 1, "pointerOnly": True}
    if kind == "drag":
        points += (_point(destination),)
        if points[0] == points[1]:
            raise Blocked("invalid_drag")
        options = {}
    current = await capture(computer, adapter, previous.identity)
    if current.binding != previous.binding:
        raise Blocked("window_changed")
    _check_pixels(previous, current, points)
    _check_viewport(current, await adapter.viewport_png(), points)
    if await computer.focused_window(current.identity) != current.binding:
        raise Blocked("window_changed")

    async def recheck():
        if await adapter.identity() != previous.identity:
            raise local_failure("The browser tab or document changed before dispatch.", "page_changed")
        current_operation_budget().checkpoint()
        attempt.update(dispatch="unknown", cleanup="unknown")

    def retain(receipt):
        if receipt.get("status") in {"verified", "dispatched"}:
            attempt.update(dispatch="dispatched", confirmation=receipt["status"])
        impact = receipt.get("impact") or {}
        if impact.get("attempts"):
            last = impact["attempts"][-1]
            attempt.update(cleanup=last["cleanup"], dispatch=last["dispatch"], mechanism=last["route"])
        if receipt.get("scope_cleanup"):
            attempt["cleanup"] = receipt["scope_cleanup"]

    request = UIPointer(current.app, kind, points, options, current.binding[2])
    try:
        with before_native_send(recheck), listen_to_actions(retain):
            result = await computer.submit(request)
    except BaseException as error:
        if getattr(error, "action_receipt", None):
            retain(error.action_receipt)
        elif getattr(error, "impact", None) and "confirmation" not in attempt:
            retain({"impact": error.impact})
        if getattr(error, "scope_cleanup", None):
            attempt["cleanup"] = error.scope_cleanup
        raise
    retain({"status": result.status, "impact": result.impact})
    attempt["observation"] = result.observation_status
    return {"status": "ok" if attempt["dispatch"] == "dispatched" else "unknown"}
