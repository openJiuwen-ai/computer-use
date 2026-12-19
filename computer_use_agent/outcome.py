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
from collections.abc import Mapping
from typing import Any

from computer_use.errors import confirmed_no_requested_input

_UNCONFIRMED = "unconfirmed"
_NONE = "none"

_EFFECT = re.compile(r"^Effect:\s*(none|possible|partial)\b", re.MULTILINE)
_RECEIPT = re.compile(r"^Action \[(dispatched|unknown|uncertain)\b", re.MULTILINE)
_BARE = re.compile(r"^dispatched$", re.MULTILINE)
_SCOPE = re.compile(
    r"outside the (?:selected window's captured scope|captured windows|confirmed visible)",
    re.IGNORECASE,
)
# Only match the diagnostic line. Observations can contain the same words.
_NOT_SENT = re.compile(r"no requested (?:click|input|key|text) (?:was )?sent\b", re.IGNORECASE)
_VIEWPORT = re.compile(r"viewport progress|bounded scroll preparation", re.IGNORECASE)

MARKER = (
    "OUTCOME: unconfirmed - the input may already have been delivered; this is not the same as "
    '"nothing happened". Never repeat this action to test it. Read the affected control or destination list. '
    "For a submission, check the saved records before any retry. If the requested record is there, "
    "stop submitting and report any duplicates. A toggle counts once. If it already has the requested "
    "state, stop because a second click undoes the first.\n\n"
)

SCOPE_MARKER = (
    "SCOPE: this point did not reach the app: it lies outside the captured window scope. "
    "Read the intended window again and select a point within that capture. The same "
    "coordinates against the same frame cannot land.\n\n"
)

UNSENT_MARKER = (
    "NOT SENT. The requested input was not dispatched. Preparation may have changed focus, "
    "selection or the visible area. Check the affected state before continuing.\n\n"
)

LAST_STEP_UNSENT_MARKER = (
    "NOT SENT (last step only). Earlier actions still count. Preparation for the last step "
    "may also have changed the app. Check the affected state before continuing.\n\n"
)

_VIEWPORT_HINT = (
    "Scroll the control into view and read the window again. Use the fresh reference if the old one is stale.\n\n"
)


def strip_annotation(text: str) -> str:
    """Remove one exact agent-owned prefix when matching original tool evidence."""
    for marker in (MARKER, SCOPE_MARKER, UNSENT_MARKER, LAST_STEP_UNSENT_MARKER):
        if text.startswith(marker):
            original = text[len(marker):]
            if marker in (UNSENT_MARKER, LAST_STEP_UNSENT_MARKER):
                return original.removeprefix(_VIEWPORT_HINT)
            return original
    return text


def _receipts(progress: Mapping[str, Any] | None) -> tuple[dict, ...]:
    if not isinstance(progress, Mapping):
        return ()
    items = progress.get("receipts")
    if not isinstance(items, list):
        return ()
    return tuple(item for item in items if isinstance(item, dict))


def effect_of(text: str) -> str | None:
    """Classify a tool result as ``none``, ``unconfirmed`` or unknown (``None``)."""
    if not isinstance(text, str) or not text:
        return None
    effects = {value for value in _EFFECT.findall(text)}
    unconfirmed = bool(effects & {"possible", "partial"} or _RECEIPT.search(text) or _BARE.search(text))
    # An unsent request can still have preparation or cleanup effects.
    if unconfirmed:
        return _UNCONFIRMED
    if effects:
        return _NONE
    return None


def outside_scope(text: str) -> bool:
    """Whether an explicit geometric refusal reports a point outside its scope."""
    return bool(isinstance(text, str) and _SCOPE.search(text))


def _marker(text, *, prior_dispatch=False, failure=None):
    """Separate dispatch of the requested operation from effects of preparation."""
    failure = failure or {}
    impact = failure.get("impact")
    receipt = failure.get("receipt") or {}
    if receipt.get("status") in ("dispatched", "verified") or failure.get("effect") == "partial":
        return MARKER
    # At the block limit MCP appends the terminal error to earlier output. Only
    # the current diagnostic can establish a refusal, never a printed old error.
    start = text.rfind("\nComputerUseError:") + 1
    diagnostic = text[start:] if text.startswith("ComputerUseError:", start) else ""
    reason = diagnostic.partition("\n")[0]
    if (not impact and _NOT_SENT.search(reason)) or confirmed_no_requested_input(impact):
        marker = LAST_STEP_UNSENT_MARKER if prior_dispatch else UNSENT_MARKER
        if _VIEWPORT.search(reason):
            marker += _VIEWPORT_HINT
        return marker
    if failure.get("effect") == "possible" or effect_of(diagnostic or text) == _UNCONFIRMED:
        return MARKER
    if outside_scope(reason):
        return SCOPE_MARKER
    return ""


def annotate(text: str, *, prior_dispatch: bool = False) -> str:
    """Prefix an uncertain result with the reading the model must apply to it."""
    if strip_annotation(text) != text:
        return text
    return _marker(text, prior_dispatch=prior_dispatch) + text


def annotate_result(data: Mapping[str, Any], error: Any) -> tuple[dict, Any]:
    """Return the payload and error text a tool call should expose to the model."""
    progress = data.get("execution_progress") if isinstance(data.get("execution_progress"), Mapping) else {}
    # The result carries detailed input impact. The recovery summary omits it.
    raw = data.get("mcp_result", {})
    metadata = raw.get("_meta", {}).get("computer-use", {})
    failure = metadata.get("failure") or progress.get("failure") or {}
    content = data.get("content")
    content_like = content if isinstance(content, str) else ""
    error_like = error if isinstance(error, str) else ""
    # Progress retains only eight receipts. A later failure must not erase
    # earlier dispatches, even when the first action has left that window.
    receipts = _receipts(metadata) or _receipts(progress)
    dispatched = any(item.get("status") == "dispatched" for item in receipts)
    if "receipts" not in metadata and "receipts" not in progress:
        dispatched = bool(_RECEIPT.search(content_like) or _BARE.search(content_like))
    marker = MARKER if dispatched else ""
    if failure or progress.get("isError") or progress.get("completion") != "finished":
        blocks = raw.get("content")
        last = blocks[-1].get("text", "") if blocks else error_like or content_like
        prior = dispatched or any(item.get("status") == "verified" for item in receipts)
        marker = _marker(metadata.get("terminalDiagnostic") or last, prior_dispatch=prior, failure=failure) or marker
    if not marker:
        return dict(data), error

    def prefix(text):
        return text if strip_annotation(text) != text else marker + text

    return {**data, "content": prefix(content_like) if content_like else content}, prefix(error_like or content_like)
