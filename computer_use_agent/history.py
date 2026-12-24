# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep useful desktop observations in the model's tool history."""

import re
from collections import defaultdict
from hashlib import sha256
from itertools import pairwise
from typing import NamedTuple

from computer_use.protocol.primitives import is_exact_type

from .outcome import strip_annotation

_HISTORY = "computer_use_observations"
# A later budget pass may drop even the last copy.
_OMITTED = "[An identical full tree appeared in a later tool reply.]"
_OMITTED_BLOCK = "[Tree omitted from history.]"
_OMITTED_REPEAT = "[Tree omitted]"
_MISSING_CONTEXT = "\n[Earlier tree missing. Repeat this read with full=True in the same scope.]"
_OMITTED_IMAGE = (
    "[Screenshot dropped from history: only the most recent captures are kept in "
    "context. Capture the surface again if this one matters.]"
)
_OMITTED_TRANSIENT_IMAGE = (
    "[Screenshot omitted from history: this frame was a tooltip, preview, stale "
    "mapping, or a window the same app no longer shows.]"
)
_WINDOW_IMAGE = re.compile(r"Image: window (\d+)x(\d+) px")
_WINDOW_REF = re.compile(r"Window reference: (\d+)")
_APP_ID = re.compile(r"application:([0-9a-f]+)")
_WINDOW_MENTION = re.compile(r"(?:Window(?: references?)?:?\s+|window=)(\d+)\b")
_OBSERVATION = re.compile(r'(?:^Window \d+:)|(?:^App: ")', re.MULTILINE)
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
_WINDOW_SCOPE = re.compile(r'^Window \d+[:,].*App: "', re.MULTILINE)
_APP_SCOPE = re.compile(r'^App: "', re.MULTILINE)
_APP_HEADER = re.compile(r'^(?:App: "|Window \d+[:,])')
_ELEMENT_HEADER = re.compile(r"^Element \d+:\nTree: ")
_TREE = re.compile(r"^Tree: (.*)$", re.MULTILINE)
_TREE_HEADER = re.compile(r'^(?:Window \d+[:,]|App: ")')


def _compaction_identity(span):
    """Identify the window even when an OCR legend is delivered before the tree."""
    from .state import window_identity

    identity = window_identity(span)
    if identity is not None or not isinstance(span, str):
        return identity
    lines = span.splitlines()
    for index, line in enumerate(lines):
        if _TREE_HEADER.match(line):
            return window_identity("\n".join(lines[index:]))
    return None


_OMITTED_SUPERSEDED = (
    "[An earlier observation of this window is omitted: a newer capture of the same "
    "window is retained later in history.]"
)
_SUMMARY_KEYS = (
    "Document text",
    "selected",
    "个项目",
    "个字符",
    "Foreground:",
    "Item status",
    "Display is",
    "显示为",
)
_BASELINE_TREE = re.compile(r"^Tree: (?:full|diff)\b", re.MULTILINE)


def _digest(text):
    return sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def observation_marks(blocks, marks):
    """Only a unique producer mark on the unmodified block establishes its origin."""
    positions = {}
    if isinstance(marks, list):
        for mark in marks:
            if isinstance(mark, dict) and is_exact_type(mark.get("index"), int):
                index = mark["index"]
                positions[index] = mark if index not in positions else None
    verified = {}
    for index, mark in positions.items():
        if not mark or not 0 <= index < len(blocks):
            continue
        block = blocks[index]
        if block["type"] == "text" and mark.get("sha256") == _digest(block["text"]):
            verified[index] = mark
    return verified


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
        selection = route.get("selection") or {}
        executions = (route.get("outcome") or {}).get("executions") or ()
        # Keep a write and the following verification on the same baseline.
        # If the routed reply disappears, the next public read must stand alone.
        observed = selection.get("kind") == "gui" or any(item.get("observation") for item in executions)
        message.metadata[_HISTORY] = {"digest": _digest(content), "observations": [], "routed": observed}


