# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pointer input for one retained AT-SPI object, without keyboard focus.

Geometry belongs to the requested object. Python may select its exact native
hit as a passive control member, with retained structural evidence; this unit
does not substitute a child as the requested recipient. Enclosing notebook
pages may be selected to reveal that same object. NativePointer owns dispatch,
cleanup and receipts; this unit supplies the element-bound gesture guard.
"""

import math
import time
from typing import Any, NamedTuple

from computer_use_linux.contracts.protocol import Failure, require
from computer_use_linux.control.native_pointer import NativePointer, PointerRouteState


class ElementPointerTarget(NamedTuple):
    obj: Any
    states: Any
    interfaces: Any
    role: Any
    enabled: Any
    selected: Any
    native: Any


class ElementPointerSample(NamedTuple):
    """Element gesture geometry and the exact window sampled for its hit check."""

    points: tuple[tuple[float, float], ...]
    frame: Any
    selected: Any
    native: Any
    hit_ready: bool


class NativeElementPointer(NativePointer):
    def __init__(self, backend, store, directory, captures):
        super().__init__(backend, store, directory, captures)
        self.ax = self.b.ax

    def read_target(self, target, within, ctx):
        self.ax.begin(ctx)
        obj, states, interfaces, role, enabled = self.target.read(target, within, ctx)
        selected = self.directory.surfaces[target["surface"]]
        native = self.desktop.validate(selected)
        return ElementPointerTarget(obj, states, interfaces, role, enabled, selected, native)

    def _hit(self, root, point, ctx):
        # AT-SPI may return an immediate child or a deeper descendant. Descend
        # until the provider returns self/None. A null result at the root is
        # unknown, not evidence that a requested child's rectangle can be used.
        current, seen, reported = root, set(), False
        for _ in range(64):
            ctx.check()
            self.ax.live(current)
            key = self.ax.native_key(current)
            require(key not in seen, "Native pointer hit path is cyclic.", "input_unavailable")
            seen.add(key)
            interfaces = self.target.call("Accessible", "get_interfaces", current)
            require(
                isinstance(interfaces, (list, tuple)),
                "Native pointer hit interfaces are unavailable.",
                "input_unavailable",
            )
            if "Component" not in interfaces:
                return current if reported else None
            child = self.target.call(
                "Component", "get_accessible_at_point", current, *point, self.ax.atspi.CoordType.SCREEN
            )
            if child is None:
                return current if reported else None
            if self.ax.native_key(child) == key:
                return current
            current, reported = child, True
        raise Failure("Native pointer hit path exceeded its budget.", "input_unavailable")

    @staticmethod
    def _candidate_pixels(frame, window, fixed_point, *, find_recipient):
        x, y, width, height = window
        left, top = max(frame[0], x), max(frame[1], y)
        right, bottom = min(frame[0] + frame[2], x + width), min(frame[1] + frame[3], y + height)
        require(
            right > left and bottom > top, "The selected control is outside its working window.", "input_unavailable"
        )
        # AT-SPI SCREEN and XTEST share integer screen pixels. Only an element
        # click may choose among its own pixels, and only before the first motion.
        min_x, min_y = math.ceil(left), math.ceil(top)
        max_x, max_y = math.ceil(right) - 1, math.ceil(bottom) - 1
        require(
            min_x <= max_x and min_y <= max_y, "The visible control region has no usable pixel.", "input_unavailable"
        )
        if fixed_point is not None:
            require(
                min_x <= fixed_point[0] <= max_x and min_y <= fixed_point[1] <= max_y,
                "The previously selected click point left the visible control.",
                "input_unavailable",
            )
            return (fixed_point,)
        mid_x, mid_y = (min_x + max_x + 1) // 2, (min_y + max_y + 1) // 2
        points = ((mid_x, mid_y),)
        if find_recipient:
            # Interior half-axes and near-corners give bounded coverage for an
            # overlapping sibling, another window, or a narrow visible edge.
            near_x, far_x = min(min_x + 1, mid_x), max(max_x - 1, mid_x)
            near_y, far_y = min(min_y + 1, mid_y), max(max_y - 1, mid_y)
            points += (
                ((min_x + mid_x) // 2, mid_y),
                ((mid_x + max_x + 1) // 2, mid_y),
                (mid_x, (min_y + mid_y) // 2),
                (mid_x, (mid_y + max_y + 1) // 2),
                (near_x, near_y),
                (far_x, near_y),
                (near_x, far_y),
                (far_x, far_y),
            )
        return tuple(dict.fromkeys(points))

    def _optional_fact(self, ctx, interface, method, obj, *args):
        try:
            return self.target.call(interface, method, obj, *args)
        except (Failure, self.ax.glib.Error) as error:
            ctx.check()
            if isinstance(error, Failure) and error.code not in ("input_unavailable", "stale_target"):
                raise
            return None

    def _sibling_regions(self, recipient, frame, ctx):
        # ATK's default ref_accessible_at_point returns the first containing
        # child in accessibility order. A later painted sibling can receive the
        # real button. Prefer a pixel outside a positively observed overlap.
        parent = self._optional_fact(ctx, "Accessible", "get_parent", recipient)
        if parent is None:
            return []
        count = self._optional_fact(ctx, "Accessible", "get_child_count", parent)
        if not isinstance(count, int) or count < 2:
            return []
        index = self._optional_fact(ctx, "Accessible", "get_index_in_parent", recipient)
        if not isinstance(index, int) or not 0 <= index < count:
            return []
        # Bound optional discovery in very large lists/virtual tables.
        start = max(0, min(index - 8, count - 16))
        regions = []
        for i in range(start, min(start + 16, count)):
            if i == index:
                continue
            sibling = self._optional_fact(ctx, "Accessible", "get_child_at_index", parent, i)
            if sibling is None or self.ax.native_key(sibling) == self.ax.native_key(recipient):
                continue
            rect = self._optional_fact(ctx, "Component", "get_extents", sibling, self.ax.atspi.CoordType.SCREEN)
            if rect is None or rect.width <= 0 or rect.height <= 0:
                continue
            left, top = max(frame[0], rect.x), max(frame[1], rect.y)
            right = min(frame[0] + frame[2], rect.x + rect.width)
            bottom = min(frame[1] + frame[3], rect.y + rect.height)
            if left < right and top < bottom:
                states = self._optional_fact(ctx, "Accessible", "get_state_set", sibling)
                if states is not None and states.contains(self.ax.atspi.StateType.SHOWING):
                    regions.append((sibling, left, top, right, bottom))
        return regions

    def _selected_branch_hit(self, hit, recipient, point, frame, ctx):
        """Continue a coarse container hit through its selected original branch.

        Some providers stop at a selection container even though the selected
        child's own hit query reaches its content. Its label bounds need not
        describe that content. Selection and ancestry only admit this query;
        the ordinary exact-hit and window checks still authorize input.
        """
        interfaces = self._optional_fact(ctx, "Accessible", "get_interfaces", hit)
        if not isinstance(interfaces, (list, tuple)) or "Selection" not in interfaces:
            return hit
        if self._optional_fact(ctx, "Selection", "get_n_selected_children", hit) != 1:
            return hit
        branch = self._optional_fact(ctx, "Selection", "get_selected_child", hit, 0)
        if branch is None:
            return hit
        branch_key, hit_key = self.ax.native_key(branch), self.ax.native_key(hit)
        current, seen = recipient, set()
        for _ in range(64):
            ctx.check()
            if current is None:
                return hit
            self.ax.live(current)
            key = self.ax.native_key(current)
            if key in seen or key == hit_key:
                return hit
            seen.add(key)
            parent = self._optional_fact(ctx, "Accessible", "get_parent", current)
            if key == branch_key:
                if parent is None or self.ax.native_key(parent) != hit_key:
                    return hit
                break
            current = parent
        else:
            return hit
        if any(
            left <= point[0] < right
            and top <= point[1] < bottom
            and self._optional_fact(ctx, "Component", "contains", sibling, *point, self.ax.atspi.CoordType.SCREEN)
            is not False
            for sibling, left, top, right, bottom in self._sibling_regions(branch, frame, ctx)
        ):
            return hit
        refined = self._hit(branch, point, ctx)
        # Provider callbacks can change the selected page while querying it.
        current_branch = self._optional_fact(ctx, "Selection", "get_selected_child", hit, 0)
        if (
            current_branch is None
            or self.ax.native_key(current_branch) != branch_key
            or self._optional_fact(ctx, "Selection", "get_n_selected_children", hit) != 1
        ):
            return hit
        return refined if refined is not None else hit

    def query_geometry(self, read, ctx, *, kind, options, recipient=None, fixed_point=None):
        obj, states, interfaces, _, enabled, selected, native = read
        require(
            getattr(self.desktop, "can_input", False),
            "This desktop has no native pointer event route.",
            "unsupported_operation",
        )
        require(enabled, "The selected pointer control is disabled.", "input_unavailable")
        require(
            native.mapped
            and "Component" in interfaces
            and all(states.contains(getattr(self.ax.atspi.StateType, state)) for state in ("VISIBLE", "SHOWING")),
            "The selected control has no currently visible pointer geometry.",
            "input_unavailable",
        )
        rect = self.target.call("Component", "get_extents", obj, self.ax.atspi.CoordType.SCREEN)
        require(rect is not None, "The selected control has no native bounds.", "input_unavailable")
        frame = tuple(getattr(rect, key, None) for key in ("x", "y", "width", "height"))
        require(
            all(type(v) in (int, float) and abs(v) <= 2147483647 and math.isfinite(v) for v in frame)
            and frame[2] > 0
            and frame[3] > 0,
            "The selected control has invalid pointer bounds.",
            "input_unavailable",
        )
        recipient_key = self.ax.native_key(recipient) if recipient is not None else None
        points = self._candidate_pixels(frame, native.rect, fixed_point, find_recipient=recipient is not None)
        root = native.accessible
        if root is None:
            root = self.ax.matching_window(native, self.ax.windows())
        require(root is not None, "The working window has no unique native accessibility root.", "input_unavailable")
        first_hit = covered_target = None
        sibling_regions = None
        for point in points:
            try:
                self.desktop.pointer_preflight(kind, (point,), **options)
            except Failure as error:
                if error.code != "invalid_request":
                    raise
                # Native geometry can reach beyond XTEST's absolute coordinate space.
                continue
            try:
                hit = self._hit(root, point, ctx)
                if hit is not None and recipient is not None and self.ax.native_key(hit) != recipient_key:
                    hit = self._selected_branch_hit(hit, recipient, point, frame, ctx)
            except (Failure, self.ax.glib.Error) as error:
                ctx.check()
                if fixed_point is not None or recipient_key is None:
                    raise
                if isinstance(error, Failure) and error.code not in (
                    "stale_target",
                    "input_unavailable",
                    "observation_incomplete",
                ):
                    raise
                # The hit provider can lose a sibling or fail at one pixel.
                # Only positive evidence can qualify another pixel in this sample.
                continue
            if hit is None:
                continue
            result = (point,), (tuple(native.rect), frame, point), hit
            if recipient is None:
                return result
            if self.ax.native_key(hit) == recipient_key:
                if sibling_regions is None:
                    sibling_regions = self._sibling_regions(recipient, frame, ctx)
                if any(
                    left <= point[0] < right
                    and top <= point[1] < bottom
                    and self._optional_fact(
                        ctx, "Component", "contains", sibling, *point, self.ax.atspi.CoordType.SCREEN
                    )
                    is not False
                    for sibling, left, top, right, bottom in sibling_regions
                ):
                    continue
                if fixed_point is not None or self._route(selected, point):
                    return result
                if covered_target is None:
                    covered_target = result
            if first_hit is None:
                first_hit = result
        # A covered target can still be exposed. A child hit still supports
        # a separate, guarded controlPart query without authorizing that child.
        if covered_target is not None:
            return covered_target
        if first_hit is not None:
            return first_hit
        raise Failure("No native pointer hit was available within the control.", "input_unavailable")

    def _gesture_geometry(self, operation, read, selection, ctx, *, fixed_point=None):
        kind = operation.intent["kind"]
        recipient = None
        if kind == "click":
            recipient = (
                read[0]
                if selection is None
                else self.store.get(selection.recipient["node"], selection.recipient["surface"]).obj
            )
        return self.query_geometry(
            read,
            ctx,
            kind=kind,
            options=self.options(operation.intent),
            recipient=recipient,
            fixed_point=fixed_point,
        )

    def _member(self, operation, target, within, selection, ctx, *, continuing_hit=None):
        if selection is None:
            self.target.validate_scope(target, within, ctx)
            return self.store.get(target["node"], target["surface"]).obj
        if selection.actuator["relation"] == "scrollPointer":
            require(
                operation.intent["kind"] == "scroll" and selection.requested == target,
                "A selected scroll member requires its original element scroll.",
            )
            region = selection.actuator["region"]
            # A scroll area can be the requested element's ancestor. Both the
            # original element and the selected hit must remain inside that
            # same fixed area; ordinary controlPart descendant rules differ.
            constraints = tuple(within) + (() if region == target["node"] or region in within else (region,))
            self.target.validate_scope(target, constraints, ctx)
            path = selection.actuator.get("contentPath")
            member = dict(selection.recipient, node=path[-1]) if continuing_hit is not None else selection.recipient
            self.target.validate_scope(member, () if member["node"] == region else (region,), ctx)
            obj = (
                continuing_hit if continuing_hit is not None else self.store.get(member["node"], target["surface"]).obj
            )
            states = self.target.state(obj)
            require(
                any(states.contains(getattr(self.ax.atspi.StateType, key)) for key in ("ENABLED", "SENSITIVE")),
                "The selected scroll member is disabled.",
                "input_unavailable",
            )
            if continuing_hit is None:
                selection.check(ctx)
            else:
                selection.check_scroll_content(continuing_hit, ctx)
            return obj
        require(
            operation.intent["kind"] == "click" and selection.actuator["relation"] == "controlPart",
            "A selected pointer member requires its original element click.",
        )
        # Reuse exact owner/member containment, without using the member's
        # geometry or turning it into a text receiver. Facts are checked after
        # geometry/provider callbacks on every continuous sequence boundary.
        member, _ = self.target.selected(target, within, selection, ctx, check=True)
        return self.store.get(member["node"], member["surface"]).obj

    def _geometry_read(self, operation, target, selection, ctx, requested):
        if selection is None or selection.actuator["relation"] != "scrollPointer":
            return requested
        require(operation.intent["kind"] == "scroll", "Scroll geometry requires a scroll intent.")
        require(requested[4], "The requested scroll element is disabled.", "input_unavailable")
        region = dict(target, node=selection.actuator["region"])
        read = self.read_target(region, (), ctx)
        # Python may use an explicitly requested generic container as its own
        # area. Borrowing an ancestor still requires a declared native pane;
        # the selection evidence keeps the original role and path unchanged.
        require(
            region["node"] == target["node"] or read[3] == "scroll pane",
            "The selected ancestor is no longer a native scroll pane.",
            "input_unavailable",
        )
        return read

    def require_member_hit(self, hit, member):
        require(
            self.ax.native_key(hit) == self.ax.native_key(member),
            "The control center no longer hits its selected native pointer target.",
            "input_unavailable",
        )

    def window_root_hit(self, hit, native):
        root = native.accessible
        if root is None:
            root = self.ax.matching_window(native, self.ax.windows())
        return hit is not None and root is not None and self.ax.native_key(hit) == self.ax.native_key(root)

    def _bound_target(self, contract, ctx):
        read = self.read_target(contract["target"], contract["within"], ctx)
        require(
            self.ax.native_key(read.obj) == contract["object"] and read.role == contract["role"],
            "The original pointer control identity or role changed.",
            "stale_target",
        )
        return read

    def _sample(self, operation, contract, ctx, *, preparing=False) -> ElementPointerSample:
        read = self._bound_target(contract, ctx)
        selected, native = read.selected, read.native
        geometry = self._geometry_read(operation, contract["target"], contract.get("selection"), ctx, read)
        selection = contract.get("selection")
        frozen = contract["gesture"] if operation.intent["kind"] == "click" else None
        points, frame, hit = self._gesture_geometry(operation, geometry, selection, ctx, fixed_point=frozen)
        continuing = (
            hit
            if (contract.get("scrollStarted") and selection is not None and selection.actuator.get("contentPath"))
            else None
        )
        member = self._member(
            operation, contract["target"], contract["within"], selection, ctx, continuing_hit=continuing
        )
        exact = self.ax.native_key(hit) == self.ax.native_key(member)
        if not exact:
            require(
                preparing and self.window_root_hit(hit, native),
                "The current hit does not confirm the selected native pointer target.",
                "input_unavailable",
            )
        return ElementPointerSample(points, frame, selected, native, exact)

    def _route(self, selected, point):
        try:
            self.desktop.require_hit(selected, point)
        except Failure as error:
            if error.code not in ("stale_target", "input_unavailable"):
                raise
            return False
        return True

    def _needs_reveal(self, read):
        atspi = self.ax.atspi
        return (
            read.enabled
            and read.native.mapped
            and "Component" in read.interfaces
            and read.states.contains(atspi.StateType.VISIBLE)
            and not read.states.contains(atspi.StateType.SHOWING)
        )

    def _can_scroll_into_view(self, read):
        atspi = self.ax.atspi
        return (
            self._needs_reveal(read)
            and callable(getattr(getattr(atspi, "Component", None), "scroll_to", None))
            and getattr(getattr(atspi, "ScrollType", None), "ANYWHERE", None) is not None
        )

    def _page_index(self, container, page, ctx):
        # Selection takes the ordinary accessible child index, not an index
        # in the selected-child list. Refresh it after every preparation.
        parent = self._optional_fact(ctx, "Accessible", "get_parent", page)
        if parent is None or self.ax.native_key(parent) != self.ax.native_key(container):
            return None
        index = self._optional_fact(ctx, "Accessible", "get_index_in_parent", page)
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            return None
        child = self._optional_fact(ctx, "Accessible", "get_child_at_index", container, index)
        return index if child is not None and self.ax.native_key(child) == self.ax.native_key(page) else None

    def _unselected_page(self, read, ctx):
        """Find an enclosing notebook page, never select arbitrary list items.

        A page tab is a direct child of a page-tab list; its descendants are
        the content it exposes. Prefer the outermost hidden page so nested
        notebooks become reachable in order. This optional discovery changes
        nothing and cannot remove the existing scroll route.
        """
        if not callable(getattr(getattr(self.ax.atspi, "Selection", None), "select_child", None)):
            return None
        current = self._optional_fact(ctx, "Accessible", "get_parent", read.obj)
        root = read.native.accessible
        seen, candidate = set(), None
        for _ in range(64):
            ctx.check()
            if current is None or (root is not None and self.ax.native_key(current) == self.ax.native_key(root)):
                return candidate
            key = self.ax.native_key(current)
            if key in seen:
                return None
            seen.add(key)
            parent = self._optional_fact(ctx, "Accessible", "get_parent", current)
            if (
                parent is not None
                and self._optional_fact(ctx, "Accessible", "get_role_name", current) == "page tab"
                and self._optional_fact(ctx, "Accessible", "get_role_name", parent) == "page tab list"
            ):
                interfaces = self._optional_fact(ctx, "Accessible", "get_interfaces", parent)
                index = self._page_index(parent, current, ctx)
                supports_selection = isinstance(interfaces, (list, tuple)) and "Selection" in interfaces
                if (
                    supports_selection and index is not None
                    and self._optional_fact(ctx, "Selection", "is_child_selected", parent, index) is False
                ):
                    candidate = parent, current
            current = parent
        return None

    @staticmethod
    def _reveal_evidence(contract, evidence, description):
        row = {
            "kind": "pointerPreparation",
            "scope": dict(contract["target"]),
            "dispatch": "unknown",
            "effect": "contentPossible",
            "continuation": "observe",
            "observations": [description],
            "wait": "unavailable",
        }
        evidence.append(row)
        return row

    def _select_enclosing_page(self, operation, contract, page, ctx, evidence):
        """Try page preparation once; a declined route does not rule out scrolling."""
        container, branch = page
        key = ("selectPage", self.ax.native_key(container), self.ax.native_key(branch))
        if key in operation.background_unavailable:
            return False  # This route is spent; the original target may still scroll into view.
        # Reuse the retained target's scope proof with the exact page as an
        # additional ancestor. An index or a replacement page is not identity.
        ref = self.store.keep(contract["target"]["surface"], branch)
        self.target.validate_scope(contract["target"], (*contract["within"], ref), ctx)
        index = self._page_index(container, branch, ctx)
        require(index is not None, "The enclosing page left its selection container.", "stale_target")
        selected = self._optional_fact(ctx, "Selection", "is_child_selected", container, index)
        if selected is None:
            # No selection has been sent. The caller revalidates the original
            # element before trying its independent Component.scroll_to route.
            return False
        if selected:
            return True
        index = self._page_index(container, branch, ctx)
        require(index is not None, "The enclosing page changed before selection.", "stale_target")
        ctx.sent()
        operation.background_unavailable.add(key)
        row = self._reveal_evidence(
            contract, evidence, "Requested Selection.select_child on the original element's enclosing page."
        )
        accepted = self.target.call("Selection", "select_child", container, index)
        row["dispatch"] = "dispatched"
        if not accepted:
            row["observations"].append("The provider did not confirm selecting the enclosing page.")
            return False
        until = min(ctx.deadline, time.monotonic() + 0.2)
        while True:
            self._bound_target(contract, ctx)
            index = self._page_index(container, branch, ctx)
            require(index is not None, "The enclosing page changed after selection.", "stale_target")
            if self.target.call("Selection", "is_child_selected", container, index):
                row["wait"] = "satisfied"
                row["observations"].append("originalTargetPageProgress=confirmed")
                return True
            remaining = until - time.monotonic()
            if remaining <= 0:
                row["wait"] = "exhausted"
                row["observations"].append("The enclosing page did not become selected.")
                return False
            ctx.pause(min(remaining, 0.02))

    def _wait_visible(self, contract, ctx):
        until = min(ctx.deadline, time.monotonic() + 0.2)
        while True:
            read = self._bound_target(contract, ctx)
            remaining = until - time.monotonic()
            if read.states.contains(self.ax.atspi.StateType.SHOWING) or remaining <= 0:
                return read
            ctx.pause(min(remaining, 0.02))

    def reveal_click_target(self, operation, contract, ctx, evidence):
        read = self._bound_target(contract, ctx)
        if read.states.contains(self.ax.atspi.StateType.SHOWING):
            return  # The original target became visible after the offer.
        first_row = len(evidence)
        page_selected = False
        for _ in range(64):
            page = self._unselected_page(read, ctx) if self._needs_reveal(read) else None
            if page is None:
                break
            page_selected = self._select_enclosing_page(operation, contract, page, ctx, evidence)
            read = self._bound_target(contract, ctx)
            if read.states.contains(self.ax.atspi.StateType.SHOWING) or not page_selected:
                break
        if page_selected and not read.states.contains(self.ax.atspi.StateType.SHOWING):
            # A successful page-selection reply can precede its layout/state
            # notification. Give it the same bounded visibility wait as scroll.
            read = self._wait_visible(contract, ctx)
        if not read.states.contains(self.ax.atspi.StateType.SHOWING):
            key = ("scrollIntoView", contract["object"])
            require(
                self._can_scroll_into_view(read) and key not in operation.background_unavailable,
                "The original element cannot be scrolled into view.",
                "input_unavailable",
            )
            ctx.sent()
            operation.background_unavailable.add(key)
            row = self._reveal_evidence(
                contract, evidence, "Requested Component.scroll_to on the original offscreen element."
            )
            accepted = self.target.call("Component", "scroll_to", read.obj, self.ax.atspi.ScrollType.ANYWHERE)
            row["dispatch"] = "dispatched"
            require(
                accepted,
                "The provider did not confirm scrolling the original element into view.",
                "input_unavailable",
            )
            read = self._wait_visible(contract, ctx)
            if not read.states.contains(self.ax.atspi.StateType.SHOWING):
                row["wait"] = "exhausted"
                raise Failure("The original element did not become visible after scrolling.", "input_unavailable")
            row["wait"] = "satisfied"
        for row in evidence[first_row:]:
            row["continuation"] = "withinScope"
            row["observations"].append("originalTargetViewportProgress=confirmed")

    def inspect(self, operation, target, within, ctx, selection=None):
        read = self.read_target(target, within, ctx)
        obj, _, _, role, enabled, selected, native = read
        operation.bind(target, within, self.store)
        hit, points = None, None
        pointer_failure = None
        try:
            geometry = self._geometry_read(operation, target, selection, ctx, read)
            points, _, hit = self._gesture_geometry(operation, geometry, selection, ctx)
        except (Failure, self.ax.glib.Error) as error:
            if isinstance(error, Failure) and error.code not in (
                "input_unavailable",
                "unsupported_operation",
                "observation_incomplete",
                "stale_target",
            ):
                raise
            pointer_failure = {
                "code": error.code if isinstance(error, Failure) else "provider_error",
                "detail": str(error)[:512],
            }
        member = self._member(operation, target, within, selection, ctx) if selection is not None else obj
        geometry = points is not None
        exact = hit is not None and self.ax.native_key(hit) == self.ax.native_key(member)
        preparable_root = geometry and self.window_root_hit(hit, native) and not native.override_redirect
        if hit is not None and not exact and not preparable_root:
            pointer_failure = {
                "code": "hit_mismatch",
                "detail": "The current native hit identifies a different accessible object.",
            }
        ready = exact and self._route(selected, points[0])
        supported = bool(getattr(self.desktop, "can_input", False)) and (
            not exact or ready or not native.override_redirect
        )
        reveal = (
            supported
            and operation.click_contract is not None
            and operation.intent["kind"] == "click"
            and selection is None
            and self._needs_reveal(read)
            and (
                self._unselected_page(read, ctx) is not None
                or (
                    self._can_scroll_into_view(read)
                    and ("scrollIntoView", self.ax.native_key(obj)) not in operation.background_unavailable
                )
            )
        )
        identifier = operation.contract(
            "pointer_sequence",
            target,
            within,
            object=self.ax.native_key(obj),
            role=role,
            supported=supported,
            elementPointer=True,
            revealTarget=reveal,
            pointerFailure=pointer_failure,
            gesture=None,
            selection=selection,
        )
        pending = ([] if enabled else ["enabled"]) + ([] if exact or preparable_root else ["geometry"])
        if (exact or preparable_root) and not ready:
            pending.append("foreground")
        primitive = dict(
            id=identifier,
            unit="pointer_sequence",
            channel="pointer",
            globalInput="yes",
            supported="yes" if supported else "no",
            readiness="yes" if ready else "no",
            pending=pending,
            backgroundPreparation="yes" if reveal else "no",
        )
        result = self.target.context(target, within, [primitive], enabled, role)
        result["input"].update(geometryCurrent="yes" if geometry else "unknown", pointerRoute="yes" if ready else "no")
        if hit is not None:
            # This reference is an observation, not authority to click a child.
            # Python supplies a guarded controlPart before a distinct hit can
            # become executable. Keep it alive through that bounded lookup.
            ref = self.store.keep(target["surface"], hit)
            self.store.pins.add(ref)
            result["input"]["pointerHit"] = ref
        return result

    def execute(self, operation, command, ctx):
        contract = operation.contracts.get(command["primitiveId"])
        require(
            operation.intent["kind"] in ("click", "scroll")
            and contract is not None
            and contract.get("elementPointer") is True,
            "The addressed pointer contract is unavailable.",
            "stale_target",
        )
        return super().execute(operation, command, ctx)

    def guard(self, operation, contract, ctx, *, during_drag=False):
        require(not during_drag, "Element pointer input does not support dragging.", "invalid_request")
        points, frame, selected, native, _ = self._sample(operation, contract, ctx)
        self.desktop.require_hit(selected, points[0])
        if operation.intent["kind"] == "click":
            # The event train already owns this absolute pixel after its motion.
            # _sample rechecks the same pixel, recipient and scope before every press.
            contract["gesture"] = points[0]
        elif contract["gesture"] is None:
            contract["gesture"] = frame
        else:
            require(
                contract["gesture"] == frame,
                "Element pointer geometry changed during the sequence.",
                "input_unavailable",
            )
        return points, selected, native

    def click_state(self, operation, contract, ctx) -> PointerRouteState:
        points, _, selected, native, exact = self._sample(operation, contract, ctx, preparing=True)
        return PointerRouteState(points, selected, native, exact and self._route(selected, points[0]))

    def prepare(self, operation, contract, foreground, ctx, preparation):
        points, _, selected, native, exact = self._sample(operation, contract, ctx, preparing=True)
        if exact and self._route(selected, points[0]):
            return True
        if not foreground:
            return False
        require(
            not native.override_redirect,
            "An unmanaged popup cannot be activated to repair a pointer route.",
            "input_unavailable",
        )
        self.desktop.require_idle_input()
        preparation.append("foreground")
        self.desktop.activate(native, ctx)
        # Recheck identity, modality, geometry and exact hit after preparation.
        # There is no gesture yet; moving the same control is not a stale image.
        points, _, selected, _, _ = self._sample(operation, contract, ctx)
        self.desktop.require_hit(selected, points[0])
        return True
