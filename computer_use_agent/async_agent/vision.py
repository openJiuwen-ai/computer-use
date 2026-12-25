"""One immutable SDK image per visual decision, independent of the input queue."""

from __future__ import annotations

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from io import BytesIO

from PIL import Image

from .common import digest, pack
from .sdk import Target, View, foreground_connection, ms, stamp
from .sdk_surface import metadata, sdk_view

PAIR_FPS = 30


@dataclass(frozen=True)
class Picture:
    encoded: bytes
    size: tuple[int, int]
    source: tuple[int, int]
    binding: object
    checksum: str
    window: bool = False

    @property
    def png(self):
        """Legacy PNG-only consumers must not tag JPEG bytes as PNG."""
        if self.encoded.startswith(b"\xff\xd8\xff"):
            raise ValueError("JPEG picture: use encoded")
        return self.encoded

    @property
    def geometry(self):
        if self.window:
            return {"window": True, "source": self.source}
        return {
            "source": self.source,
            "origin": self.binding.origin,
            "scale": self.binding.scale,
        }

    def target(self, pixel):
        x, y = pixel
        w, h = self.size
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError(f"pixel ({x}, {y}) outside the {w} x {h} decision image")
        fx, fy = x * self.source[0] / w, y * self.source[1] / h
        if self.window:
            # The immutable SDK Target retains this delivered image even after
            # later App.read calls. Map on the writer thread, never during parsing.
            point = (int(fx), int(fy))
        else:
            point = self.binding.screen_point(fx, fy)
        return Target(
            0,
            "Point",
            (),
            (*point, 1, 1),
            True,
            False,
            False,
            (),
            anchor=self.binding if self.window else None,
        )


def encode(image, binding, *, window=False, jpeg=False):
    source = image.size
    # Keep small controls legible. Never pad, crop, or enlarge the decision grid.
    image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    out = BytesIO()
    if jpeg:
        image.save(out, "JPEG", quality=85, subsampling=0)
    else:
        image.save(out, "PNG", compress_level=1)
    data = out.getvalue()
    return Picture(data, image.size, source, binding, digest(data), window)


def illustrated(tree, picture, start, timing, *, confirmed=True, tree_status=None):
    if tree is None:
        tree = View(pack({"app": "", "tree": ""}), {}, (), 0, 0, 0, True)
    data = json.loads(tree.text)
    data["screen"] = {
        "width": picture.size[0],
        "height": picture.size[1],
        "area": "selected window" if picture.window else "primary display",
    }
    if not confirmed:
        data["screen"]["effect"] = "image not yet confirmed after latest input"
    if tree_status:
        data["screen"]["accessibility"] = tree_status
    elapsed = ms(start)
    return replace(
        tree,
        text=pack(data),
        picture=picture,
        read_ms=elapsed,
        work_us=int(elapsed * 1000),
        image_timing=timing,
    )


def window_view(reader, hybrid, jpeg=False):
    """One scoped read provides the pixels, their binding and optional SDK tree."""
    start = stamp()
    with reader.lock:
        obs, anchor, tree = _window_read(reader, hybrid, start)
    timing = {"windowReadMs": ms(start)}
    before = stamp()
    with Image.open(BytesIO(obs.screenshot)) as image:
        picture = encode(image.convert("RGB"), anchor, window=True, jpeg=jpeg)
    timing["encodeMs"] = ms(before)
    return illustrated(tree, picture, start, timing, tree_status="same window read" if hybrid else None)


def _window_read(reader, hybrid, start, *, visual="never"):
    if reader.bound is None:
        reader.bound = reader._choose()
    window = reader.bound.window_ref
    app = reader.computer.app(reader.bound.app_id)
    reader.reads["image"] += 1
    reader.reads["tree"] += int(hybrid)
    obs = app.read(
        window=window,
        view="both" if hybrid else "image",
        visual=visual,
        full=not reader.prefer_diff,
    )
    if not obs.screenshot:
        details = next((s for s in obs.text.splitlines() if s.startswith("image: ")), "")
        raise ValueError("SDK returned no screenshot for the selected window. " + details)
    anchor = app.point((0, 0), window=window)
    try:
        meta = metadata(obs)
    except (RuntimeError, ValueError, LookupError):
        meta = {}
    tree = sdk_view(obs, meta, start) if hybrid else None
    # The SDK reports input membership for image-only reads too. Keep this
    # local for the user's window scope, without sending an AX tree.
    reader.box = tree.window[:4] if tree else ()
    reader.bound_image = True
    reader.in_selection = meta.get("input_state") == "member"
    reader.selection = (reader.box, reader.in_selection)
    return obs, anchor, tree