def _tree_contexts(blocks, metadata, positions):
    """A context cannot qualify a receipt, a print or a stale producer mark as a tree."""
    contexts = {}
    for index, row in observation_marks(blocks, metadata.get("observationContext")).items():
        parents = row.get("requires")
        token = row.get("id")
        mode = row.get("mode")
        if index not in positions or not isinstance(token, str) or not token:
            continue
        if mode not in ("full", "diff", "unchanged") or not isinstance(parents, list):
            continue
        if mode == "full" and parents:
            continue
        if not all(isinstance(item, str) and item and item != token for item in parents):
            continue
        contexts[index] = {"id": token, "requires": tuple(parents), "mode": mode}
        if mode == "unchanged" and parents:
            contexts[index]["unchanged_digest"] = row["sha256"]
    return contexts


def _prefixed_trees(body, terminal):
    """Locate window trees after a printed prefix in an unmarked legacy reply."""
    region = body.partition("\n\n")[0] if terminal else body
    starts = sorted(match.start() for pattern in (_WINDOW_SCOPE, _APP_SCOPE) for match in pattern.finditer(region))
    for start, end in pairwise([*starts, len(region)]):
        if _TREE.search(region, start, end):
            yield start, end


def remember_observations(message, result, *, stopped=False, display_blocks=None):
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
    # Authenticate producer marks on the original content. Record offsets in
    # the compact text that the model actually saw, with identical block order.
    original = result.get("content", ())
    blocks = original if display_blocks is None else display_blocks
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
    positions = observation_marks(original, marks)
    contexts = _tree_contexts(original, metadata, positions)
    for index, block in enumerate(blocks):
        if block["type"] == "text":
            body = block["text"]
            end = offset + len(body)
            identified = _APP_HEADER.match(body)
            marked = "observationBlocks" in metadata
            recorded = index in positions if marked else identified or _ELEMENT_HEADER.match(body)
            heading = _TREE.search(body) if recorded and index not in contexts else None
            if index in contexts:
                # A real full tree can start with a bare row. Its text digest
                # alone cannot substitute another handle's delivery lineage.
                observations.append((offset, end, None))
                history.setdefault("contexts", {})[offset] = contexts[index]
            elif heading:
                # Local Element numbers alone do not identify an app/window.
                # Trim older subtrees for budget, never cross-deduplicate them.
                # A provider note can itself contain a verbatim "Tree: full".
                # Multiple possible headings cannot establish a complete view.
                terminal = not marked and result.get("isError") and block is blocks[-1] and "\n\n" in body
                if terminal:
                    end = offset + len(body.partition("\n\n")[0])
                full = not terminal and identified and heading[1] == "full"
                complete = full and not _TREE.search(body, heading.end())
                digest = _digest(body) if complete else None
                observations.append((offset, end, digest))
            elif not marked and not recorded:
                # Legacy servers may include a printed prefix in the tree block.
                terminal = result.get("isError") and block is blocks[-1]
                for start, stop in _prefixed_trees(body, terminal):
                    observations.append((offset + start, offset + stop, None))
            offset += len(body) + 2
    # A matched MCP reply with no trees still has known evidence boundaries.
    # Its receipts/errors must not fall back to whole-message truncation.
    message.metadata[_HISTORY] = history


def _observation_history(message):
    history = message.metadata.get(_HISTORY) if message.role == "tool" else None
    if history and isinstance(message.content, str) and _digest(message.content) == history["digest"]:
        # JSON storage converts the offset keys to strings, but block
        # boundaries remain numeric. Use only offsets in the verified spans.
        contexts = history.get("contexts", {})
        if any(isinstance(key, str) for key in contexts):
            restored = {}
            for start, _, _ in history["observations"]:
                if start in contexts or str(start) in contexts:
                    restored[start] = contexts.get(start, contexts.get(str(start)))
            history = {**history, "contexts": restored}
        return history
    return None


def tree_evidence(messages):
    """Identify the full trees and changes still present in the model's history."""
    for message in messages:
        history = _observation_history(message)
        if history is None:
            continue
        if history.get("routed"):
            yield message.tool_call_id, history["digest"]
        for start, end, digest in history["observations"]:
            context = history.get("contexts", {}).get(start)
            if context and context["mode"] in ("full", "diff"):
                yield context["id"]
            elif digest is not None:
                # An identical full tree retained in a later reply can replace this one.
                yield digest
            elif _BASELINE_TREE.search(message.content, start, end):
                # The same change can recur in different steps of a sequence.
                yield message.tool_call_id, _digest(message.content[start:end])


