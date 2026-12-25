"""Shared vocabulary for observation projections and Fast input."""

import re

from .common import pack

OPEN_TARGETS = (
    'Work across the desktop. Use open "<target>" with the intended application '
    "name, identifier or an exact appRef or window ref returned this turn. "
    "list_apps and list_windows take an optional quoted application query. "
    "A window ref selects that window. An appRef selects one application instance. "
    "Use only returned references, never a tree number. Names, aliases and bundle "
    "IDs can denote the same targets. Check the actual binding and effect before "
    "trying another spelling. Reopening needs a unique running target. "
    "For a new launch the SDK handles Spotlight (cmd+space) internally. Pass the "
    "desired application directly to open. Opening Spotlight itself targets the "
    "search utility. Its panel is not reliably observable. Leave launch shortcuts "
    "and search to the SDK. "
)


WINDOW_TARGETS = (
    "To show a particular window listed in the CURRENT tree, write open window=N "
    "alone, copying its window=N field exactly. Otherwise list_windows returns "
    'window refs used as open "@window:N". These are separate namespaces. '
    "Opening by application alone does not select a particular document. "
)


AX_POINTER = (
    "Use click ID, double ID, scroll ID direction. ID is ONE bare integer copied "
    "from the start of the element in the CURRENT tree. Use it directly, without "
    "brackets or a second number. A visible label needs double quotes, even for digits. "
)


PIXEL_POINTER = (
    "For an image target write click_xy x y. Choose its center in the attached image. "
    "Use two integer pixels separated by spaces, x right and y down from the top left (0,0). "
    "Use the stated image width and height. No brackets, percentages or normalized units. "
)


EDIT_COMMANDS = (
    "key chord sends keys joined by + to focus (cmd for Command). "
    'type "..." inserts one JSON string. Put a whole edit including all lines '
    "in ONE type command, using \\n for line breaks. "
)


def historical_tree(tree, current_lines, current_number):
    """Compress only prior full views against evidence already in this request.

    The current tree stays verbatim. Preserve exact prior text, including line
    endings. A single insertion or deletion can shift the rest of a large tree.
    """
    old = tree.splitlines(keepends=True)
    base = current_lines
    diff = {"relativeToObservation": current_number}
    if len(old) == len(base):
        changed = {}
        size = 0
        for n, (before, now) in enumerate(zip(old, base), 1):
            if before != now:
                size += len(before) + 8
                if size >= len(tree):
                    return tree
                changed[str(n)] = before
        diff["priorLines"] = changed
    else:
        lo = 0
        while lo < min(len(old), len(base)) and old[lo] == base[lo]:
            lo += 1
        tail = 0
        while tail < min(len(old), len(base)) - lo and old[-1 - tail] == base[-1 - tail]:
            tail += 1
        diff.update(
            fromLine=lo + 1,
            removeLines=len(base) - lo - tail,
            insertPriorText="".join(old[lo : len(old) - tail]),
        )
    return diff if len(pack(diff)) < len(tree) else tree


_ROW = (
    r"(?P<prefix>^[ \t]*| \| )"
    r"(?P<layout>(?:Region(?: \[[^\]\n]+\])?|Toolbar|Field): )?"
    r"(?P<ref>[0-9]+)(?: (?=\S)|(?=\r?$))"
)


_RANGE = r"[0-9]+(?:–[0-9]+)?(?:, [0-9]+(?:–[0-9]+)?)*"


_TOKEN = re.compile(
    r'"(?:[^"\\\n]|\\.)*"'  # The SDK quotes data containing its separators.
    rf"|{_ROW}"
    r"|(?P<parent>Parent \[|\[)[0-9]+ (?=(?:container|group|image|群组|图像)\b)"
    r"|(?P<links>Contains \[|(?:Selection|Text selection|Children) \[|\[elements? |"
    r"^Reported AX focus in window \d+ at capture: element |"
    r"^[ \t]*(?:Containers?|Elements?|Within cell|Menus unexpanded:|Reported visible rows: elements?) |"
    r"details: element |same (?:text|title) as (?:element|button) |Labels for: |"
    rf"(?:from|through) element |app\.element\(){_RANGE}"
    rf"|(?P<contains>(?<=\d )contains ){_RANGE}"
    r"|(?P<within>\[\d+ within element \d+\])"
    r"|(?P<geometry>^(?:Window|Viewport) bounds of element \d+ \(reported geometry\): .+$)",
    re.MULTILINE,
)


def semantic_tree(tree):
    def replace(m):
        if m["ref"]:
            return m["prefix"] + (m["layout"] or "") + "• "
        if m["parent"]:
            return m["parent"]
        if m["links"]:
            return m["links"] + "•"
        if m["contains"]:
            return "contains •"
        if m["geometry"] or m["within"]:
            return re.sub(_RANGE, "•", m[0])
        return m[0]

    return _TOKEN.sub(replace, tree)


VALUE = (
    "Use click target, double target, scroll target direction. When the control "
    "itself is a key for entering a value, copy its own unique visible name in "
    "JSON double quotes, even for digits. For everything else, including unnamed "
    "or ambiguous controls, copy the bare integer ID from the CURRENT tree. "
)


BATCH = (
    "If several requested clicks are already determined and their targets are "
    "present in this tree, give all those clicks now in order, one per line. "
    "Preserve repetitions. End the batch before an input that needs a new observation. "
)

REVIEW = (
    "Review the current result first. Your previous inputs belong to this same request. "
    "Match occurrences in order, including repeats. If the requested effect is visible, "
    "finish with the evidence. If it depends on outstanding input, wait for an updated "
    "observation. Otherwise continue with only the missing work. Treat proposals, "
    "dispatched inputs and observed effects as different evidence. "
)
