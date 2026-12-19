# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""iPhone-specific composition of the SDK's existing public handle requests."""

import asyncio

from computer_use.diagnostics import diagnostic, local_failure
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
from computer_use.pipeline import Contract, Effect, Pass, Pipeline, Select
from computer_use.protocol.element_path import element_path
from computer_use.session.events import action_completed, explicit_observation_completed, observations_before_write

from .elements import Elements
from .foreground import Foreground
from .images import Images
from .input import Input, unsupported
from .touch import validate_contacts


class IOSPipeline(Pipeline):
    def __init__(self, controller):
        self.device = controller.port
        self.interfaces = Interfaces(controller, controller.pipeline.write, controller.pipeline.lookup)
        super().__init__(root=self.build())

    def build(self):
        agent = AgentDispatch(self.interfaces)
        device = Pass(
            "IOSDeviceInput", self.interfaces.device_input, Contract(ComputerInput, object, frozenset(Effect))
        )
        return Select(
            name="IOSPipeline",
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
                if self.device.calls.retired:
                    try:
                        await self.device.dispose()
                    except ComputerUseError as error:
                        diagnostic({"kind": "ios_cleanup_failed", "detail": str(error)})


class Interfaces(MobileInputs):
    def __init__(self, controller, write, lookup):
        super().__init__(controller, write, lookup)
        self.device = self.discovery.directory = controller.port
        self.foreground = Foreground(self.device)
        self.elements = Elements(self.device)
        self.images = Images(controller)
        self.inputs = Input(self.foreground, self.images, self.elements)

    async def prepare(self, ui, binding=None, *, after_motion=False):
        selector = self.controller.state(ui).selector if ui is not None else getattr(binding, "surface", None)
        screen = await self.foreground.ensure(selector, binding)
        if after_motion:
            try:
                await self.inputs.touch.settle(screen)
            except ComputerUseError as error:
                if error.code not in ("observation_incomplete", "unsupported_operation") or self.device.calls.retired:
                    raise
                # A missing optional motion sample need not disable coordinates.
                await self.foreground.check_current(screen)
            # A cell which still named the original item when motion began
            # might have been recycled during the last few samples.
            await self.elements.check_cell(binding)
        return screen

    async def read_desktop(self, view, full):
        return await self.observe(None, await self.prepare(None), view, full, True)

    async def read(self, ui, view, full, menu_path, allow_foreground=False, *, explicit_read, explicit_window):
        return await self.observe(ui, await self.prepare(ui), view, full, explicit_read)

    async def observe(self, ui, screen, view, full, explicit, parent=None):
        heading = f"iOS {screen.bundle}"
        if screen.preparation:
            heading += f" ({screen.preparation})"
        lines, png, gaps = [heading], None, []
        settled = None
        try:
            settled, stable = await self.inputs.touch.settle(
                screen, observation=view != "image" and not full and not parent
            )
            if not stable:
                lines.append("Motion may still be in progress. This is the latest sample.")
        except ComputerUseError as error:
            if view == "tree" or error.code == "stale_target" or self.device.calls.retired:
                raise
            await self.foreground.check_current(screen)
            gaps.append(ObservationGap("motion", error.code, error.detail))
        if view != "tree":
            try:
                png = await self.images.capture(ui, screen)
            except ComputerUseError as error:
                if view == "image":
                    raise
                gaps.append(ObservationGap("image", error.code, error.detail))
        if view != "image":
            try:
                await self.elements.check_cell(parent)
                tree, has_descendants = await self.elements.describe(
                    screen,
                    full=full,
                    parent=parent,
                    after_write=not explicit and settled is None,
                    items=settled if not full and not parent else None,
                )
                # Across a transition UIKit can expose just the application.
                # Re-read only the screen and keep a persistent root readable.
                transitioning = not explicit or bool(screen.preparation)
                for delay in (0.1, 0.2, 0.4):
                    root_only = transitioning and not has_descendants
                    if parent or (tree and not root_only):
                        break
                    await asyncio.sleep(delay)
                    await self.foreground.check_current(screen)
                    tree, has_descendants = await self.elements.describe(screen, full=full)
                if not tree:
                    raise local_failure("No visible XCTest descendants", "observation_incomplete", screen.bundle)
                fresh_query = settled is None or parent or full
                if not explicit and screen.snapshot_queries and fresh_query:
                    # The native wait for a presentation may have crossed an
                    # app transition. Never publish that tree under the old app.
                    await self.foreground.check_current(screen)
                lines.append(tree)
            except ComputerUseError as error:
                if png is None:
                    raise
                gaps.append(ObservationGap("tree", error.code, error.detail))
        lines.extend(f"{gap.component} unavailable: {gap.detail}" for gap in gaps)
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
        return await self.elements.find(await self.prepare(ui, after_motion=True), path, timeout_ms)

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
            await self.prepare(ui, binding, after_motion=True)
            path = f"element/{binding.node}/attribute/"
            text = await self.device.request(path + "value")
            if text is None:
                text = await self.device.request(path + "label")
            text, start = str(text or ""), 0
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
            raise local_failure("Global input is disabled", "input_unavailable", "iOS")
        if intent == "gesture":
            check_duration(args, 30_000)
            validate_contacts(args)
        observations_before_write(self.controller)
        screen = await self.prepare(ui, binding, after_motion=intent != "home")
        if intent == "gesture":
            for target in points.nodes:
                if target != binding:
                    await self.elements.check_cell(target)
        elif binding and binding.capture:
            points, _ = await self.images.logical(screen, binding, points)
        try:
            await self.inputs.dispatch(screen, intent, args, binding.node if binding else None, points)
        except ComputerUseError as error:
            dispatch = {"none": "notDispatched", "partial": "partial"}.get(error.effect, "unknown")
            error.impact = self.impact(screen, global_input, dispatch)
            raise
        detail = f"XCTest dispatched {intent}"
        if screen.preparation:
            detail = screen.preparation + ". " + detail
        receipt = {
            "status": "dispatched",
            "target": screen.bundle,
            "intent": intent,
            "detail": detail,
            "impact": self.impact(screen, global_input, "dispatched"),
        }
        action_completed(receipt)
        observed = ObservedAction(receipt, observation_status="not_requested", window_lifecycle="not_applicable")
        if ui is not None and not global_input:
            observed = await self.after_write(ui, receipt, screen)
        return self.controller.adapters.action_result(receipt, observation=observed)

    def impact(self, screen, global_input, dispatch):
        attempt = {
            "route": "ios_xctest",
            "declared_global_input": "yes" if global_input else "no",
            "preparation_potential": None,
            "foreground_requested": bool(screen.preparation),
            "preparation_only": False,
            "preparation": (screen.preparation,) if screen.preparation else (),
            "dispatch": dispatch,
            "cleanup": "unknown" if self.device.calls.retired else "complete",
            "actual": None,
        }
        return {"global_input_allowed": self.device.policy.allow_global_input, "attempts": (attempt,)}

    async def after_write(self, ui, receipt, screen):
        try:
            async with asyncio.timeout(8):
                current = await self.foreground.check_current(screen)
                result = await self.observe(ui, current, "tree", False, False)
                return ObservedAction(receipt, result, "available", window_lifecycle="not_applicable")
        except (ComputerUseError, TimeoutError) as error:
            gap = FrozenRecord(
                {
                    "code": getattr(error, "code", "observation_incomplete"),
                    "detail": getattr(error, "detail", None) or "iOS read-back timed out",
                    "session_usable": not self.device.calls.retired,
                }
            )
            return ObservedAction(receipt, observation_error=gap, window_lifecycle="not_applicable")
