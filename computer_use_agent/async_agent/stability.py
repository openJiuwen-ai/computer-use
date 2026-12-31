"""Pixel-only timer for requesting a fresh observation. Never infers success."""

from collections import deque

from PIL import Image, ImageChops, ImageFilter

# Milliseconds from the input receipt (or current observation for a standalone wait).
QUIET, HISTORY, UNCHANGED, TRANSITION, LIMIT = 150, 440, 440, 900, 1000
SIZE, GRID = (384, 216), (48, 27)
AREA = 255 * GRID[0] * GRID[1]


def changes(before, after):
    diff = ImageChops.difference(before, after).point([0] * 25 + [255] * 231)
    return diff.resize(GRID, Image.Resampling.BOX).point([0] * 4 + list(range(4, 256)))


class Stability:
    """All times are on one caller-supplied monotonic clock in ms."""

    def __init__(self, start, *, local=False, guard=True):
        self.guard = guard and not local
        self.start = start
        self.earliest = start
        self.local = local
        self.displaced = False
        self.confirmed = self.motion = self.changed = None
        self.previous = self.base = None
        self.regions = deque()
        self.frames = 0

    def image(self, rgb, confirmed, at):
        if self.confirmed is not None and confirmed <= self.confirmed:
            return
        self.frames += 1
        self.confirmed = confirmed
        gray = rgb.resize(SIZE, Image.Resampling.BOX).convert("L")
        prev, self.previous = self.previous, gray
        if prev is None or confirmed < self.start:
            self.base = gray
            return

        # Ignore repeatedly moving tiles, but count large scrolling motion until it stops.
        grid = changes(prev, gray)
        while self.regions and at - self.regions[0][0] > HISTORY:
            self.regions.popleft()
        count = Image.new("L", GRID)
        for _, hot in self.regions:
            count = ImageChops.add(count, hot)
        moving = count.point([0] * 3 + [255] * 253)
        if at - self.start >= HISTORY:
            moving = moving.filter(ImageFilter.MaxFilter(3))
        self.regions.append((at, grid.point([0] * 4 + [1] * 252)))
        raw = sum(grid.tobytes()) / AREA
        if raw >= 0.001:
            self.changed = at
        fresh = sum(ImageChops.subtract(grid, moving).tobytes()) / AREA
        if fresh >= 0.001 or (self.local and raw >= 0.005):
            self.motion = at
        # A broad transition or continuing animation can leave an empty shell
        # briefly quiet. Count this grace period from the input, never restart it.
        if self.guard and (fresh >= 0.02 or sum(moving.tobytes()) >= 0.005 * AREA):
            self.earliest = self.start + TRANSITION

        # Small persistent edits count on a still screen. During playback require
        # more evidence outside animated tiles, relative to the decision image.
        stable = ImageChops.subtract(changes(self.base, gray), moving)
        playing = self.changed is not None and at - self.changed < QUIET
        self.displaced = sum(stable.tobytes()) >= (0.005 if playing else 0.001) * AREA

    def result(self, now, *, continuous=False):
        # Elapsed wall time alone cannot confirm a quiet display.
        quiet = self.confirmed is not None and self.confirmed >= (self.motion or self.start) + QUIET
        stable = quiet and self.displaced
        if stable and (not self.guard or self.confirmed >= self.earliest):
            return "settled"
        if continuous:
            return None
        # A missing change is inconclusive. Never renew this budget on motion.
        idle = TRANSITION if self.guard else UNCHANGED
        moving_input = self.local and self.motion is not None and not quiet
        if not self.displaced and not moving_input and now >= self.start + idle:
            return "unknown"
        if now >= self.start + LIMIT:
            return "limit"
        return None
