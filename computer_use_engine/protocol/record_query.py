# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bounded record queries. No caller-supplied expressions, selectors or JS."""

from math import isfinite

from .primitives import is_exact_type

_FIELDS = ("title", "text", "price", "status", "number")
_OPS = ("eq", "ne", "contains", "gte", "lte", "gt", "lt")
_METRICS = ("sum", "mean", "min", "max")
_FIELD = {"anyOf": [{"enum": list(_FIELDS)}, {"type": "integer", "minimum": 0, "maximum": 63}]}


def _obj(props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_RULE = _obj({
    "field": _FIELD, "op": {"enum": list(_OPS)},
    "value": {"anyOf": [{"type": "number"}, {"type": "string", "maxLength": 256}]},
})
_INDEXED = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "table": {"type": "integer", "minimum": 0, "maximum": 299},
        "kind": {"enum": ["row", "item", "article"]},
        "where": {"type": "array", "items": _RULE, "maxItems": 8},
        "select": {"type": "array", "items": _FIELD, "minItems": 1, "maxItems": 16, "uniqueItems": True},
        "sort": _obj({"field": _FIELD, "direction": {"enum": ["asc", "desc"]}}),
        "aggregate": _obj({"field": _FIELD, "op": {"enum": list(_METRICS)}}),
        "limit": {"type": "integer", "minimum": 0, "maximum": 300},
    },
}


_LABEL = {"type": "string", "minLength": 1, "maxLength": 128}
_CONDITION = {"anyOf": [
    _obj({op: _RULE["properties"]["value"] if op in ("=", "!=") else {"type": "number"}})
    for op in ("=", "!=", ">", ">=", "<", "<=")
] + [_obj({"contains": {"type": "string", "maxLength": 256}})]}
_NAMED = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "table": _INDEXED["properties"]["table"],
        "kind": _INDEXED["properties"]["kind"],
        "filter": {"type": "object", "propertyNames": _LABEL, "minProperties": 1, "maxProperties": 8,
                   "additionalProperties": _CONDITION},
        "min": _LABEL, "max": _LABEL, "count": {"type": "boolean"},
        "return": {**_INDEXED["properties"]["select"], "items": _LABEL},
        "limit": _INDEXED["properties"]["limit"],
    },
    "not": {"required": ["min", "max"]},
}
QUERY_SCHEMA = {"anyOf": [_INDEXED, _NAMED]}


def _valid_map(value, schema):
    return (isinstance(value, dict) and schema["minProperties"] <= len(value) <= schema["maxProperties"]
            and all(_valid(k, schema["propertyNames"]) and _valid(v, schema["additionalProperties"])
                    for k, v in value.items()))


def _valid(value, schema):
    if "anyOf" in schema:
        return any(_valid(value, part) for part in schema["anyOf"])
    if "enum" in schema:
        return value in schema["enum"]
    kind = schema["type"]
    if kind == "object":
        if "propertyNames" in schema:
            return _valid_map(value, schema)
        props = schema["properties"]
        return (isinstance(value, dict) and value.keys() <= props.keys()
                and value.keys() >= set(schema.get("required", ()))
                and ("not" not in schema or not set(schema["not"]["required"]) <= value.keys())
                and all(_valid(v, props[k]) for k, v in value.items()))
    if kind == "array":
        return (isinstance(value, list) and schema.get("minItems", 0) <= len(value) <= schema["maxItems"]
                and all(_valid(v, schema["items"]) for v in value)
                and (not schema.get("uniqueItems") or len(set(value)) == len(value)))
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return is_exact_type(value, int) and schema["minimum"] <= value <= schema["maximum"]
    if kind == "number":
        numeric = is_exact_type(value, int) or is_exact_type(value, float)
        return numeric and abs(value) <= 2**53 - 1 and isfinite(value)
    return isinstance(value, str) and schema.get("minLength", 0) <= len(value) <= schema["maxLength"]


def valid_query(value):
    return _valid(value, QUERY_SCHEMA)
