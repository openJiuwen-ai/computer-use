# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Admission and pre-serialization protection for the observation-only v1 profile."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from computer_use.protocol.primitives import is_exact_type

SOURCES = {"android": "android.accessibility", "ios": "ios.xcui"}
_NATIVE = {"android": "AccessibilityNodeInfo", "ios": "XCUIElementSnapshot"}
_REQUIRED = {"version", "mode", "authorization", "device", "osVersion", "display", "orientation", "space"}
_FLAGS = frozenset((
    "isPassword", "isEnabled", "isFocused", "isAccessibilityFocused", "isEditable",
    "isVisibleToUser", "isSelected", "isFocusable",
))
_BOUNDS = frozenset(("boundsInScreen", "boundsInWindow", "frame"))
_EDGES = frozenset(("children", "parent", "labeledBy", "labelFor", "traversalBefore", "traversalAfter"))


def _finite(value: Any) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _valid_profile(profile: Any, android: bool) -> bool:
    if not isinstance(profile, Mapping) or not _REQUIRED <= profile.keys():
        return False
    if profile.keys() - _REQUIRED - ({"windowToScreen"} if android else {"scene"}):
        return False
    if not is_exact_type(profile["version"], int) or profile["version"] != 1 or profile["mode"] != "observationOnly":
        return False
    if profile["authorization"] not in (("test", "service") if android else ("ownedAppTest",)):
        return False
    if profile["space"] not in (("screen", "window") if android else ("screen",)):
        return False
    if not is_exact_type(profile["orientation"], int) or profile["orientation"] not in (0, 90, 180, 270):
        return False
    labels = ("device", "osVersion", "display") if android else ("device", "osVersion", "display", "scene")
    return all(isinstance(profile.get(key), str) and profile[key] for key in labels)


def _check_profile(platform: str, profile: Any) -> None:
    if not _valid_profile(profile, platform == "android"):
        raise ValueError("driver observation: invalid mobile snapshot profile")
    if "windowToScreen" in profile:
        matrix = profile["windowToScreen"]
        valid_matrix = profile["space"] == "window" and isinstance(matrix, (list, tuple)) and len(matrix) == 6
        if not valid_matrix or not all(map(_finite, matrix)):
            raise ValueError("driver observation: invalid mobile coordinate transform")


def _fields(row: dict) -> list:
    fields = row.get("properties")
    if fields is None:
        return []
    if not is_exact_type(fields, list):
        raise ValueError("driver observation: invalid mobile property list")
    return fields


def _key(prop: Any) -> tuple[str, str]:
    key = prop.get("key") if isinstance(prop, dict) else None
    if not isinstance(key, list) or len(key) != 2 or not all(isinstance(x, str) for x in key):
        raise ValueError("driver observation: invalid mobile property")
    return key[0], key[1]


def _protected(fields: list) -> bool:
    for prop in fields:
        _, name = _key(prop)
        payload = prop.get("value")
        data = payload.get("data") if isinstance(payload, dict) else None
        if name == "isPassword" and data is True:
            return True
        if name == "elementType" and data == "secureTextField":
            return True
    return False


def _typed(value: dict, data: Any) -> dict:
    # A native value may also have raw bytes or free-form metadata. Retain
    # just its declared type and the explicitly validated structural data.
    return {"nativeType": value.get("nativeType"), "data": data}


def _structural_value(name: str, value: Any) -> dict | None:
    if not isinstance(value, dict):
        return None
    data = value.get("data")
    if name in _FLAGS and isinstance(data, bool):
        return _typed(value, data)
    if name in ("className", "elementType") and isinstance(data, str):
        return _typed(value, data)
    if not isinstance(data, dict):
        return None
    if name in _BOUNDS and isinstance(data.get("fields"), list):
        fields = []
        for pair in data["fields"]:
            if not isinstance(pair, list) or len(pair) != 2 or pair[0] not in ("x", "y", "width", "height"):
                return None
            item = pair[1]
            if not isinstance(item, dict) or not _finite(item.get("data")):
                return None
            fields.append([pair[0], _typed(item, item["data"])])
        return _typed(value, {"fields": fields})
    if name in _EDGES and isinstance(data.get("items"), list):
        items = []
        for item in data["items"]:
            ref = item.get("data") if isinstance(item, dict) else None
            if not isinstance(ref, dict) or not isinstance(ref.get("ref"), str):
                return None
            items.append(_typed(item, {"ref": ref["ref"]}))
        return _typed(value, {"items": items})
    return None


def _valid_detail(key: str, data: Any) -> bool:
    if key == "relation":
        return isinstance(data, bool)
    if key in ("offset", "total", "inspectedCount"):
        return is_exact_type(data, int)
    if key == "state":
        return data in ("complete", "partial", "not_read", "error", "unavailable")
    return key == "certainty" and data in ("confirmed", "candidate", "unknown")


def _edge_read(source: dict) -> dict:
    read = {}
    if isinstance(source.get("complete"), bool):
        read["complete"] = source["complete"]
    details = []
    for pair in source.get("details") or ():
        if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[1], dict):
            continue
        key, item = pair
        data = item.get("data")
        if _valid_detail(key, data):
            details.append([key, _typed(item, data)])
    if details:
        read["details"] = details
    return read


def _protected_property(prop: dict) -> dict:
    _, name = _key(prop)
    value = _structural_value(name, prop.get("value"))
    if value is None:
        return {"key": prop["key"], "state": "redacted", "value": None}
    result = {"key": prop["key"], "value": value}
    if "state" in prop:
        result["state"] = prop["state"]
    if name in _EDGES and isinstance(prop.get("read"), dict):
        result["read"] = _edge_read(prop["read"])
    return result


def protect_snapshot(raw: dict) -> dict:
    """Copy only affected rows. Remove values and auxiliary data before encoding, logging or replay."""
    if (
        not isinstance(raw, dict) or raw.get("platform") not in ("android", "ios")
        or not isinstance(raw.get("nodes"), list)
    ):
        raise ValueError("expected an Android or iOS observation")
    nodes = []
    for row in raw["nodes"]:
        if not is_exact_type(row, dict):
            raise ValueError("driver observation: invalid mobile object")
        fields = _fields(row)
        if _protected(fields):
            row = {k: v for k, v in row.items() if k not in ("read", "identity")}
            row["properties"] = [_protected_property(prop) for prop in fields]
        nodes.append(row)
    return {**raw, "nodes": nodes}


def validate_snapshot(platform: str, profile: Any, nodes: Mapping[str, Any]) -> None:
    """Enforce the same scope and object family as the native decoder."""
    _check_profile(platform, profile)
    for row in nodes.values():
        if row["kind"] != "element" or row["source"] != SOURCES[platform] or row["nativeType"] != _NATIVE[platform]:
            raise ValueError("driver observation: invalid mobile object")
        fields = _fields(row)
        for prop in fields:
            source, name = _key(prop)
            if source != SOURCES[platform] and (source, name) != ("toolkit", "actions"):
                raise ValueError("driver observation: invalid mobile property source")
        if not _protected(fields):
            continue
        if "read" in row or "identity" in row or any(prop != _protected_property(prop) for prop in fields):
            raise ValueError("driver observation: protected fields require redaction")
