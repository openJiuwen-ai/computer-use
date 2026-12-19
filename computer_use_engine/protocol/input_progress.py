# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The addressed input extension has no control names, payloads or native identities."""

from .schema import array, boolean, enum, number, obj

mechanism_family = enum("virtualRuntime", "documentCommand", "windowMessages", "pasteKey", "localFocus")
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
    allowed = {
        "key_sequence": ("virtualRuntime", "documentCommand", "windowMessages"),
        "clipboard_paste": ("windowMessages", "pasteKey"),
        "prepare_receiver": ("localFocus",),
    }
    if family not in allowed.get(unit, ()) or (
        (channel, global_input) != ("keyboard", "no")
        or click is not None
        or options is None
        or "foreground" in options
    ):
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
    if (dispatch == "dispatched") != (accepted == planned) or (
        dispatch == "notDispatched" and accepted or dispatch == "partial" and not accepted
    ):
        raise ValueError("protocol: input progress does not match dispatch")
    if confirmation == "confirmed" and confirmed != planned:
        raise ValueError("protocol: incomplete input cannot confirm the request")
    if progress["held"] and (cleanup == "complete" or progress["unit"] != "keyEvent" or dispatch == "notDispatched"):
        raise ValueError("protocol: invalid held input state")
    if reason is None and (dispatch != "dispatched" or error_code is not None or cleanup != "complete"):
        raise ValueError("protocol: interrupted input needs a reason")
    if reason is not None and not error_code:
        raise ValueError("protocol: an interrupted input step needs an error")
    if retry_reason is not None and (
        dispatch != "notDispatched" or cleanup != "complete"
        or reason not in ("unavailable", "recipientChanged", "transport", "observation")
    ):
        raise ValueError("protocol: interrupted input cannot authorize another attempt")
