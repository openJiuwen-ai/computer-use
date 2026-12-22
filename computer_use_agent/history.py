# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep useful desktop observations in the model's tool history."""

import re
from collections import defaultdict
from hashlib import sha256
from itertools import pairwise

from .outcome import strip_annotation

_HISTORY = "computer_use_observations"
_OMITTED = "[An identical full tree is retained in a later tool reply.]"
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
    "history. Read the window again if you still need it.]"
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
_ELEMENT_HEADER = re.compile(r"^Element \d+:\nTree: ")
_TREE = re.compile(r"^Tree: ", re.MULTILINE)
_FULL_TREE = re.compile(r"^Tree: full$", re.MULTILINE)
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


def _digest(text):
    return sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _observation_spans(body, terminal=False):
    """Find window trees inside a delivered block, including printed prefixes.

    Live replies often start with an outcome marker, a receipt, or whatever the
    model printed before the tree. Registration has to follow the window header
    inside that text; otherwise later compaction never sees the observation.
    Element fallbacks stay start-anchored so a business print cannot become a
    trimmable tree.
    """
    region = body.partition("\n\n")[0] if terminal else body
    if _ELEMENT_HEADER.match(region):
        return [(0, len(region), None)]
    starts = [match.start() for match in _WINDOW_SCOPE.finditer(region)]
    starts.extend(match.start() for match in _APP_SCOPE.finditer(region))
    starts = sorted(set(starts))
    spans = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(region)
        tree = region[start:end]
        if not _TREE.search(tree):
            continue
        # Exact-tree folding needs a native block that is only this tree.
        # A printed or annotated reply can still be summarized by window.
        full = start == 0 and tree == body and bool(_FULL_TREE.search(tree))
        spans.append((start, end, _digest(tree) if full else None))
    return spans


def remember_observations(message, result):
    # A later operation can fail after a complete observation was delivered.
    # Register its separate tree blocks without discarding errors or receipts.
    if message is None or not isinstance(message.content, str):
        return
    blocks = result.get("content", ())
    if any(block["type"] not in ("text", "image") for block in blocks):
        return
    text = "\n\n".join(block["text"] for block in blocks if block["type"] == "text")
    content = message.content
    if content != text and not content.startswith(text + "\n\n"):
        content = strip_annotation(content)
    if not text or (content != text and not content.startswith(text + "\n\n")):
        return
    observations, offset = [], len(message.content) - len(content)
    for block in blocks:
        if block["type"] == "text":
            body = block["text"]
            # When the block limit is reached, MCP can append a diagnostic to
            # the last tree. Only the text before the first separator is safe
            # to trim. A prefix cannot replace a full baseline.
            terminal = result.get("isError") and block is blocks[-1]
            for start, end, digest in _observation_spans(body, terminal):
                observations.append((offset + start, offset + end, digest))
            offset += len(body) + 2
    # A matched MCP reply with no trees still has known evidence boundaries.
    # Its receipts/errors must not fall back to whole-message truncation.
    message.metadata[_HISTORY] = {"digest": _digest(message.content), "observations": observations}


def _observation_history(message):
    history = message.metadata.get(_HISTORY) if message.role == "tool" else None
    if history and isinstance(message.content, str) and _digest(message.content) == history["digest"]:
        return history
    return None


def _replace_observations(message, replacements, retain_replaced=False):
    """Replace known tree spans and retain the surrounding evidence boundary."""
    content = message.content
    by_start = {start: replacement for start, _, replacement in replacements}
    retained, shift = [], 0
    for start, end, digest in message.metadata[_HISTORY]["observations"]:
        if start in by_start:
            replacement = by_start[start]
            if retain_replaced:
                retained.append((start + shift, start + shift + len(replacement), None))
            shift += len(replacement) - (end - start)
        else:
            retained.append((start + shift, end + shift, digest))
    for start, end, replacement in reversed(replacements):
        content = content[:start] + replacement + content[end:]
    # An empty span list still protects receipts/errors after every tree was
    # omitted. Later text-budget passes must not treat them as a raw tree.
    metadata = {**message.metadata, _HISTORY: {"digest": _digest(content), "observations": retained}}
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
    from .state import window_identity

    found = []
    latest_message = {}
    latest_full = {}
    latest_app_message = {}
    app_mentions = {}
    for index, message in enumerate(messages):
        history = _observation_history(message)
        if history is None:
            continue
        for start, end, _digest in history["observations"]:
            span = message.content[start:end]
            identity = window_identity(span)
            if identity is None:
                continue
            is_full = bool(_FULL_TREE.search(span))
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
        by_message.setdefault(index, []).append((start, end, summary))
    for index, replacements in by_message.items():
        messages[index] = _replace_observations(messages[index], replacements, retain_replaced=True)
        changed = True
    return changed


