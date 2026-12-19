# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Positive AX classification of a system capture status child, never a name filter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from computer_use.session.interfaces import WindowIdentity

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computer_use.protocol.records import NativeDirectory, SurfaceInfo

    from .window_parts import WindowPart


SHARING_CONTROL_FIELDS = (
    "AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXHelp", "AXURL", "AXValue", "AXEnabled",
    "AXFocused", "AXModal", "AXSelectedText", "AXPlaceholderValue",
)

# Classification only avoids an incidental pixel read; it must leave the
# requested image time to run. Native collectors share this soft allowance;
# operation/RPC deadlines and cleanup retain their ordinary lifetimes.
SHARING_CONTROL_BUDGET_MS = 100


def optional_classification_exhausted(code: str, detail: str) -> bool:
    """Recognize the negotiated soft time budget, not generic or node/depth incompleteness.

    Older native replies expose this optional-budget reason through their
    observation_incomplete detail; a general partial tree is not this signal.
    """
    return code == "observation_incomplete" and detail in (
        "optional observation budget exhausted; retain the window's pixels",
        "Observation budget exhausted: Optional observation collection budget exhausted",
    )


@dataclass(frozen=True)
class SharingControlContext:
    """Window relationships and AX facts that justify a cached sharing classification."""

    session: str
    principal: str | None
    focused_window: str | None
    kind: str
    modal: bool | None
    parent_state: str
    parent_window: str | None
    parent_identity: WindowIdentity | None
    node: str | None
    accessibility: bool | None


def sharing_control_context(
    item: SurfaceInfo, directory: NativeDirectory, principal: str | None,
) -> SharingControlContext:
    """Record the current relationships that justify omitting this child's pixels."""
    parent = next((row for row in directory["surfaces"] if row["window"] == item["parent"]), None)
    return SharingControlContext(
        session=directory["session"], principal=principal, focused_window=directory.get("focusedWindow"),
        kind=item["kind"], modal=item["modal"], parent_state=item["parentState"], parent_window=item["parent"],
        parent_identity=WindowIdentity.of(parent) if parent is not None else None,
        node=item.get("node"), accessibility=item.get("accessibility"),
    )


@dataclass(frozen=True)
class CapturedSharingControl:
    """Current exact source facts; no claim that the parent's image contains this child."""

    parent: WindowIdentity
    root: str
    button: str


def unclassified_visual_child(item: SurfaceInfo, directory: NativeDirectory) -> bool:
    """The incomplete directory has only native window and relationship evidence."""
    return (
        directory.get("rootDiscoveryComplete") is False and item["kind"] == "window" and item["modal"] is None
        and item.get("nativeWindow") is True and item.get("node") is None and item.get("accessibility") is False
    )


def captured_family_parent(
    item: SurfaceInfo, directory: NativeDirectory, parts: Sequence[WindowPart], *, allow_unclassified: bool = False,
    allow_focused_sheet: bool = False,
) -> WindowIdentity | None:
    """Identify the parent using its pixels or those of its current focused sheet."""
    if directory.get("platform") != "macos":
        return None
    nonmodal = item["kind"] == "dialog" and item["modal"] is False
    if not nonmodal and not (allow_unclassified and unclassified_visual_child(item, directory)):
        return None
    if item["parentState"] != "known" or item["parent"] is None or directory.get("focusedWindow") == item["window"]:
        return None
    parent = next((row for row in directory["surfaces"] if row["window"] == item["parent"]), None)
    if parent is None:
        return None
    identity = WindowIdentity.of(parent)
    sources = {identity}
    if allow_focused_sheet:
        focused_window = directory.get("focusedWindow")
        for row in directory["surfaces"]:
            if row["window"] != focused_window or row["kind"] != "sheet" or row["modal"] is not True:
                continue
            if row["parentState"] == "known" and row["parent"] == parent["window"]:
                sources.add(WindowIdentity.of(row))
    for part in parts:
        if part.image is None or part.image.target.session != directory["session"]:
            continue
        target = part.image.target
        if WindowIdentity(target.root_window, target.surface, target.instance) in sources:
            return identity
    return None
