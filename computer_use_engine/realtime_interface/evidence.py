"""Read optional evidence only from public SDK captures, retaining original references."""

import json
import math
import re

# SDK contextual grids can attach row and column annotations to the same
# element. Neither number is an element reference.
GRID_PREFIX = r"(?:Row \d+(?: \(column unknown\))?: )?(?:Column \d+: |\(column unknown\) )?"
_LABEL_REF = re.compile(
    r"(?:^[ \t]*| \| )" + GRID_PREFIX + r"(?:[^\W\d_][\w -]*: )?(\d+) (?=\S)",
    re.MULTILINE,
)
_FIELD = re.compile(r'^\t"([\w.]+)": (.+)$', re.MULTILINE)
_WINDOW_HEADER = re.compile(r"^(?:Window|[\w -]+ source) ([0-9]+):.*; window=\1(?: |$)", re.MULTILINE)
_DIRECTORY = re.compile(r"Windows in read scope, not expanded \(([0-9]+)\)")
_MEMBER = re.compile(r'^\twindow=([0-9]+) ("(?:[^"\\]|\\.)*")(?: \([^\n]*\))?$')
_METADATA = "Captured interface metadata: "
_QUOTED = r'"(?:[^"\\\n]|\\.)*"'
_SINGLE = re.compile(
    rf"Window (\d+)(?:: ({_QUOTED}))?, App: ({_QUOTED}); "
    r"computer\.app\((\d+)\)\.read\(window=\1\)\."
)
_TREE_GUIDE = re.compile(
    r"(?:Reported AX focus in window (\d+) at capture: element \d+\.\n)?"
    r"(?:Foreground view\. Content scoped to the viewport\. Action discovery skipped\.\n)?"
    r"(?:Index is 0-based\.(?: Row/Column are 1-based\.)?\n)?"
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


def desktop_metadata(observation):
    """Project public AX fields from a full, single-window read.

    Unscoped read_details can render the entire retained interface, even for a
    short page of metadata. The SDK omits a single title when the root's name
    already carries it. Accept only that explicit header and its bound root.
    No field is carried across observations. Ambiguity uses the full directory.
    """
    text = observation.text
    header, sep, body = text.partition("\nTree: full\n")
    if header and sep and body.startswith("AX: collected; Image: not requested.\n"):
        first, *notes = header.splitlines()
        match = _SINGLE.fullmatch(first)
        if match and all(line.startswith("Directory partial: ") for line in notes):
            # These SDK guide lines precede the root on focused or gridded
            # pages. Never scan ahead through an unrecognized directory.
            guide = _TREE_GUIDE.match(body, body.index("\n") + 1)
            if guide[1] is not None and guide[1] != match[1]:
                return metadata(observation)
            ref = _LABEL_REF.match(body, guide.end())
            if ref:
                try:
                    root = fields(observation, int(ref[1]))
                    name = json.loads(match[2]) if match[2] else root.get("name")
                    if root.get("role") == "window" and root.get("window") is not None and isinstance(name, str):
                        return {
                            "application": json.loads(match[3]),
                            "application_ref": int(match[4]),
                            "input_state": "member",
                            "windows": [
                                {
                                    "current": True,
                                    "ref": int(match[1]),
                                    "native_window": root["window"],
                                    "title": name,
                                }
                            ],
                        }
                except (ValueError, LookupError, TypeError):  # Incomplete retained details need the full path.
                    pass
    return metadata(observation)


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


def directory(capture, *, scoped=False):
    try:
        return metadata(capture) if scoped else desktop_metadata(capture)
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


FOCUS = re.compile(r"(?m)^[ \t]*(\d+) text (?:area|field) \(reports focus\)")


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
        values[key + status] = json.loads(raw)
    return (source["session"], source["node"]), values


def position(text, span):
    encoded = text.encode("utf-16-le")
    a, b = span["start"], span["end"]
    if any(isinstance(n, bool) or not isinstance(n, int) for n in (a, b)):
        raise ValueError("bad text range")
    if not 0 <= a <= b <= len(encoded) // 2:
        raise ValueError("bad text range")

    def point(i):
        before = encoded[: 2 * i].decode("utf-16-le")
        return [before.count("\n") + 1, len(before.rpartition("\n")[2]) + 1]

    return {"插入点[行,列]": point(a)} if a == b else {"选区[行,列]，终点不含": [point(a), point(b)]}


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
    return {"编号": ref, **position(value, spans[0])}


def selection(capture, app):
    refs = FOCUS.findall(capture.text)
    if len(refs) != 1:
        return None
    try:
        return _position(capture, app, int(refs[0]))
    except Exception:  # noqa: BLE001 - The optional caret hint may disappear as focus changes.
        return None


def image_point(attributes, image):
    box = attributes.get("geometry.bounds") or {}
    if box.get("space") != "macos:screen" or box.get("valid") is False:
        return None
    rect = [box.get(k) for k in ("x", "y", "width", "height")]
    if not all(isinstance(n, (float, int)) and math.isfinite(n) for n in rect):
        return None
    x, y, w, h = rect
    if w <= 0 or h <= 0:
        return None
    frame = image.frame
    center = (x + w / 2, y + h / 2)
    axes = zip(center, frame.origin, frame.scale, (image.width, image.height), image.source, strict=True)
    point = [round((p - origin) * scale * length / source) for p, origin, scale, length, source in axes]
    if 0 <= point[0] < image.width and 0 <= point[1] < image.height:
        return point
    return None
