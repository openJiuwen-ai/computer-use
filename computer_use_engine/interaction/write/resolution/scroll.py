# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve element scrolling to native page buttons or a qualified wheel region.

The nearest scrolling ancestor defines the viewport. Its native page button
or observed hit path supplies the actuator for the selected route.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.native.contracts import ScrollActuator, ScrollPointerActuator
from computer_use.native.query.graph import UNKNOWN, NativeGraph
from computer_use.native.semantics import normalize_control_values, role_name

if TYPE_CHECKING:
    from typing import Any, Mapping

    from computer_use.interaction.records import Remaining
    from computer_use.native.contracts import Binding
    from computer_use.native.port import NativePort
    from computer_use.protocol.records import FactNode


class PageRouteUnavailable(ComputerUseError):
    """Report unavailable page-button evidence after the scrolling region is known.

    This failure lets the caller consider a separately supported wheel route
    before any requested input has been sent.
    """


class _ScrollRegionQuery(NativeGraph):
    """Share bounded ancestor and enabled-state queries for scrolling routes."""

    async def _node(self, token: str, *, depth: int | None = None) -> FactNode:
        # Scroll resolution needs the ancestor/bar path, not the document body.
        return await super()._node(token, depth=0)

    async def _one(self, token: str, relation: str) -> str | None:
        """Return the unique target of a native relation, failing when it is ambiguous."""
        values = tuple(
            dict.fromkeys(
                await self._relation(
                    token, relation, read_missing=relation in ("verticalScrollBar", "horizontalScrollBar")
                )
            )
        )
        if len(values) > 1:
            self.fail("ambiguous_target", "More than one native object declares the " + relation + " relationship.")
        return values[0] if values else None

    async def _enabled(self, token: str) -> None:
        """Reject a disabled scrolling control using platform enabled/sensitive evidence."""
        enabled = await self._field(token, "enabled")
        if self.platform == "linux" and enabled is not True:
            sensitive = await self._field(token, "sensitive")
            enabled = normalize_control_values("linux", {"enabled": enabled, "sensitive": sensitive})["enabled"]
        if enabled is False:
            self.fail("input_unavailable", "The selected scrolling control is disabled.")

    async def nearest_region(self) -> str | None:
        """Return the nearest scroll area or scroll bar within the window boundary."""
        region, _ = await self._region_and_path()
        return region

    async def _region_and_path(self) -> tuple[str | None, set[str]]:
        """Keep the traversed parent identities together with the region they established."""
        current, visited = self.root.node, set()
        while current is not None:
            if current in visited or len(visited) >= self.max_depth:
                self.fail("observation_incomplete", "Scrolling ancestors are cyclic or exceed the query budget.")
            visited.add(current)
            role = await self._field(current, "role")
            if role is UNKNOWN or role is None:
                self.fail("observation_incomplete", "The nearest scrolling region cannot be identified.")
            role = role_name(self.platform, role)
            if role in ("scrollArea", "scrollBar"):
                return current, visited
            if role in ("window", "sheet", "application"):
                break
            current = await self._one(current, "parent")
        return None, visited

    async def _web_wheel_anchor(self, region: str) -> str | None:
        """Find a local boundary for an addressed landmark or plain text inside it."""
        root = self.root.node
        capabilities = getattr(self.port, "capabilities", ())
        if self.platform != "macos" or "nativeScrollAnchor" not in capabilities:
            return None
        role = await self._field(root, "role")
        if role == "AXGroup" and await self._field(root, "subrole") == "AXLandmarkRegion":
            anchor = root
        elif role == "AXStaticText" and "nativeScrollAncestorAnchor" in capabilities:
            anchor = None
        else:
            return None
        # nearest_region has already established this bounded, acyclic path.
        current = await self._one(root, "parent")
        while current is not None and current != region:
            role = await self._field(current, "role")
            if role == "AXWebArea":
                return anchor
            if anchor is None:
                # Text wrapped by a control has its own input semantics.
                if role not in ("AXGroup", "AXStaticText"):
                    return None
                if role == "AXGroup" and await self._field(current, "subrole") == "AXLandmarkRegion":
                    anchor = current
            current = await self._one(current, "parent")
        return None


