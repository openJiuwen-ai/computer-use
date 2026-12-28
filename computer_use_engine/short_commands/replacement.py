# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Private editor evidence for replacing text that the platform cannot type."""

from computer_use.diagnostics import local_failure
from computer_use.native.semantics import normalize_control_values
from computer_use.protocol.validation import validate_paste_text, validate_text
from computer_use.session.results import display_read_results

from .bindings import element_binding, element_platform, target_snapshot

_VALUE_FIELDS = ("AXValue", "Value.Value")
_TEXT_FIELDS = ("Text.DocumentRange", "Text.text")
_SELECTION_FIELDS = ("AXSelectedTextRange", "AXSelectedTextRanges", "Text.Selection", "Text.selections")


def replacement_shortcut(element, value):
    """Keep native replacement where possible, including CR/LF on Windows."""
    platform = element_platform(element)
    if platform not in ("macos", "windows", "linux"):
        return None
    try:
        validate_text(value, windows=platform == "windows")
        return None
    except ValueError:
        pass
    try:
        validate_paste_text(value)
    except ValueError as error:
        raise local_failure(str(error)) from error
    # The X11 clipboard route rejects larger requests. Do not select the
    # document first if that particular paste cannot be sent.
    if platform == "linux" and len(value.encode("utf-8")) > 64 * 1024:
        raise local_failure("X11 clipboard paste supports at most 64 KiB per operation.", "input_unavailable")
    return "super+a" if platform == "macos" else "ctrl+a"


def _check_editable(node, platform, supplements):
    states = node.get("states") or {}
    if platform == "linux":
        states = normalize_control_values(platform, {**states, "sensitive": supplements.get("linux.sensitive")})
    text = node.get("text") or {}
    read_only = (node.get("control_value") or {}).get("read_only") is True or text.get("read_only") in (True, "mixed")
    if states.get("protected") or "password" in (node.get("role"), node.get("role_detail")):
        raise local_failure("The text is protected. No paste sent.", "input_unavailable")
    if states.get("enabled") is False or states.get("editable") is False or node.get("role") == "static_text":
        raise local_failure("The target is not an enabled editor. No paste sent.", "input_unavailable")
    if read_only or any(
        (span.get("attributes") or {}).get("read_only") in (True, "mixed") for span in text.get("selections") or ()
    ):
        raise local_failure("The text is read-only. No paste sent.", "input_unavailable")


def _editor_gaps(capture, token):
    fields = (*_VALUE_FIELDS, *_TEXT_FIELDS, *_SELECTION_FIELDS, "Text.SelectionBounds", "AXSelectedText")
    evidence = capture.lookup_evidence(fields)
    row = next((item for item in evidence["nodes"] if item["node"] == token), {})
    status = row.get("fieldStatus", {})
    gaps = {key: fact for key, fact in status.items() if fact.get("state") in ("partial", "truncated")}
    # UIA reports its text budget inside each range, even when the top-level
    # field is complete. The geometry variant is a fallback source only.
    values = row.get("values", {})
    selection = values.get("Text.Selection") or values.get("Text.SelectionBounds") or {}
    if selection.get("state") not in (None, "complete") or any(
        "text" in item.get("fieldStatus", {}) for item in selection.get("ranges", ())
    ):
        gaps["Text.Selection"] = {"state": "partial"}
    return gaps


def _editor_node(element):
    target = element_binding(element)
    with display_read_results(lambda _: None):
        view = element.read()
    snapshot = target_snapshot(view, target)
    if snapshot is None:
        raise local_failure("The original editor is missing from the capture.", "stale_target")
    fields = ("role", "role_detail", "states", "text", "control_value", "supplements")
    node = snapshot.capture.node_view(target.node, fields) or {}
    supplements = {item["key"]: item["value"] for item in node.get("supplements") or ()}
    _check_editable(node, element_platform(element), supplements)
    return node, supplements, _editor_gaps(snapshot.capture, target.node)


def _extent(value, text, preview):
    unit = text.get("unit")
    count = text.get("character_count")
    size = None
    if unit == "utf16_code_unit":
        size = len(value.encode("utf-16-le")) // 2
    elif unit == "unicode_codepoint":
        size = len(value)
    # Continuation sizes count UTF-16 units even on providers whose selection offsets do not.
    expected = preview.get("totalUnits") if preview and unit == "utf16_code_unit" else None
    if not preview:
        expected = size
    if count is None:
        count = expected
    if count is None or (expected is not None and count != expected):
        raise local_failure("Cannot establish the full text extent. No paste sent.", "observation_incomplete")
    if size is not None and size > count:
        raise local_failure("The preview exceeds the reported text extent. No paste sent.", "observation_incomplete")
    return count


def _check_empty(node, supplements, gaps):
    """An unavailable document can appear as an empty value despite a nonempty range."""
    text = node.get("text") or {}
    count = (supplements.get("provider.macos.text_capture_count") or {}).get("result")
    spans = text.get("selections") or ()
    if text.get("content") or (node.get("control_value") or {}).get("value"):
        raise local_failure("Nonempty text conflicts with a zero character count.", "observation_incomplete")
    if gaps or text.get("selected_text") or len(spans) > 1:
        raise local_failure("The empty value conflicts with the editor. No paste sent.", "observation_incomplete")
    if isinstance(count, int) and count > 0:
        raise local_failure("The original text is unavailable. No paste sent.", "observation_incomplete")
    for span in (*spans, text.get("caret") or {}):
        if span.get("collapsed") is False or any(span.get(key) for key in ("start", "end", "text")):
            raise local_failure("A range conflicts with the empty editor. No paste sent.", "observation_incomplete")


def _fully_selected(text, supplements, gaps, value, count, preview):
    spans = text.get("selections") or ()
    total = (supplements.get("text.selections.coverage") or {}).get("total")
    if len(spans) != 1 or total not in (None, 1) or any(key in gaps for key in _SELECTION_FIELDS):
        return False
    span = spans[0]
    if span.get("collapsed") is True:
        return False
    selected = text.get("selected_text")
    if limited := gaps.get("AXSelectedText"):
        if limited.get("totalUnits") != count or selected != value:
            return False
    elif selected is not None and (selected != value or preview):
        return False
    if "start" in span or "end" in span:
        return span.get("start") == 0 and span.get("end") == count
    # UIA TextPattern can supply complete range text without character offsets.
    return not preview and span.get("collapsed") is False and span.get("text") == value


def editor_selection(element):
    """Match selection offsets to the same capture's full extent, never to a clipped preview."""
    node, supplements, gaps = _editor_node(element)
    text = node.get("text") or {}
    value = text.get("content")
    fields = _TEXT_FIELDS
    if text.get("content_field") == ["control_value", "value"]:
        value = (node.get("control_value") or {}).get("value")
        fields = _VALUE_FIELDS
    if not isinstance(value, str):
        raise local_failure("Cannot read the original editor text. No paste sent.", "observation_incomplete")
    preview = next((gaps[key] for key in fields if key in gaps), None)
    count = _extent(value, text, preview)
    # Continuation tokens can change across reads of the same value.
    original = value, text.get("unit"), count
    if not count:
        _check_empty(node, supplements, gaps)
        return original, True
    return original, _fully_selected(text, supplements, gaps, value, count, preview)
