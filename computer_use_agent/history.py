# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep useful desktop observations in the model's tool history."""

import re
from collections import defaultdict
from hashlib import sha256
from itertools import pairwise
from typing import NamedTuple

from .outcome import strip_annotation

_HISTORY = "computer_use_observations"
# A later budget pass may drop even the last copy.
_OMITTED = "[An identical full tree appeared in a later tool reply.]"
_OMITTED_IMAGE = (
    "[Screenshot dropped from history: only the most recent captures are kept in "
    "context. Capture the surface again if this one matters.]"
)
_OMITTED_TEXT = (
    "[... {size} characters of this earlier observation were dropped from the model's "
    "history.{hint}]"
)
# Accessibility observations are the other unbounded payload.  A text-only run
# (actual_budget) carried 493,882 tool characters by call 93 -- 158k estimated
# tokens with only three images, so the image cap alone would not have saved it.
# The budget is spent newest-first: what the model is acting on stays whole, and
# only observations it has already moved past are cut down to their opening.
MAX_TOOL_CHARS = 150_000
TOOL_TEXT_HEAD = 800
# Scope-based dedup only collapses repeats of the same window.  A task that
# walks through many windows keeps one image per scope, so history grows without
# bound: run 174447 carried 66 images (105k estimated tokens of 200,766) and the
# gateway answered 413 Payload Too Large after 32 minutes of work.  This cap is
# independent of any scope evidence, so it still applies when the engine sends
# none.
MAX_IMAGES = 8
_APP_HEADER = re.compile(r'^(?:App: "|Window \d+[:,])')
_TREE = re.compile(r"^Tree: (.*)$", re.MULTILINE)


def _digest(text):
    return sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def observation_marks(blocks, marks):
    """Only a unique producer mark on the unmodified block establishes its origin."""
    positions = {}
    if isinstance(marks, list):
        for mark in marks:
            if isinstance(mark, dict) and type(mark.get("index")) is int:
                index = mark["index"]
                positions[index] = mark if index not in positions else None
    return {
        index: mark
        for index, mark in positions.items()
        if mark and 0 <= index < len(blocks) and blocks[index]["type"] == "text"
        and mark.get("sha256") == _digest(blocks[index]["text"])
    }


_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
_WINDOW_LABEL = re.compile(
    r"\n(?:Window \d+:[^\n]*; window=\d+|"
    r"AX: (?:collected|unavailable|not requested|included in host tree); "
    r"Image: (?:collected|unavailable|not requested|included in host image)\.)(?=\n|$)"
)


def observed_text(text):
    """Separate tool headings from UI text in a producer-identified tree."""
    heading = _TREE.search(text)
    mode = heading[1].partition(" ")[0] if heading else ""
    if mode not in ("full", "diff", "unchanged", "partial", "unavailable", "not"):
        return (text,), False
    # Preserve exact quoted application/window names, including member
    # windows after the mode line. Keep all original text for display.
    header = text[:heading.start()]
    parts = _QUOTED.findall(header) if _APP_HEADER.match(header) else [header]
    offset = heading.end()
    for label in _WINDOW_LABEL.finditer(text, offset):
        parts.append(text[offset:label.start()])
        parts.extend(_QUOTED.findall(label[0]))
        offset = label.end()
    parts.append(text[offset:])
    return parts, mode != "full"


def remember_route(message, data):
    """A routed execution already has bounded output and no standalone UI tree."""
    if message is None or not isinstance(data, dict) or not isinstance(data.get("route"), dict):
        return
    route = data["route"]
    if not (route.get("outcome") or {}).get("executions") and route.get("routing_status") != "error":
        return
    content = data.get("content")
    if isinstance(content, str) and message.content == content:
        # Cutting the JSON prefix would drop receipts and any user stop.
        message.metadata[_HISTORY] = {"digest": _digest(content), "observations": []}


