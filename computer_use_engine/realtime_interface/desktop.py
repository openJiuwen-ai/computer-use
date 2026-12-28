"""The sole adapter to SDK observations, frame streams and foreground input."""

from __future__ import annotations

import time
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from functools import partial
from io import BytesIO
from threading import Lock

from computer_use import App, ClickOption, Computer, ComputerUseError, Frame
from computer_use import Observation as Capture
from computer_use.session.results import display_read_results
from PIL import Image

from .protocol import Action


@dataclass(frozen=True, slots=True)
class Screenshot:
    jpeg: bytes = field(repr=False)
    width: int
    height: int
    frame: Frame = field(repr=False)  # Metadata only. No retained full-resolution pixel buffer.

    def point(self, x: int, y: int) -> tuple[float, float]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError(f"Pixel ({x}, {y}) outside the {self.width} x {self.height} decision image")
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

    def belongs_to(self, owner: object) -> bool:
        return self._owner is owner

    def resolve_element(self, ref: int):
        """Verify membership locally and resolve the original SDK session's numeric binding."""
        if self._capture is None or self._app is None:
            raise ValueError("No AX tree in this observation. Supply image pixels")
        self._capture.read_details(element=ref, length=1)
        return self._app.element(ref)


class Screen:
    """A native latest-frame ring. A confirmation can advance even on an unchanged display."""

    def __init__(self, computer: Computer, max_side: int):
        self.computer = computer
        self.max_side = max_side
        self.stream = None
        self.previous = None

    def close(self):
        stream, self.stream = self.stream, None
        self.previous = None
        if stream is not None:
            stream.close()

    def start(self):
        if self.stream is None:
            self.stream = self.computer.watch(fps=30)

    def read(self, floor: float) -> Screenshot:
        try:
            self.start()
            frame = self.stream.latest(timeout=2)
            deadline = time.monotonic() + 0.1
            while frame.confirmed_at < floor and time.monotonic() < deadline:
                time.sleep(0.008)
                frame = self.stream.latest(timeout=2)
            if frame.confirmed_at < floor:
                # A backed-up ring can repeatedly return an old slot after an input.
                self.close()
                self.start()
                frame = self.stream.latest(timeout=2)
                if frame.confirmed_at < floor:
                    raise RuntimeError(f"Frame confirmed at {frame.confirmed_at}, required at least {floor}")
        except Exception:
            self.close()
            raise
        metadata = replace(frame, pixels=b"")
        if self.previous is not None and self.previous.frame.frame_id == frame.frame_id:
            return replace(self.previous, frame=metadata)
        image = Image.frombytes("RGB", (frame.width, frame.height), frame.pixels, "raw", "BGRX")
        image.thumbnail((self.max_side, self.max_side), Image.Resampling.LANCZOS, reducing_gap=1.5)
        buffer = BytesIO()
        image.save(buffer, "JPEG", quality=85, subsampling=0)
        self.previous = Screenshot(buffer.getvalue(), image.width, image.height, metadata)
        return self.previous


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

    def __init__(self, mode: str, max_side: int):
        self._lock = Lock()
        self._front = None
        self._paired_text = None
        self._paired_floor = 0.0
        with ExitStack() as stack:

            def connect():
                return stack.enter_context(Computer(allow_global_input=True, input_mode="foreground"))

            self.writer = connect()
            self.ax = connect() if mode != "image" else None
            self.screen = Screen(connect(), max_side) if mode != "ax" else None
            if self.screen:
                stack.callback(self.screen.close)
            self._resources = stack.pop_all()

    def close(self):
        self._resources.close()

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
            for window in windows:
                if window.app_is_foreground:
                    self._front = name
                    return self.ax.app(window.app_id)
        raise RuntimeError("No foreground window identified by the SDK")

    def sample(self, owner: object, seq: int, floor: float) -> Observation:
        started = time.monotonic_ns()
        issues = []
        image = capture = app = None
        text = ""
        if self.ax:
            try:
                with self._lock, display_read_results(lambda _: None):
                    app = self._foreground()
                    capture = app.read(view="tree", full=True, visual="never")
                    text = _compact(capture.text)
            except Exception as error:
                if not self.screen:
                    raise
                issues.append(f"AX: {error}")
                capture = app = None
        if self.screen:
            if text != self._paired_text and text:
                self._paired_floor = time.time()
            self._paired_text = text
            try:
                image = self.screen.read(max(floor, self._paired_floor))
            except Exception as error:
                if capture is None:
                    raise RuntimeError("; ".join([*issues, f"Image: {error}"])) from error
                issues.append(f"Image: {error}")
            if image:
                text = f"Image {image.width}x{image.height} px (0,0 top left)\n" + text
        text = "\n".join([*issues, text.rstrip("\n")])
        return Observation(seq, started, time.monotonic_ns(), text, image, tuple(issues), owner, app, capture)

    @contextmanager
    def prepare(self, action: Action, frame: Observation):
        """Resolve without dispatching. Keep the AX session exclusive through its input."""
        with ExitStack() as stack:
            stack.enter_context(display_read_results(lambda _: None))
            if action.ref is not None or action.op == "open":
                stack.enter_context(self._lock)
            yield self._prepare(action, frame)

    def _prepare(self, action: Action, frame: Observation):
        writer = self.writer
        op = action.op
        if op == "open":
            app = writer.app(action.text)
            return partial(app.read, view="tree" if self.ax else "image", visual="never")
        if op in {"type", "paste"}:
            paste = op == "paste" or any(c in action.text for c in "\r\n\t")
            return partial(writer.paste if paste else writer.type_text, action.text)
        if op == "key":
            return partial(writer.press_key, action.text)

        if action.ref is not None:
            writer = self.ax
            destination = {"target": frame.resolve_element(action.ref)}
        else:
            image = frame.image
            if image is None:
                raise ValueError("No screenshot in this observation. Supply an AX reference")
            target = image.point(*(action.xy or (image.width // 2, image.height // 2)))
            if op == "drag":
                return partial(writer.drag, target, image.point(*action.end))
            destination = {"at": target}
        if op == "scroll":
            return partial(writer.scroll, action.direction, pages=action.pages, **destination)
        options = ClickOption(button="right" if op == "right_click" else "left", count=2 if op == "double" else 1)
        return partial(writer.click, options, **destination)