def compact_screenshots(messages, image_scopes):
    """Keep each scope's latest batch at its most recent capture positions.

    Keeping an identical bitmap at an older position makes the screenshot cap
    age it out while newer observations still refer to it. Replace old images
    with a standalone omission note; the newest batch owns the actual pixels.
    """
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
            if capture is not None and isinstance(image_url, dict) and image_url.get("url") == capture[1]:
                by_scope[capture[0]].append((index, position, text, capture[1]))
        for scope, batch in by_scope.items():
            scoped_batches[scope].append(batch)

    retained, changes = {}, defaultdict(dict)
    for scope, batches in scoped_batches.items():
        for _, _, label, url in batches[-1]:
            retained[label] = (scope, url)
        for batch in batches[:-1]:
            for index, block, _, _ in batch:
                changes[index][block] = "[Screenshot omitted from history after a newer capture of the same scope.]"
    for index, replacements in changes.items():
        message = messages[index]
        blocks = message.content.copy()
        for position, note in replacements.items():
            blocks[position] = {"type": "text", "text": note}
        messages[index] = message.model_copy(update={"content": blocks})
    return retained, bool(changes)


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


def trim_screenshots(messages, keep=MAX_IMAGES):
    """Keep only the most recent ``keep`` tool-produced screenshots.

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
    by_message = defaultdict(list)
    for index, position in positions[:-keep] if keep else positions:
        by_message[index].append(position)
    for index, blocks in by_message.items():
        message = messages[index]
        content = list(message.content)
        for position in blocks:
            # The "Image <id>" label travels as its own text block right before
            # the image, so it stays readable without repeating it here.
            content[position] = {"type": "text", "text": _OMITTED_IMAGE}
        messages[index] = message.model_copy(update={"content": content})
    return True


def _trim_text(content, head):
    note = _OMITTED_TEXT.format(size=max(0, len(content) - head))
    trimmed = content[:head] + note
    return trimmed if len(content) > head and len(trimmed) < len(content) else content


def trim_tool_text(messages, budget=MAX_TOOL_CHARS, head=TOOL_TEXT_HEAD):
    """Bound the total characters carried by tool replies.

    Screenshots are capped separately, but a window's accessibility tree is
    also large (often 40–60k characters) and a long run keeps every one of
    them.  Spending the budget newest-first keeps the observation the model is
    acting on intact and reduces older tree blocks (full or diff) to their
    opening lines, where the window/app header still identifies the surface.
    Other mapped MCP blocks retain the action evidence needed for recovery.
    The model can always re-read a surface instead of carrying it.
    """
    indexes = [
        index
        for index, message in enumerate(messages)
        if getattr(message, "role", "") == "tool" and isinstance(getattr(message, "content", None), str)
    ]
    if not indexes or sum(len(messages[index].content) for index in indexes) <= budget:
        return False
    kept = 0
    latest = indexes[-1]
    changed = False
    for index in reversed(indexes):
        content = messages[index].content
        if index == latest or kept + len(content) <= budget:
            kept += len(content)
            continue
        history = _observation_history(messages[index])
        if history is not None:
            # Only registered observation blocks are eligible for trimming.
            # Outcome notes, receipts, errors and printed evidence stay intact.
            replacements = []
            for start, end, _ in history["observations"]:
                body = content[start:end]
                trimmed = _trim_text(body, head)
                if trimmed != body:
                    replacements.append((start, end, trimmed))
            if replacements:
                messages[index] = _replace_observations(messages[index], replacements)
        else:
            # Preserve the established cap for replies with no separable trees.
            trimmed = _trim_text(content, head)
            if trimmed != content:
                messages[index] = messages[index].model_copy(update={"content": trimmed})
        kept += len(messages[index].content)
        changed |= messages[index].content != content
    return changed
