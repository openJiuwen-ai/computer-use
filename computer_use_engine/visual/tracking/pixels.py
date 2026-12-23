# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only pixel evidence for a single window. OpenCV is optional until a binding is created."""

from dataclasses import dataclass

from .model import Box

_MIN_SCORE = 0.90
_MIN_MARGIN = 0.08
_MIN_INLIERS = 6


@dataclass(frozen=True)
class PixelMatch:
    """Only a unique observation has a box. Competing positions are diagnostic evidence."""

    box: Box | None
    score: float
    reason: str
    alternatives: tuple[Box, ...] = ()
    search: str = "container"
    flow_points: int = 0


def _decode(png: bytes):
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise ImportError("Install openjiuwen-computeruse[tracking] for OpenCV pixel tracking") from exc
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG frame")
    try:
        image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error as exc:
        raise ValueError("Invalid PNG frame") from exc
    if image is None:
        raise ValueError("Invalid PNG frame")
    return image


def _crop(image, box):
    rows = slice(box.y, box.y + box.height)
    columns = slice(box.x, box.x + box.width)
    return image[rows, columns]


def _contains(outer, inner):
    return (
        outer.x <= inner.x
        and outer.y <= inner.y
        and inner.x + inner.width <= outer.x + outer.width
        and inner.y + inner.height <= outer.y + outer.height
    )


def _predict(previous, gray, box):
    """Return a search hint in frame coordinates, never a match based on motion alone."""
    import cv2
    import numpy as np

    corners = cv2.goodFeaturesToTrack(_crop(previous, box), maxCorners=64, qualityLevel=0.01, minDistance=3)
    if corners is None or len(corners) < _MIN_INLIERS:
        return None, 0
    corners += (box.x, box.y)
    params = {"winSize": (15, 15), "maxLevel": 2}
    forward, ok, _ = cv2.calcOpticalFlowPyrLK(previous, gray, corners, None, **params)
    backward, back_ok, _ = cv2.calcOpticalFlowPyrLK(gray, previous, forward, None, **params)
    valid = (ok & back_ok).astype(bool) & (np.linalg.norm(backward - corners, axis=2) <= 1)
    offsets = (forward - corners)[valid]
    if len(offsets) < _MIN_INLIERS:
        return None, len(offsets)
    errors = np.linalg.norm(offsets - np.median(offsets, axis=0), axis=1)
    inliers = offsets[errors <= 3]
    if len(inliers) < _MIN_INLIERS:
        return None, len(inliers)
    dx, dy = np.median(inliers, axis=0)
    return (box.x + round(float(dx)), box.y + round(float(dy))), len(inliers)