def remember_observations(message, result, *, stopped=False):
    # A later operation can fail after a complete observation was delivered.
    # Register its separate tree blocks without discarding errors or receipts.
    if message is None or not isinstance(message.content, str):
        return
    metadata = (result.get("_meta") or {}).get("computer-use") or {}
    history = {"digest": _digest(message.content), "observations": [], "stopped": stopped}
    if stopped or metadata.get("interruptedProgress"):
        # Empty and image-only replies, or a reset with an expanded recovery
        # notice, can carry progress without any separable text blocks.
        message.metadata[_HISTORY] = history
    blocks = result.get("content", ())
    if any(block["type"] not in ("text", "image") for block in blocks):
        return
    text = "\n\n".join(block["text"] for block in blocks if block["type"] == "text")
    content = message.content
    if content != text and not content.startswith(text + "\n\n"):
        content = strip_annotation(content, metadata.get("progress"))
    if not text or (content != text and not content.startswith(text + "\n\n")):
        return
    observations, offset = history["observations"], len(message.content) - len(content)
    marks = metadata.get("observationBlocks")
    positions = observation_marks(blocks, marks)
    for index, block in enumerate(blocks):
        if block["type"] == "text":
            body = block["text"]
            end = offset + len(body)
            identified = _APP_HEADER.match(body)
            recorded = index in positions if "observationBlocks" in metadata else identified
            if recorded and (heading := _TREE.search(body)):
                # Local Element numbers alone do not identify an app/window.
                # Trim older subtrees for budget, never cross-deduplicate them.
                # A provider note can itself contain a verbatim "Tree: full".
                # Multiple possible headings cannot establish a complete view.
                complete = identified and heading[1] == "full" and not _TREE.search(body, heading.end())
                digest = _digest(body) if complete else None
                observations.append((offset, end, digest))
            offset = end + 2
    # A matched MCP reply with no trees still has known evidence boundaries.
    # Its receipts/errors must not fall back to whole-message truncation.
    message.metadata[_HISTORY] = history


def _observation_history(message):
    history = message.metadata.get(_HISTORY) if message.role == "tool" else None
    if history and isinstance(message.content, str) and _digest(message.content) == history["digest"]:
        return history
    return None


def _replace_observations(message, replacements):
    """Replace known tree spans and retain the surrounding evidence boundary."""
    content = message.content
    by_start = {start: replacement for start, _, replacement in replacements}
    retained, pieces = [], []
    shift = cursor = 0
    for start, end, digest in message.metadata[_HISTORY]["observations"]:
        if start in by_start:
            pieces.extend((content[cursor:start], by_start[start]))
            cursor = end
            shift += len(by_start[start]) - (end - start)
        else:
            retained.append((start + shift, end + shift, digest))
    pieces.append(content[cursor:])
    content = "".join(pieces)
    # An empty span list still protects receipts/errors after every tree was
    # omitted. Later text-budget passes must not treat them as a raw tree.
    history = {**message.metadata[_HISTORY], "digest": _digest(content), "observations": retained}
    metadata = {**message.metadata, _HISTORY: history}
    return message.model_copy(update={"content": content, "metadata": metadata})


def compact_observations(messages):
    """Omit exact duplicate full trees while retaining distinct baselines and all diffs."""
    full_texts = set()
    changed = False
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        history = _observation_history(message)
        if history is None:
            continue
        retained, replacements = [], []
        for start, end, digest in history["observations"]:
            if digest is None:
                continue
            if digest in full_texts:
                header = message.content[start:end].partition("\n")[0]
                replacements.append((start, end, header + "\n" + _OMITTED))
            else:
                retained.append(digest)
        # The SDK can keep separate diff baselines for different handles of
        # the same displayed window. Window numbers cannot identify a baseline.
        full_texts.update(retained)
        if replacements:
            messages[index] = _replace_observations(message, replacements)
            changed = True
    return changed


class ScopedImage(NamedTuple):
    scope: str
    url: str
    superseded: bool = False


def compact_screenshots(messages, image_scopes):
    """Keep each scope's latest batch at its most recent capture positions.

    Keeping an identical bitmap at an older position makes the screenshot cap
    age it out while newer observations still refer to it. Replace old images
    with a standalone omission note; the newest batch owns the actual pixels.
    """
    if not image_scopes:
        return {}, trim_screenshots(messages)
    scoped_batches = defaultdict(list)
    for index in range(1, len(messages)):
        message = messages[index]
        # DeepAgent adds tool images in a user message after the tool reply.
        if message.role != "user" or messages[index - 1].role != "tool" or not isinstance(message.content, list):
            continue
        by_scope = defaultdict(list)
        for position, (label, image) in enumerate(pairwise(message.content), start=1):
            if not isinstance(label, dict) or label.get("type") != "text":
                continue
            if not isinstance(image, dict) or image.get("type") != "image_url":
                continue
            text, image_url = label.get("text"), image.get("image_url")
            capture = image_scopes.get(text) if isinstance(text, str) else None
            if capture is not None and isinstance(image_url, dict) and image_url.get("url") == capture.url:
                by_scope[capture.scope].append((index, position, text))
        for scope, batch in by_scope.items():
            scoped_batches[scope].append(batch)

    latest, changes = [], defaultdict(dict)
    for batches in scoped_batches.values():
        latest.extend(batches[-1])
        for batch in batches[:-1]:
            for index, block, _ in batch:
                changes[index][block] = "[Screenshot omitted from history after a newer capture of the same scope.]"
    for index, replacements in changes.items():
        message = messages[index]
        blocks = message.content.copy()
        for position, note in replacements.items():
            blocks[position] = {"type": "text", "text": note}
        messages[index] = message.model_copy(update={"content": blocks})
    superseded = {(i, p) for i, p, label in latest if image_scopes[label].superseded}
    trimmed = trim_screenshots(messages, superseded=superseded)
    retained = {
        label: image_scopes[label] for i, p, label in latest if messages[i].content[p]["type"] == "image_url"
    }
    return retained, trimmed or bool(changes)