def _replace_observations(message, original, by_start, *, gaps=(), retain_replaced=False):
    """Replace known tree spans and retain the surrounding evidence boundary."""
    content = message.content
    retained, pieces, contexts = [], [], {}
    shift = cursor = 0
    for start, end, digest in original["observations"]:
        context = original.get("contexts", {}).get(start)
        if start in by_start:
            if retain_replaced:
                retained.append((start + shift, start + shift + len(by_start[start]), None))
            pieces.extend((content[cursor:start], by_start[start]))
            cursor = end
            shift += len(by_start[start]) - (end - start)
        else:
            position = start + shift
            if start in gaps:
                pieces.extend((content[cursor:end], _MISSING_CONTEXT))
                cursor = end
                shift += len(_MISSING_CONTEXT)
                context = {**context, "gap": True}
            retained.append((position, end + shift, digest))
            if context is not None:
                contexts[position] = context
    pieces.append(content[cursor:])
    content = "".join(pieces)
    # An empty span list still protects receipts/errors after every tree was
    # omitted. Later text-budget passes must not treat them as a raw tree.
    history = {**original, "digest": _digest(content), "observations": retained, "contexts": contexts}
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
        retained, replacements = [], {}
        for start, end, digest in history["observations"]:
            if digest is None:
                continue
            if digest in full_texts:
                header = message.content[start:end].partition("\n")[0]
                replacements[start] = header + "\n" + _OMITTED
            else:
                retained.append(digest)
        # The SDK can keep separate diff baselines for different handles of
        # the same displayed window. Window numbers cannot identify a baseline.
        full_texts.update(retained)
        if replacements:
            messages[index] = _replace_observations(message, history, replacements)
            changed = True
    return changed


def _summarize_tree(tree):
    lines = tree.splitlines()
    kept = lines[:8]
    for line in lines[8:]:
        if any(key in line for key in _SUMMARY_KEYS):
            kept.append(line[:240])
        if sum(len(item) + 1 for item in kept) >= 800:
            break
    kept.append(_OMITTED_SUPERSEDED)
    summary = "\n".join(kept)
    return summary if len(summary) < len(tree) else tree


def compact_superseded_observations(messages):
    """Keep the current baseline of each window and summarize older captures.

    Cross-application tasks revisit Explorer, dialogs and editors. Exact-tree
    dedup leaves every changed directory listing in history. App name plus
    window number identifies the surface even after the caption changes.
    The latest reply and the latest full-tree baseline stay whole so the
    model can still read current element IDs and interpret a following diff.
    Earlier captures of that window shrink to headers and key facts. A
    dialog or other window that a later read of the same app no longer
    lists is summarized even if it was that window's last full tree.
    """
    found = []
    latest_message = {}
    latest_full = {}
    latest_app_message = {}
    app_mentions = {}
    for index, message in enumerate(messages):
        history = _observation_history(message)
        if history is None or history.get("stopped"):
            continue
        for start, end, _digest in history["observations"]:
            span = message.content[start:end]
            # An unchanged reply refers back to the last view, including its diff.
            heading = _TREE.search(span)
            if not heading or heading[1].partition(" ")[0] == "unchanged":
                continue
            identity = _compaction_identity(span)
            if identity is None:
                continue
            is_full = heading[1] == "full"
            found.append((index, start, end, identity, is_full))
            latest_message[identity] = index
            if is_full:
                latest_full[identity] = index
            app = identity[0]
            latest_app_message[app] = index
            app_mentions.setdefault(app, []).append((index, span))
    changed = False
    by_message = {}
    for index, start, end, identity, is_full in found:
        app, window = identity
        closed = False
        if window.startswith("#") and latest_app_message.get(app, index) > index:
            number = window[1:]
            closed = not any(
                later > index and re.search(rf"Window {number}\b", text)
                for later, text in app_mentions.get(app, ())
            )
        # A single reply can carry more than one tree of the same window.
        # Those trees stay until a later reply captures that window again.
        if latest_message.get(identity) == index and not closed:
            continue
        # Keep the newest full tree: later diffs are written against it.
        if is_full and latest_full.get(identity) == index and not closed:
            continue
        summary = _summarize_tree(messages[index].content[start:end])
        if summary == messages[index].content[start:end]:
            continue
        by_message.setdefault(index, {})[start] = summary
    # A retained diff still needs the producer baseline it was written against.
    id_at, requires, pending = {}, {}, []
    for index, message in enumerate(messages):
        history = _observation_history(message)
        if history is None:
            continue
        replaced = by_message.get(index, {})
        for start, context in history.get("contexts", {}).items():
            id_at[context["id"]] = (index, start)
            requires[index, start] = context["requires"]
            if start not in replaced:
                pending.append((index, start))
    while pending:
        index, start = pending.pop()
        for token in requires.get((index, start), ()):
            parent = id_at.get(token)
            if parent is None:
                continue
            parent_index, parent_start = parent
            parent_replacements = by_message.get(parent_index)
            if parent_replacements is None or parent_replacements.pop(parent_start, None) is None:
                continue
            if not parent_replacements:
                by_message.pop(parent_index, None)
            pending.append(parent)
    for index, replacements in by_message.items():
        message = messages[index]
        messages[index] = _replace_observations(
            message, _observation_history(message), replacements, retain_replaced=True
        )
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


