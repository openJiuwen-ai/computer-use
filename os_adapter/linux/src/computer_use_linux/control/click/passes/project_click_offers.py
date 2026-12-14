# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Project retained native contracts; no native preparation or input."""

from copy import deepcopy

from computer_use_linux.control.action.support import equivalent_action


def project_click_offers(operation, result):
    primary = None
    parameters = operation.intent["parameters"]
    has_action_catalogue = (
        operation.action_intent_offers and result["actionsComplete"] and (result["binding"]["node"] is not None)
    )
    if has_action_catalogue and parameters.get("button", "left") == "left" and (parameters.get("count", 1) == 1):
        names = [p["action"]["name"] for p in result["primitives"] if p["unit"] == "native_action"]
        primary = equivalent_action("click", result["nativeRole"], names)
    for primitive in result["primitives"]:
        contract = operation.contracts[primitive["id"]]
        action = primitive["unit"] == "native_action"
        pending = primitive["pending"]
        options = []
        equivalent = action and primitive["action"]["name"] == primary
        if operation.action_intent_offers and action and not equivalent:
            admission, reason = "unavailable", "This AT-SPI action does not implement the requested primary click."
        elif primitive["supported"] != "yes":
            admission, reason = "unavailable", "The selected native mechanism is unavailable."
        elif primitive["readiness"] == "yes":
            admission, reason = "ready", None
        elif "enabled" in pending:
            admission, reason = "unavailable", "The selected control is disabled."
        elif contract.get("revealTarget"):
            admission, reason = "preparationRequired", "The original element needs its page or viewport exposed."
            options = ["background"]
        elif pending == ["foreground"] and not action:
            admission, reason = "preparationRequired", "The selected point is currently covered."
            options = ["foreground"]
        else:
            admission, reason = (
                "insufficientEvidence",
                "The selected mechanism lacks current geometry or target evidence.",
            )
            failure = contract.get("pointerFailure")
            if not action and failure is not None:
                reason += f" {failure['code']}: {failure['detail']}"
        offer = dict(
            routeFamily="linux.atspi.action" if action else "linux.x11.xtest",
            interaction="semantic" if action else "pointer",
            delivery="object_action" if action else "desktop_pointer",
            admission=admission,
            reason=reason,
            preparationOptions=options,
            preferenceProfile="default",
        )
        if equivalent:
            offer["equivalence"] = "elementClick"
        # The same retained offer authorizes dispatch; callers cannot supply or
        # alter a mechanism/target by sending a fresh public record back.
        contract["click"] = deepcopy(offer)
        primitive["click"] = offer
    return result


CONTRACT = {
    "input": ("operation", "result"),
    "output": "input context with click offers",
    "effects": ("RESOURCE",),
    "borrows": ("operation", "result"),
    "writes": ("native operation contracts",),
    "failure_boundary": "no preparation, dispatch, fallback or retry",
}
