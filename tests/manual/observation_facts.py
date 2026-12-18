# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Join a retained driver frame to one prepared public tree without reading the desktop.

Node and property indexes address the original raw arrays (zero based). Display lines
address the public full rendering (one based), before MCP budgeting or history edits.
A detail address names a retained source. It does not assert that every driver field
survived normalization or that the client saw the source.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256

from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails
from computer_use.interaction.read.presentation.rendering.document import render_document

# Only direct provider text slots. Require the normalized value and the Rust
# comparison's actual numbered declaration as independent evidence below.
_SHARED_TEXT = {
    ("macos.ax", "AXHelp"): ("help", "Help"),
    ("macos.ax", "AXDescription"): ("description", "Description"),
    ("windows.uia", "HelpText"): ("help", "Help"),
    ("windows.uia", "FullDescription"): ("description", "Description"),
    ("windows.uia", "ItemStatus"): ("item_status", "Item status"),
    ("linux.atspi", "description"): ("description", "Description"),
}


def _pooled(raw, item, key, pool):
    if item is not None and key in item:
        return raw[pool][item[key]]
    return item


def _read(raw, row):
    return _pooled(raw, row.get("read"), "metadataRead", "readMetadata") or {}


def _issues(read):
    return [issue["reason"] for issue in read.get("issues", ())]


def _value_kind(value):
    if value is None:
        return "unavailable"
    data = value["data"]
    if data is None:
        return "null"
    if isinstance(data, str):
        return "text" if data else "empty_string"
    if isinstance(data, dict):
        return next((part for part in ("fields", "items", "ref") if part in data), "encoded")
    return "scalar"


def _same_descriptions(catalogue, view):
    if not catalogue or catalogue.get("state") != "complete":
        return False
    source = [(a["name"], a["description"]) for a in catalogue["items"] if a.get("description")]
    mapped = [(a.get("key"), a["description"]) for a in view.get("actions", ()) if a.get("description")]
    return bool(source) and source == mapped


def _properties(raw, node, view, declarations, catalogue):
    if node["properties"] is None:
        return None
    entries = [_pooled(raw, item, "property", "propertyPool") for item in node["properties"]]
    counts = Counter(tuple(item["key"]) for item in entries)
    result = []
    for index, entry in enumerate(entries):
        key = tuple(entry["key"])
        read = _read(raw, entry)
        value = _pooled(raw, entry["value"], "metadataValue", "metadataValues")
        fact = {
            "index": index,
            "key": list(key),
            "state": entry.get("state", "value"),
            "complete": read.get("complete"),
            "value_kind": _value_kind(value),
            "disposition": "unknown",
        }
        if "property" in node["properties"][index]:
            fact["pool"] = node["properties"][index]["property"]
        if read.get("issues"):
            fact["issues"] = _issues(read)
        result.append(fact)
        if (
            not declarations
            or counts[key] != 1
            or entry.get("arguments")
            or fact["state"] != "value"
            or fact["complete"] is False
            or "issues" in fact
        ):
            continue
        if key == ("toolkit", "actions") and fact["complete"] is True and _same_descriptions(catalogue, view):
            lines = [row["full_line"] for row in declarations if row["field"] == "Action descriptions"]
            if len(lines) == 1 and lines[0] is not None:
                fact["shared_descriptions_line"] = lines[0]
        if key[0] != node["source"] or key not in _SHARED_TEXT or not isinstance(value["data"], str):
            continue
        path, label = _SHARED_TEXT[key]
        values = [view[path]] if path in view else []
        values.extend(s.get("value") for s in view.get("supplements", ()) if s["key"] == path)
        lines = [record["full_line"] for record in declarations if record["field"] == label]
        if values == [value["data"]] and len(lines) == 1 and lines[0] is not None:
            fact.update(disposition="shared", full_line=lines[0])
    return result