class ScrollQuery(_ScrollRegionQuery):
    """Find the native page button for an integral-page request on macOS."""

    def __init__(
        self,
        port: NativePort,
        operation: str,
        target: Binding,
        remaining: Remaining,
        *,
        max_nodes: int = 256,
        max_depth: int = 40,
    ) -> None:
        super().__init__(
            port,
            operation,
            target,
            remaining,
            fields=("role", "subrole", "orientation", "enabled"),
            max_nodes=max_nodes,
            max_depth=max_depth,
        )

    async def _backlink(self, token: str, expected: str) -> None:
        """Validate published parent links against the selected region or bar."""
        seen = {token}
        for _ in range(self.max_depth):
            parent = await self._one(token, "parent")
            if parent is None or parent == expected:
                return  # No reverse edge does not erase the standard forward link.
            if parent in seen or await self._field(parent, "role") not in ("AXGroup", "AXUnknown"):
                self.fail(
                    "observation_incomplete", "The selected native scrolling relationship has a conflicting parent."
                )
            seen.add(parent)
            token = parent
        self.fail("observation_incomplete", "Scrolling parent validation exceeded its depth budget.")

    async def resolve(self, parameters: Mapping[str, Any]) -> ScrollActuator | None:
        """Resolve an integral-page request to an enabled macOS scroll-bar page button.

        Args:
            parameters: Scroll direction and positive page count.

        Returns:
            The native page actuator, or None when this request needs another route.

        Raises:
            PageRouteUnavailable: Page-button evidence is incomplete after the nearest
                scrolling region has been established.
        """
        if not set(parameters) <= {"direction", "pages"} or parameters.get("direction") not in (
            "up",
            "down",
            "left",
            "right",
        ):
            raise ValueError("Element scroll requires a direction and optional positive pages")
        pages = parameters.get("pages", 1)
        if type(pages) not in (int, float) or not 0 < pages <= 9_007_199_254_740_991 or not math.isfinite(pages):
            raise ValueError("Scroll pages must be finite and positive")
        # Discrete native page buttons cannot preserve fractional-page intent.
        if pages != int(pages) or self.platform != "macos":
            return None
        region = await self.nearest_region()
        if region is None:
            return None
        role = await self._field(region, "role")
        if role == "AXScrollArea" and await self._web_wheel_anchor(region) is not None:
            # A page button on the containing document cannot address this local region.
            return None
        await self._enabled(region)
        try:
            return await self._page(region, role, parameters)
        except ComputerUseError as error:
            if error.effect != "none" or error.code not in (
                "observation_incomplete",
                "ambiguous_target",
                "input_unavailable",
            ):
                raise
            # Only this page-candidate stage is optional. Identity/modal/deadline
            # errors and failures finding the original nearest region propagate.
            raise PageRouteUnavailable(
                {"code": error.code, "effect": error.effect, "target": error.target, "detail": error.detail},
                cause=error,
            ) from error

    async def _page(self, region: str, role: Any, parameters: Mapping[str, Any]) -> ScrollActuator | None:
        """Find the unique increment/decrement page button for the requested axis."""
        vertical = parameters["direction"] in ("up", "down")
        bar = (
            region
            if role == "AXScrollBar"
            else await self._one(region, "verticalScrollBar" if vertical else "horizontalScrollBar")
        )
        if bar is None:
            return None
        if await self._field(bar, "role") != "AXScrollBar":
            self.fail("observation_incomplete", "The declared scroll-bar relationship does not identify a scroll bar.")
        axis = await self._field(bar, "orientation")
        matches_axis = (
            True
            if (
                axis is UNKNOWN
                or region == bar
                and axis is None
                or axis is not None
                and axis != ("AXVerticalOrientation" if vertical else "AXHorizontalOrientation")
            )
            else False
        )
        if matches_axis:
            self.fail(
                "observation_incomplete", "The scroll-bar orientation is unavailable or conflicts with the request."
            )
        await self._enabled(bar)
        subrole = "AXIncrementPage" if parameters["direction"] in ("down", "right") else "AXDecrementPage"
        candidates = []
        for child in dict.fromkeys(await self._relation(bar, "children")):
            child_role = await self._field(child, "role")
            if child_role is UNKNOWN or child_role is None:
                self.fail("observation_incomplete", "An unread scroll-bar child may be a page button.")
            if child_role != "AXButton":
                continue
            child_subrole = await self._field(child, "subrole")
            if child_subrole is UNKNOWN:
                self.fail("observation_incomplete", "A scroll-bar button has an unknown subrole.")
            if child_subrole == subrole:
                candidates.append(child)
        if len(candidates) > 1:
            self.fail("ambiguous_target", "The selected scroll bar contains multiple matching page buttons.")
        if not candidates:
            return None
        button = candidates[0]
        await self._enabled(button)
        actions = await self._actions(button)
        if actions["state"] != "complete":
            self.fail("observation_incomplete", "The page button has incomplete native action declarations.")
        if sum(a["name"] == "AXPress" for a in actions["items"]) != 1:
            return None
        # Forward links select the route. Explicit backward conflicts are not
        # ignored; a missing redundant parent remains usable by the live unit.
        for node, expected in ((bar, region), (button, bar)):
            if node == expected:
                continue
            await self._backlink(node, expected)
        return ScrollActuator(button, region, bar)


