"""The sole adapter to SDK observations, frame streams and foreground input."""

from __future__ import annotations

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from functools import partial
from io import BytesIO
from threading import Lock

from computer_use import App, ClickOption, Computer, ComputerUseError, Frame, FrameStream
from computer_use import Observation as Capture
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.delivery import repeat
from computer_use.session.results import display_read_results
from computer_use.session.window_catalogue import is_foreground_window
from PIL import Image

from . import evidence
from .catalogue import Catalogue
from .protocol import Action

_MISSING = re.compile(r"^Tree: (?:unavailable|not requested)\b", re.MULTILINE)
_SURFACE_AX = re.compile(r"^AX: (collected|included in host tree|unavailable)\b", re.MULTILINE)
_IMAGE_FALLBACK_CODES = {"observation_unavailable", "observation_incomplete", "stale_target"}
_POINTER_FIRST = {"button", "link", "static_text"}
_ACTIVATE = _POINTER_FIRST | {
    "menu_button", "menu_item", "popup_button", "combo_box", "combobox", "list_item", "option",
}


class _MissingTree(ValueError):
    """No actionable tree. An opted-in desktop can still supply its own pixels."""


def _missing_tree(text: str) -> bool:
    # The tree heading describes the whole read. Each AX status describes
    # just one surface: a menu can disappear while the document is intact.
    if not text.strip() or _MISSING.search(text):
        return True
    return set(_SURFACE_AX.findall(text)) == {"unavailable"}


@dataclass(frozen=True, slots=True)
class Screenshot:
    jpeg: bytes = field(repr=False)
    width: int
    height: int
    frame: Frame | None = field(repr=False)  # Metadata only. No full-resolution pixel buffer.
    anchor: object | None = field(default=None, repr=False)
    source: tuple[int, int] | None = None
    thumbnail_rgb: bytes | None = field(default=None, repr=False)

    def point(self, x: int, y: int) -> tuple[float, float]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError(f"Pixel ({x}, {y}) outside the {self.width} x {self.height} decision image")
        if self.anchor is not None:
            return int(x * self.source[0] / self.width), int(y * self.source[1] / self.height)
        return self.frame.screen_point(x * self.frame.width / self.width, y * self.frame.height / self.height)


