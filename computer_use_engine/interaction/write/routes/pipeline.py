# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Select an input route, then execute its family through the native-unit scope."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.interaction.write.dispatch import address
from computer_use.interaction.write.model import ResolvedWrite, RoutePlan
from computer_use.interaction.write.progress import failure
from computer_use.interaction.write.routes.policy import route_key
from computer_use.interaction.write.routes.selection.model import SelectionRequest
from computer_use.interaction.write.routes.selection.pipeline import RouteChoicePipeline
from computer_use.native.contracts import Knowledge, UnitCommand
from computer_use.pipeline import Contract, Pipeline, Select, Sequence

if TYPE_CHECKING:
    from computer_use.interaction.write.model import AttemptOutcome
    from computer_use.interaction.write.progress import WriteRunState
    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control, Step


class RouteSelectionPipeline(Sequence["Any", "Any"]):
    """Select a native command for the resolved write.

    Combine current target facts with a snapshot of the write's attempt history.
    Return the chosen primitive and preparation mode as a RoutePlan, using the
    last route failure to explain selection exhaustion when applicable.

    Attributes:
        native: Supplies the host policy used by route selection.
        state: Owns the route history, accumulated effects, and last route failure.
    """

    def __init__(self, native: NativePort, state: WriteRunState) -> None:
        self.native, self.state = native, state
        # The child is an explicit pure graph: candidate generation, history
        # filtering, ready/background/property/foreground branches and refusal.
        super().__init__(name="RouteSelectionPipeline", steps=[RouteChoicePipeline()])
        self.contract = Contract(
            ResolvedWrite,
            RoutePlan,
            requires=("current native contracts", "read-only attempts"),
            failures=("no route", "ambiguous action", "target boundary"),
        )

    def _run(self, resolved: ResolvedWrite, control: Control) -> RoutePlan:
        """Select a command using a frozen view of this write's route history."""
        # Snapshot history once so selection and failure reporting use the same
        # attempt and dispatch state.
        view = self.state.view()
        target, spec = resolved.target, resolved.bound.spec
        self.state.planning = "selection"
        self.state.independent_routes |= target.facts.independent_routes
        request = SelectionRequest(
            target.facts, spec.intent, self.native.policy, view.history, target.needs_editing_evidence
        )
        decision = None
        if self.state.independent_routes:
            if target.facts.binding == spec.target:
                if target.facts.receiver is None and target.facts.actuator is None:
                    for offer in target.facts.primitives:
                        if offer.supported != Knowledge.NO and offer.global_input != Knowledge.YES:
                            self.state.offered[route_key(UnitCommand(offer, spec.target, spec.intent))] = None
                if self.state.minimum and not target.facts.primitives:
                    self.state.address_issue = target.facts.address_issue
                    self.state.actions_complete = target.facts.actions_complete
                if spec.intent.kind == "insert" and not any(
                    offer.unit == "native_text_edit" for offer in target.facts.primitives
                ):
                    self.state.selection_issue = target.facts.selection_issue
            decision = {
                "stage": "selection", "intent": spec.intent.kind, "address": address(spec.target),
                "reason": "noCandidate", "minimum": self.state.minimum,
                "candidates": tuple(
                    {"route": p.click.route_family if p.click is not None else p.unit, "unit": p.unit,
                         "admission": p.click.admission if p.click is not None else None,
                         "global_input": p.global_input.value, "preparation": p.preparation_options,
                         "mechanism": p.mechanism_family, "supported": p.supported.value,
                         "readiness": p.readiness.value, "pending": p.pending}
                    for p in target.facts.primitives
                ),
            }
            self.state.decisions.append(decision)
        try:
            command = super()._run(request, control)
        except ComputerUseError as unavailable:
            last = view.last_route_failure
            if last is not None and unavailable.code in ("input_unavailable", "permission_required"):
                if spec.intent.kind == "click":
                    detail = unavailable.detail
                    if last.detail and last.detail not in detail:
                        detail += f" Previous click attempt: {last.detail}"
                    raise failure(
                        unavailable.code, target.facts.target_label, detail, view.dispatched, view.preparation
                    ) from unavailable
                if (
                    unavailable.code == "input_unavailable" and not target.needs_editing_evidence
                    and target.facts.enabled != Knowledge.NO
                ):
                    previous = failure(
                        last.error_code, target.facts.target_label, last.detail, view.dispatched, view.preparation
                    )
                    if not self.state.independent_routes:
                        raise previous from unavailable
                    # An earlier preparation may have an uncertain outcome
                    # even when the requested input definitely never ran.
                    # Let the Gate see this pass's actual selection gap.
                    self.state.exhaustion_error = previous
            raise
        self.state.planning = ""
        if decision is not None:
            choice = command.primitive
            decision.update(
                reason="prepare" if command.prepare else "selected",
                route=choice.click.route_family if choice.click is not None else choice.unit,
                mechanism=choice.mechanism_family,
            )
        return RoutePlan(resolved, command.primitive, command.prepare, command.foreground, command.click_selection)

    async def _arun(self, resolved: ResolvedWrite, control: Control) -> RoutePlan:
        return self._run(resolved, control)


class RouteExecutionPipeline(Pipeline["RoutePlan", "AttemptOutcome"]):
    """Execute the native unit belonging to the chosen route family.

    Translate the RoutePlan into a command and send it through the shared
    NativeUnitPipeline. Return the unit's AttemptOutcome for progress tracking.

    Attributes:
        native: Driver port used by the selected execution branch.
        state: Write state shared by native-unit execution and progress tracking.
    """

    def __init__(self, native: NativePort, state: WriteRunState) -> None:
        self.native, self.state = native, state
        super().__init__(root=self.build())

    def build(self) -> Step[RoutePlan, AttemptOutcome]:
        native, state = self.native, self.state
        from computer_use.interaction.write.routes.native_unit.passes.build_unit_command import (
            stage as build_unit_command,
        )
        from computer_use.interaction.write.routes.native_unit.pipeline import NativeUnitPipeline
        from computer_use.interaction.write.routes.passes.select_route_family import stage as select_route_family

        # Every family borrows this same native scope and the operation's state.
        unit = NativeUnitPipeline(native, state)
        family_units = {
            "ObjectActionPipeline": ("native_action", "native_selection"),
            "TextEditPipeline": ("native_text_edit", "native_value_replace"),
            "KeyboardPipeline": ("key_sequence",),
            "ClipboardPipeline": ("clipboard_paste",),
            "PointerPipeline": ("pointer_sequence",),
            "NativeScrollPipeline": ("native_scroll",),
            "FocusPreparationPipeline": ("prepare_receiver",),
            "LaunchPipeline": ("launch_application",),
        }
        family = {unit_name: name for name, units in family_units.items() for unit_name in units}
        branches = {name: Sequence(name=name, steps=[build_unit_command(), unit]) for name in family_units}
        return Select(name="RouteExecutionPipeline", selector=select_route_family(family=family), branches=branches)


if TYPE_CHECKING:
    pass
