# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""HarmonyOS-specific composition of the SDK's existing public handle requests."""

import asyncio
import time

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.identity import FrozenRecord
from computer_use.interaction.agent.pipeline import AgentDispatch
from computer_use.interaction.agent.requests import CloseWindow, DiscoverWindows, ObserveDrag, ReopenApplication
from computer_use.interaction.operation import HostOperation
from computer_use.interaction.passes.select_route import AGENT_ROUTES, GLOBAL
from computer_use.interaction.passes.select_route import stage as select_route
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.views.publication import publish
from computer_use.interaction.requests import AppDragInput, ComputerInput
from computer_use.interaction.write.request.model import ObservedAction
from computer_use.mobile.inputs import MobileInputs, check_duration
from computer_use.mobile.observation import MotionWatch, steady
from computer_use.pipeline import Contract, Effect, Pass, Pipeline, Select
from computer_use.protocol.element_path import element_path
from computer_use.protocol.png import png_size
from computer_use.session.events import action_completed, explicit_observation_completed, observations_before_write
from computer_use.session.operations import current_operation_budget

from .elements import Elements
from .foreground import Foreground
from .images import Images
from .input import Input, key_event, unsupported


class HarmonyOSPipeline(Pipeline):
    def __init__(self, controller):
        self.device = controller.port
        self.interfaces = Interfaces(controller, controller.pipeline.write, controller.pipeline.lookup)
        super().__init__(root=self.build())

    def build(self):
        agent = AgentDispatch(self.interfaces)
        device = Pass(
            "HarmonyOSDeviceInput", self.interfaces.device_input, Contract(ComputerInput, object, frozenset(Effect))
        )
        return Select(
            name="HarmonyOSPipeline",
            selector=select_route(),
            branches={**{route: agent for route in AGENT_ROUTES}, GLOBAL: HostOperation(device)},
        )

    async def arun(self, request, control=None):
        if isinstance(request, (CloseWindow, DiscoverWindows, ObserveDrag, ReopenApplication, AppDragInput)):
            raise unsupported(type(request).__name__)
        if getattr(request, "window", None) is not None or getattr(
            getattr(request, "owner", None), "_window_title", None
        ):
            raise unsupported("desktop window selection")
        if getattr(request, "menu_path", None):
            raise unsupported("menu_path")
        async with self.device.lock:
            try:
                with self.interfaces.foreground.operation():
                    return await super().arun(request, control)
            finally:
                if self.device.hdc.retired:
                    self.device.calls.retired = True
                    await self.device.shutdown()