@dataclass(frozen=True, slots=True)
class Observation:
    id: int
    started_ns: int
    finished_ns: int
    text: str
    image: Screenshot | None
    issues: tuple[str, ...]
    _owner: object = field(repr=False)
    _app: App | None = field(repr=False)
    _capture: Capture | None = field(repr=False)

    _state: str = field(default="{}", repr=False)
    _windows: tuple[int, ...] = ()
    _native: object | None = field(default=None, repr=False)
    _member: bool = False
    _platform: str | None = None

    @property
    def window_refs(self) -> tuple[int, ...]:
        """Window references actually published in this observation's tree."""
        return self._windows

    @property
    def window_bounds(self) -> tuple[int, int, int, int] | None:
        """Optional screen geometry from the retained window, never a live lookup."""
        if self._capture is None:
            return None
        screen = self.state().get("screen", {})
        if "window" in screen:
            return tuple(screen["window"]) if screen["window"] else None
        try:
            return evidence.window_bounds(self._capture, self._native)
        except (LookupError, ValueError, TypeError, ComputerUseError):
            return None

    def resolve_label(self, text: str) -> int:
        """Return one exact label match among published element references."""
        if self._capture is None:
            raise ValueError("No AX tree in this observation")
        return evidence.resolve_label(self._capture, text)

    def literal_target(self, text: str) -> tuple[int, str]:
        """Resolve a unique selection in the text visible in this observation."""
        return evidence.literal_target(self._capture, text)

    def state(self, *, after: Observation | None = None) -> dict:
        """Optionally compare with the last observation retained by this consumer."""
        state = json.loads(self._state)
        if after is None or after.id >= self.id or not after.belongs_to(self._owner):
            return state
        new = state.get("tree", "")
        if self._app is None or "Tree: full" not in new:
            return state
        if not after.matches_window(self._app, self._native, self._windows):
            return state
        old = after.state().get("tree", "")
        if "Tree: full" not in old:
            return state
        mode, body = repeat.from_baseline(old, new, age=(self.finished_ns - after.finished_ns) / 1e9)
        if mode != "patch" or _patch_preserves_structure(old, new):
            state["tree"] = body
        return state

    def belongs_to(self, owner: object) -> bool:
        return self._owner is owner

    def matches_window(self, app: App, native: object | None, windows: tuple[int, ...]) -> bool:
        """A tree comparison requires the same app handle, active window and published window references."""
        return self._app is app and self._native == native and self._windows == windows

    def resolve_window(self, ref: int, name: str) -> int:
        """Only a reference actually published by this observation can select its window."""
        if ref not in self._windows:
            raise ValueError("Copy window=N from this observation. Catalogue references use @window:N.")
        if name and name.casefold() != self.state()["app"].casefold():
            raise ValueError("Window belongs to a different application")
        return ref

    def resolve_input_app(self, window, windows) -> App:
        """Check current window membership without replacing the original input binding."""
        if not self._member or not any(
            w.app_id == window.app_id and w.window_ref == window.window_ref and w.app_is_foreground for w in windows
        ):
            raise ValueError("Selected window is not the current input target")
        return self._app

    def resolve_element(self, ref: int):
        """Verify membership locally and resolve the original SDK session's numeric binding."""
        if self._capture is None or self._app is None:
            raise ValueError("No AX tree in this observation. Supply image pixels")
        self._capture.read_details(element=ref, length=1)
        return self._app.element(ref)

    def element_feedback(self, ref: int, *, implicit_click: bool, activate_controls: bool = False) -> dict:
        """Use retained geometry and window identity from the decision frame."""
        try:
            details = evidence.fields(self._capture, ref)
        except (LookupError, ValueError, TypeError, ComputerUseError):
            details = {}
        role = details.get("role")
        feedback = {"role": role, "target": {"role": role, "label": evidence.labels(details)}}
        if self.image.anchor is not None:
            feedback["image_xy_status"] = "AX center cannot be mapped to this window crop."
            return feedback
        point = evidence.image_point(details, self.image)
        if point:
            feedback["image_xy"] = point
        else:
            feedback["image_xy_status"] = "AX center unavailable or outside the decision image."
        inline = role == "menu_item" and self._native is not None and details.get("window") == self._native
        space = (details.get("geometry.bounds") or {}).get("space")
        mac = self._platform == "macos" or (not self._platform and space == "macos:screen")
        pressable = role in {"checkbox", "check_box"} or inline
        if mac and implicit_click:
            if pressable:
                feedback["semantic"] = True
            elif activate_controls and role in _ACTIVATE:
                feedback["pointer_first"] = role in _POINTER_FIRST
        return feedback


def _patch_preserves_structure(old, new):
    # The SDK patch is keyed by reference. It cannot describe a move, a
    # repeated reference, or changes to a directory, focus note or grid row.
    def structure(tree):
        rows, refs = [], set()
        for line in tree.splitlines():
            match = re.match(r"^(\s*)(\d+)\s+", line)
            if not match:
                rows.append((None, line))
            elif match[2] in refs:
                return None, None
            else:
                refs.add(match[2])
                rows.append((match[2], match[1]))
        return rows, refs

    before, old_refs = structure(old)
    after, new_refs = structure(new)
    if before is None or after is None:
        return False
    common = old_refs & new_refs | {None}
    return [row for row in before if row[0] in common] == [row for row in after if row[0] in common]


def _frame_key(frame: Frame):
    """Frame IDs can repeat across streams with different screen geometry."""
    return frame.frame_id, frame.width, frame.height, frame.origin, frame.scale