class ScrollPointerQuery(_ScrollRegionQuery):
    """Qualify a wheel-event hit within the requested element's nearest scrolling region.

    The content path identifies collection items that may be recreated during
    scrolling. The driver rechecks this path and the selected region at dispatch.
    """

    _CONTENT_ROLES = frozenset(
        ("textArea", "textField", "table", "outline", "list", "browser", "row", "column", "cell", "webArea", "document")
    )
    _LAYOUT_ROLES = frozenset(("group", "staticText", "heading", "image"))
    _COLLECTION_ROLES = frozenset(("table", "outline", "list", "browser"))
    _ITEM_ROLES = frozenset(("row", "column", "cell"))

    def __init__(
        self,
        port: NativePort,
        operation: str,
        target: Binding,
        remaining: Remaining,
        *,
        max_nodes: int = 80,
        max_depth: int = 40,
    ) -> None:
        super().__init__(
            port,
            operation,
            target,
            remaining,
            fields=(
                "role",
                "subrole",
                "enabled",
                "sensitive",
                "editable",
                "focusWritable",
                "valueWritable",
                "textWritable",
            ),
            max_nodes=max_nodes,
            max_depth=max_depth,
        )

    async def resolve(
        self, hit: str | None = None, *, expected_region: str | None = None
    ) -> ScrollPointerActuator | None:
        """Qualify a supplied wheel hit against the nearest scrolling region.

        Args:
            hit: Current native hit token, or None to use the region itself.
            expected_region: Viewport already pinned by this operation.

        Returns:
            The wheel actuator and any proved collection-content path, or None
            when the hit belongs to another control or scrolling region.
        """
        if self.platform not in ("macos", "linux"):
            return None
        region, original_path = await self._region_and_path()
        # Some providers expose a scrolling widget as an ordinary container.
        # An explicitly requested container supplies its own wheel area; this
        # does not invent a scrolling ancestor for an arbitrary descendant.
        addressed_container = (
            region is None
            and self.platform == "linux"
            and role_name(self.platform, await self._field(self.root.node, "role"))
            in self._COLLECTION_ROLES | {"group"}
        )
        if addressed_container:
            region = self.root.node
        if expected_region is not None and region != expected_region:
            self.fail("input_unavailable", "The original scrolling region changed before the wheel fallback.")
        # A scroll bar has no content viewport; do not interpret its narrow
        # rectangle as a page. It retains the separate native-page route.
        if (
            region is None
            or not addressed_container
            and role_name(self.platform, await self._field(region, "role")) != "scrollArea"
        ):
            return None
        await self._enabled(region)
        anchor = await self._web_wheel_anchor(region)
        boundary = anchor or region
        if hit is None or hit == boundary:
            return ScrollPointerActuator(boundary, region, anchor=anchor)
        current, visited, path = hit, set(), []
        while current != boundary:
            if current in visited or len(visited) >= self.max_depth:
                self.fail("observation_incomplete", "The wheel hit path is cyclic or exceeds the query budget.")
            visited.add(current)
            role = role_name(self.platform, await self._field(current, "role"))
            path.append((current, role))
            if role not in self._CONTENT_ROLES and role not in self._LAYOUT_ROLES:
                return None
            if anchor is not None and (
                role in ("webArea", "document") or await self._field(current, "subrole") == "AXLandmarkRegion"
            ):
                return None
            # The hit's original viewport, roles and parent chain establish wheel
            # ownership. Invokable actions on its content are independent of scrolling.
            if role in self._LAYOUT_ROLES:
                # An AX group on the addressed path may accept keyboard focus while its
                # enclosing scroll area handles the wheel. Keep concrete editing evidence
                # and the existing independent-layout checks for a hit on another branch.
                fields = ("editable", "valueWritable", "textWritable")
                if not (self.platform == "macos" and role == "group" and current in original_path):
                    fields += ("focusWritable",)
                for field in fields:
                    value = await self._field(current, field)
                    if value is True or value is UNKNOWN:
                        return None
            current = await self._one(current, "parent")
            if current is None:
                return None
        path.append((boundary, role_name(self.platform, await self._field(boundary, "role"))))
        # Only a proven item path may change identities while its collection
        # remains fixed. Drivers compare new objects with these exact raw facts;
        # they do not classify rows, editors or independent controls themselves.
        content_path = ()
        if anchor is None and "nativeScrollContentPath" in getattr(self.port, "capabilities", ()):
            for index, (_, role) in enumerate(path):
                if role in self._COLLECTION_ROLES:
                    prefix = path[:index]
                    if any(r in self._ITEM_ROLES for _, r in prefix) and all(
                        r in self._ITEM_ROLES | self._LAYOUT_ROLES for _, r in prefix
                    ):
                        content_path = tuple(node for node, _ in path[: index + 1])
                    break
        return ScrollPointerActuator(hit, region, content_path, anchor)
