# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Test a recorded window with one changed short field, action, enabled report or layout transform at a time.

Use only authorized test frames. Each probe uses the same session and compares
to the original document. Missing markers are review candidates, including
intentional redaction or partial coverage. Output has no actual interface text.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails
from computer_use.interaction.read.presentation.rendering.document import render_document

if __package__:
    from .observation_replay import WindowReplay
else:
    from observation_replay import WindowReplay


TEXT = {
    "AXValue",
    "AXTitle",
    "AXDescription",
    "AXHelp",
    "AXPlaceholderValue",
    "Name",
    "HelpText",
    "Value.Value",
    "Text.DocumentRange",
    "name",
    "description",
    "Text.text",
    "Value.text",
}
MARKER = "Jk7Z"
GEOMETRY = {
    "AXPosition",
    "AXSize",
    "AXFrame",
    "BoundingRectangle",
    "ClickablePoint",
    "Win32.ClientRectangle",
    "Win32.WindowRectangle",
    "Component.extents",
    "frame",
    "boundsInScreen",
}
TRANSFORMS = ((1, 337, 185), (1, -2000, -700), (2, 0, 0))


def _properties(raw):
    for node in raw["nodes"]:
        for index, entry in enumerate(node.get("properties") or ()):
            prop = raw["propertyPool"][entry["property"]] if "property" in entry else entry
            value = prop.get("value") or {}
            if "metadataValue" in value:
                value = raw["metadataValues"][value["metadataValue"]]
            yield node, index, prop, value


def geometry_variant(data, scale, dx, dy):
    """Transform the coordinate records, never the shared pool or a value inside user content."""
    raw = json.loads(data)
    offsets = {"x": dx, "left": dx, "right": dx, "y": dy, "top": dy, "bottom": dy, "width": 0, "height": 0}

    def transform(record):
        count = 0
        fields = record.get("data")
        if not isinstance(fields, dict):
            return count
        for key, field in fields.get("fields", ()):
            number = field.get("data")
            if isinstance(number, dict):
                count += transform(field)
            # Keep unavailable-position sentinels such as AT-SPI's INT_MIN.
            elif key.lower() in offsets and type(number) in (int, float) and -(2**31) < number < 2**31 - 1:
                field["data"] = number * scale + offsets[key.lower()]
                count += 1
        return count

    total = 0
    for node, index, prop, value in _properties(raw):
        if prop["key"][-1] in GEOMETRY:
            local = deepcopy(value)
            changed = transform(local)
            if changed:
                total += changed
                node["properties"][index] = {**prop, "value": local}
    return total, json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode()


def verify_geometry(data, capabilities=()):
    """Check translation and scale invariance. Layout differences need review, including rounding."""
    reader = WindowReplay(capabilities=capabilities)
    coordinates, control = geometry_variant(data, 1, 0, 0)
    if not coordinates:
        raise ValueError("No supported coordinate fields")

    def read(wire):
        snap, _, _, doc = reader.read_document(wire, json.loads(wire), lambda name=None: None)
        return snap.refs, doc.text

    refs, body = read(data)
    if "Presentation fallback" in body or read(control) != (refs, body):
        raise ValueError("Cannot establish an unchanged geometry control")
    issues = []
    for scale, dx, dy in TRANSFORMS:
        count, wire = geometry_variant(data, scale, dx, dy)
        current, text = read(wire)
        checks = {"coordinates": count == coordinates, "bindings": refs == current, "body": body == text}
        if not all(checks.values()):
            issues.append({"transform": [scale, dx, dy], "changed": [k for k, ok in checks.items() if not ok]})
    return {
        "engine": reader.digest,
        "input": hashlib.sha256(data).hexdigest(),
        "capabilities": reader.capabilities,
        "coordinates": coordinates,
        "transforms": TRANSFORMS,
        "checked": len(TRANSFORMS),
        "issues": issues,
    }


