# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Separate an uncertain input effect from a failure that changed nothing.

The engine reports several different outcomes through the same failure channel:

* ``Effect: none`` - the requested input was never delivered;
* ``Effect: possible`` / ``Effect: partial`` / ``Action [dispatched]`` - the
  input was submitted but its effect could not be confirmed;
* a plain error - the request was rejected before any input.

All of them arrive as ``isError``, so the agent sees one red "failed" label. A
model that reads "failed" retries; on an uncertain write that retry is a second
business event. The runs show both shapes: a click reported as dispatched was
repeated on the same element, and a submit that reported ``Effect: possible``
produced a duplicate payment.

Two of them also arrive with no address for the input at all: a point outside
the captured frame, and a window the engine cannot name - a dialog whose title
is empty and whose type reads ``modal unknown``, or a receipt that says
``Reported input window: unknown``. The keystroke then lands nowhere, the app
keeps the state it had, and a model reading "failed, no effect" retries the same
keys against the same frame six times while the dialog stays untouched.

The engine already knows which case it is. This module carries that knowledge
into the text the model reads, instead of leaving it to a prompt rule that has
to guess. Markers are applied per call from both the rendered text and, when
present, ``execution_progress`` receipts so a later refused step cannot erase an
earlier dispatch, and a read-only observation cannot be misread as lost input.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

_UNCONFIRMED = "unconfirmed"
_NONE = "none"

_EFFECT = re.compile(r"^Effect:\s*(none|possible|partial|confirmed|complete)\b", re.MULTILINE)
_RECEIPT = re.compile(r"^Action \[(dispatched|unknown|uncertain)\b", re.MULTILINE)
_BARE = re.compile(r"^dispatched$", re.MULTILINE)
_SCOPE = re.compile(
    r"outside the (?:selected window's captured scope|captured windows|confirmed visible)",
    re.IGNORECASE,
)
# A window that reports a dialog it cannot enumerate, plus the receipt that says
# it could not attribute the input to any window. The listing prints
# ``(main, current, modal unknown, not expanded)`` for the window being held and
# ``(modal unknown, parent=1)`` for the dialog as a separate entry: the first is
# a modal sitting on the window you are typing into, the second is just another
# window in the list. Only the first means the keystrokes are being swallowed.
_UNOWNED = re.compile(r"input window:\s*unknown|modal unknown, not expanded", re.IGNORECASE)
# The native click path gives up when it cannot bring an element into the
# viewport: the control exists, the preparation moved the document a little, and
# no input was sent. It still reports ``Effect: possible``, so the model reads a
# click that may have landed, re-reads, finds nothing, and retries the same stale
# handle (community_meal sent one Publish element four times, then scrolled for
# the rest of its budget). Nothing was sent; say so and name the way forward.
_NOT_SENT = re.compile(r"no requested (?:click|input|key|text) sent", re.IGNORECASE)

MARKER = (
    "OUTCOME: unconfirmed - the input may already have been delivered; this is not the same as "
    '"nothing happened". Read the surface, or the list the action writes to, before acting again. '
    "Never repeat this action to find out whether it landed. A toggle - like, save, star, switch - "
    "counts once: if the control already reads the state you wanted, stop, because a second "
    "dispatch undoes the first and the event count is scored with the state.\n\n"
)

SCOPE_MARKER = (
    "SCOPE: the input did not reach the app - either the point lies outside the frame you are "
    "holding, or the window you are acting on reports a dialog it cannot enumerate and no window "
    "it can attribute the input to. A dialog sitting on that window owns the keystrokes: bring it "
    "into the capture (the whole desktop, or the dialog's own window), confirm the field took the "
    "text, and judge the edit on the document it changes, not on the dialog having opened. The "
    "same coordinates against the same frame cannot land.\n\n"
)

UNSENT_MARKER = (
    "NOT SENT: nothing was clicked - the control exists but sits outside the area the engine "
    "could bring into view, so the app is unchanged and there is no effect to verify. Scroll the "
    "form or its list until the control is on screen, read the window again, and click the "
    "element that read returns: the handle from an earlier frame is stale and cannot be prepared. "
    "Scrolling further in the same frame will not give the old handle a viewport.\n\n"
)

LAST_STEP_UNSENT_MARKER = (
    "NOT SENT (last step only): a later action in this call was refused before input left the "
    "agent. Earlier Action [dispatched]/verified receipts in the same result still stand — "
    "read those surfaces before repeating them. For the refused step, scroll into view, re-read, "
    "and click the element from the new frame.\n\n"
)


def strip_annotation(text: str) -> str:
    """Remove one exact agent-owned prefix when matching original tool evidence."""
    for marker in (MARKER, SCOPE_MARKER, UNSENT_MARKER, LAST_STEP_UNSENT_MARKER):
        if text.startswith(marker):
            return text[len(marker):]
    return text


