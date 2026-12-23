# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Share repeated display fields within one model-facing observation.

Keep aliases on the first row that uses them. Inserting legend rows would
shift the display line numbers referenced by later tree diffs.
"""

import re
from collections import Counter
from string import ascii_uppercase

_HEADER = re.compile(r'^(?:App: "|Window \d+[:,]|Element \d+:\nTree: )')
_TREE = re.compile(r"^Tree: (?:full|diff)(?: \([^\n]*\))?\n", re.MULTILINE)
_ROW = re.compile(r"^[+~ ]?\t*(?:Region: )?\d+ ")
_ALIAS = re.compile(r"@[A-Z]")
# The renderer quotes commas and escapes quotes inside captions and values.
# Match an index only immediately after the element reference, as quoted
# names can also contain a literal "Index: 0, Description: ..." substring.
_FIELD = re.compile(
    rf"(?P<ref>{_ROW.pattern})(?P<index>Index: \d+, Description:)(?= )"
    r"|(?<!\S)(?:Minimum: -?\d+, Maximum: -?\d+, )?"
    r'(?:Secondary )?Actions: "[\w.-]+"(?:[,;] "[\w.-]+")*(?= +\| \d+ |$)'
)


def compact_observation(text: str) -> str:
    """Preserve the window, every element and every line of a native tree block."""
    if not _HEADER.match(text) or _ALIAS.search(text):
        return text
    # The MCP block limit may append a diagnostic after a blank line.
    observation, separator, tail = text.partition("\n\n")
    heading = _TREE.search(observation)
    if not heading:
        return text
    start = heading.end()
    rows = observation[start:].split("\n")
    fields = Counter()
    for row in rows:
        if _ROW.match(row):
            fields.update(match["index"] or match[0] for match in _FIELD.finditer(row))
    repeated = (name for name, count in fields.items() if count >= 4)
    aliases = {name: "@" + letter for name, letter in zip(repeated, ascii_uppercase)}
    if not aliases:
        return text
    defined = set()

    def encode(match):
        field = match["index"] or match[0]
        if field not in aliases:
            return match[0]
        replacement = (match["ref"] or "") + aliases[field]
        if field in defined:
            return replacement
        defined.add(field)
        return replacement + "=" + field

    body = "\n".join(_FIELD.sub(encode, row) if _ROW.match(row) else row for row in rows)
    return observation[:start] + body + separator + tail


def compact_blocks(blocks, positions=None):
    """Copy only changed text blocks. Retain image metadata and unmodified evidence."""
    result = blocks
    for index, block in enumerate(blocks):
        if positions is not None and index not in positions:
            continue
        if block.get("type") != "text" or not isinstance(block.get("text"), str):
            continue
        compact = compact_observation(block["text"])
        if compact != block["text"]:
            if result is blocks:
                result = list(blocks)
            result[index] = {**block, "text": compact}
    return result
