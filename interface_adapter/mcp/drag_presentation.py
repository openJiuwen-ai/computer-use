# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Presentation of SDK drag results; no dispatch, capture, or gesture registry."""

from computer_use.session.observation_data import observation_data
from computer_use.types import DragFeedback

from .receipts import plain


def error_details(error):
    """Keep stage failures separate from the already executed input."""
    result = {"code": getattr(error, "code", type(error).__name__), "detail": str(error)[:2000]}
    effect = getattr(error, "effect", None)
    if effect is not None:
        result["effect"] = effect
    return result


def observation_details(observation):
    # Capture availability is not delivery authority: only the Runtime's image
    # publisher knows which image and mapping fit in the final tool response.
    result = {"image_capture": "available" if observation is not None and observation.screenshot is not None
              else "unavailable"}
    if observation is None:
        return result
    metadata = observation_data(observation)
    if metadata is not None:
        result.update(
            partial=metadata["partial"], content_available=metadata["content_available"],
            gaps=[{"component": gap.component, "code": gap.code, "detail": gap.detail}
                  for gap in metadata["gaps"]],
            missing_components=sorted({component for record in metadata["window_coverage"]
                                       for component in record["missing"]}),
        )
    return result


def drag_result_record(result, *, scope=None, window=None, target_space=None, error=None, action_number=None):
    """Describe sampled facts, not alignment or the state at the next tool call."""
    feedback = isinstance(result, DragFeedback)
    state = result.gesture if feedback else result
    record = {
        "kind": "move_and_observe" if feedback else "status",
        "scope": scope if scope is not None else (state or {}).get("scope"),
        # The public mapping may be used for later coordinate calculations.
        # Retain the sampled nested position independently for text and metadata.
        "gesture": plain(state),
        "state_basis": "native sample; not renewed or guaranteed current at the next call",
        "coordinates": {"gesture_position_space": "native_screen"},
    }
    if window is not None:
        record["coordinates"]["observation_window"] = window
    if target_space is not None:
        record["coordinates"]["target_space"] = target_space
    if feedback:
        record["action_status"] = result.action["status"] if result.action is not None else None
        if action_number is not None:
            record["action_number"] = action_number
        record["observation"] = observation_details(result.observation)
        for name, failure in (("observation_error", result.observation_error), ("state_error", result.gesture_error)):
            if failure is not None:
                record[name] = error_details(failure)
    if error is not None:
        record["error"] = error_details(error)
    if record["scope"] == "app":
        record["holding_means"] = "owned window-directed event pair; control acceptance unconfirmed"
    return record
