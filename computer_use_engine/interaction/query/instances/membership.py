# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Confirm explicit Window containment independently of application ownership."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from computer_use.native.contracts import Binding, Knowledge
from computer_use.native.scopes import window_binding
from computer_use.session.interfaces import WindowIdentity, WindowLifetime
from computer_use.session.surface_content import content_within

if TYPE_CHECKING:
    from computer_use.interaction.records import ElementSnapshot, UIHandle
    from computer_use.native.port import NativePort
    from computer_use.protocol.records import NativeDirectory as DirectoryFacts


def native_retained_input(port: NativePort) -> bool:
    """The input operation checks the original binding and live window boundary together."""
    return "nativeRetainedInputScopeV1" in getattr(port, "capabilities", ()) and port.platform in ("macos", "windows")


def ancestry(directory: DirectoryFacts, window: str, root: str) -> Knowledge:
    """Prove containment or exclusion; unread/malformed paths remain unknown."""
    items = {item["window"]: item for item in directory["surfaces"]}
    seen = set()
    while window is not None:
        if window == root:
            return Knowledge.YES
        if window in seen:
            return Knowledge.UNKNOWN
        seen.add(window)
        item = items.get(window)
        if item is None or item["parentState"] == "unknown":
            return Knowledge.UNKNOWN
        if item["parentState"] == "none":
            return Knowledge.NO
        window = item["parent"]
    return Knowledge.UNKNOWN


def ancestor(directory: DirectoryFacts, window: str, root: str) -> bool:
    """Return whether a window is the root or a confirmed descendant of it.

    Args:
        directory: Window catalogue containing parent relationships.
        window: Window key whose ancestry is being checked.
        root: Instance/window key that bounds the requested scope.
    """
    return ancestry(directory, window, root) is Knowledge.YES


def retained_root(ui: UIHandle, target: Binding) -> bool:
    """The exact native window is owned by this App and satisfies any fixed root directly."""
    # pylint: disable=protected-access
    instance = ui._instance
    fixed = getattr(ui, "_window_identity", None)
    if target.root_window is None or target.session != instance.session:
        return False
    if ui._anchor is not None and window_binding(target) != fixed:
        return False
    evidence = instance.evidence.get(WindowIdentity(target.root_window, target.surface, target.instance))
    return (
        evidence is not None and evidence.lifetime is WindowLifetime.RETAINED
        and evidence.membership is not Knowledge.NO
    )


def retained_window_node(ui: UIHandle, snapshot: ElementSnapshot) -> bool:
    """Native admission revalidates this node and its directly bound window as one target."""
    target = snapshot["binding"]
    identity = WindowIdentity(target.root_window, target.surface, target.instance)
    return (
        target.node is not None and snapshot.get("scope_kind") == "window"
        and not snapshot.get("native_window_outside") and snapshot.get("window_identity", identity) == identity
        and retained_root(ui, target)
    )


def in_scope(ui: UIHandle, surface: str | None) -> bool:
    """Check whether a native surface belongs to the App/window view."""
    # The pipeline shares retained bindings with their owning service.
    # pylint: disable-next=protected-access
    instance = ui._instance
    # pylint: disable-next=protected-access
    anchor = ui._anchor
    item = next((item for item in instance.members.values() if item["surface"] == surface), None)
    if getattr(ui, "_strict_window", False):
        return item is not None and item["window"] == anchor
    return item is not None and (
        anchor is None or interaction_contains(cast("DirectoryFacts", instance.directory), item["window"], anchor)
    )


def interaction_contains(directory: DirectoryFacts, window: str, root: str) -> bool:
    """Observation/name-query scope includes proved attached control content."""
    return content_within({item["window"]: item for item in directory["surfaces"]}, window, root)
