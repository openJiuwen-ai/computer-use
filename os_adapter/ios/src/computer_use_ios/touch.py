# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Submit all contact groups in one command and observe the affected viewports."""

import json
import time
from itertools import chain

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.mobile.inputs import check_duration, touch_tracks
from computer_use.mobile.motion import center, contains, innermost, intersect, measured, stroke
from computer_use.mobile.observation import MotionWatch, local_state, steady
from computer_use.session.operations import current_operation_budget

from .elements import ELEMENT, names, role

_SCROLLABLE = {"scrollView", "collectionView", "table", "pickerWheel", "webView"}
_AREAS = ["XCUIElementType" + role_name[:1].upper() + role_name[1:] for role_name in sorted(_SCROLLABLE | {"picker"})]


def _touch_query(screen, *targets, areas=False):
    # WDA visibility/attributes are expensive. Filter a fresh snapshot by
    # retained IDs and the roles needed for planning, never by mutable text.
    if not screen.snapshot_queries:
        return "TRUEPREDICATE"
    return "cua:" + json.dumps({"touchTargets": targets, "touchAreas": _AREAS if areas else []})


def rectangle(item):
    rect = item["rect"]
    x, y = rect["x"], rect["y"]
    return x, y, x + rect["width"], y + rect["height"]


def _viewport(item, items, display):
    bounds = intersect(rectangle(item), display)
    if role(item) == "pickerWheel":
        # UIKit can expose a wheel's AX frame 38 pt beyond each edge
        # of its UIPickerView. Only the visible portion is a scroll lane.
        container = innermost((rectangle(i) for i in items if role(i) == "picker"), center(bounds))
        if container:
            bounds = intersect(bounds, container)
    return bounds


def _visible_areas(items, display):
    for item in items:
        if role(item) not in _SCROLLABLE:
            continue
        x, y, right, bottom = intersect(rectangle(item), display)
        if x < right and y < bottom:
            yield _viewport(item, items, display)


def _scroll_area(node, items, display):
    elements = {item[ELEMENT]: item for item in items}
    if node not in elements:
        raise local_failure("The scroll target is no longer visible", "stale_target")
    item = elements[node]
    bounds = _viewport(item, items, display)
    anchor = center(bounds)
    if role(item) in _SCROLLABLE:
        return bounds, None
    # A single scrollable inside a wrapper or the smallest enclosing
    # scroller. Ambiguous columns are left to the chosen element's own area.
    areas = list(_visible_areas(items, display))
    inside = [area for area in areas if intersect(area, bounds) == area and area != bounds]
    outside = [area for area in areas if intersect(area, bounds) == bounds]
    if len(inside) == 1:
        return inside[0], None
    if not inside and outside:
        return min(outside, key=lambda r: (r[2] - r[0]) * (r[3] - r[1])), anchor
    return bounds, None


def validate_contacts(args):
    """XCTest may emit an extra tap for a new path joining an existing touch."""
    spans = []
    for track in args["tracks"]:
        for kind, at, _ in track:
            if kind == "down":
                down = at
            elif kind == "up":
                spans.append((down, at))
    start = end = 0
    for at, lift in sorted(spans):
        if start < at < end:
            raise local_failure(
                "XCTest can add a spurious tap when another finger joins. "
                "Start the fingers together and hold before moving the second finger.",
                "unsupported_operation",
            )
        start, end = at, max(lift, end)


def _receivers(tracks, args, targets, keyboard):
    """Retain only the facts a later contact must recheck on the phone."""
    for track, description in zip(tracks, args["tracks"]):
        for event, (_, _, index) in zip(track, description):
            if index is None:
                continue
            binding, _ = targets.locations[index]
            if binding and binding.node:
                target = event["target"] = {"node": binding.node}
                if getattr(binding, "cell", None):
                    target["cell"], target["record"] = binding.cell
            elif binding and binding.capture and keyboard is not None:
                event["keyboard"] = keyboard


def actions(tracks, display, screen):
    # WDA accumulates time per source. After lift, a new pointerMove on the
    # old XCPointerEventPath can move an already released finger. Open a fresh
    # path at its absolute start time for every subsequent contact instead.
    sources = []
    for track in tracks:
        previous_lift, target, point = None, None, None
        for event in track:
            kind, at = event["kind"], event["at"]
            if kind == "down":
                last = 0
                steps = []
                source = {
                    "type": "pointer",
                    "id": f"touch{len(sources)}",
                    "parameters": {"pointerType": "touch"},
                    "actions": steps,
                }
                sources.append(source)
                repeat = at == previous_lift and event.get("target") == target and tuple(event["point"]) == point
                delayed = screen.timed_touch and at > 0 and not repeat
            if kind == "up":
                previous_lift = at
            if "point" in event:
                point = tuple(event["point"])
                target = event.get("target")
                if delayed and "keyboard" in event:
                    source["cuaKeyboard"] = event["keyboard"]
                if not contains(display, point):
                    raise local_failure("Gesture point outside the iOS display")
            if kind != "up" or at > last:
                # An explicit zero-distance move pins the finger until this
                # time. A pause alone does not add a vertex to XCTest's path.
                x, y = point
                if delayed and target:
                    source.setdefault("cuaTargets", {})[str(len(steps))] = target
                steps.append({"type": "pointerMove", "duration": at - last, "x": x, "y": y})
            if kind in ("down", "up"):
                steps.append({"type": "pointerDown" if kind == "down" else "pointerUp", "button": 0})
            last = at
    sources.sort(key=lambda source: source["actions"][0]["duration"])
    previous_end = None
    tick = group = 0
    for index, source in enumerate(sources):
        steps = source["actions"]
        start = steps[0]["duration"]
        end = sum(step.get("duration", 0) for step in steps)
        # One finger can re-press immediately inside one XCTest record. The
        # UP and next DOWN must be in distinct milliseconds, or XCTest treats
        # the second path as overlapping and sends an additional early tap.
        fixed_path = not source.get("cuaTargets") and "cuaKeyboard" not in source
        if len(tracks) == 1 and previous_end == start and fixed_path:
            tick += 16
            steps[0]["duration"] += tick
        else:
            group, tick = start, 0
        previous_end = end
        if screen.timed_touch:
            source["id"] = f"cua-touch:{screen.pid}:{screen.orientation or 0}:{group}:{index}"
        elif group:
            raise local_failure("Use the SDK's WebDriverAgent for spaced contacts.", "unsupported_operation")
    return sources


