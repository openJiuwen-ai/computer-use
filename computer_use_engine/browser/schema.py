# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Shared browser action contract for hosts. Session-specific capabilities narrow the schema."""

from copy import deepcopy

from jsonschema import Draft202012Validator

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
    "if": {"required": ["cursor"]},
    "then": {"properties": {"kind": {"const": "snapshot"}, "mode": {"const": "dom"}}},
})


def action_validator(schema):
    return Draft202012Validator({**_VALIDATOR.schema, "properties": schema["properties"]})


def input_schema(*, headless, chooser_cancel=False, borrowed=False):
    """Expose only available observation modes, without changing the shared wire validator."""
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
