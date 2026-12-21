# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit window activation before collecting the requested observation."""

import builtins
from collections.abc import Mapping
from contextlib import asynccontextmanager
from dataclasses import replace

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError, format_failure
from computer_use.interaction.global_input import foreground_enabled
from computer_use.interaction.query.instances.scope import allowed, member_target
from computer_use.interaction.read.model import AppObservation, MenuAppObservation
from computer_use.interaction.records import window_anchor
from computer_use.native.contracts import Binding
from computer_use.native.query.directory import select_surface
from computer_use.pipeline import Contract, Effect
from computer_use.pipeline.core import Node
from computer_use.protocol.primitives import frozen
from computer_use.session.surface_content import content_kind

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
    """Use the requested window first, then the application's observation primary."""
    # pylint: disable-next=protected-access
    instance = ui._instance
    anchor = window_anchor(ui)
    if anchor is None and instance.anchor is not None:
        anchor = instance.anchor.root.root_window
    if anchor is None and foreground_enabled(controller):
        # A background app with several documents may report no focused window.
        # Use catalogue order only for activation, never as a new input binding.
        anchor = next((
            row["window"] for row in directory["surfaces"]
            if row.get("nativeWindow") and row.get("parentState") == "none" and content_kind(row) == "window"
        ), None)
    if anchor is None:
        return None
    options = {"follow_modal": False} if getattr(ui, "_strict_window", False) else {}
    current = select_surface(directory, anchor, **options)
    item = next((row for row in allowed(ui).values() if row["surface"] == current.surface), None)
    if item is None:
        raise local_failure("the observation window is not confirmed in this instance")
    return await ObservationPreparationPipeline(controller.port).arun(member_target(instance, item))


class PreparedWindowSource(WindowSource):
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
