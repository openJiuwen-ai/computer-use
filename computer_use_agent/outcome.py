# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Preserve input effect evidence in the text delivered to the model.

Possible/partial effects and dispatched receipts require observation before a
retry. Missing focus or modal metadata describes an observation, not whether
input was delivered: it must not override those effects or turn a read into an
input failure. Only explicit scope and unsent-input diagnostics establish a
refusal; earlier receipts in the same call still stand.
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
    "SCOPE: this point did not reach the app: it lies outside the captured window scope. "
    "Read the intended window again and select a point within that capture. The same "
    "coordinates against the same frame cannot land.\n\n"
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


def outside_scope(text: str) -> bool:
    """Whether an explicit geometric refusal reports a point outside its scope."""
    return bool(isinstance(text, str) and _SCOPE.search(text))


def unsent_input(text: str) -> bool:
    """Whether the engine refused before sending anything."""
    return bool(isinstance(text, str) and _NOT_SENT.search(text))


def annotate(text: str, *, prior_dispatch: bool = False) -> str:
    """Prefix an uncertain result with the reading the model must apply to it."""
    if unsent_input(text):
        marker = LAST_STEP_UNSENT_MARKER if prior_dispatch else UNSENT_MARKER
        if text.startswith((marker, UNSENT_MARKER, LAST_STEP_UNSENT_MARKER)):
            return text
        return marker + text
    if outside_scope(text):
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
    effect = effect_of(content_like) or effect_of(error_like)
    scoped = outside_scope(content_like) or outside_scope(error_like)
    unsent = unsent_input(content_like) or unsent_input(error_like)
    if effect != _UNCONFIRMED and not scoped and not unsent:
        return dict(data), error
    marked_content = (
        annotate(content_like, prior_dispatch=prior_dispatch)
        if content_like
        else content
    )
    marked_error = (
        annotate(error_like, prior_dispatch=prior_dispatch)
        if error_like
        else annotate(content_like, prior_dispatch=prior_dispatch)
    )
    return {**data, "content": marked_content}, marked_error
