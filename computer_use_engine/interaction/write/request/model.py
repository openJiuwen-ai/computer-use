# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

from computer_use.interaction.requests import ExecuteAction

if TYPE_CHECKING:
    from computer_use.interaction.records import Remaining
    from computer_use.native.contracts import Binding, Intent, OperationTarget
    from computer_use.protocol.records import Record
    from computer_use.session.results import PendingObservation
    from computer_use.session.state import AppState
    from computer_use.types import Observation, ObservationError, WindowInfo


@dataclass(frozen=True)
class ActionPlan:
    """Controller action paired with its App reconciliation and call-budget requirements.

    Attributes:
        request: Original API operation and target scope.
        state: App state needed for keyboard input or element-path reconciliation.
        reconcile: Whether to refresh the App's selected working-window scope before execution.
        remaining: Borrowed budget callback supplied by the reconciliation call scope.
        target: Native target used when the action reaches the write engine.
        mechanism: Lowered mechanism intent, while request retains the public operation.
        close_recovery_root: Original window relation source for one effect-free close refresh.
    """

    request: ExecuteAction
    state: AppState | None = None
    reconcile: bool = False
    remaining: Remaining | None = None
    target: OperationTarget | None = None
    mechanism: Intent | None = None
    close_recovery_root: Binding | None = None

    def native_intent(self) -> Intent:
        """Translate only the addressed element's observed key at dispatch."""
        intent = self.mechanism or self.request.intent
        snapshot = self.request.snapshot
        if intent.kind == "action" and snapshot and self.mechanism is None:
            key = intent.parameters["action"]
            name = snapshot.get("action_aliases", {}).get(key)
            if name is not None:
                return replace(intent, parameters={"action": name}, action_key=key)
        return intent


@dataclass(frozen=True)
class ObservedAction:
    """Keep the authoritative write receipt separate from its optional read result."""

    receipt: Record | None
    observation: Observation | None = None
    observation_status: Literal["available", "partial", "unavailable", "not_requested"] = "unavailable"
    observation_error: ObservationError | None = None
    window_lifecycle: Literal["observed", "closed", "unknown", "not_applicable"] = "unknown"
    choices: tuple[WindowInfo, ...] = ()
    pending: PendingObservation | None = None