def _scores(image, template):
    """Map candidate top-left corners to scores. Flat patches need bounded color components."""
    import cv2
    import numpy as np

    if np.ptp(template, axis=(0, 1)).max() > 2:
        return cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)

    # A constant channel in each BGR plane makes normalized correlation undefined.
    h, w = template.shape[:2]
    scores = np.full((image.shape[0] - h + 1, image.shape[1] - w + 1), -1, dtype=np.float32)
    color = template.mean(axis=(0, 1))
    mask = cv2.inRange(image, color - 8, color + 8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    x, y, width, height, area = stats[1:].T
    # Require both a boundary at the expected position and substantial fill. A
    # larger flat background is not a family of smaller target-sized rectangles.
    same_size = (width == w) & (height == h)
    scores[y[same_size], x[same_size]] = area[same_size] / (w * h)
    return scores


def _require_anchor(scores, evidence, dx, dy):
    """Gate target positions by the seed offset, including anchors to the left or above."""
    import numpy as np

    left, top = max(0, -dx), max(0, -dy)
    right, bottom = min(scores.shape[1], evidence.shape[1] - dx), min(scores.shape[0], evidence.shape[0] - dy)
    valid = np.zeros(scores.shape, dtype=bool)
    if left < right and top < bottom:
        rows = slice(top + dy, bottom + dy)
        columns = slice(left + dx, right + dx)
        valid[top:bottom, left:right] = evidence[rows, columns] >= _MIN_SCORE
    scores[~valid] = -1


def _peak(scores, prediction, scope, width, height):
    """Search around the motion estimate first, allowing stronger competitors anywhere."""
    import cv2

    if prediction:
        px, py = prediction[0] - scope.x, prediction[1] - scope.y
        left, top = max(0, px - width // 2), max(0, py - height // 2)
        right = min(scores.shape[1], px + width // 2 + 1)
        bottom = min(scores.shape[0], py + height // 2 + 1)
        if left < right and top < bottom:
            _, local, _, (x, y) = cv2.minMaxLoc(scores[top:bottom, left:right])
            if local >= _MIN_SCORE and local >= scores.max():
                return local, left + x, top + y, "local"
    _, score, _, (x, y) = cv2.minMaxLoc(scores)
    return score, x, y, "container"


def _suppress(scores, x, y, width, height):
    """For equal-size boxes, IoU > 1/2 iff 3 * intersection > 2 * area."""
    import numpy as np

    left, right = max(0, x - width + 1), min(scores.shape[1], x + width)
    top, bottom = max(0, y - height + 1), min(scores.shape[0], y + height)
    horizontal = width - np.abs(np.arange(left, right) - x)
    vertical = height - np.abs(np.arange(top, bottom) - y)
    overlap = vertical[:, None] * horizontal
    scores[top:bottom, left:right][3 * overlap > 2 * width * height] = -1


class PixelTracker:
    """Track a fixed-size seed within its original container, in absolute PNG pixels.

    A supplied anchor must remain at its original displacement from the target.
    Rebind on a scale or coordinate-system change. No template is ever updated.
    """

    def __init__(self, first_png: bytes, target: Box, *, container: Box | None = None, anchor: Box | None = None):
        image = _decode(first_png)
        import cv2

        bounds = Box(0, 0, image.shape[1], image.shape[0])
        self._scope = container or bounds
        if not _contains(bounds, self._scope) or not _contains(self._scope, target):
            raise ValueError("Seed target must be inside the frame and container")
        if anchor and not _contains(self._scope, anchor):
            raise ValueError("Seed anchor must be inside the container")
        self._template = _crop(image, target).copy()
        self._anchor = _crop(image, anchor).copy() if anchor else None
        self._offset = (anchor.x - target.x, anchor.y - target.y) if anchor else None
        self._previous = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        self._last = target

    def update(self, png: bytes, *, discontinuity: bool = False) -> PixelMatch:
        """Check one frame, dropping the motion prior on gaps and uncertain observations."""
        image = _decode(png)
        import cv2

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        prediction, count = None, 0
        if not discontinuity and self._last and self._previous.shape == gray.shape:
            prediction, count = _predict(self._previous, gray, self._last)
        result = self._match(_crop(image, self._scope), prediction, count)
        self._last = result.box
        self._previous = gray if result.box else None
        return result

    def _match(self, image, prediction, count):
        import cv2

        h, w = self._template.shape[:2]
        for patch in (self._template, self._anchor):
            if patch is not None and (patch.shape[0] > image.shape[0] or patch.shape[1] > image.shape[1]):
                return PixelMatch(None, 0.0, "lost")
        # A new identical button can appear outside the flow neighborhood. Keep the
        # full container response for the uniqueness check even after a local hit.
        scores = _scores(image, self._template)
        if self._anchor is not None:
            _require_anchor(scores, _scores(image, self._anchor), *self._offset)
        origin_x, origin_y = self._scope.x, self._scope.y
        score, x, y, search = _peak(scores, prediction, self._scope, w, h)
        if score < _MIN_SCORE:
            return PixelMatch(None, max(0.0, score), "lost", flow_points=count)
        best = Box(origin_x + x, origin_y + y, w, h)
        _suppress(scores, x, y, w, h)
        _, runner, _, (x2, y2) = cv2.minMaxLoc(scores)
        if score - runner < _MIN_MARGIN:
            other = Box(origin_x + x2, origin_y + y2, w, h)
            return PixelMatch(None, score, "ambiguous", (best, other), search, count)
        return PixelMatch(best, score, "matched", search=search, flow_points=count)
