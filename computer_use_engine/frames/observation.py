# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Observe a fixed SDK window. A missing stream never authorizes a different target."""

from dataclasses import replace
from io import BytesIO
from time import monotonic_ns

from computer_use.client.watch import host_frame_sampling
from computer_use.errors import ComputerUseError
from computer_use.frames.output import render_image
from computer_use.session.images import single_window_size
from computer_use.session.results import display_read_results
from computer_use.session.window_catalogue import native_window_identity
from PIL import Image


class FrameUnavailable(RuntimeError):
    """A window is temporarily unavailable without evidence of a replacement."""


class WindowObservation:
    """Borrow one Computer. Its application and window references are session-scoped."""

    def __init__(self, computer, app_name: str, title: str, *, foreground=False, native_identity=None):
        if not app_name.strip() or not (title.strip() or foreground or native_identity):
            raise ValueError("Specify an application name and exact window title")
        self._computer = computer
        self._app_name = app_name
        self._title = title
        self._foreground = foreground
        self._native_identity = native_identity
        self._binding: tuple[int, int] | None = None
        self._stream = None
        self._can_watch = True
        self._closed = False
        self.stage = "capture"

    @property
    def identified(self):
        """A trusted native identity can outlive a temporary absence from the catalogue."""
        return self._native_identity is not None

    @property
    def bound(self):
        return self._binding is not None

    def accepts_target(self, title, native_identity):
        """Do not discard a known identity if a later receipt temporarily lacks a title."""
        if native_identity:
            return native_identity == self._native_identity
        return self.identified or self._binding is not None or title == self._title

    def _match_native(self, catalogue):
        def candidates(snapshot):
            return [item for item in snapshot.windows if native_window_identity(item) == self._native_identity]

        matches = candidates(catalogue)
        if not matches:
            # Recheck once within this identity, even if a different window is visible.
            catalogue = self._computer.list_windows(app_name=self._app_name)
            matches = candidates(catalogue)
        if not catalogue.windows:
            raise FrameUnavailable("No visible windows for the selected application")
        if not any(native_window_identity(item) for item in catalogue.windows):
            raise RuntimeError("Native window identity is unavailable")
        if len(matches) != 1:
            raise RuntimeError("The original window disappeared or was replaced during capture")
        binding = matches[0].app_id, matches[0].window_ref
        if self._binding is not None and self._binding != binding:
            raise RuntimeError("The original window disappeared or was replaced during capture")
        self._binding = binding
        return binding

    def _bind_or_check(self) -> tuple[int, int]:
        self.stage = "catalogue"
        catalogue = self._computer.list_windows(app_name=self._app_name)
        if self.identified:
            return self._match_native(catalogue)
        if self._binding is not None and not catalogue.windows and not catalogue.stop_reasons:
            # A visible window can briefly disappear from the SDK catalogue.
            # Recheck metadata once. Never rebind by title or follow a new foreground app.
            catalogue = self._computer.list_windows(app_name=self._app_name)
        if catalogue.stop_reasons:
            raise RuntimeError("Window catalogue incomplete, cannot verify unique target")
        if not catalogue.windows:
            raise FrameUnavailable("No visible windows for the selected application")
        if self._binding is None:
            # Navigation can change the title even before the first capture returns.
            # Pin the SDK identities before reading pixels, independently of delivery.
            if self._foreground and not self._title:
                matches = [item for item in catalogue.windows if item.app_is_foreground]
            else:
                matches = [item for item in catalogue.windows if item.title == self._title]
            if len(matches) != 1:
                raise RuntimeError("Expected exactly one window with the requested title")
            self._binding = matches[0].app_id, matches[0].window_ref
            self._native_identity = native_window_identity(matches[0])
        elif not any((item.app_id, item.window_ref) == self._binding for item in catalogue.windows):
            raise RuntimeError("The original window disappeared or was replaced during capture")
        return self._binding

    def pin(self):
        """Register identity only, without starting capture."""
        with display_read_results(lambda _: None):
            self._bind_or_check()

    def close(self):
        self._closed = True
        self._release_stream()

    def _release_stream(self):
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.close()

    def _latest(self, app, ref, fps, final):
        if self._stream is None:
            watch = getattr(app, "watch", None)
            if not self._can_watch or watch is None or not self.identified:
                return None
            # A final read has a 300 ms deadline. A slow consumer still needs at
            # least one producer tick in that interval after a user action.
            self._stream = watch(window=ref, fps=max(5, fps), require_exact=True)
        mark = self._stream.checkpoint() if final else None
        frame = self._stream.latest(timeout=0.3, confirmed_after=mark)
        if (frame.pid, frame.window_id) != self._native_identity:
            self._release_stream()
            raise RuntimeError("The original window disappeared or was replaced during capture")
        return frame

    def _pixels(self, app, ref, fps, final):
        self.stage = "read"
        try:
            frame = self._latest(app, ref, fps, final)
        except ComputerUseError as error:
            # Do not turn a revoked grant, cancellation or identity change into a new read.
            if error.code not in ("unsupported_operation", "observation_unavailable", "timeout"):
                raise
            if error.code == "unsupported_operation":
                self._can_watch = False
                self._release_stream()
            # A timeout may have crossed a close/reopen. Recheck before reading
            # anything by the old reference, and again after the read below.
            self._bind_or_check()
            self.stage = "read"
            frame = None
        if frame is not None:
            scale = getattr(frame, "scale", None)
            if isinstance(scale, tuple):
                return frame, (round(frame.width / scale[0], 5), round(frame.height / scale[1], 5))
            return frame, None
        with host_frame_sampling():
            result = app.read(view="image", window=ref)
            # Compare and render the same window extent as watch(). Leave the
            # SDK presentation and its click-coordinate mapping untouched.
            image = getattr(result, "source_screenshot", None)
            if not isinstance(image, (bytes, bytearray)):
                image = result.screenshot
        if not image:
            raise FrameUnavailable("The selected window did not provide a screenshot")
        # Keep the PNG identity until rendering has copied its capture facts.
        return image, single_window_size(image)

    def _observe(self, fps, final):
        if self._closed:
            raise RuntimeError("Window observation is closed")
        with display_read_results(lambda _: None):
            binding = self._bind_or_check() if self._stream is None or final else self._binding
            app_id, ref = binding
            read_started_ns = monotonic_ns()
            pixels, extent = self._pixels(self._computer.app(app_id), ref, fps, final)
            if isinstance(pixels, (bytes, bytearray)) or final:
                self._bind_or_check()
        return pixels, read_started_ns, binding, extent

    def current_size(self, *, fps=1):
        """Recheck the pinned instance and geometry without preparing another model image."""
        pixels, _, _, extent = self._observe(fps, True)
        if extent is not None:
            return extent
        if isinstance(pixels, (bytes, bytearray)):
            with Image.open(BytesIO(pixels)) as image:
                return image.size
        return pixels.width, pixels.height

    def read(self, spec, *, fps=1, final=False):
        """Return the image, a monotonic delivery reference in seconds, and the binding.

        The legacy reference falls back to the read start for scheduling. Use
        image.metadata for capture and confirmation evidence.
        """
        pixels, read_started_ns, binding, extent = self._observe(fps, final)
        self.stage = "encode"
        if isinstance(pixels, (bytes, bytearray)):
            output = render_image(pixels, spec)
            facts = replace(output.metadata, read_started_monotonic_ns=read_started_ns)
            output = replace(output, window_size=extent, _metadata=facts)
            reference = (facts.confirmed_monotonic_ns or read_started_ns) / 1_000_000_000
        else:
            output = pixels.render(spec)
            if extent is not None:
                output = replace(output, window_size=extent)
            reference = getattr(pixels, "confirmed_monotonic", None) or read_started_ns / 1_000_000_000
        return output, reference, binding