def probes(data, published, *, start=0, stride=1):
    """Inline pooled properties locally. A probe must never edit another consumer."""
    if start < 0 or stride < 1:
        raise ValueError("Need a nonnegative start and positive stride")
    raw = json.loads(data)
    targets = []
    for node, index, prop, value in _properties(raw):
        key = prop["key"][-1]
        if node["id"] not in published or key not in TEXT:
            continue
        text = value.get("data")
        if not isinstance(text, str) or len(text) > 192:
            continue
        node["properties"][index] = {**prop, "value": {**value, "data": MARKER + text}}
        targets.append((key, node["id"], text == ""))
    # Encode the large tree once. Each individual wire differs from this
    # materialized template by exactly one inserted ASCII string.
    marker = MARKER.encode()
    pieces = json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode().split(marker)
    if len(pieces) != 1 + len(targets):
        raise ValueError("The marker is already present in the input")
    template = b"".join(pieces)
    offset = len(pieces[0])
    for i, (key, source, empty) in enumerate(targets):
        if i >= start and (i - start) % stride == 0:
            yield i, key, source, empty, template[:offset] + marker + template[offset:]
        offset += len(pieces[i + 1])


def verify(data, capabilities=(), *, start=0, stride=1, limit=None):
    """Run the public SDK read path. Check MCP transport separately by replay."""
    if limit is not None and limit < 1:
        raise ValueError("Limit must be positive")
    reader = WindowReplay(capabilities=capabilities)
    raw = json.loads(data)

    def read(wire):
        # These probes never change platform, session, roots or surface.
        snap, _, _, doc = reader.read_document(wire, raw, lambda name=None: None)
        return snap, doc

    base, original = read(data)
    if MARKER in original.text or "Presentation fallback" in original.text:
        raise ValueError("Cannot evaluate this marker on the original document")
    totals = Counter()
    checked = empty = 0
    issues = []
    for ordinal, key, source, blank, wire in probes(data, base.aliases, start=start, stride=stride):
        if checked == 0:
            control, view = read(wire.replace(MARKER.encode(), b"", 1))
            if view.text != original.text or control.refs != base.refs:
                raise ValueError("Materializing pooled properties changed the baseline")
            del control, view
        current, doc = read(wire)
        diff = plan_document_diff(original, doc, base.refs, current.refs)
        update = render_document(doc, diff, public_api=True)
        ref = base.aliases[source]
        detail = CapturedElementDetails.from_document(doc)(int(ref)).text if ref in current.refs else ""
        checks = {
            "bindings": current.refs == base.refs,
            "body": MARKER in doc.text,
            "delta": MARKER in update,
            "detail": MARKER in detail,
            "presentation": "Presentation fallback" not in doc.text,
        }
        if not all(checks.values()):
            issues.append({"index": ordinal, "field": key, "missing": [k for k, ok in checks.items() if not ok]})
        checked += 1
        empty += int(blank)
        totals[key] += 1
        if limit is not None and checked >= limit:
            break
    return {
        "engine": reader.digest,
        "input": hashlib.sha256(data).hexdigest(),
        "capabilities": reader.capabilities,
        "start": start,
        "stride": stride,
        "limit": limit,
        "checked": checked,
        "empty": empty,
        "fields": dict(totals),
        "issues": issues,
    }


def _update(before, after):
    diff = plan_document_diff(before[1], after[1], before[0].refs, after[0].refs)
    return render_document(after[1], diff, public_api=True)


def _command_sites(raw, published):
    """Split at property *references*, so a change to a pooled catalogue always stays local."""
    sites = []
    for node, index, prop, value in _properties(raw):
        if node["id"] not in published or prop["key"] != ["toolkit", "actions"]:
            continue
        record = value.get("data")
        if not isinstance(record, dict) or not record.get("items"):
            continue
        slot = node["properties"]
        sites.append((node["id"], slot[index], prop, value))
        slot[index] = MARKER
    pieces = _encode(raw).split(_encode(MARKER))
    if len(pieces) != len(sites) + 1:
        raise ValueError("The marker is already present in the input")
    buffer = bytearray(pieces[0])
    locations = []
    for (_, entry, _, _), suffix in zip(sites, pieces[1:], strict=True):
        start = len(buffer)
        buffer.extend(_encode(entry))
        locations.append((start, len(buffer)))
        buffer.extend(suffix)
    template = bytes(buffer)
    for (source, _, prop, value), (left, right) in zip(sites, locations, strict=True):
        yield source, prop, value, template, left, right


def _encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def _direct(view):
    return [a for a in view.get("actions", ()) if a.get("key") and not a.get("target")]


