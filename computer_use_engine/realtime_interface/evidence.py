"""Read optional evidence from frozen SDK captures, retaining original references."""

import json
import math
import re

from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.headers import InterfaceHeader
from computer_use.session.observation import observation_document

_FIELD = re.compile(r'^\t"([\w.]+)": (.+)$', re.MULTILINE)
_WINDOW_HEADER = re.compile(r"^(?:Window|[\w -]+ source) ([0-9]+):.*; window=\1(?: |$)", re.MULTILINE)
_DIRECTORY = re.compile(r"Windows in read scope, not expanded \(([0-9]+)\)")
_MEMBER = re.compile(r'^\twindow=([0-9]+) ("(?:[^"\\]|\\.)*")(?: \([^\n]*\))?$')
_METADATA = "Captured interface metadata: "
_QUOTED = r'"(?:[^"\\\n]|\\.)*"'
_SINGLE = re.compile(
    rf"Window (\d+)(?:: ({_QUOTED}))?, App: ({_QUOTED})(?: \(window scope\))?; "
    r"computer\.app\((\d+)\)\.read\(window=\1\)\."
)


def _details(observation, element=None):
    """Page retained data only. No additional system read or live element lookup."""
    page = observation.read_details(element=element, length=4096)
    if not isinstance(page.text, str):
        raise TypeError("Missing retained SDK text")
    parts = [page.text]
    marker = "\n" if element is None else '\n\t"supplements['
    while page.next:
        if element is None:
            if marker in "".join(parts).partition(_METADATA)[2] or _METADATA not in parts[0]:
                break
        elif any(s in parts[-1] for s in (marker, "\nNative read issues", "\nNative relations")):
            break
        page = observation.read_details(cursor=page.next, length=16384)
        parts.append(page.text)
    return "".join(parts)


def metadata(observation):
    line = _details(observation).partition(_METADATA)[2].partition("\n")[0]
    if not line:
        raise ValueError("The SDK did not return a window directory for this observation")
    return json.loads(line)


def _directory(header: InterfaceHeader):
    # Project only the fields used by this interface. Serializing the entire
    # captured diagnostic document to obtain the first page can cost seconds.
    return {
        "application": header.application,
        "platform": header.directory.get("platform"),
        "input_state": header.input_state,
        "windows": [
            {
                "ref": row.ref,
                "native_window": row.native_window,
                "title": row.title,
                "in_scope": row.in_scope,
                "expanded": row.expanded,
                "current": row.current,
            }
            for row in header.windows
        ],
    }


def fields(observation, ref):
    doc = _details(observation, ref)
    source = doc.partition("\nSource: ")[2].partition("\n")[0]
    if not source:
        return {}
    scope = json.loads(source).get("scope", [])
    values = {"window": scope[2] if len(scope) >= 3 else None}
    for key, raw in _FIELD.findall(doc):
        try:
            values[key] = json.loads(raw)
        except json.JSONDecodeError:
            # The last page may end inside an unrelated field.
            continue
    return values


def published_windows(text, windows):
    """Resolve directory entries on the same reader that published the AX tree.

    The SDK groups unexpanded windows in its preamble. An arbitrary text row in
    the app, an element number or a writer's @window handle is not a directory.
    Each grouped line must match the captured metadata (including its title).
    """
    found = {int(n) for n in _WINDOW_HEADER.findall(text)}
    by_id = {w["ref"]: w for w in windows if "ref" in w}
    first = _SINGLE.fullmatch(text.partition("\n")[0])
    if first:
        ref = int(first[1])
        item = by_id.get(ref, {})
        if item.get("in_scope") and (not first[2] or json.loads(first[2]) == item.get("title")):
            found.add(ref)
    remaining = 0
    for line in text.split("\n"):
        if line.startswith(("Tree:", "AX: ")):
            break
        group = _DIRECTORY.fullmatch(line)
        if group:
            remaining = int(group[1])
            continue
        if not remaining:
            continue
        row = _MEMBER.fullmatch(line)
        if not row:
            remaining = 0
            continue
        remaining -= 1
        idx = int(row[1])
        member = by_id.get(idx, {})
        if member.get("in_scope") and member.get("expanded") is False:
            try:
                title = json.loads(row[2])
            except ValueError:
                continue
            if member.get("title") == title:
                found.add(idx)
    return tuple(idx for idx in by_id if idx in found)