class Display:
    """A dedicated SDK connection and encoder; slow AX reads never queue images."""

    def __init__(self, *, jpeg=False):
        self.jpeg = jpeg
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="screen")
        self.computer = self.stream = self.picture = None
        self.last_input = 0
        self.refreshed_after = 0
        self.paired_input = None
        self.paired_tree = None
        self.paired_floor = 0

    def _watch(self, fps):
        if not self.computer:
            self.computer = foreground_connection()
        if not self.stream:
            self.stream = self.computer.watch(fps=fps)

    def _read(self, floor=None, frontier=None):
        try:
            return self._sample(floor, frontier)
        except Exception:
            # A terminated SDK stream never becomes readable again. Report
            # the failed observation; the next observation can open a new one.
            stream, self.stream = self.stream, None
            self.picture = None
            if stream:
                stream.close()
            raise

    def _sample(self, floor=None, frontier=None):
        start = stamp()
        after = self.last_input
        fps = PAIR_FPS if floor is not None else 12
        self._watch(fps)
        frame = self.stream.latest(timeout=2)
        initial = frame.confirmed_at
        polls = 0
        if floor is not None:
            # latest() is a non-blocking snapshot of an already populated ring.
            # Reconfirmation of identical pixels is sufficient. Never wait for
            # the content or a particular UI element to change.
            deadline = time.monotonic() + 3 / fps
            while frame.confirmed_at < floor and frontier == self.last_input:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(remaining, 0.25 / fps))
                frame = self.stream.latest(timeout=2)
                polls += 1
        # latest() can return a frame older than the last receipt even when
        # called *after* it. A backed-up native stream can stay behind for
        # several model calls. Request a new capture for that input frontier.
        # No action is replayed or vetoed. The writer never waits for this.
        refresh = (
            self.refreshed_after < after and frame.confirmed_at < after
            if floor is None
            else frontier == self.last_input and frame.confirmed_at < floor
        )
        if refresh:
            self.stream.close()
            self.stream = None
            self._watch(fps)
            frame = self.stream.latest(timeout=2)
            self.refreshed_after = after
        timing = {
            "frameId": frame.frame_id,
            "capturedAt": frame.captured_at,
            "confirmedAt": frame.confirmed_at,
            "latestMs": ms(start),
            "encodeMs": 0,
            "refreshed": refresh,
            "sampledAt": time.time(),
            "inputAt": after,
        }
        if floor is not None:
            timing.update(
                initialConfirmedAt=initial,
                framePolls=polls,
            )
        if self.picture is None or frame.frame_id != self.picture.binding.frame_id:
            before = stamp()
            image = Image.frombytes("RGB", (frame.width, frame.height), frame.pixels, "raw", "BGRX")
            self.picture = encode(image, frame, jpeg=self.jpeg)
            timing["encodeMs"] = ms(before)
        else:
            self.picture = replace(self.picture, binding=frame)
        return self.picture, timing

    @staticmethod
    def _tree(reader):
        start = time.time()
        try:
            tree = reader.read()
        except Exception as exc:  # noqa: BLE001 - keep the paired frame if its AX provider fails
            tree = exc
        return tree, start, time.time()

    async def read(self, device):
        """Keep capture running while AX reads, then select pixels for this tree."""
        loop = asyncio.get_running_loop()
        start = stamp()
        crossed = 0
        while True:
            frontier = self.last_input
            sampling = time.monotonic_ns()
            (tree, began, ended), _ = await asyncio.gather(
                loop.run_in_executor(device.observer, self._tree, device.reader),
                loop.run_in_executor(self.pool, self._watch, PAIR_FPS),
            )
            if frontier != self.last_input:
                crossed += 1
                continue
            key = None if isinstance(tree, Exception) else tree.signature
            changed = key != self.paired_tree
            new_input = frontier != self.paired_input
            # An input receipt does not mean the app has painted its response.
            # A new AX state or input needs a new confirmation. Repeated idle
            # observations can reuse that confirmation, even on a static screen.
            floor = max(frontier, ended) if changed or new_input else self.paired_floor
            read = loop.run_in_executor(self.pool, self._read, floor, frontier)
            recheck = new_input and not changed and key is not None
            if recheck:
                # Immediately after an action, AX itself may still be the
                # previous tree. Recheck in parallel with frame selection/PNG.
                image, (other, recheck_start, checked) = await asyncio.gather(
                    read,
                    loop.run_in_executor(device.observer, self._tree, device.reader),
                )
                if not isinstance(other, Exception) and other.signature != key:
                    tree, key = other, other.signature
                    began, ended = recheck_start, checked
                    floor = max(frontier, checked)
                    if frontier == self.last_input and image[1]["confirmedAt"] < floor:
                        image = await loop.run_in_executor(self.pool, self._read, floor, frontier)
            else:
                image = await read
            if frontier == self.last_input:
                break
            # Input crossed this pair. Resample both channels together. Neither
            # the input nor any ID from the discarded pair is replayed.
            crossed += 1
        picture, timing = image
        timing.update(
            treeStartedAt=began,
            treeEndedAt=ended,
            axRechecked=recheck,
            newInput=new_input,
            axChanged=key != self.paired_tree,
            requiredAt=floor,
            confirmationLagMs=round((timing["confirmedAt"] - floor) * 1000, 3),
            frameAfterTreeMs=round((timing["confirmedAt"] - ended) * 1000, 3),
            pairedMs=ms(start),
            crossedInputs=crossed,
            pairStartedNs=sampling,
        )
        self.paired_input, self.paired_tree, self.paired_floor = frontier, key, floor
        status = "foreground app, sampled concurrently"
        if isinstance(tree, Exception):
            status = f"unavailable: {type(tree).__name__}: {tree}"
            tree = None
        elif isinstance(tree, BaseException):
            raise tree
        return illustrated(
            tree,
            picture,
            start,
            timing,
            confirmed=timing["confirmedAt"] >= floor,
            tree_status=status,
        )

    def _close(self):
        try:
            if self.stream:
                self.stream.close()
        finally:
            if self.computer:
                self.computer.close()

    async def close(self):
        try:
            await asyncio.get_running_loop().run_in_executor(self.pool, self._close)
        finally:
            self.pool.shutdown()