class Interfaces(MobileInputs):
    def __init__(self, controller, write, lookup):
        super().__init__(controller, write, lookup)
        self.device = self.discovery.directory = controller.port
        self.foreground = Foreground(self.device)
        self.elements = Elements(self.device)
        self.images = Images(controller)
        self.motion = MotionWatch()
        self.opening_keyboard = False
        self.edit = None
        self.fling = False

    async def prepare(self, ui, binding=None):
        selector = self.controller.state(ui).selector if ui is not None else getattr(binding, "surface", None)
        return await self.foreground.ensure(selector, binding)

    async def read_desktop(self, view, full):
        screen = await self.foreground.ensure(require_window=view == "tree")
        return await self.observe(None, screen, view, full, True)

    async def read(self, ui, view, full, menu_path, allow_foreground=False, *, explicit_read, explicit_window):
        return await self.observe(ui, await self.prepare(ui), view, full, explicit_read)

    async def _settle(self, screen):
        watch = self.motion.take((screen.bundle, screen.pid, screen.window))
        edit, self.edit = self.edit, None
        if not watch:
            return None, True
        try:
            if self.opening_keyboard and not screen.keyboard:
                # An editor can already be focused and stationary while the
                # keyboard process is still starting. Probe WMS, not the whole tree.
                deadline = min(watch[1], time.monotonic() + 0.65)
                budget = current_operation_budget()
                while time.monotonic() < deadline:
                    remaining = budget.remaining() if budget else None
                    if remaining is not None and remaining < 150:
                        break
                    latest = await self.foreground.check(screen)
                    if latest != screen:
                        screen = latest
                        break
                    await asyncio.sleep(0.04)
            if edit:
                # A key event or paste can return before ArkUI publishes the
                # change. Only resample the unchanged original editor. A
                # formatter/filter may legitimately leave its value intact.
                token, previous, deadline = edit
                budget = current_operation_budget()
                while True:
                    layout = await self.foreground.layout(screen)
                    editor = layout.by_token.get(token)
                    remaining = budget.remaining() if budget else None
                    budget_low = remaining is not None and remaining < 150
                    if not editor or editor.text != previous:
                        return layout, True
                    if time.monotonic() >= deadline or budget_low:
                        return layout, True
                    await asyncio.sleep(0.025)
            return await steady(
                watch,
                lambda: self.foreground.layout(screen),
                lambda data, points: data.motion_state(points),
                decelerating=self.fling,
            )
        except ComputerUseError as error:
            if error.code != "observation_incomplete" or self.device.hdc.retired:
                raise
            # Missing component data cannot disable a screenshot or a raw tap.
            return None, False

    async def observe(self, ui, screen, view, full, explicit, parent=None, *, refresh=True):
        heading = f"HarmonyOS {screen.bundle}"
        if self.foreground.preparation:
            heading += " (" + ", ".join(self.foreground.preparation) + ")"
        lines, gaps, encoded, png, layout = [heading], [], None, None, None
        settled, stable = await self._settle(screen)
        if not stable:
            lines.append("Motion may still be in progress. This is the latest sample.")
        if view != "image":
            try:
                layout = settled or await self.foreground.layout(screen)
            except ComputerUseError as error:
                if view == "tree" or error.code == "stale_target":
                    raise
                gaps.append(ObservationGap("tree", error.code, error.detail))
        start = time.monotonic()
        if view != "tree":
            try:
                encoded = await self.device.screenshot()
            except ComputerUseError as error:
                if layout is None:
                    raise
                gaps.append(ObservationGap("image", error.code, error.detail))
        # Never publish a foreign frame or refs, even if only one component was requested.
        current = await self.foreground.check(screen)
        if current != screen and refresh:
            # The window is still ours, but its coordinate space changed
            # during the read. Refresh both components once without activating
            # anything, dispatching input, or publishing the discarded frame.
            return await self.observe(ui, current, view, full, explicit, parent, refresh=False)
        if encoded is not None:
            try:
                if current != screen:
                    raise local_failure("Screen layout changed during capture", "observation_incomplete")
                png = self.images.capture(ui, screen, encoded, start)
            except ComputerUseError as error:
                if layout is None:
                    raise
                gaps.append(ObservationGap("image", error.code, error.detail))
        if layout is not None:
            if png is not None:
                size = png_size(png)
                lines.append(
                    f"Tree bounds (x, y, width, height) use {size['width']}x{size['height']} device pixels. "
                    "Use displayed image pixels for app.click(at=...) and phone.point(...). "
                    "A plain tuple for phone.click(at=...) uses device pixels."
                )
            lines.append(self.elements.describe(screen, layout, full, parent))
        lines.extend(f"{gap.component} unavailable: {gap.detail}" for gap in gaps)
        if explicit and png:
            self.device.notify("frame", (screen, png))
        return publish(
            self.controller,
            ui,
            "\n".join(lines),
            png,
            full=full,
            scope=screen.bundle,
            view="desktop" if ui is None else "window",
            partial=bool(gaps),
            gaps=tuple(gaps),
            on_observation=explicit_observation_completed if explicit else None,
        )

    async def element(self, ui, target, timeout_ms, control, *, fresh=False):
        if isinstance(target, int):
            item = self.elements.retained(target)
            if await self.foreground.bundle(self.controller.state(ui).selector) != item["binding"].surface:
                raise local_failure("Element reference belongs to another app", "stale_target")
            return item
        try:
            path = element_path([target] if isinstance(target, str) else target)
        except ValueError as error:
            raise local_failure(str(error)) from error
        screen = await self.prepare(ui)
        deadline = time.monotonic() + timeout_ms / 1000
        settled, _ = await self._settle(screen)
        while True:
            layout = settled or await self.foreground.layout(screen, path=path)
            settled = None
            match = layout.find(path)
            if match:
                await self.foreground.check(screen)
                return self.elements.remember(screen, match)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise local_failure("No visible component matches this path", "element_not_found", screen.bundle)
            await asyncio.sleep(min(0.08, remaining))
            screen = await self.foreground.check(screen, readback=True)

    async def read_element(self, ui, snapshot, cursor):
        if cursor:
            raise unsupported("element tree continuation")
        binding = snapshot["binding"]
        return await self.observe(ui, await self.prepare(ui, binding), "tree", True, True, binding)

    async def read_text(self, ui, snapshot, cursor, length):
        binding = snapshot["binding"]
        if cursor:
            previous = self.text_cursors.resolve(cursor, binding)
            text, start = previous.value, previous.position
        else:
            screen = await self.prepare(ui, binding)
            settled, _ = await self._settle(screen)
            layout = settled or await self.foreground.layout(screen)
            node = layout.resolve(binding.node)
            text, start = node.text, 0
            if not text and not node.editable:
                text = "\n".join(child.text for child in layout.nodes if node.contains(child) and child.text)
            await self.foreground.check(screen)
        end = start + length
        token = self.text_cursors.publish(binding, text, end) if end < len(text) else None
        page = {"text": text[start:end], "total": len(text), "next": token}
        return self.controller.adapters.captured_text(page, snapshot["source"])

    async def act_element(self, ui, snapshot, intent, parameters, control, *, global_input=False):
        return await self.perform(ui, intent, parameters, snapshot["binding"], global_input=global_input)

    async def keyboard(self, ui, method, parameters, control, *, global_input=False, target=None):
        intent = {"type_text": "insert", "press_key": "key"}.get(method, method)
        return await self.perform(ui, intent, parameters, target, global_input=global_input)

    async def perform(self, ui, intent, args, binding=None, points=(), *, global_input=False):
        if global_input and not self.device.policy.allow_global_input:
            raise local_failure("Global input is disabled", "input_unavailable", "HarmonyOS")
        if intent not in (
            "click",
            "drag",
            "insert",
            "replace",
            "key",
            "scroll",
            "home",
            "back",
            "swipe",
            "focus",
            "gesture",
        ):
            raise unsupported(intent)
        if intent == "click" and args.get("button", "left") != "left":
            raise unsupported("mouse buttons")
        if intent == "key":
            key_event(args["key"])
        if intent == "gesture":
            check_duration(args, 20_000)
        observations_before_write(self.controller)
        inputs = Input(self.foreground)
        try:
            screen = await self.prepare(ui, binding)
            if intent in ("click", "scroll", "gesture", "drag"):
                await self._settle(screen)
            frame = points.capture if intent == "gesture" else binding
            if frame and frame.capture:
                self.images.check(frame, screen)
            await inputs.dispatch(screen, intent, args, binding, points, app=ui is not None)
        except ComputerUseError as error:
            if inputs.steps:
                error.detail = f"Completed {', '.join(inputs.steps)}. {error.detail}"
                if error.effect == "none":
                    error.effect = "partial"
            dispatch = {"none": "notDispatched", "partial": "partial"}.get(error.effect, "unknown")
            error.impact = self.impact(inputs.steps, global_input, dispatch)
            raise
        detail = "HarmonyOS dispatched " + ", ".join(inputs.steps) if inputs.steps else "No input needed"
        if self.foreground.preparation:
            detail = ". ".join([*self.foreground.preparation, detail])
        receipt = {
            "status": "dispatched" if inputs.steps else "verified",
            "target": screen.bundle,
            "intent": intent,
            "detail": detail,
            "impact": self.impact(inputs.steps, global_input, "dispatched" if inputs.steps else "notDispatched"),
        }
        self.opening_keyboard = inputs.touch.editor and not screen.keyboard
        self.edit = (*inputs.edit, time.monotonic() + 0.35) if inputs.edit else None
        # On ArkUI a coasting list can snap again after over 3 s. A
        # stationary lift doesn't need the extra observation budget.
        self.fling = inputs.touch.fling
        self.motion.mark(
            (screen.bundle, screen.pid, screen.window), inputs.touch.points, timeout=4.5 if self.fling else 1.8
        )
        action_completed(receipt)
        observed = ObservedAction(receipt, observation_status="not_requested", window_lifecycle="not_applicable")
        if ui is not None and not global_input:
            observed = await self.after_write(ui, receipt, screen)
        if inputs.steps:
            self.device.notify("observed")
        return self.controller.adapters.action_result(receipt, observation=observed)

    def impact(self, steps, global_input, dispatch):
        preparation = self.foreground.preparation
        effects = [
            *preparation,
            *(step for step in steps if step in ("focus", "selectAll", "clipboard", "clipboardAttempt")),
        ]
        attempt = {
            "route": "harmonyos_foreground",
            "declared_global_input": "yes" if global_input else "no",
            "preparation_potential": None,
            "foreground_requested": bool(preparation),
            "preparation_only": bool(effects) and dispatch == "notDispatched",
            "preparation": tuple(effects),
            "dispatch": dispatch,
            "cleanup": "unknown" if self.device.hdc.retired or self.device.hdc.cleanup_failed else "complete",
            "actual": None,
        }
        return {"global_input_allowed": self.device.policy.allow_global_input, "attempts": (attempt,)}

    async def after_write(self, ui, receipt, screen):
        try:
            async with asyncio.timeout(8):
                current = await self.foreground.check(screen, readback=True)
                result = await self.observe(ui, current, "tree", False, False)
                return ObservedAction(receipt, result, "available", window_lifecycle="not_applicable")
        except (ComputerUseError, TimeoutError) as error:
            gap = FrozenRecord(
                {
                    "code": getattr(error, "code", "observation_incomplete"),
                    "detail": getattr(error, "detail", None) or "HarmonyOS read-back timed out",
                    "session_usable": not self.device.hdc.retired,
                }
            )
            return ObservedAction(receipt, observation_error=gap, window_lifecycle="not_applicable")
