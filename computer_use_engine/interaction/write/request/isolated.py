# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind foreground input on the isolated desktop to the original API target."""

from contextlib import nullcontext

from computer_use.diagnostics import local_failure
from computer_use.interaction.global_input import empty_text_input, execute_global_receipt
from computer_use.interaction.write.request.model import ActionPlan
from computer_use.native.contracts import Binding, GlobalTarget, Intent
from computer_use.native.transport import encode_target
from computer_use.pipeline import Contract, Effect, Pass


def isolated_object_write(controller):
    async def dispatch(plan, _control):
        return await isolated_write(controller.port, plan)

    return Pass("IsolatedObjectWrite", dispatch, Contract(ActionPlan, dict, frozenset(Effect)))


async def isolated_write(port, plan):
    request, target = plan.request, plan.target
    intent = plan.mechanism or request.intent
    if not isinstance(target, Binding) or target.surface is None:
        raise local_failure(
            "the isolated desktop needs a bound window or element for this operation", "input_unavailable"
        )
    if request.path:
        raise local_failure("this deferred target must be resolved on the isolated desktop", "unsupported_operation")
    if intent.kind not in (
        "click",
        "scroll",
        "drag",
        "insert",
        "key",
        "paste",
        "replace",
        "focus",
        "openMenu",
        "action",
    ):
        raise local_failure(f"isolated foreground {intent.kind} is unavailable", "unsupported_operation")
    parameters = dict(intent.parameters)
    if request.intent.kind == "closeWindow":
        parameters = {}
        scope_kind = "closeControl"
    elif request.forward_current:
        scope_kind = "container"
    elif request.snapshot is not None or target.node is not None and intent.kind in ("click", "scroll", "drag"):
        scope_kind = "element"
    elif target.root_window is None:
        scope_kind = "application"
    else:
        scope_kind = "window"
    parameters.pop("pointerOnly", None)
    parameters["isolatedTarget"] = {
        "target": encode_target(target),
        "scope": scope_kind,
    }

    def already_satisfied(step):
        if intent.kind in ("openMenu", "action"):
            return step.satisfied_intent == "openMenu"
        return empty_text_input(intent) or intent.kind in ("focus", "replace")

    scope = GlobalTarget(target.session)
    budget = nullcontext(plan.remaining) if plan.remaining is not None else port.calls.claim(30000)
    with budget as remaining:
        return await execute_global_receipt(
            port, scope, Intent(intent.kind, parameters, global_input=True), remaining,
            foreground_requested=True,
            accepts_confirmed_noop=already_satisfied,
        )
