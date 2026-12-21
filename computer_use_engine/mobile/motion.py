# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Touch geometry and release profiles. Only inferred strokes get edge margins."""

from computer_use.diagnostics import local_failure

RELEASE_MS = 120
SCROLL_MS = 300
DRAG_MS = 420
PRESS_MS = 550


def intersect(a, b):
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])


def contains(rect, point):
    return rect[0] <= point[0] < rect[2] and rect[1] <= point[1] < rect[3]


def innermost(rectangles, point, default=None):
    """Prefer the smallest known viewport that actually contains this finger."""
    return min(
        (r for r in rectangles if contains(r, point)), key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=default
    )


def center(rect):
    x, y, right, bottom = rect
    if right <= x or bottom <= y:
        raise local_failure("Target has no visible touch area", "input_unavailable")
    return (x + right) // 2, (y + bottom) // 2


def stroke(rect, args, *, at=None, anchor=None):
    """Content scroll moves opposite the finger. A directional swipe names finger travel.

    Only an explicit coordinate fixes the press. An element leaves room to
    centre the stroke in its viewport and stay on the selected scroll axis.
    """
    direction = args["direction"]
    dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[direction]
    x, y = center(rect)
    width, height = rect[2] - rect[0], rect[3] - rect[1]
    if "pages" not in args:
        start = x - dx * (width // 4), y - dy * (height // 4)
        end = x + dx * (width // 4), y + dy * (height // 4)
    else:
        axis = 0 if dx else 1
        length = width if dx else height
        margin = min(max(1, round(length * 0.06)), max(0, (length - 2) // 2))
        low = rect[axis] + margin
        high = rect[axis + 2] - max(1, margin)
        delta = -(dx or dy) * max(1, round(length * min(1, args["pages"])))
        if at is None:
            delta = max(low - high, min(high - low, delta))
            # Preserve the cross-axis lane even for a small child in a long list.
            p = list(anchor if anchor and contains(rect, anchor) else (x, y))
            p[axis] = round((low + high - delta) / 2)
            start = tuple(p)
        else:
            start = at
            # An explicit press inside the margin must not reverse the direction.
            low = min(low, at[axis])
            high = max(high, at[axis])
        p = list(start)
        p[axis] = max(low, min(high, p[axis] + delta))
        end = tuple(p)
    if start == end:
        raise local_failure("No space for this gesture", "input_unavailable")
    return start, end


def measured(start, end, *, drag=False):
    """Short acceleration, straight travel, deceleration and stationary lift."""
    duration = DRAG_MS if drag else SCROLL_MS
    offset = PRESS_MS if drag else 0
    track = [{"kind": "down", "at": 0, "point": start}]
    if offset:
        track.append({"kind": "hold", "at": offset})
    for elapsed, distance in ((0.2, 0.12), (0.8, 0.88), (1, 1)):
        p = tuple(round(a + distance * (b - a)) for a, b in zip(start, end))
        if p != start and (p == end) == (elapsed == 1) and p != track[-1].get("point"):
            track.append({"kind": "move", "at": offset + round(duration * elapsed), "point": p})
    finish = offset + duration + RELEASE_MS
    track.extend(({"kind": "hold", "at": finish}, {"kind": "up", "at": finish}))
    return [track]