def _tool_produced_image(messages, index) -> bool:
    """Whether this message carries a desktop capture from a tool turn.

    Initial user attachments are reference material and must stay in place when
    the history is capped. DeepAgent places tool screenshots in the user message
    that follows a tool reply; those count toward the quota.
    """
    message = messages[index]
    role = getattr(message, "role", "")
    if role == "tool":
        return True
    if role != "user" or index == 0:
        return False
    return getattr(messages[index - 1], "role", "") == "tool"


def trim_screenshots(messages, keep=MAX_IMAGES, *, superseded=()):
    """Keep the most recent tool screenshots, evicting superseded frames first.

    Scope matching cannot bound the history on its own: it needs engine scope
    evidence, and even then it only folds repeats of one window.  This walks
    tool captures and replaces all but the newest ones with a text placeholder.
    User-provided reference images are never part of the quota.
    """
    positions = []
    for index, message in enumerate(messages):
        if not isinstance(message.content, list) or not _tool_produced_image(messages, index):
            continue
        for position, block in enumerate(message.content):
            if isinstance(block, dict) and block.get("type") == "image_url":
                positions.append((index, position))
    if len(positions) <= keep:
        return False
    if superseded:
        positions.sort(key=lambda position: position not in superseded)
    by_message = defaultdict(list)
    for index, position in positions[:-keep] if keep else positions:
        by_message[index].append(position)
    for index, blocks in by_message.items():
        message = messages[index]
        content = list(message.content)
        origin = _observation_history(messages[index - 1]) if message.role == "user" else None
        note = "[Screenshot dropped from history.]" if origin and origin.get("stopped") else _OMITTED_IMAGE
        for position in blocks:
            # The "Image <id>" label travels as its own text block right before
            # the image, so it stays readable without repeating it here.
            content[position] = {"type": "text", "text": note}
        messages[index] = message.model_copy(update={"content": content})
    return True


def _trim_text(content, head, *, stopped=False):
    # An ordinary reread can return only a diff against the discarded view.
    if stopped:
        hint = ""
    elif _APP_HEADER.match(content) and _TREE.search(content):
        hint = " For current state, repeat app.read with full=True in the same scope."
    else:
        hint = " Read the window again if you still need it."
    note = _OMITTED_TEXT.format(size=max(0, len(content) - head), hint=hint)
    trimmed = content[:head] + note
    return trimmed if len(content) > head and len(trimmed) < len(content) else content


def trim_tool_text(messages, budget=MAX_TOOL_CHARS, head=TOOL_TEXT_HEAD):
    """Spend a soft character budget on tool replies, newest observations first.

    Screenshots are capped separately, but a window's accessibility tree is
    also large (often 40–60k characters) and a long run keeps every one of
    them. The latest reply, mapped action evidence and the opening of each
    older tree stay visible even if they alone exceed the budget. One reply
    may contain several windows and independent reads.
    """
    indexes = [
        index
        for index, message in enumerate(messages)
        if getattr(message, "role", "") == "tool" and isinstance(getattr(message, "content", None), str)
    ]
    total = sum(len(messages[index].content) for index in indexes)
    if total <= budget:
        return False
    # Reserve everything that must survive, including receipts in older replies.
    candidates = []
    for index in indexes[:-1]:
        content = messages[index].content
        history = _observation_history(messages[index])
        spans = history["observations"] if history is not None else [(0, len(content), None)]
        for start, end, _ in spans:
            trimmed = _trim_text(content[start:end], head, stopped=history and history.get("stopped"))
            if len(trimmed) < end - start:
                total -= end - start - len(trimmed)
                candidates.append((index, start, end, trimmed, history is not None))

    # Restore entire blocks while they fit. A large tree should not displace
    # another view in the same reply that can still be retained intact.
    replacements = defaultdict(list)
    changed = False
    for index, start, end, trimmed, registered in reversed(candidates):
        cost = end - start - len(trimmed)
        if total + cost <= budget:
            total += cost
            continue
        if registered:
            replacements[index].append((start, end, trimmed))
        else:
            messages[index] = messages[index].model_copy(update={"content": trimmed})
        changed = True
    for index, edits in replacements.items():
        messages[index] = _replace_observations(messages[index], edits)
    return changed
