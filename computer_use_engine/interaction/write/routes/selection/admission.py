# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Stage admission shared by every write route, before history and host policy.

Native declarations distinguish dispatch readiness from available preparation.
Geometry pending means an unconfirmed coordinate binding. A covered or unfocused
point with valid geometry instead needs receiver/foreground preparation.
"""

from dataclasses import dataclass
from typing import Literal, cast

from computer_use.native.contracts import Binding, Channel, Facts, Knowledge, Primitive

PreparationMode = Literal["background", "foreground"]


@dataclass(frozen=True)
class StageAdmission:
    """Current execution readiness and preparations offered by the native route."""

    ready: bool
    preparation: tuple[PreparationMode, ...] = ()
    blockers: tuple[str, ...] = ()

    @property
    def available(self) -> bool:
        return self.ready or bool(self.preparation)


def directed_contract(facts: Facts, primitive: Primitive) -> bool:
    """A concrete scoped endpoint remains callable without a provider's prediction of success."""
    target = facts.binding
    if not isinstance(target, Binding) or target.surface is None or target.is_desktop:
        return False
    if primitive.global_input != Knowledge.NO or primitive.supported == Knowledge.NO:
        return False
    if primitive.click is not None:
        # A modal block on object actions is not a block on a window pointer.
        return primitive.click.delivery == "surface_pointer" or (
            not facts.blocked_by and primitive.click.delivery != "desktop_pointer"
        )
    if primitive.preparation_options is not None or primitive.mechanism_family or primitive.text_route:
        return True
    # Legacy contracts can explicitly declare a ready address without
    # preparation. Generic keyboard capability alone does not bind an editor.
    return (
        not facts.blocked_by and primitive.readiness == Knowledge.YES
        and primitive.background_preparation == Knowledge.NO
    )


def stage_admission(primitive: Primitive, facts: Facts | None = None) -> StageAdmission:
    """Project a native contract without preparing a target or choosing a route."""
    if primitive.click is not None:
        offer = primitive.click
        if offer.admission == "ready":
            return StageAdmission(True)
        if offer.admission == "preparationRequired":
            return StageAdmission(False, cast("tuple[PreparationMode, ...]", offer.preparation_options))
        return StageAdmission(False, blockers=(offer.reason or offer.admission,))
    directed = facts is not None and directed_contract(facts, primitive)
    if primitive.supported != Knowledge.YES and not directed:
        return StageAdmission(False, blockers=("support",))
    can_attempt = directed and primitive.readiness == Knowledge.UNKNOWN and not primitive.pending
    if primitive.unit != "prepare_receiver" and (primitive.readiness == Knowledge.YES or can_attempt):
        return StageAdmission(True)
    if primitive.preparation_options is not None:
        # Readiness and preparation answer different questions. In particular
        # a preparation may supply information absent from current readiness.
        return StageAdmission(
            False, primitive.preparation_options, () if primitive.preparation_options else primitive.pending
        )
    # Older drivers do not distinguish a missing declaration from an available
    # preparation. Preserve their behavior while the paired backend migrates.
    blockers = tuple(condition for condition in primitive.pending if condition in ("enabled", "geometry"))
    if blockers:
        return StageAdmission(False, blockers=blockers)
    if primitive.readiness == Knowledge.YES and primitive.unit == "prepare_receiver":
        return StageAdmission(False, ("background",))  # Confirm current context without requiring activation.
    if primitive.channel == Channel.OBJECT and primitive.unit in ("native_text_edit", "native_value_replace"):
        # Addressed text mutations have no receiver-preparation endpoint. Missing
        # selection must be established by a separately declared editor/keyboard
        # route, then refreshed; it does not invent an activation command here.
        return StageAdmission(False, blockers=primitive.pending or ("editing",))
    background = primitive.background_preparation != Knowledge.NO and "foreground" not in primitive.pending
    preparation: tuple[PreparationMode, ...] = ("background", "foreground") if background else ("foreground",)
    return StageAdmission(False, preparation)