class Screen:
    """A native latest-frame ring. A confirmation can advance even on an unchanged display."""

    FPS = 30

    def __init__(self, computer: Computer, max_side: int, thumbnail_size=None, *, follow_foreground=False):
        self.computer = computer
        self.max_side = max_side
        self.thumbnail_size = thumbnail_size
        self.stream = None
        self.display = None
        self.follow_foreground = follow_foreground
        self.previous = None
        self._resize_pool = None

    def close(self):
        self.display = None
        self._close_stream()

    def _close_stream(self):
        stream, self.stream = self.stream, None
        pool, self._resize_pool = self._resize_pool, None
        self.previous = None
        try:
            if stream is not None:
                stream.close()
        finally:
            if pool is not None:
                pool.shutdown()

    def follow(self, bounds=None):
        """Rebind only when the selected monitor or its pixel transform changed."""
        display = self.computer._frame_display(bounds)  # pylint: disable=protected-access
        if display == self.display:
            return False
        self.close()
        self.display = display
        return True

    def start(self):
        if self.stream is None:
            if self.follow_foreground and self.display is None:
                self.follow()
            if self.display is None:
                self.stream = self.computer.watch(fps=self.FPS)
            else:
                self.stream = self.computer._watch_display(self.display["id"], self.FPS)  # pylint: disable=protected-access

    def _latest(self, floor):
        previous = self.previous.frame if self.previous else None
        timed = previous is not None and previous.kind == "desktop" and previous.confirmed_monotonic_ns is not None
        windows_stream = sys.platform == "win32" and isinstance(self.stream, FrameStream)
        if windows_stream and timed and previous.confirmed_at < floor:
            # WGC may already be copying a sample taken after the UIA read.
            # Filter on its actual confirmation before copying a stale slot.
            try:
                return self.stream._wait(0.25, utc_floor=floor)  # pylint: disable=protected-access
            except ComputerUseError as exc:
                # A lost Windows producer can fail confirm before the wait expires.
                # The protocol maps native observation_unavailable to execution_failed.
                if exc.effect != "none" or exc.code not in {
                    "stale_target", "execution_failed", "observation_unavailable",
                }:
                    raise
                return None
        frame = self.stream.latest(timeout=2)
        deadline = time.monotonic() + 0.1
        if frame.confirmed_at < floor and frame.confirmed_monotonic_ns is not None:
            try:
                frame = self.stream.latest(confirmed_after=self.stream.checkpoint(), timeout=0.25)
            except ComputerUseError as exc:
                if exc.code != "observation_unavailable":
                    raise
        while frame.confirmed_at < floor and time.monotonic() < deadline:
            time.sleep(0.008)
            frame = self.stream.latest(timeout=2)
        return frame

    def latest(self, floor: float) -> Frame:
        try:
            self.start()
            frame = self._latest(floor)
            if frame is None or frame.confirmed_at < floor:
                # Renew the same display once. Never relax the post-input timestamp.
                self._close_stream()
                self.start()
                frame = self.stream.latest(timeout=2)
                if frame.confirmed_at < floor:
                    raise RuntimeError(f"Frame confirmed at {frame.confirmed_at}, required at least {floor}")
        except Exception:
            self.close()
            raise
        return frame

    def read(self, floor: float) -> Screenshot:
        frame = self.latest(floor)
        # The stream's content key also owns the immutable full-size pixel buffer.
        metadata = replace(frame, pixels=b"", _content_key=None, _renderer=None)
        if self.previous is not None and _frame_key(self.previous.frame) == _frame_key(frame):
            return replace(self.previous, frame=metadata)
        source = frame.width, frame.height
        # Splitting channels costs more than it saves on tiny images.
        resize = max(source) > self.max_side and frame.width * frame.height >= 256 * 256
        if sys.platform == "win32" and frame.kind == "desktop" and resize:
            if self._resize_pool is None:
                self._resize_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="thumbnail")
            image, thumbnail = _resize_bgrx(frame.pixels, source, self.max_side, self._resize_pool, self.thumbnail_size)
            self.previous = _jpeg(image, source, metadata, thumbnail=thumbnail)
        else:
            image = Image.frombytes("RGB", source, frame.pixels, "raw", "BGRX")
            self.previous = encode(image, self.max_side, metadata, thumbnail_size=self.thumbnail_size)
        return self.previous