def _comparison(document, unavailable):
    (tree,) = ComparisonDocument.capture(document).to_data()["trees"]
    visible = tree.get("visible_lines")
    if visible is None:
        unavailable["visible_lines"] = "No visible comparison for this preparation"
        return None, []
    records = {item["ref"]: item for item in tree["nodes"]}
    if "shared" not in tree:
        unavailable["shared"] = "No declaration index in this comparison"
        return records, []
    # Gaps, notes and document text can shift physical line numbers. Match the
    # complete line digest only when it occurs once in the actual public text.
    lines = defaultdict(list)
    if tree["shared"]:
        for number, text in enumerate(render_document(document, public_api=True).split("\n"), start=1):
            lines[sha256(text.encode()).hexdigest()].append(number)
    shared = []
    for index, label, members, _signature in tree["shared"]:
        matches = lines[visible[index]]
        shared.append(
            {
                "field": label,
                "members": list(members),
                "body_line": index + 1,
                "full_line": matches[0] if len(matches) == 1 else None,
            }
        )
    return records, shared


def _normalization(handle, projection, unavailable):
    describe = getattr(handle, "normalization_evidence", None)
    evidence = describe() if describe else None
    normalized = defaultdict(list)
    if evidence is None:
        unavailable["normalization"] = "No field ledger on this preparation"
        unavailable["provider_inputs"] = "No provider ordinal trace on this preparation"
        return normalized, {}, {}
    dispositions = defaultdict(list)
    for part, branch in enumerate(projection or ()):
        if branch is None:
            continue
        for index, disposition in enumerate(branch["fields"]):
            dispositions[disposition["source"], disposition["attribute"]].append([part, index])
    for row in evidence["fields"]:
        token, ref = row.pop("node"), row.pop("ref")
        row["dispositions"] = [address for name in row["attributes"] for address in dispositions[ref, name]]
        normalized[token, ref].append(row)
    inputs = evidence.get("inputs")
    if inputs is None:
        unavailable["provider_inputs"] = "No provider ordinal trace on this preparation"
    return normalized, evidence["sources"] or {}, inputs or {}


def _origins(raw, node, paths, sources, inputs, properties):
    # A provider identifies an input of normalization, not the final spelling.
    # Repeated property names, arguments and non-native namespaces need the
    # exact provider ordinal. Do not infer it from a coincident value.
    positions = defaultdict(list)
    supplements = defaultdict(list)
    if inputs is not None:
        for item in inputs:
            index, provider = item["index"], item["provider"]
            properties[index].update(provider=provider, normalization_path=item["path"])
            positions[provider].append(index)
            # A successful supplement writes the value at this exact slot.
            # Its normalized row describes the record one level above it.
            # Failed conversions use a named path and never own a slot.
            path = item["path"]
            if path and len(path) == 3 and path[0] == "supplements" and type(path[1]) is int and path[2] == "value":
                supplements[path[1]].append(index)
    else:
        for index, item in enumerate(node["properties"] or ()):
            entry = _pooled(raw, item, "property", "propertyPool")
            namespace, key = entry["key"]
            if namespace == node["source"] and isinstance(key, str):
                positions[key].append(None if entry.get("arguments") else index)
    for row in paths:
        indexes = positions.get(sources.get(row["key"]), ())
        path = row["path"]
        if not indexes and path and len(path) == 2 and path[0] == "supplements" and type(path[1]) is int:
            indexes = supplements.get(path[1], ())
        row["property_index"] = indexes[0] if len(indexes) == 1 else None
    return paths


