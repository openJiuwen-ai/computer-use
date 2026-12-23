# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only snapshots of an existing native held gesture."""

from uuid import UUID

from .schema import enum, number, obj, string

_request = obj({"gestureId": string(min=1)})
_state = obj({
    "gestureId": string(min=1),
    "scope": enum("global", "app").nullable().optional(),
    "releaseDispatch": enum("dispatched", "notDispatched").nullable().optional(),
    "state": enum("holding", "released", "expired", "unknown"),
    "remainingMs": number(min=0, max=60000, integer=True).nullable(),
    "timeoutMs": number(min=1000, max=60000, integer=True).nullable(),
    "endReason": enum("explicit_release", "expired", "cancelled", "operation_failed", "connection_closed",
                      "user_takeover").nullable(),
    "position": obj({"x": number(), "y": number()}).nullable(),
    "sampledAtUptimeMs": number(min=0),
})


def decode_drag_state_request(value):
    """Validate before the query is sent; no admission or mouse event is involved."""
    result = _request.parse(value)
    UUID(result["gestureId"])
    return result


def decode_drag_state(value):
    result = _state.parse(value)
    UUID(result["gestureId"])
    if result["endReason"] == "user_takeover" and (
        result.get("scope") != "app" or result.get("releaseDispatch") != "notDispatched"
    ):
        raise ValueError("takeover ends a directed gesture without a synthetic release")
    if result["state"] == "unknown":
        if any(result[key] is not None for key in ("remainingMs", "timeoutMs", "endReason", "position")):
            raise ValueError("unknown gesture cannot carry invented lifecycle state")
    elif any(result[key] is None for key in ("remainingMs", "timeoutMs", "position")):
        raise ValueError("known gesture requires native timing and position")
    elif result["state"] == "holding":
        if result["endReason"] is not None or result["remainingMs"] > result["timeoutMs"]:
            raise ValueError("held gesture has contradictory lifecycle state")
    elif (result["remainingMs"] != 0 or result["endReason"] is None
          or (result["state"] == "expired") != (result["endReason"] == "expired")):
        raise ValueError("ended gesture has contradictory lifecycle state")
    return result