def _thumbnail(image, max_side, *, streamed):
    gap = 1.5 if streamed and max(image.size) >= 4800 else 2.0
    image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS, reducing_gap=gap)
    return image


def _resize_bgrx(pixels, source, max_side, pool, thumbnail_size):
    # Map the immutable BGRX bytes without a full-size RGB copy. Lanczos treats
    # channels independently, so every task uses the original sampling grid.
    packed = Image.frombuffer("RGBX", source, pixels, "raw", "RGBX", 0, 1)

    def channel(index):
        plane = packed.getchannel(index)
        # Stability and the model must sample the same original pixels, before JPEG rescaling.
        sample = plane.resize(thumbnail_size, Image.Resampling.BOX) if thumbnail_size else None
        return _thumbnail(plane, max_side, streamed=True), sample

    red = pool.submit(channel, 2)
    green = pool.submit(channel, 1)
    blue = channel(0)
    channels, samples = zip(red.result(), green.result(), blue, strict=True)
    thumbnail = Image.merge("RGB", samples).tobytes() if thumbnail_size else None
    return Image.merge("RGB", channels), thumbnail


def encode(image, max_side, frame=None, anchor=None, *, thumbnail_size=None):
    source = image.size
    thumbnail = image.resize(thumbnail_size, Image.Resampling.BOX).tobytes() if thumbnail_size else None
    return _jpeg(_thumbnail(image, max_side, streamed=frame is not None), source, frame, anchor, thumbnail)


def _jpeg(image, source, frame, anchor=None, thumbnail=None):
    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=85, subsampling=0)
    return Screenshot(buffer.getvalue(), image.width, image.height, frame, anchor, source, thumbnail)


def _compact(text: str) -> str:
    # Keep the SDK's own IDs, grid structure, focus, content and diagnostics.
    header, marker, body = text.partition("\nTree: full\n")
    if not marker:
        return text
    body = body.removeprefix("AX: collected; Image: not requested.\n")
    body = body.removeprefix("Foreground view. Content scoped to the viewport. Action discovery skipped.\n")
    return header + "\n" + body