def directory(capture):
    document = observation_document(capture)
    if document is not None:
        for part in getattr(document, "parts", ()):
            if isinstance(part, DisplayText) and part.kind == "interface_header":
                header = part.values[0]
                if isinstance(header, InterfaceHeader):
                    return _directory(header)
        return {}
    try:
        return metadata(capture)
    except (ValueError, LookupError, AttributeError, TypeError):
        # A directory is optional. Never infer a binding from an unrelated read.
        return {}


def current_window(meta):
    windows = meta.get("windows", [])
    return next((w for w in windows if w.get("current")), windows[0] if len(windows) == 1 else {})


def scoped_tree(text, meta):
    # Directory diagnostics can include unrelated titles even for a selected window.
    if text.startswith("Tree:"):
        return text
    _, marker, body = text.partition("\nTree:")
    if not marker:
        raise ValueError("Missing selected-window AX tree")
    state = meta.get("input_state", "unknown")
    return f"Window scope. Reported input: {state}." + marker + body


_GRID = r"(?:Row \d+(?: \(column unknown\))?: )?(?:Column \d+: |\(column unknown\) )?"
_CELL = r"(?:^[ \t]*| \| )" + _GRID
_LABEL = re.compile(_CELL + r"(?:[^\W\d_][\w -]*: )?(\d+) (?=\S)", re.MULTILINE)
_WINDOW = re.compile(_CELL + r"(?:Region: )?(\d+) (?:window|dialog)\b", re.MULTILINE)
FOCUS = re.compile(_CELL + r"(\d+) text (?:area|field) \(reports focus\)", re.MULTILINE)


def labels(item):
    values = (item.get(key) for key in ("name", "description", "control_value.value"))
    return tuple(dict.fromkeys(str(value) for value in values if value is not None and value != ""))


def resolve_label(capture, text):
    """Only unique, exact matches. A quoted number is a label, not an AX ID."""
    if not isinstance(text, str) or not text:
        raise ValueError("Expected a nonempty label")
    matches = []
    for ref in dict.fromkeys(map(int, _LABEL.findall(capture.text))):
        item = fields(capture, ref)
        if text in labels(item):
            matches.append(ref)
    if len(matches) != 1:
        raise ValueError(f"Expected one AX element labelled {text!r}, found {len(matches)}")
    return matches[0]


def window_bounds(capture, native):
    for ref in _WINDOW.findall(capture.text):
        item = fields(capture, int(ref))
        if native is not None and item.get("window") != native:
            continue
        if item.get("role") in ("window", "dialog"):
            rect = _bounds(item)
            return tuple(map(round, rect)) if rect else None
    return None


def details(obs, ref):
    """Only public, frozen read_details pages for the specified observation."""
    page = obs.read_details(element=ref, length=16384)
    pages = [page.text]
    while page.next:
        page = obs.read_details(cursor=page.next, length=16384)
        pages.append(page.text)
    text = "".join(pages)
    sources = re.findall(r"^Source: (.+)$", text, re.MULTILINE)
    if len(sources) != 1:
        raise ValueError("no unique captured source")
    source = json.loads(sources[0])
    values = {}
    pattern = r'^\t"(role|control_value.value|states.focused|text\.(?:unit|selections))"( status)?: (.+)$'
    for key, status, raw in re.findall(pattern, text, re.MULTILINE):
        if key + status in values:
            raise ValueError("ambiguous captured field")
        values[key + status] = json.loads(raw)
    return (source["session"], source["node"]), values