def _state(items, points, region):
    relevant = []
    for item in items:
        kind = role(item)
        if kind in ("application", "window", "group", "progressIndicator"):
            continue
        rect = rectangle(item)
        if region:
            x, y, right, bottom = intersect(rect, region)
            if x >= right or y >= bottom:
                continue
        relevant.append((rect, kind in _SCROLLABLE, names(item)))
    return local_state(points, relevant)


class Touch:
    def __init__(self, foreground, images, elements):
        self.foreground = foreground
        self.images = images
        self.elements = elements
        self.watch = MotionWatch()
        self.fling = False
        self.display_size = None

    async def settle(self, screen, *, observation=False):
        watch = self.watch.take((screen.bundle, screen.pid, screen.orientation))
        if not watch:
            return None, True
        region = None
        query = local = "TRUEPREDICATE"
        if screen.snapshot_queries:
            # Include an adjacent touch target on each side of the path.
            xs, ys = zip(*watch[0])
            region = (min(xs) - 44, min(ys) - 44, max(xs) + 44, max(ys) + 44)
            local = "cua:" + json.dumps({"motionRect": region})
            query = local
            if self.fling and screen.timed_touch:
                budget = current_operation_budget()
                remaining = budget.remaining() if budget else None
                available = int(1000 * (watch[1] - time.monotonic()))
                if remaining is not None:
                    available = min(available, remaining)
                # Reserve at least half for AX sampling and the final read.
                wait = min(2000, available // 2)
                if wait >= 120:
                    query = "cua:" + json.dumps(
                        {"motionRect": region, "motionWaitMs": wait, "displaySize": self.display_size}
                    )
        complete = False

        async def sample():
            nonlocal query, complete
            complete = query in ("cua:compact", "TRUEPREDICATE")
            items = await self.elements.visible(query=query)
            if screen.snapshot_queries:
                # The second sample can serve as the final observation.
                # Compare only the original region across both projections.
                query = "cua:compact" if observation and not self.fling else local
            return items

        items, stable = await steady(
            watch, sample, lambda values, points: _state(values, points, region), decelerating=self.fling
        )
        if observation and self.fling and not complete:
            # On a busy application the full page can take longer to encode
            # than the animation. Collect it once, after observing the lane.
            items = await self.elements.visible(query="cua:compact")
            complete = True
        await self.foreground.check_current(screen)
        return items if complete else None, stable

    async def perform(self, screen, kind, args, node, points):
        size = await self.images.size()
        display = (0, 0, *size)
        if kind == "gesture":
            centers = {}
            if points.nodes:
                query = _touch_query(screen, *(b.node for b in points.nodes))
                for item in await self.elements.visible(query=query):
                    if any(target.node == item[ELEMENT] for target in points.nodes):
                        if not item.get("enabled", True):
                            raise local_failure("Gesture target is disabled", "input_unavailable")
                        centers[item[ELEMENT]] = center(intersect(display, rectangle(item)))
                if any(target.node not in centers for target in points.nodes):
                    raise local_failure("Gesture target no longer visible", "stale_target")
            pixels, keyboard = (), None
            if points.capture:
                pixels, keyboard = await self.images.logical(screen, points.capture, points.pixels, size=size)
            tracks = touch_tracks(args, points.resolve(pixels, centers.__getitem__))
            _receivers(tracks, args, points, keyboard)
        elif kind == "drag":
            tracks = measured(*points, drag=True)
        elif kind == "swipe":
            start, end = stroke(display, args)
            tracks = [
                [
                    {"kind": "down", "at": 0, "point": start},
                    {"kind": "move", "at": 240, "point": end},
                    {"kind": "up", "at": 240},
                ]
            ]
        elif node:
            items = await self.elements.visible(query=_touch_query(screen, node, areas=True))
            area, anchor = _scroll_area(node, items, display)
            tracks = measured(*stroke(area, args, anchor=anchor))
        else:
            area = display
            try:
                items = await self.elements.visible(query=_touch_query(screen, areas=True))
            except ComputerUseError as error:
                if error.code not in ("observation_incomplete", "element_not_found", "unsupported_operation"):
                    raise
            else:
                area = innermost(_visible_areas(items, display), points[0], display)
            tracks = measured(*stroke(area, args, at=points[0]))
        body = {"actions": actions(tracks, display, screen)}
        current = await self.foreground.check_current(screen)
        if current.orientation != screen.orientation:
            raise local_failure("Screen rotated during touch preparation.", "stale_target")
        if kind == "gesture":
            check_duration(args, 30_000)
        await self.foreground.device.request("actions", body, write=True)
        if any(e["kind"] == "move" for track in tracks for e in track):
            self.fling = any(t[-2]["kind"] == "move" and t[-2]["at"] == t[-1]["at"] for t in tracks)
            self.display_size = size
            self.watch.mark(
                (screen.bundle, screen.pid, screen.orientation),
                [tuple(event["point"]) for event in chain.from_iterable(tracks) if "point" in event],
                timeout=4.5 if self.fling else 1.8,
            )