def _action_name(item):
    record = item.get("data")
    if not isinstance(record, dict):
        return None
    names = [v.get("data") for k, v in record.get("fields", ()) if k == "name"]
    return names[0] if len(names) == 1 and isinstance(names[0], str) else None


def _without_command(raw, prop, value, positions):
    items = value["data"]["items"]
    record = {**value["data"], "items": [item for i, item in enumerate(items) if i not in positions]}
    replacement = {**prop, "value": {**value, "data": record}}
    # Keep the *unread* count constant. Inline any pooled count/read record
    # only for this action catalogue, just as we do for the list above.
    read = prop.get("read") or {}
    if "metadataRead" in read:
        read = raw["readMetadata"][read["metadataRead"]]
    details = list(read.get("details") or ())
    for i, (name, count) in enumerate(details):
        if name == "total":
            if "metadataValue" in count:
                count = raw["metadataValues"][count["metadataValue"]]
            old = count["data"]
            size = len(positions)
            new = {**old, "integer": str(int(old["integer"]) - size)} if isinstance(old, dict) else old - size
            details[i] = [name, {**count, "data": new}]
            replacement["read"] = {**read, "details": details}
    return replacement


def verify_commands(data, commands, capabilities=(), *, start=0, stride=1, limit=None):
    """Withdraw one direct command. A disabled receiver or an inferred click can retain the same summary."""
    if start < 0 or stride < 1 or (limit is not None and limit < 1):
        raise ValueError("Need a nonnegative start, positive stride and positive limit")
    reader = WindowReplay(capabilities=capabilities)
    raw = json.loads(data)

    def read(wire):
        # Only a property below the window changes. Session and scope stay fixed.
        snap, _, _, doc = reader.read_document(wire, raw, lambda name=None: None)
        if "Presentation fallback" in doc.text:
            raise ValueError("Cannot establish a comparable presentation")
        return snap, doc

    original = read(data)
    base, doc = original
    details = CapturedElementDetails.from_document(doc)
    results, skipped = [], []
    index = -1
    for source, prop, value, template, left, right in _command_sites(json.loads(data), base.aliases):
        ref = int(base.aliases[source])
        view = base.capture.node_view(source)
        actions = _direct(view)
        items = value["data"]["items"]
        positions = defaultdict(set)
        for i, item in enumerate(items):
            positions[_action_name(item)].add(i)
        seen = set()
        for action in actions:
            kind, key = action["kind"], action["key"]
            if kind not in commands or action.get("available") is False or key in seen:
                continue
            seen.add(key)
            index += 1
            if index < start or (index - start) % stride:
                continue
            matching = positions[key]
            first = next(iter(matching), None)
            if (
                first is None
                or any(a != action for a in actions if a["key"] == key)
                or any(items[i] != items[first] for i in matching)
            ):
                skipped.append({"ref": ref, "kind": kind})
                continue
            others = [a for a in actions if a["key"] != key]
            replacement = _without_command(raw, prop, value, matching)
            wire = b"".join((template[:left], _encode(replacement), template[right:]))
            current = read(wire)
            now, new = current
            same = now.refs == base.refs
            remaining = _direct(now.capture.node_view(source)) if same else None
            competing = "invoke" if kind == "show_menu" else "show_menu"
            results.append(
                {
                    "ref": ref,
                    "kind": kind,
                    "occurrences": len(matching),
                    "input": hashlib.sha256(wire).hexdigest(),
                    "paired": any(a["kind"] == competing and a.get("available") is not False for a in others),
                    "disabled": view.get("states", {}).get("enabled") is False,
                    "bindings": same,
                    "isolated": remaining == others,
                    "body": doc.text != new.text,
                    "delta": _update(original, current) != "Tree: unchanged",
                    "restore": _update(current, original) != "Tree: unchanged",
                    "detail": same and details(ref).text != CapturedElementDetails.from_document(new)(ref).text,
                }
            )
            if limit is not None and len(results) >= limit:
                break
        if limit is not None and len(results) >= limit:
            break
    return {
        "engine": reader.digest,
        "input": hashlib.sha256(data).hexdigest(),
        "capabilities": reader.capabilities,
        "start": start,
        "stride": stride,
        "limit": limit,
        "checked": len(results),
        "skipped": skipped,
        "results": results,
    }