def _receipts(progress: Mapping[str, Any] | None) -> tuple[dict, ...]:
    if not isinstance(progress, Mapping):
        return ()
    items = progress.get("receipts")
    if not isinstance(items, list):
        return ()
    return tuple(item for item in items if isinstance(item, dict))


def _prior_dispatch(progress: Mapping[str, Any] | None) -> bool:
    return any(str(item.get("status") or "") in ("dispatched", "verified") for item in _receipts(progress))


def _write_signal(text: str) -> bool:
    """Whether the text carries an error, effect, receipt, or refused-input marker."""
    return any((
        "ComputerUseError" in text,
        _EFFECT.search(text),
        _RECEIPT.search(text),
        _NOT_SENT.search(text),
    ))


def _write_failure(progress: Mapping[str, Any] | None, error: Any, text: str) -> bool:
    failure = progress.get("failure") if isinstance(progress, Mapping) else None
    if isinstance(failure, Mapping) and failure:
        return True
    if isinstance(error, str) and error.strip():
        return True
    return _write_signal(text)


def effect_of(text: str) -> str | None:
    """Classify a tool result as ``none``, ``unconfirmed`` or unknown (``None``)."""
    if not isinstance(text, str) or not text:
        return None
    effects = {value for value in _EFFECT.findall(text)}
    unconfirmed = bool(effects & {"possible", "partial"} or _RECEIPT.search(text) or _BARE.search(text))
    # "no requested X sent" means nothing left the agent. The native path still
    # prints Effect: possible on that refusal — ignore that false label. An
    # Action [dispatched] earlier in the same call still counts as unconfirmed.
    if _NOT_SENT.search(text):
        return _UNCONFIRMED if (_RECEIPT.search(text) or _BARE.search(text)) else _NONE
    if unconfirmed:
        return _UNCONFIRMED
    if effects:
        return _NONE
    return None


def unowned_input(text: str, *, write_context: bool = False) -> bool:
    """Whether the input had no window it could land in.

    Geometric out-of-scope errors always count. ``Reported input window: unknown``
    and ``modal unknown, not expanded`` only count when a write was attempted —
    the same phrases appear on read-only observations and must keep their
    original meaning there.
    """
    if not isinstance(text, str) or not text:
        return False
    if _SCOPE.search(text):
        return True
    if not _UNOWNED.search(text):
        return False
    if not write_context:
        return True
    return _write_signal(text)


def unsent_input(text: str) -> bool:
    """Whether the engine refused before sending anything."""
    return bool(isinstance(text, str) and _NOT_SENT.search(text))


def annotate(text: str, *, write_context: bool = False, prior_dispatch: bool = False) -> str:
    """Prefix an uncertain result with the reading the model must apply to it."""
    if unsent_input(text):
        marker = LAST_STEP_UNSENT_MARKER if prior_dispatch else UNSENT_MARKER
        if text.startswith((marker, UNSENT_MARKER, LAST_STEP_UNSENT_MARKER)):
            return text
        return marker + text
    if unowned_input(text, write_context=write_context):
        if write_context and not _SCOPE.search(text) and not _write_signal(text):
            return text
        return text if text.startswith(SCOPE_MARKER) else SCOPE_MARKER + text
    if effect_of(text) != _UNCONFIRMED:
        return text
    if text.startswith(MARKER):
        return text
    return MARKER + text


def annotate_result(data: Mapping[str, Any], error: Any) -> tuple[dict, Any]:
    """Return the payload and error text a tool call should expose to the model."""
    progress = data.get("execution_progress") if isinstance(data.get("execution_progress"), Mapping) else None
    prior_dispatch = _prior_dispatch(progress)
    content = data.get("content")
    content_like = content if isinstance(content, str) else ""
    error_like = error if isinstance(error, str) else ""
    combined = "\n".join(part for part in (content_like, error_like) if part)
    write_context = _write_failure(progress, error, combined) or prior_dispatch
    effect = effect_of(content_like) or effect_of(error_like)
    scoped = unowned_input(content_like, write_context=True) or unowned_input(error_like, write_context=True)
    if scoped and not write_context and not _SCOPE.search(combined):
        scoped = False
    unsent = unsent_input(content_like) or unsent_input(error_like)
    if effect != _UNCONFIRMED and not scoped and not unsent:
        return dict(data), error
    marked_content = (
        annotate(content_like, write_context=write_context, prior_dispatch=prior_dispatch)
        if content_like
        else content
    )
    marked_error = (
        annotate(error_like, write_context=write_context, prior_dispatch=prior_dispatch)
        if error_like
        else annotate(content_like, write_context=write_context, prior_dispatch=prior_dispatch)
    )
    return {**data, "content": marked_content}, marked_error