class Desktop:
    """Applications, windows and element numbers belong to the session that supplied them."""

    def __init__(
        self, mode: str, max_side: int, *, app=None, title=None, prefer_diff=False,
        allow_image_fallback=False, on_demand=False, thumbnail_size=None, activate_controls=False, task_pointer=False,
    ):
        self._image_fallback = allow_image_fallback and not app and mode == "hybrid"
        self._full = not prefer_diff
        self._scope = None
        self._name = app
        self.max_side = max_side
        self._thumbnail_size = thumbnail_size
        self._activate_controls = activate_controls
        self._mode = mode
        self._last_input = 0.0
        self._lock = Lock()
        self._front = None
        self._paired_text = None
        self._paired_floor = 0.0
        self._desktop_epoch = None
        self._verified = False
        self._inventory = None
        with ExitStack() as stack:

            def connect():
                return stack.enter_context(Computer(allow_global_input=True, input_mode="foreground"))

            self.writer = connect()
            self.ax = connect() if mode != "image" else None
            task_overlay = task_pointer and not app and sys.platform in {"darwin", "win32"}
            if task_overlay and self.ax is not None:
                # The first AX read starts the indicator. The other input channel
                # may publish actions, but must not start a second idle pointer.
                # pylint: disable=protected-access
                self.ax._controller.transport.pointer_mode = "task"
                self.writer._controller.transport.pointer_mode = "follow"
            self.catalogue = Catalogue(self.writer)
            if app:
                matches = [w for w in self.ax.list_windows(app_name=app).windows if w.title == title]
                if len(matches) != 1:
                    raise ValueError(f"Expected one exact window, found {len(matches)}")
                self._scope = matches[0]
                self.ax.show_window(window=self._scope.window_ref)
            self.screen = None
            if not app and mode != "ax":
                # On demand the desktop stream can warm the Windows input driver
                # during the first UIA read. Continuous sampling retains a separate
                # connection so a refresh never queues behind a long input.
                share = sys.platform == "win32" and on_demand and mode == "hybrid"
                if share:
                    self._desktop_epoch = object()
                self.screen = Screen(
                    self.writer if share else connect(), max_side, thumbnail_size, follow_foreground=mode == "hybrid"
                )
            self._encoder = (
                stack.enter_context(ThreadPoolExecutor(max_workers=1, thread_name_prefix="frame"))
                if self.screen
                else None
            )
            if self.screen:
                stack.callback(self.screen.close)
            self._resources = stack.pop_all()

    def close(self):
        self._resources.close()

    def _observe_inventory(self, windows):
        if self._desktop_epoch is None:
            return
        inventory = tuple((w.app_id, w.window_ref, w.title, is_foreground_window(w)) for w in windows)
        if not inventory or inventory != self._inventory:
            self._inventory = inventory
            self._desktop_epoch = object()

    def _foreground(self):
        def candidates():
            if self._front is not None:
                yield self._front
            for app in self.ax.list_apps():
                if app.is_running and app.visible_window_count != 0 and app.display_name != self._front:
                    yield app.display_name

        for name in candidates():
            try:
                windows = self.ax.list_windows(app_name=name).windows
            except ComputerUseError as error:
                if error.code not in {"element_not_found", "ambiguous_target", "stale_target"}:
                    raise
                continue
            candidates_for_app = [w for w in windows if w.app_is_foreground]
            if candidates_for_app:
                self._front = name
                self._observe_inventory(candidates_for_app)
                active = next((w for w in candidates_for_app if is_foreground_window(w)), None)
                ref = active.window_ref if active and len(candidates_for_app) > 1 else None
                return self.ax.app(candidates_for_app[0].app_id), ref
        self._observe_inventory(())
        caption = self.ax.read(view="image", visual="never").text
        found = re.search(r'^Foreground: ("(?:[^"\\]|\\.)*"); computer\.app\((\d+)\)$', caption, re.MULTILINE)
        if not found:
            raise _MissingTree("No foreground window identified by the SDK")
        self._front = json.loads(found[1])
        return self.ax.app(int(found[2])), None

    def _foreground_tree(self, on_sample):
        with self._lock, display_read_results(lambda _: None):
            app, ref = self._foreground()
            scope = {"window": ref} if ref is not None else {}
            with tree_cache.desktop_observation(self._desktop_epoch, on_sample) as observation:
                capture = app.read(view="tree", full=self._full, visual="never", allow_foreground=False, **scope)
            self._verified = observation is not None and observation.verified
            if _missing_tree(capture.text):
                if self._image_fallback and capture.text.strip():
                    # Preserve the SDK's status report, never the previous
                    # capture's elements. No action or second input is issued.
                    return None, capture, time.time()
                raise _MissingTree("Missing AX tree in SDK observation")
            # A frame confirmed while rendering the live UIA reply is fresh.
            # With multiple batches or no evidence, wait for read return.
            sampled_at = observation.sampled_at if observation is not None else None
            return app, capture, sampled_at or time.time()

    def _read_ax(self, issues, on_sample=None):
        try:
            return self._read_foreground(issues, on_sample)
        except (_MissingTree, ComputerUseError) as exc:
            self._observe_inventory(())
            if not self._image_fallback:
                raise
            if isinstance(exc, ComputerUseError) and (exc.effect != "none" or exc.code not in _IMAGE_FALLBACK_CODES):
                raise
            issues.append(str(exc))
            return None, None, time.time()

    def _read_foreground(self, issues, on_sample):
        try:
            return self._foreground_tree(on_sample)
        except ComputerUseError as exc:
            if exc.code != "stale_target" or exc.effect != "none":
                raise
            # Resolve a vanished foreground window once. Never reissue an input.
            self._front = None
            self._observe_inventory(())
            issues.append(str(exc))
        return self._foreground_tree(on_sample)

    def _window_pair(self, *, pixels_only=False):
        with self._lock, display_read_results(lambda _: None):
            ref = self._scope.window_ref
            app = self.ax.app(self._scope.app_id)
            # A popup can own focus between samples. Only selection and
            # focus_window should raise its parent during observation.
            capture = app.read(
                window=ref, view="image" if pixels_only else "both", full=self._full,
                visual="never", allow_foreground=False,
            )
            if not capture.screenshot:
                raise ValueError("Missing selected-window screenshot")
            anchor = app.point((0, 0), window=ref)
        with Image.open(BytesIO(capture.screenshot)) as image:
            return app, capture, encode(
                image.convert("RGB"), self.max_side, anchor=anchor, thumbnail_size=self._thumbnail_size
            )

    def latest_image(self, floor):
        if self._scope:
            return self._window_pair(pixels_only=True)[2]
        if self.screen is None:
            raise ValueError("This runtime did not request images")
        # A quiet producer can hold the same frame beyond a polling interval.
        # Ask it for a new confirmation before treating the screen as stable.
        if self.screen.display:
            self.screen.follow()
        return self.screen.latest(max(floor, time.time() - 1 / self.screen.FPS))

    def _paired_read(self, floor, issues, *, overlap):
        # On a likely cache hit, encode immediately. Otherwise wait for the
        # live provider reply and overlap its presentation with WGC and JPEG.
        warm = None if overlap or self.screen.stream is not None else self._encoder.submit(self.screen.start)
        pending = self._encoder.submit(self.screen.read, floor) if overlap else None
        sample = None

        def after_sample(observation):
            nonlocal pending, sample
            if pending is None and warm is None:
                sample = observation
                pending = self._encoder.submit(self.screen.read, max(floor, observation.sampled_at))

        try:
            app, capture, ended = self._read_ax(issues, after_sample)
        finally:
            if warm is not None:
                warm.result()
            image = pending.result() if pending is not None else None
        # Another batch or a retry can supersede the first live reply,
        # including within the same tick of the system clock.
        if sample is not None and (sample.sampled_at is None or sample.epoch is not self._desktop_epoch):
            image = None
        return app, capture, ended, image

    def _pair(self, floor, issues):
        # Start the stream alongside the foreground read. Only accept an image
        # confirmed after the new tree or input. Static pixels can be reconfirmed.
        new_input = floor > self._last_input
        if new_input and self._desktop_epoch is not None:
            self._desktop_epoch = object()
        epoch = self._desktop_epoch
        # A known miss always requires another image after the walk. Avoid
        # copying and encoding an entire desktop that we would discard.
        overlap = not new_input and self._paired_text is not None and tree_cache.desktop_candidate(epoch)
        if new_input and epoch is not None:
            # The first reply may require a second live sample. Only encode
            # the one we will deliver, so the check never waits on a JPEG.
            app, capture, ended = self._read_ax(issues)
            image = None
        else:
            app, capture, ended, image = self._paired_read(max(floor, self._paired_floor), issues, overlap=overlap)
        changed = capture is None or capture.text != self._paired_text or self._desktop_epoch is not epoch
        rebuilt = epoch is not None and not self._verified
        barrier = max(floor, ended) if changed or new_input or rebuilt else self._paired_floor
        if new_input and not changed:
            if self._desktop_epoch is not None:
                # The UI may still be painting after dispatch. This check
                # must observe the provider again, even on a quiet window.
                self._desktop_epoch = object()
            epoch = self._desktop_epoch
            next_app, other, checked, image = self._paired_read(barrier, issues, overlap=epoch is None)
            # Equal rendered text doesn't imply equal Windows bindings or
            # geometry. Pair the last live reply with its own confirmed pixels.
            if epoch is not None or other is None or other.text != capture.text:
                app, capture, barrier = next_app, other, max(barrier, checked)
        elif overlap and not self._verified:
            # Rebuilt after a cache miss. Even equal text can have new geometry.
            image = None
        if image is None or image.frame.confirmed_at < barrier:
            image = self.screen.read(barrier)
        self._paired_text, self._paired_floor, self._last_input = capture.text if capture else None, barrier, floor
        return app, capture, image

    def sample(self, owner: object, seq: int, floor: float) -> Observation:
        started = time.perf_counter_ns()
        issues = []
        app = capture = image = None
        if self._scope:
            app, capture, image = self._window_pair()
        elif self._mode == "hybrid":
            try:
                app, capture, image = self._pair(floor, issues)
            except ComputerUseError as exc:
                if exc.effect != "none" or (exc.code, str(exc).split("\n", 1)[0]) not in {
                    ("observation_unavailable", "frame stream ended"),
                    ("execution_failed", "frameStream [native request]: CancellationError()"),
                }:
                    raise
                issues.append(str(exc))
                self.screen.close()
                app, capture, image = self._pair(floor, issues)
        elif self.ax:
            app, capture, _ = self._read_ax(issues)
        else:
            image = self.screen.read(floor)
        if self._scope and _missing_tree(capture.text):
            raise ValueError("Missing AX tree in SDK observation")
        report = ""
        if app is None and capture is not None:
            report, capture = capture.text, None
            issues.append("Missing AX tree in SDK observation")
        with display_read_results(lambda _: None):
            meta = evidence.directory(capture) if capture and self._mode == "hybrid" else {}
        current = evidence.current_window(meta)
        native = current.get("native_window") if current.get("current") else None
        bounds = None
        if image and self.screen and self.screen.display:
            if capture:
                try:
                    with display_read_results(lambda _: None):
                        bounds = evidence.window_bounds(capture, native)
                except (LookupError, ValueError, TypeError, ComputerUseError):
                    pass
            # AX and JPEG were acquired concurrently. A display transition
            # invalidates only the speculative pixels, never the AX bindings.
            if self.screen.follow(bounds):
                image = self.screen.read(max(floor, time.time()))
        tree = capture.text if capture else report
        if self._scope:
            tree = evidence.scoped_tree(tree, meta)
        state = {
            "app": meta.get("application", self._name or self._front or ""),
            "title": current.get("title", ""),
            "tree": tree,
        }
        if capture is None and self._image_fallback:
            state.update(app="", accessibility="unavailable")
        if capture and "reports focus" in tree:
            with self._lock, display_read_results(lambda _: None):
                hint = evidence.selection(capture, app)
            if hint:
                state["文本位置"] = hint
        text = _compact(tree)
        if image:
            state["screen"] = {
                "width": image.width,
                "height": image.height,
                "area": "selected window" if self._scope else "primary display",
                "accessibility": "same window read" if self._scope else (
                    "foreground app, sampled concurrently" if capture else "unavailable"
                ),
            }
            if self.screen and self.screen.display:
                state["screen"].update(
                    area="foreground display",
                    display=self.screen.display["id"],
                    origin=image.frame.origin,
                    scale=image.frame.scale,
                    pixels=image.source,
                    window=bounds,
                )
            text = f"Image {image.width}x{image.height} px (0,0 top left)\n" + text
        return Observation(
            seq,
            started,
            time.perf_counter_ns(),
            text.rstrip("\n"),
            image,
            tuple(issues),
            owner,
            app,
            capture,
            json.dumps(state, ensure_ascii=False),
            evidence.published_windows(tree, meta.get("windows", [])),
            native,
            meta.get("input_state") == "member",
            meta.get("platform"),
        )

    @contextmanager
    def prepare(self, action: Action, frame: Observation):
        """Resolve without dispatching. Keep the original SDK session through its input."""
        with ExitStack() as stack:
            stack.enter_context(display_read_results(lambda _: None))
            if self._scope or action.ref is not None or action.op in {"open", "select"}:
                stack.enter_context(self._lock)
            feedback = {}
            yield self._prepare(action, frame, feedback), feedback

    def _open(self, action, frame):
        if action.window is not None:
            ref = frame.resolve_window(action.window, action.text)
            return partial(self.ax.show_window, window=ref)
        if self._mode == "image":
            return partial(self.writer.app(action.text).read, view="image", visual="never")
        info, window = self.catalogue.resolve(action.text, action.alternate)

        def send():
            result = self.catalogue.activate(info, window, action.alternate or action.text)
            if info and result["status"] in ("verified", "dispatched"):
                # A name can cross SDK connections. An application ID cannot.
                self._front = info.display_name
            return result

        return send

    def _prepare(self, action, frame, feedback):
        writer = self.writer
        op = action.op
        scope = {}
        if self._scope:
            if op in {"open", "list_apps", "list_windows", "drag"}:
                raise ValueError("Outside selected window")
            window = self._scope
            if op == "focus_window":
                return partial(self.ax.show_window, window=window.window_ref)
            windows = self.ax.list_windows(app_name=self._name).windows
            app = frame.resolve_input_app(window, windows)
            if op in {"key", "type", "paste"}:
                writer, scope = app, {"window": window.window_ref}
        if op == "focus_window":
            raise ValueError("focus_window requires a selected window")
        if op in {"list_apps", "list_windows"}:
            return partial(self.catalogue.lookup, op, action.text)
        if op == "open":
            return self._open(action, frame)
        if op in {"type", "paste"}:
            paste = op == "paste" or any(s in action.text for s in ("\r", "\n", "\t", '"', "'", "  ", "--", "..."))
            feedback["text_channel"] = "paste" if paste else "type_text"
            return partial(writer.paste if paste else writer.type_text, action.text, **scope)
        if op == "key":
            fn = writer.type_text if action.text in {"+", "*", "(", ")"} else writer.press_key
            return partial(fn, action.text, **scope)
        if op == "select":
            ref, value = frame.literal_target(action.text)
            element = frame.resolve_element(ref)
            feedback.update(binding="AX element", ref=ref)
            return partial(element.select_text, action.text, expected_value=value, observe=False)
        if action.ref is not None:
            writer = self.ax
            element = frame.resolve_element(action.ref)
            feedback["binding"] = "AX element"
            if op == "replace":
                return partial(element.type_text, action.text, replace=True)
            if frame.image:
                feedback.update(frame.element_feedback(
                    action.ref, implicit_click=op == "click" and not action.button,
                    activate_controls=self._activate_controls,
                ))
                if feedback.get("semantic"):
                    feedback["method"] = "AXPress"
                    return partial(element.perform_action, "AXPress")
                if "pointer_first" in feedback:
                    feedback["method"] = "Element.activate"
                    return partial(element.activate, observe=False, pointer_first=feedback["pointer_first"])
            destination = {"target": element}
        else:
            image = frame.image
            if image is None:
                raise ValueError("No screenshot in this observation. Supply image pixels")
            pixel = action.xy or (image.width // 2, image.height // 2)
            target = image.point(*pixel)
            feedback["image_xy"] = pixel
            if op == "drag":
                return partial(writer.drag, target, image.point(*action.end))
            if image.anchor is not None:
                writer = self.ax
                destination = {"target": image.anchor.at(target)}
            else:
                destination = {"at": target}
        if op == "scroll":
            return partial(writer.scroll, action.direction, pages=action.pages, **destination)
        options = ClickOption(
            button=action.button or ("right" if op == "right_click" else "left"), count=2 if op == "double" else 1
        )
        return partial(writer.click, options, **destination)