def _image_label(message, position):
    if position <= 0 or not isinstance(message.content, list):
        return ""
    previous = message.content[position - 1]
    if isinstance(previous, dict) and previous.get("type") == "text":
        return previous.get("text") or ""
    return ""


def _message_text(message):
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            block.get("text") or ""
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return ""


def _tooltip_frame(label):
    size = _WINDOW_IMAGE.search(label)
    if size is None:
        return False
    width, height = int(size.group(1)), int(size.group(2))
    # Notepad hover tips arrive as wide, short window captures such as 331x120.
    return width >= 200 and height <= 200 and width >= 2 * height


def _transient_image(label):
    return "Coordinate mapping: stale" in label or "Point preview" in label or _tooltip_frame(label)


def compact_transient_screenshots(messages):
    """Drop leftover tooltip, preview and closed-window frames from history.

    Live Notepad steps often attach a 331x120 tooltip beside the document
    capture. Those frames, point previews and stale mappings stay useful only
    for the reply that just delivered them. A later read of the same app also
    retires screenshots of windows that read no longer lists.
    """
    captures = []
    latest_batch = None
    observations = []
    for index, message in enumerate(messages):
        if getattr(message, "role", "") == "tool":
            text = _message_text(message)
            if _OBSERVATION.search(text):
                observations.append((index, set(_APP_ID.findall(text)), set(_WINDOW_MENTION.findall(text))))
        if not isinstance(message.content, list) or not _tool_produced_image(messages, index):
            continue
        for position, block in enumerate(message.content):
            if not isinstance(block, dict) or block.get("type") != "image_url":
                continue
            label = _image_label(message, position)
            window = _WINDOW_REF.search(label)
            app = _APP_ID.search(label)
            captures.append(
                {
                    "index": index,
                    "position": position,
                    "label": label,
                    "window": window.group(1) if window else None,
                    "app": app.group(1) if app else None,
                }
            )
            latest_batch = index
    if latest_batch is None:
        return False
    changes = defaultdict(list)
    for capture in captures:
        if capture["index"] == latest_batch:
            continue
        drop = _transient_image(capture["label"])
        if not drop and capture["app"] and capture["window"]:
            later = [
                windows
                for index, apps, windows in observations
                if index > capture["index"] and capture["app"] in apps
            ]
            drop = bool(later) and capture["window"] not in later[-1]
        if drop:
            changes[capture["index"]].append(capture["position"])
    if not changes:
        return False
    for index, positions in changes.items():
        message = messages[index]
        content = list(message.content)
        for position in positions:
            content[position] = {"type": "text", "text": _OMITTED_TRANSIENT_IMAGE}
        messages[index] = message.model_copy(update={"content": content})
    return True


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


def _required_views(contexts, latest):
    """Keep the newest observation and its predecessors, even after a later receipt."""
    owners = {}
    pending = []
    for position, row in contexts.items():
        token = row["id"]
        owners[token] = position if token not in owners else None
        if position[0] == latest:
            pending.append(position)
    required = set(pending)
    while pending:
        current = pending.pop()
        for token in contexts[current]["requires"]:
            parent = owners.get(token)
            if parent is not None and parent < current and parent not in required:
                required.add(parent)
                pending.append(parent)
    return required


