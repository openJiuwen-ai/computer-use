# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Plan foreground hand movements against a live HarmonyOS viewport."""

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.mobile.inputs import check_duration, touch_tracks
from computer_use.mobile.motion import RELEASE_MS, SCROLL_MS, contains, innermost, intersect, measured, stroke

from .timed import execute


def viewport(layout, node, display):
    """A wrapper may own one scroller. A row belongs to its innermost viewport."""
    enclosing, children = [], []
    for item in layout.nodes:
        if not item.flag("scrollable"):
            continue
        if item.contains(node):
            enclosing.append(item)
        elif node.contains(item) and not any(c.contains(item) for c in children):
            children.append(item)
    if not node.flag("scrollable") and len(children) == 1:
        enclosing.append(children[0])
    if not enclosing or (len(children) > 1 and not node.flag("scrollable")):
        return node, intersect(node.rect, display), None
    rect = display
    for parent in enclosing:
        rect = intersect(rect, parent.rect)
    owner = enclosing[-1]
    anchor = node.center if owner is not node and owner.contains(node) else None
    return owner, rect, anchor


def pixels(point):
    return tuple(int(value) for value in point)


def _linear(tracks):
    """uinput -T -m expresses up to three simultaneous straight lines plus a shared rest."""
    paths = []
    timing = None
    for track in tracks:
        if [e["kind"] for e in track] not in (["down", "move", "up"], ["down", "move", "hold", "up"]):
            return None
        duration = track[1]["at"]
        rest = track[-1]["at"] - duration
        if track[0]["at"] or not 1 <= duration <= 15_000:
            return None
        if timing is not None and timing != (duration, rest):
            return None
        timing = duration, rest
        paths.append((pixels(track[0]["point"]), pixels(track[1]["point"])))
    return paths, *timing


class Touch:
    def __init__(self, inputs):
        self.inputs = inputs
        self.device = inputs.device
        self.points = ()
        self.editor = False
        self.fling = False

    def taps(self, screen, points, nodes):
        if not nodes:
            # A pixel tap need not query the tree. If this frame already
            # contains a known input, use it just to plan the read-back.
            latest = self.device.latest
            if latest and latest[0] == screen:
                nodes = [n for n in latest[1].nodes if any(contains(n.rect, p) for p in points)]
        self.editor = any(n.editable for n in nodes)
        if self.editor or any(n.slot for n in nodes):
            self.points = points

    async def gesture(self, screen, args, targets):
        nodes = {}
        if targets.nodes:
            layout = await self.inputs.foreground.layout(screen)
            for binding in targets.nodes:
                node = layout.resolve(binding.node)
                if node.disabled:
                    raise local_failure("Gesture target is disabled", "input_unavailable")
                nodes[binding.node] = node

        def node_center(key):
            node = nodes.get(key)
            if node is None:
                raise local_failure("Gesture target is no longer available", "stale_target")
            return node.center

        points = targets.resolve(targets.pixels, node_center)
        if screen.window and any(not contains(screen.rect, p) for p in points):
            raise local_failure("Gesture point outside the current display")
        self.inputs.image_point = bool(targets.capture)
        check_duration(args, 20_000)
        tracks = touch_tracks(args, points)
        guards = tuple(nodes.values())
        if any(event["kind"] == "move" for track in tracks for event in track):
            self.points = tuple(map(pixels, points))
            self.fling = any(t[-2]["kind"] == "move" for t in tracks)
        else:
            self.taps(screen, tuple(map(pixels, points)), guards)
        lines = _linear(tracks)
        if lines and len(tracks) <= 3:
            paths, duration, rest = lines
            if "move" in self.device.uinput:
                return await self._move(screen, guards, paths, duration, rest)
            if not rest and len(paths) == 1 and paths[0][0] != paths[0][1]:
                start, end = paths[0]
                speed = round(max(abs(x - y) for x, y in zip(start, end)) * 1000 / duration)
                if 200 <= speed <= 40_000 and min(*start, *end) > 0:
                    return await self._uitest(screen, guards, start, end, "swipe", speed)
        # An earlier contact may move a later target or bring up a keyboard.
        # Retain the binding of every affected vertex, not just its old point.
        for track, plan in zip(tracks, args["tracks"], strict=True):
            for event, (kind, at, index) in zip(track, plan, strict=True):
                if kind == "down":
                    delayed = at > 0
                if not delayed or index is None:
                    continue
                binding = targets.locations[index][0]
                if binding and binding.node:
                    event["node"] = nodes[binding.node]
                elif binding and binding.capture:
                    event["image"] = True
        return await execute(self.inputs, screen, guards, tracks)

    async def slide(self, screen, kind, args, points, node=None, layout=None):
        if kind == "drag":
            start, end = points
        else:
            if not screen.window:
                raise local_failure("No HarmonyOS display geometry for this gesture", "input_unavailable")
            if node:
                node, rect, anchor = viewport(layout, node, screen.rect)
                start, end = stroke(rect, args, anchor=anchor)
            else:
                area = screen.rect
                if kind == "scroll" and points:
                    try:
                        layout = await self.inputs.foreground.layout(screen)
                    except ComputerUseError as error:
                        if error.code != "observation_incomplete":
                            raise
                    else:
                        areas = (intersect(n.rect, screen.rect) for n in layout.nodes if n.flag("scrollable"))
                        area = innermost(areas, points[0], area)
                start, end = stroke(area, args, at=points[0] if points else None)
        if start == end:
            raise local_failure("No space for this gesture")
        self.points = (start,)
        self.fling = kind == "swipe"
        if kind == "drag" and self.device.timed_touch:
            # Request the same long-press/move/stationary lift as other
            # mobile drivers. UITest's legacy drag varies with path length.
            try:
                return await execute(self.inputs, screen, node, measured(start, end, drag=True), intent="drag")
            except ComputerUseError as error:
                if error.code != "unsupported_operation" or error.effect != "none":
                    raise
        if "move" in self.device.uinput and kind != "drag":
            stop = kind == "scroll"
            return await self._move(screen, node, [(start, end)], SCROLL_MS if stop else 240, RELEASE_MS if stop else 0)
        distance = max(abs(x - y) for x, y in zip(start, end))
        speed = max(200, min(40000, round(distance / (0.65 if kind == "scroll" else 0.35))))
        await self._uitest(screen, node, start, end, "drag" if kind == "drag" else "swipe", speed)

    async def _uitest(self, screen, guards, start, end, operation, speed):
        command = f"{operation} {start[0]} {start[1]} {end[0]} {end[1]} {speed}"
        await self.inputs.send_input(screen, command, operation, guards)

    async def _move(self, screen, guards, paths, duration, rest):
        coords = " ".join(f"{x} {y} {u} {v}" for (x, y), (u, v) in paths)
        timing = f"-k {rest} {duration}" if rest else str(duration)
        command = f"uinput -T -m {coords} {timing}"
        result = await self.inputs.send_guarded(screen, guards, False, "swipe", "", command)
        expected = [f"startX:{x}, startY:{y}, endX:{u}, endY:{v}" for (x, y), (u, v) in paths]
        expected += [f"fingerCount:{len(paths)}", f"keepTimeMs:{rest}", f"smoothTimeMs:{duration}"]
        if result.splitlines()[: len(expected)] != expected:
            raise self.device.hdc.failure("swipe", "unconfirmed touch trajectory", write=True)
        self.inputs.steps.append("swipe")
