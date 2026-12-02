# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Enrich focus."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

from computer_use.interaction.write.model import ResolutionFrame
from computer_use.interaction.write.resolution.checks import inspect_target, parts
from computer_use.interaction.write.resolution.focus_member import FocusMemberQuery
from computer_use.interaction.write.resolution.focus_scope import FocusScopeQuery
from computer_use.interaction.write.resolution.virtual_focus import VirtualFocusQuery
from computer_use.interaction.write.routes.policy import (
    has_direct_keyboard_route,
    has_exact_keyboard_edit_route,
    has_independent_text_route,
    has_ready_route,
    has_ready_value_replacement,
)
from computer_use.interaction.write.routes.selection.candidates import enumerate_candidates
from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
from computer_use.interaction.write.routes.selection.unit_choice import eligible_unit_routes
from computer_use.native.contracts import Knowledge
from computer_use.pipeline import Contract, Effect, Pass

if TYPE_CHECKING:
    from typing import Awaitable, Callable

    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control


def create(*, native: NativePort) -> Callable[[ResolutionFrame, Control], Awaitable[ResolutionFrame]]:
    async def enrich_focus(frame: ResolutionFrame, _: object) -> ResolutionFrame:
        """Enrich keyboard input facts with a confirmed focus relation.

        When the target lacks a ready or independent editing route, check supported
        member, popup, and ancestor focus relations. Reinspect the target using the
        first usable receiver and retain its evidence in the resolution scope.
        """
        intent, target, operation, remaining = parts(frame)
        facts, scope = (frame.facts, dict(frame.scope))
        capabilities = getattr(native, "capabilities", ())
        matches_intent = (
            True
            if (
                intent.kind in ("focus", "key", "insert", "replace", "paste")
                and {"nativeVirtualFocus", "nativeFocusMembers", "nativeFocusScopes"} & set(capabilities)
                and (cast("Binding", target).node is not None)
                and (not (intent.kind in ("insert", "paste") and intent.parameters.get("text") == ""))
                and (facts.input.focused_node is not None)
                and not has_ready_route(
                    facts,
                    intent,
                    native.policy,
                    frame.request.history,
                    needs_editing_evidence=frame.needs_editing_evidence,
                )
                and (not has_independent_text_route(facts, intent, frame.request.history))
                and not has_exact_keyboard_edit_route(facts, intent, frame.request.history)
                and not has_direct_keyboard_route(facts, intent, native.policy, frame.request.history)
                and not has_ready_value_replacement(
                    facts,
                    intent,
                    native.policy,
                    frame.request.history,
                )
            )
            else False
        )
        if matches_intent:
            editor = replace(target, node=facts.actuator.node) if facts.actuator else target
            refresh_original = False
            for capability, query_type in (
                ("nativeFocusMembers", FocusMemberQuery),
                ("nativeVirtualFocus", VirtualFocusQuery),
                ("nativeFocusScopes", FocusScopeQuery),
            ):
                if capability not in capabilities:
                    continue
                query = query_type(native, operation, editor, remaining)
                receiver = await query.resolve(facts.input.focused_node)
                if receiver is None:
                    continue
                related_scope = {**scope, "receiver": receiver, "basis": scope.get("basis", ()) + query.basis}
                related = await inspect_target(native, frame, **related_scope)
                if (
                    intent.kind == "key"
                    and any(p.unit == "key_sequence" and p.supported == Knowledge.NO for p in related.primitives)
                ):
                    selection = SelectionRequest(
                        related, intent, native.policy, frame.request.history, frame.needs_editing_evidence
                    )
                    candidates = CandidateSet(selection, enumerate_candidates(related, intent, native.policy))
                    if not eligible_unit_routes(candidates).commands:
                        refresh_original = True
                        continue
                return replace(frame, facts=related, scope=related_scope)
            if refresh_original:
                # Each native inspect replaces the operation's primitive IDs.
                # Requalify the untouched scope before choosing its command.
                facts = await inspect_target(native, frame, **scope)
        return replace(frame, facts=facts, scope=scope)

    return enrich_focus


stage = Pass.factory(
    name="FocusTargetPipeline",
    factory=create,
    contract=Contract(
        ResolutionFrame,
        ResolutionFrame,
        {Effect.QUERY},
        requires=("pinned original target", "active native lease"),
        failures=("query", "target boundary"),
    ),
)
if TYPE_CHECKING:
    from computer_use.native.contracts import Binding
