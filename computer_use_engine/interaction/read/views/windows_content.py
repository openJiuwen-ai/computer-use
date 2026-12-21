# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows-specific window preparation and visible-desktop image recovery."""

import builtins
from collections.abc import Mapping
from contextlib import asynccontextmanager
from dataclasses import replace

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError, format_failure
from computer_use.interaction.query.instances.scope import allowed, member_target
from computer_use.interaction.read.acquisition.components.support import collect_component
from computer_use.interaction.read.model import AppObservation, MenuAppObservation
from computer_use.interaction.records import instance_state, window_anchor
from computer_use.native.contracts import Binding
from computer_use.native.query.directory import select_surface
from computer_use.pipeline import Contract, Effect
from computer_use.pipeline.core import Node
from computer_use.protocol.primitives import frozen

from .source import WindowSource


class ObservationPreparationPipeline(Node):
    """Prepare one observed window in a bounded lease."""

    def __init__(self, port):
        self.port = port
        self.children = ()
        super().__init__(
            "ObservationPreparation",
            Contract(Binding, dict, {Effect.QUERY, Effect.PREPARE, Effect.RESOURCE}),
        )

    async def _arun(self, target, control):
        window = replace(target, node=None, capture=None)
        receipt = None
        try:
            async with self.port.calls.open(window, 3000) as lease:
                receipt = await self.port.prepare_observation(
                    lease.token, lease.target, lease.remaining()
                )
            return receipt
        except BaseException as error:
            if receipt is not None:
                annotate_preparation_failure(error, receipt)
            raise

    def _run(self, target, control):
        raise TypeError("Observation preparation requires arun()")


def annotate_preparation_failure(error, preparation):
    """Preserve requested preparation across a subsequent read failure."""
    if isinstance(error, (builtins.KeyboardInterrupt, builtins.SystemExit)):
        return error
    # Preserve cancellation semantics while retaining evidence for its owner.
    error.observation_preparation = frozen(preparation)
    note = (
        f"Observation preparation: activation={preparation['activation']}; "
        f"raise={preparation['raiseStatus']}."
    )
    if not isinstance(error, ComputerUseError):
        error.add_note(note)
        return error
    changed = preparation["activation"] != "notRequested" or preparation["raiseStatus"] in ("requested", "unknown")
    # Preserve subtype-specific lifetime evidence (e.g. FixedWindowInvalidated.binding).
    if changed and error.effect == "none":
        error.effect = "possible"
    error.detail += " " + note
    error.args = (
        format_failure(
            {
                "code": error.code,
                "effect": error.effect,
                "target": error.target,
                "detail": error.detail,
            }
        ),
    )
    return error


async def prepare_window_read(controller, ui, directory):
    """Restore the selected Windows window when this read explicitly allows it."""
    # pylint: disable-next=protected-access
    instance = ui._instance
    if window_anchor(ui) is None and instance.anchor is None:
        return None
    anchor = window_anchor(ui) or instance.anchor.root.root_window
    options = {"follow_modal": False} if getattr(ui, "_strict_window", False) else {}
    current = select_surface(directory, anchor, **options)
    item = next((row for row in allowed(ui).values() if row["surface"] == current.surface), None)
    if item is None:
        raise local_failure("the observation window is not confirmed in this instance")
    return await ObservationPreparationPipeline(controller.port).arun(member_target(instance, item))


async def visible_desktop_image(controller, directory, ui):
    """Return Windows desktop pixels and their own map when exact window pixels are unavailable."""
    if getattr(ui, "_strict_window", False):
        return None, None
    controller.port.capture_references = controller.interfaces.windows.capture_references()
    desktop, gap = await collect_component(controller.port, "desktop image", controller.desktop_reader.read)
    if desktop is None or desktop["screenshot"] is None:
        return None, gap
    controller.desktop.record(desktop)
    return desktop, gap


class WindowsWindowSource(WindowSource):
    desktop_image = staticmethod(visible_desktop_image)
    replaceable_tree_roots = True

    @staticmethod
    def supplement_visual_result(image, member):
        """An occluded page can retain old pixels. PrintWindow can also return just the frame."""
        from io import BytesIO

        from computer_use.native.queries import reading_write_result
        from computer_use.protocol.captures import capture_metadata
        from PIL import Image

        if not reading_write_result.get():
            return False
        if image is None or member.get("detachedDocument") is True:
            return True
        if not (capture_metadata(image.image) or {}).get("stopReasons"):
            return False
        try:
            with Image.open(BytesIO(image.image), formats=["PNG"]) as pixels:
                # This is only a positive hint to add a tree. Even a real,
                # entirely blank canvas keeps its exact pixels and coordinates.
                w, h = pixels.size
                with pixels.crop((w // 12, h // 6, w - w // 12, h - h // 12)) as interior:
                    return interior.getcolors(1) is not None
        except (ValueError, OSError, Image.DecompressionBombError):
            return False

    @staticmethod
    def owned_window_notice(anchor, surfaces):
        """Fixed-title scope cannot show a separate HWND or loan out its refs."""
        if anchor is not None and any(item["window"] == anchor for item in surfaces) and any(
            item.get("parentState") == "known" and item.get("parent") == anchor and item["window"] != anchor
            for item in surfaces
        ):
            return "An owned window is open outside this exact window. Use the application scope to inspect it."
        return None

    @staticmethod
    def read_app_root(plan, directory, item, anchor, view):
        # UIA reads each HWND with its own strict scope. Reading the application
        # tree here would collect owned popups twice and confuse their pixel maps.
        return False

    @staticmethod
    def use_unselected_members(ui, request):
        return (
            request.related is not None
            and not request.related.window_family_only
            and request.view == "image"
            and not getattr(ui, "_strict_window", False)
            and bool(instance_state(ui).members)
        )

    @staticmethod
    def preserve_visual_view(view):
        return view == "image"

    @staticmethod
    def launch_receipt(first):
        receipt = first.launch if isinstance(first, (AppObservation, MenuAppObservation)) else first
        return receipt if isinstance(receipt, Mapping) else None

    @classmethod
    @asynccontextmanager
    async def prepared(cls, controller, ui, directory, first, permitted):
        launch = cls.launch_receipt(first)
        preparation = None
        try:
            if permitted:
                preparation = await prepare_window_read(controller, ui, directory)
            yield preparation
        except BaseException as error:
            annotated = annotate_preparation_failure(error, preparation) if preparation is not None else error
            if launch is not None:
                # NativeAppReader owns the launch receipt shared with the post-launch view.
                # pylint: disable-next=protected-access
                annotated = controller.reader._after_launch(annotated, launch)
            if annotated is not error:
                raise annotated from error
            raise