def _focused_value(tree, ref, old):
    """Require that the entire captured value was displayed in the focused row."""
    value = old.get("control_value.value")
    if (
        old.get("states.focused") is not True
        or old.get("role") not in ("text_area", "text_field")
        or old.get("control_value.value status")
    ):
        return None
    if not isinstance(value, str) or value.rstrip().endswith(("…", "...", "[truncated]")):
        return None
    match = FOCUS.search(tree)
    if not match or match[1] != str(ref) or FOCUS.search(tree, match.end()):
        return None
    if len(re.findall(_CELL + rf"(?:Region: )?{ref} ", tree, re.MULTILINE)) != 1:
        return None
    row = tree[match.end():].partition("\n")[0]
    prefix, _, raw = row.partition("Value: ")
    if not raw or not (prefix == " " or prefix.endswith(", ")):
        return None
    if raw.startswith('"'):
        try:
            visible, end = json.JSONDecoder().raw_decode(raw)
        except ValueError:
            return None
        if visible != value:
            return None
    else:
        if not raw.startswith(value):
            return None
        end = len(value)
    suffix = rf"(?:, Enabled: (?:\?|true|false))?(?:, Action list: incomplete)?(?: \| {_GRID}\d+ \S.*)?"
    if re.fullmatch(suffix, raw[end:]):
        return value
    return None


def literal_target(capture, literal):
    refs = FOCUS.findall(capture.text) if capture is not None else []
    if len(refs) != 1:
        raise ValueError("Expected one focused text control in this observation")
    ref = int(refs[0])
    _, old = details(capture, ref)
    value = _focused_value(capture.text, ref, old)
    index = value.find(literal) if value and literal else -1
    if index < 0 or index != value.rfind(literal):
        raise ValueError("Expected one exact occurrence in the focused control's complete visible value")
    return ref, value


def position(text, span, *, literal=False):
    encoded = text.encode("utf-16-le")
    a, b = span["start"], span["end"]
    if any(isinstance(n, bool) or not isinstance(n, int) for n in (a, b)):
        raise ValueError("bad text range")
    if not 0 <= a <= b <= len(encoded) // 2:
        raise ValueError("bad text range")

    def point(i):
        before = encoded[: 2 * i].decode("utf-16-le")
        return [before.count("\n") + 1, len(before.rpartition("\n")[2]) + 1]

    if a == b:
        return {"插入点[行,列]": point(a)}
    hint = {"选区[行,列]，终点不含": [point(a), point(b)]}
    if literal:
        start, end = 2 * a, 2 * b
        hint["已选原文"] = encoded[start:end].decode("utf-16-le")
    return hint


def _position(capture, app, ref):
    source, old = details(capture, ref)
    role = old.get("role")
    value = old.get("control_value.value")
    if role not in ("text_area", "text_field") or old.get("states.focused") is not True or not isinstance(value, str):
        return None
    element = app.element(ref)
    current = element.read()
    root = int(re.match(r"Element (\d+):", current.text)[1])
    identity, new = details(current, root)
    if source != identity or new.get("states.focused") is not True:
        return None
    if new.get("role") != role or new.get("control_value.value") != value:
        return None
    spans = new.get("text.selections", [])
    if new.get("text.unit") != "utf16_code_unit" or new.get("text.selections status") or len(spans) != 1:
        return None
    literal = (
        old.get("text.selections", spans) == spans
        and not new.get("control_value.value status")
        and not new.get("text.unit status")
        and _focused_value(capture.text, ref, old) == value
    )
    return {"编号": ref, **position(value, spans[0], literal=literal)}


def selection(capture, app):
    refs = FOCUS.findall(capture.text)
    if len(refs) != 1:
        return None
    try:
        return _position(capture, app, int(refs[0]))
    except Exception:  # noqa: BLE001 - The optional caret hint may disappear as focus changes.
        return None


def _bounds(attributes):
    box = attributes.get("geometry.bounds") or {}
    if box.get("space") not in ("macos:screen", "windows:screen") or box.get("valid") is False:
        return None
    rect = [box.get(k) for k in ("x", "y", "width", "height")]
    if not all(isinstance(n, (float, int)) and math.isfinite(n) for n in rect):
        return None
    if rect[2] <= 0 or rect[3] <= 0:
        return None
    return rect


def image_point(attributes, image):
    rect = _bounds(attributes)
    if rect is None:
        return None
    x, y, w, h = rect
    frame = image.frame
    center = (x + w / 2, y + h / 2)
    axes = zip(center, frame.origin, frame.scale, (image.width, image.height), image.source, strict=True)
    point = [round((p - origin) * scale * length / source) for p, origin, scale, length, source in axes]
    if 0 <= point[0] < image.width and 0 <= point[1] < image.height:
        return point
    return None