def verify_enablement(data, references, capabilities=(), *, previous=()):
    """Exercise only unambiguous Boolean reports. A passive label may legitimately have a silent change."""
    reader = WindowReplay(capabilities=capabilities)
    raw = json.loads(data)

    def read(wire):
        snap, _, _, doc = reader.read_document(wire, json.loads(wire), lambda name=None: None)
        if "Presentation fallback" in doc.text:
            raise ValueError("Cannot establish a comparable presentation")
        return snap, doc

    history = []
    for wire in previous:
        read(wire)
        history.append(hashlib.sha256(wire).hexdigest())
    original = read(data)
    snap, doc = original
    fields = defaultdict(list)
    for node, index, prop, value in _properties(raw):
        if prop["key"][-1] in {"AXEnabled", "IsEnabled", "enabled", "isEnabled"}:
            fields[node["id"]].append((node["properties"], index, prop, value))
    results, skipped = [], []
    for ref in sorted(set(references)):
        if str(ref) not in snap.refs:
            raise ValueError(f"Unknown element reference {ref}")
        source = snap.refs[str(ref)]
        candidates = fields[source]
        if len(candidates) != 1 or type(candidates[0][3].get("data")) is not bool:
            skipped.append(ref)
            continue
        properties, index, prop, value = candidates[0]
        old = value["data"]
        if snap.capture.node_view(source).get("states", {}).get("enabled") is not old:
            skipped.append(ref)
            continue
        detail = CapturedElementDetails.from_document(doc)(ref).text
        for kind, replacement in (
            ("flip", {**prop, "value": {**value, "data": not old}}),
            ("partial", {**prop, "read": {**(prop.get("read") or {}), "complete": False}}),
            ("missing", None),
        ):
            # Inline only the affected recipient. One pool entry can back many controls.
            saved = properties[index]
            patch = [] if replacement is None else [replacement]
            properties[index : index + 1] = patch
            wire = json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode()
            properties[index : index + len(patch)] = [saved]
            current = read(wire)
            now, view = current
            forward, reverse = _update(original, current), _update(current, original)
            same = now.refs == snap.refs
            results.append(
                {
                    "ref": ref,
                    "kind": kind,
                    "input": hashlib.sha256(wire).hexdigest(),
                    "before": old,
                    "reported": now.capture.node_view(source).get("states", {}).get("enabled") if same else None,
                    "bindings": same,
                    "body": doc.text != view.text,
                    "delta": forward != "Tree: unchanged",
                    "restore": reverse != "Tree: unchanged",
                    "detail": same and CapturedElementDetails.from_document(view)(ref).text != detail,
                    "notice": f"Enabled [elements {ref}]: <unknown>" in forward,
                    "resumed": f"Enabled [elements {ref}]: true" in reverse,
                }
            )
    return {
        "engine": reader.digest,
        "input": hashlib.sha256(data).hexdigest(),
        "previous": history,
        "capabilities": reader.capabilities,
        "checked": len(results),
        "skipped": skipped,
        "results": results,
    }


def read_frame(path):
    data = path.read_bytes()
    return gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("--capability", action="append", default=[])
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--geometry", action="store_true", help="Check whole-window translation and scaling only.")
    modes.add_argument("--enabled", type=int, action="append", help="Check one element reference. Repeat for more.")
    modes.add_argument(
        "--command", action="append", choices=("invoke", "show_menu"), help="Remove one direct command at a time."
    )
    parser.add_argument(
        "--previous", type=Path, action="append", default=[], help="Earlier frame for --enabled, in order."
    )
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    data = read_frame(args.frame)
    if (args.geometry or args.enabled) and (args.start or args.stride != 1 or args.limit is not None):
        parser.error("Field sampling options cannot be used with --geometry or --enabled")
    if args.previous and not args.enabled:
        parser.error("--previous requires --enabled")
    if args.geometry:
        report = verify_geometry(data, args.capability)
    elif args.enabled:
        report = verify_enablement(data, args.enabled, args.capability, previous=map(read_frame, args.previous))
    elif args.command:
        report = verify_commands(
            data, args.command, args.capability, start=args.start, stride=args.stride, limit=args.limit
        )
    else:
        report = verify(data, args.capability, start=args.start, stride=args.stride, limit=args.limit)
    sys.stdout.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
