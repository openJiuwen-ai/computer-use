# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The addressed input extension has no control names, payloads or native identities."""

from .schema import array, boolean, enum, number, obj, string

# Driver-defined route identity. Unit, channel and preparation carry its semantics.
mechanism_family = string(max=64, pattern=r"^[a-z][a-zA-Z0-9]*\Z", patternLabel="input mechanism identifier")
input_progress = obj(
    {
        "unit": enum("utf16", "keyEvent", "command"),
        "planned": number(integer=True, min=1),
        "acceptedAtLeast": number(integer=True, min=0),
        "confirmedAtLeast": number(integer=True, min=0),
        "moreMayHaveRun": boolean(),
        "stopReason": enum(
            "userTakeover",
            "recipientChanged",
            "cancelled",
            "deadline",
            "transport",
            "observation",
            "unavailable",
            "cleanup",
        ).nullable(),
        "held": array(enum("key"), max=1),
    }
)


def validate_mechanism(family, unit, channel, global_input, options, click):
    mechanism_family.parse(family)
    addressed_unit = unit in ("key_sequence", "clipboard_paste", "prepare_receiver")
    keyboard = (channel, global_input) == ("keyboard", "no") and click is None
    background = options is not None and "foreground" not in options
    if not addressed_unit or not keyboard or not background:
        raise ValueError("protocol: an independent input mechanism requires an addressed keyboard contract")


def validate_progress(progress, dispatch, confirmation, cleanup, retry_reason, error_code):
    """Keep one terminal decision. A missing reply cannot certify a zero-length prefix."""
    planned = progress["planned"]
    accepted = progress["acceptedAtLeast"]
    confirmed = progress["confirmedAtLeast"]
    unknown = progress["moreMayHaveRun"]
    reason = progress["stopReason"]
    if not 0 <= confirmed <= accepted <= planned or (progress["unit"] == "command" and planned != 1):
        raise ValueError("protocol: inconsistent input progress bounds")
    if unknown != (dispatch == "unknown") or (unknown and accepted == planned):
        raise ValueError("protocol: input progress does not match the unresolved dispatch")
    completion_mismatch = (dispatch == "dispatched") != (accepted == planned)
    invalid_zero = dispatch == "notDispatched" and accepted != 0
    invalid_partial = dispatch == "partial" and not accepted
    if completion_mismatch or invalid_zero or invalid_partial:
        raise ValueError("protocol: input progress does not match dispatch")
    if confirmation == "confirmed" and confirmed != planned:
        raise ValueError("protocol: incomplete input cannot confirm the request")
    can_hold = cleanup != "complete" and progress["unit"] == "keyEvent" and dispatch != "notDispatched"
    if progress["held"] and not can_hold:
        raise ValueError("protocol: invalid held input state")
    if reason is None:
        if dispatch != "dispatched" or error_code is not None or cleanup != "complete":
            raise ValueError("protocol: interrupted input needs a reason")
    elif not error_code:
        raise ValueError("protocol: an interrupted input step needs an error")
    if retry_reason is not None:
        retriable = reason in ("unavailable", "recipientChanged", "transport", "observation")
        if dispatch != "notDispatched" or cleanup != "complete" or not retriable:
            raise ValueError("protocol: interrupted input cannot authorize another attempt")
