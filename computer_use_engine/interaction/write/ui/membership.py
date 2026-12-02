# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep the addressed image's original window binding before native input."""

from __future__ import annotations

from computer_use.interaction.query.instances.membership import ancestry
from computer_use.interaction.query.instances.scope import allowed
from computer_use.interaction.records import instance_state, window_anchor
from computer_use.native.contracts import Knowledge
from computer_use.session.interfaces import WindowIdentity, WindowLifetime


def capture_membership(image, ui, target: str) -> Knowledge:
    """Compare only the addressed capture's member and ancestors with current scope evidence."""
    current = allowed(ui)
    instance = instance_state(ui)
    anchor = window_anchor(ui)
    previous = {item[0]: item for item in image.membership}
    identities = {identity.window: identity for identity in image.identities}
    member = target
    seen = set()
    if member not in previous:
        return Knowledge.NO
    while member in previous:
        item = current.get(member)
        identity = identities.get(member)
        lifetime = instance.evidence.get(identity) if identity is not None else None
        if member in seen:
            return Knowledge.NO
        if identity is not None and (lifetime is None or lifetime.lifetime is WindowLifetime.RETIRED):
            return Knowledge.NO
        if item is None:
            if identity is None:
                return Knowledge.NO
            omitted_member = anchor is not None and member in instance.members
            if omitted_member and (
                getattr(ui, "_strict_window", False) or ancestry(instance.directory, member, anchor) is Knowledge.NO
            ):
                return Knowledge.NO
            return Knowledge.UNKNOWN
        if identity is not None and WindowIdentity.of(item) != identity or previous[member][1] != item["surface"]:
            return Knowledge.NO
        if member == anchor:
            return Knowledge.YES
        if anchor in current and member == target and item.get("nativeWindow"):
            # Original and current containment establish the selected scope even
            # when this native window gained or lost an intermediate parent.
            root = identities.get(anchor)
            if root is not None:
                original = image.for_window(anchor)
                if WindowIdentity.of(current[anchor]) != root or original is None:
                    return Knowledge.NO
                return Knowledge.YES if any(piece.window == target for piece in original.pieces) else Knowledge.NO
        if previous[member][2:4] != (item["parent"], item["parentState"]):
            return Knowledge.UNKNOWN if "unknown" in (previous[member][3], item["parentState"]) else Knowledge.NO
        seen.add(member)
        member = item["parent"]
    return Knowledge.YES