def _context_gaps(contexts, replacements, histories):
    """A retained delta supplies no complete baseline when its own parent was evicted."""
    available, seen = set(), set()
    unresolved = []
    for position, row in contexts.items():
        index, start = position
        token = row["id"]
        if token in seen:
            available.discard(token)
        elif start not in replacements.get(index, {}):
            if not row.get("gap") and all(parent in available for parent in row["requires"]):
                available.add(token)
            elif not histories[index].get("stopped"):
                unresolved.append(position)
        seen.add(token)

    # An unchanged reply always refers to the last substantive block. If
    # that block was lost, an identical repeat needs just one recovery hint.
    # Never collapse a diff, an independent lineage, or a referenced block.
    gaps = defaultdict(set)
    if not unresolved:
        return gaps
    referenced = {parent for row in contexts.values() for parent in row["requires"]}
    latest_repeat = {}
    for index, start in reversed(unresolved):
        row = contexts[index, start]
        digest = row.get("unchanged_digest")
        if digest:
            key = (tuple(row["requires"]), digest)
            if latest_repeat.setdefault(key, index) > index and row["id"] not in referenced:
                replacements[index][start] = _OMITTED_REPEAT
                continue
        if not row.get("gap"):
            gaps[index].add(start)
    return gaps


def trim_tool_text(messages, budget=MAX_TOOL_CHARS, head=TOOL_TEXT_HEAD):
    """Spend a soft character budget on tool replies, newest observations first.

    Screenshots are capped separately, but a window's accessibility tree is
    also large (often 40–60k characters) and a long run keeps every one of
    them. The latest reply, mapped action evidence and the opening of each
    older unstructured tree stay visible even if they alone exceed the budget.
    Producer-linked trees are retained or omitted as complete blocks, keeping
    a table's rows, header and exceptions together.
    """
    indexes = [
        index
        for index, message in enumerate(messages)
        if getattr(message, "role", "") == "tool" and isinstance(getattr(message, "content", None), str)
    ]
    if not indexes:
        return False
    total = sum(len(messages[index].content) for index in indexes)
    histories = {index: _observation_history(messages[index]) for index in indexes}
    contexts = {}
    for index, history in histories.items():
        if history:
            for start, context in history.get("contexts", {}).items():
                contexts[index, start] = context
    if total <= budget and not contexts:
        return False
    # Reserve everything that must survive, including receipts in older replies.
    candidates = []
    for index in indexes[:-1] if total > budget else ():
        content = messages[index].content
        history = histories[index]
        spans = history["observations"] if history is not None else [(0, len(content), None)]
        for start, end, _ in spans:
            context = contexts.get((index, start))
            if context is not None:
                trimmed = _OMITTED_REPEAT if context.get("unchanged_digest") else _OMITTED_BLOCK
            else:
                trimmed = _trim_text(content[start:end], head, stopped=history and history.get("stopped"))
            if len(trimmed) < end - start:
                total -= end - start - len(trimmed)
                candidates.append((index, start, end, trimmed, history is not None))

    # Restore entire blocks while they fit. A large tree should not displace
    # another view in the same reply that can still be retained intact.
    if candidates and contexts:
        latest = next((i for i in reversed(indexes) if histories[i] and histories[i]["observations"]), indexes[-1])
        required = _required_views(contexts, latest)
        # Stable partition: restore required predecessors first and keep
        # newest-first order among all other independent observations.
        candidates.sort(key=lambda item: (item[0], item[1]) in required)
    replacements = defaultdict(dict)
    changed = False
    for index, start, end, trimmed, registered in reversed(candidates):
        cost = end - start - len(trimmed)
        if total + cost <= budget:
            total += cost
            continue
        if registered:
            replacements[index][start] = trimmed
        else:
            messages[index] = messages[index].model_copy(update={"content": trimmed})
        changed = True
    gaps = _context_gaps(contexts, replacements, histories)
    for index in replacements.keys() | gaps.keys():
        messages[index] = _replace_observations(
            messages[index], histories[index], replacements[index], gaps=gaps[index]
        )
    return changed or bool(gaps) or bool(replacements)
