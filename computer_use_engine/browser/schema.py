# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Shared browser action contract for hosts. Session-specific capabilities narrow the schema."""

from copy import deepcopy

from jsonschema import Draft202012Validator

from computer_use.protocol.record_query import QUERY_SCHEMA

READ_FIELDS = {
    "navigate": ("url",),
    "newPage": ("url",),
    "tabs": (),
    "switch": ("targetId",),
    "snapshot": ("cursor", "targetId"),
}


_COORD = {"type": "integer", "minimum": 0}
_LABEL = {"type": "string", "minLength": 1, "maxLength": 4096}
_TARGET = {
    "type": "object",
    "properties": {
        "by": {"type": "string", "enum": ["role", "text", "selector", "vision", "intent", "ref"]},
        "ref": _LABEL,
        "snapshotId": _LABEL,
        "role": _LABEL,
        "within": _LABEL,
        "name": _LABEL,
        "query": _LABEL,
        "x": _COORD,
        "y": _COORD,
        "screenshotRef": _LABEL,
    },
    "required": ["by"],
    "if": {"required": ["by"], "properties": {"by": {"const": "ref"}}},
    "then": {
        "required": ["ref", "snapshotId"],
        "propertyNames": {"enum": ["by", "ref", "snapshotId"]},
    },
    "else": {"not": {"anyOf": [{"required": ["ref"]}, {"required": ["snapshotId"]}]}},
    "additionalProperties": False,
}
INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {
            "type": "string",
            "enum": [
                "navigate",
                "snapshot",
                "inspectImage",
                "locate",
                "click",
                "type",
                "drag",
                "waitFor",
                "tabs",
                "switch",
                "newPage",
                "closePage",
                "continue",
                "discard",
            ],
        },
        "url": {"type": "string", "minLength": 1, "maxLength": 8192},
        "focusRefs": {"type": "array", "items": {"type": "string", "pattern": "^e[1-9][0-9]{0,7}$"},
                      "minItems": 1, "maxItems": 8, "uniqueItems": True},
        "recordQuery": QUERY_SCHEMA,
        "domWatch": {"enum": ["start", "read", "stop", "prefetch", "records"]},
        "afterSnapshotId": {"type": "string", "pattern": "^[0-9a-f]{32}$", "maxLength": 32},
        "cursor": {"type": "string", "pattern": "^[0-9a-f]{32}$", "maxLength": 32},
        "actionId": _LABEL,
        "targetId": _LABEL,
        "documentId": _LABEL,
        "target": _TARGET,
        "to": {**_TARGET, "required": []},
        "text": {"type": "string", "maxLength": 65536},
        "entry": {"type": "string", "enum": ["keys"]},
        "sensitive": {"type": "boolean"},
        "mode": {"type": "string", "enum": ["dom", "vision"]},
        "continuation": _LABEL,
        "x": _COORD,
        "y": _COORD,
    },
    "required": ["kind"],
    "additionalProperties": False,
}
# The hosted tool card only preserves the object schema. Keep cross-field rules in the wire validator.
_VALIDATOR = Draft202012Validator({
    **INPUT_SCHEMA,
    "allOf": [
        {"if": {"required": ["recordQuery"]},
         "then": {"required": ["domWatch"], "properties": {"domWatch": {"const": "records"}}}},
        {"if": {"required": ["domWatch"], "properties": {"domWatch": {"const": "prefetch"}}},
         "then": {"required": ["focusRefs"]}},
        {"if": {"required": ["domWatch"], "properties": {"domWatch": {"const": "records"}}},
         "then": {"not": {"required": ["focusRefs"]}}},
        {"if": {"required": ["focusRefs"]}, "then": {"required": ["afterSnapshotId"]}},
        {"if": {"required": ["domWatch"]}, "then": {
            "properties": {"kind": {"const": "snapshot"}, "mode": {"const": "dom"}},
            "not": {"required": ["cursor"]},
        }},
        {"if": {"required": ["domWatch"], "properties": {"domWatch": {"enum": ["read", "stop"]}}},
         "then": {"not": {"required": ["afterSnapshotId"]}}},
    ],
    "if": {"anyOf": [{"required": ["cursor"]}, {"required": ["afterSnapshotId"]}]},
    "not": {"required": ["cursor", "afterSnapshotId"]},
    "then": {"properties": {"kind": {"const": "snapshot"}, "mode": {"const": "dom"}}},
})


def normalize_action(action):
    """Both agent interfaces accept a record query as an implicit records observation."""
    if action.get("kind") == "snapshot" and "recordQuery" in action and "domWatch" not in action:
        return {**action, "domWatch": "records"}
    return action


def action_validator(schema):
    return Draft202012Validator({**_VALIDATOR.schema, "properties": schema["properties"]})


def _access_schema(access):
    if access.interactive:
        from computer_use_browser.site import SITE_ACTIONS

        fields = deepcopy(INPUT_SCHEMA["properties"])
        fields["kind"]["enum"] = list(SITE_ACTIONS)
        fields["url"]["enum"] = list(access.pages)
        fields["text"]["maxLength"] = 256
        target = fields["target"]["properties"]
        target["by"]["enum"] = ["ref", "text"]
        fields["target"]["properties"] = {k: target[k] for k in ("by", "ref", "snapshotId", "query")}
        allowed = {"kind", *(k for keys in SITE_ACTIONS.values() for k in keys)}
        return {**INPUT_SCHEMA, "properties": {k: v for k, v in fields.items() if k in allowed}}
    if access.shared_cards is not None:
        return {**INPUT_SCHEMA, "properties": {"kind": {"type": "string", "enum": ["snapshot"]}}}
    fields = INPUT_SCHEMA["properties"]
    return {
        **INPUT_SCHEMA,
        "properties": {
            "kind": {"type": "string", "enum": list(READ_FIELDS)},
            "url": {**fields["url"], "enum": list(access.pages)},
            "targetId": fields["targetId"],
            "cursor": fields["cursor"],
        },
    }


def input_schema(*, headless, chooser_cancel=False, borrowed=False, access=None):
    """Expose only available observation modes, without changing the shared wire validator."""
    if access is not None:
        return _access_schema(access)
    if not headless and not chooser_cancel and not borrowed:
        return INPUT_SCHEMA
    schema = deepcopy(INPUT_SCHEMA)
    fields = schema["properties"]
    actions = fields["kind"]["enum"]
    if borrowed:
        actions[:] = [k for k in actions if k not in ("navigate", "tabs", "switch", "newPage", "closePage")]
    if chooser_cancel and not headless:
        actions.append("checkFileChooser")
    fields["mode"]["enum"] = ["dom"]
    for name in ("target", "to"):
        target = fields[name]["properties"]
        target["by"]["enum"] = [entry for entry in target["by"]["enum"] if entry != "vision"]
        target.pop("screenshotRef", None)
    return schema
