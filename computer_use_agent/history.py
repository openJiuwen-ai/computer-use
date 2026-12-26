# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep useful desktop observations in the model's tool history."""

import re
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import pairwise

from .outcome import strip_annotation

_HISTORY = "computer_use_observations"
_OMITTED = "[An identical full tree is retained in a later tool reply.]"
_OMITTED_IMAGE = (
    "[Screenshot dropped from history: only the most recent captures are kept in "
    "context. Capture the surface again if this one matters.]"
)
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
_APP_HEADER = re.compile(r'^(?:App: "|Window \d+[:,])')
_ELEMENT_HEADER = re.compile(r"^Element \d+:\nTree: ")
_TREE = re.compile(r"^Tree: ", re.MULTILINE)
_FULL_TREE = re.compile(r"^Tree: full$", re.MULTILINE)


def _digest(text):
    return sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


_TREE_LABELS = {
    "text field (text-input)": "@field",
    'text field: Selected text: ""': "@emptySel",
    "button (collapsed)": "@btn",
    "text (collapsed)": "@text",
    "cell (focusable)": "@cell",
    "text (clickable)": "@clickText",
}
_NODE_LABEL = re.compile(
    r"((?:^[+~ -]?\t*| \| )[0-9]+ )(" + "|".join(map(re.escape, _TREE_LABELS)) + r")(?= |$)",
    re.MULTILINE,
)


def _short_tree(body):
    """Factor repeated node labels before generic context offloading."""
    if len(body) < 1024 or any(alias in body for alias in _TREE_LABELS.values()):
        return body
    header, separator, rest = body.partition("\n")
    counts = Counter(match[2] for match in _NODE_LABEL.finditer(rest))
    labels = {key: alias for key, alias in _TREE_LABELS.items() if counts[key] >= 12}
    if not labels:
        return body

    def shorten(match):
        return match[1] + labels.get(match[2], match[2])

    legend = "Tree labels: " + " | ".join(f"{alias} = {key}" for key, alias in labels.items())
    return header + separator + legend + "\n" + _NODE_LABEL.sub(shorten, rest)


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
    prefix = message.content[: len(message.content) - len(content)]
    observations, rendered, offset = [], [], len(prefix)
    for block in blocks:
        if block["type"] == "text":
            body = block["text"]
            # When the block limit is reached, MCP can append a diagnostic to
            # the last tree. Only the text before the first separator is safe
            # to trim. A prefix cannot replace a full baseline.
            terminal = result.get("isError") and block is blocks[-1]
            tree = body.partition("\n\n")[0] if terminal else body
            scoped_tree = _APP_HEADER.match(tree) and _TREE.search(tree)
            if scoped_tree or _ELEMENT_HEADER.match(tree):
                # Element headers lack window/session identity. Like diffs,
                # they can be trimmed but never deduplicated across replies.
                full = scoped_tree and tree == body and _FULL_TREE.search(tree)
                # Presentation can change, but identity belongs to the original full tree.
                short = _short_tree(tree)
                observations.append((offset, offset + len(short), _digest(tree) if full else None))
                body = short + body.removeprefix(tree)
            rendered.append(body)
            offset += len(body) + 2
    message.content = prefix + "\n\n".join(rendered) + content.removeprefix(text)
    # A matched MCP reply with no trees still has known evidence boundaries.
    # Its receipts/errors must not fall back to whole-message truncation.
    message.metadata[_HISTORY] = {"digest": _digest(message.content), "observations": observations}


def _observation_history(message):
    history = message.metadata.get(_HISTORY) if message.role == "tool" else None
    if history and isinstance(message.content, str) and _digest(message.content) == history["digest"]:
        return history
    return None


def _replace_observations(message, replacements):
    """Replace known tree spans and retain the surrounding evidence boundary."""
    content = message.content
    by_start = {start: replacement for start, _, replacement in replacements}
    retained, shift = [], 0
    for start, end, digest in message.metadata[_HISTORY]["observations"]:
        if start in by_start:
            shift += len(by_start[start]) - (end - start)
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