def observation_facts(raw, snapshot, prepared, *, document=None):
    """Return JSON evidence for an already admitted frame and its own numbered snapshot.

    Pass the actual single-tree DisplayDocument when it has a scope or a text prefix.
    This function never promotes a comparison to the presenter's delivered baseline.
    """
    # Sampling is deliberately before the auditor's own details and layout queries.
    measure = getattr(snapshot.capture, "read_work", None)
    work = measure() if measure is not None else None
    inspect_sources = getattr(snapshot.capture, "read_evidence", None)
    reports = inspect_sources() if inspect_sources is not None else None
    if document is None:
        document = DisplayDocument.tree(prepared)
    (part,) = (item for item in document.parts if isinstance(item, DisplayTree))
    if part.prepared is not prepared or prepared.snapshot is not snapshot:
        raise ValueError("Observation evidence needs the same numbered snapshot and prepared document")
    origin = dict(raw["read"]["details"])["observation_id"]
    observed = _pooled(raw, origin, "metadataValue", "metadataValues")["data"]
    if (raw["session"], raw["platform"], observed) != (snapshot.session, snapshot.backend, snapshot.id) or tuple(
        raw["read"]["intervalNs"]
    ) != snapshot.interval_ns:
        raise ValueError("Raw observation and captured source differ")
    # These are the exact roots that produced this document. Preparing again
    # could pick another policy or layout. An older binary may lack this export.
    describe = getattr(prepared.handle, "presentation_evidence", None)
    projection = describe() if describe is not None else None
    unavailable = {
        "field_dispositions": "Provider paths trace normalization. Only verified shared lines prove full-text placement."
    }
    if not projection or None in projection:
        unavailable["elisions"] = "Some roots have no compact presentation evidence"
    if not projection or any(root is None or root["stages"] is None for root in projection):
        unavailable["stage_trace"] = "Per-rule diagnostics were not recorded for all roots"
    normalized, sources, inputs = _normalization(prepared.handle, projection, unavailable)
    records, shared = _comparison(document, unavailable)
    declarations = defaultdict(list)
    for row in shared:
        for member in row["members"]:
            declarations[member].append(row)
    catalogues = {}
    if any(row["field"] == "Action descriptions" for row in shared):
        catalogues = {row["node"]: row["actions"] for row in snapshot.capture.lookup_evidence([])["nodes"]}
    targets = set(prepared.refs)
    continuations = set(prepared.inline_child_refs)
    by_token = {token: ref for ref, token in snapshot.refs.items()}
    details = CapturedElementDetails.from_document(document)
    nodes = []
    for index, node in enumerate(raw["nodes"]):
        token = node["id"]
        ref = by_token.get(token)
        record = records.get(ref, {}) if records is not None else {}
        fields = ["role", "geometry", "states"]
        if ref in declarations:
            fields.extend(("help", "description", "supplements", "actions"))
        view = snapshot.capture.node_view(token, fields) or {}
        element = None
        if ref is not None and ref.isdecimal() and str(int(ref)) == ref:
            element = int(details(int(ref)).reference)
        properties = _properties(raw, node, view, declarations.get(ref), catalogues.get(token))
        paths = _origins(raw, node, normalized[token, ref], sources.get(token, {}), inputs.get(token), properties)
        nodes.append(
            {
                "index": index,
                "id": token,
                "source": node["source"],
                "native_type": node["nativeType"],
                "kind": node["kind"],
                "observed": snapshot.capture.contains_observed(token),
                "issues": _issues(_read(raw, node)),
                "ref": ref,
                "role": view.get("role"),
                "states": view.get("states"),
                "bounds": view.get("geometry", {}).get("bounds"),
                "source_report": reports.get(token) if reports is not None else None,
                "parent_ref": record.get("parent"),
                "prepared_target": ref in targets,
                "body_record": bool(record) if records is not None else None,
                "child_continuation": ref in continuations,
                "details_element": element,
                "normalization": paths,
                "properties": properties,
            }
        )
    return {
        "platform": snapshot.backend,
        "session": snapshot.session,
        "observation_id": snapshot.id,
        "roots": list(snapshot.roots),
        "scope": list(part.scope),
        "projection": projection,
        "work": work,
        "nodes": nodes,
        "shared": shared,
        "unavailable": unavailable,
    }
