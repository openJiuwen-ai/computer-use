# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Follow the panel's initial foreground window, then only actual SDK window observations."""

import asyncio
from dataclasses import replace
from time import monotonic

from computer_use import ComputerUseError

from .vision import ActionVision, FrameSampler, WindowSource, window_frame


def _identity(pid, number):
    for value in (pid, number):
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            return None
    return pid, number


class FollowingVision(ActionVision):
    """The MCP desktop and the local sampler have separate ID namespaces."""

    def __init__(self, computer, fps, metrics, app, title, *, front_window=None, front_pid=None, front_failure=""):
        self._computer = computer
        self._fps = fps
        self._retired = []
        self._metrics = metrics
        self._target = None
        self._epoch = 0
        self._source = None
        self._fallback = None
        self._initial = None
        self._front_failure = front_failure or "no_foreground_window"
        super().__init__(FrameSampler(self, fps))
        if app and not front_failure:
            native = _identity(front_pid, front_window)
            if native is None and (front_pid is not None or front_window is not None):
                raise ValueError("Incomplete foreground window identity")
            self._source = WindowSource(computer, app, title, foreground=True, native_identity=native, fps=self._fps)
        self._metrics.vision_status("waiting", app)

    async def pin(self, *, capture_initial=False):
        """At mic activation bind only. First speech triggers capture(), which revalidates before and after read."""
        if self._source is None:
            self._metrics.capture_failed("pin", self._front_failure)
            self._metrics.vision_status("unavailable")
            return
        try:
            await self._source.pin()
        except (ComputerUseError, OSError, RuntimeError, ValueError) as error:
            # A known native target may reappear by the time speech starts.
            self._metrics.capture_failed("pin", error)
            self._metrics.vision_status("unavailable")
            if not self._source.window.identified:
                self._source = None
        if self._source is not None and capture_initial:
            # The foreground window can vanish during Harness startup or connection setup.
            # A microphone waiting for speech must never prime a frame.
            self._initial = await self.capture()

    def follow(self, meta, *, reset=False):
        """Only trusted, structured worker metadata can switch the sampler. Never parse prints."""
        self._fallback = None
        if not reset and "observedWindow" not in meta:
            return
        row = None if reset else meta["observedWindow"]
        key = None
        title = ""
        native = None
        if row:
            key = row["appId"], row["windowRef"]
            # Accessibility titles can include a workspace or application suffix.
            # Only the worker can correlate that observation with its own catalogue entry.
            title = row.get("catalogueTitle", row["title"])
            identity = row.get("nativeIdentity")
            if isinstance(identity, dict):
                native = _identity(identity.get("pid"), identity.get("windowId"))
            if not native and "nativeIdentity" in row:
                title = ""
            if meta.get("fallbackPixels"):
                self._fallback = meta["fallbackPixels"], monotonic()
            if key == self._target and self._source is not None and self._source.window.accepts_target(title, native):
                return
        if self._source is not None:
            self._retired.append(self._source)
        self._target = key
        self.discard()
        self._epoch += 1
        self._initial = None
        self.reference = None
        self.final_observed = False
        self._source = None
        identified = native is not None or title.strip()
        if row and row["app"].strip() and identified:
            self._source = WindowSource(self._computer, row["app"], title, native_identity=native, fps=self._fps)
            self._metrics.vision_status("capturing", row["app"])
        elif self._fallback:
            self._metrics.vision_status("capturing", row["app"])
        else:
            self._metrics.vision_status("waiting")

    def current(self, frame):
        return frame.epoch == self._epoch

    async def sample_final(self, *, force=False):
        """Use this receipt's verified pixels once if the independent sampler missed the target."""
        fallback, self._fallback = self._fallback, None
        epoch = self._epoch
        frame = await super().sample_final(force=force)
        if frame is not None or epoch != self._epoch:
            return frame
        if not force and self.reference is not None and self.reference.origin == "live":
            return None
        if not fallback or self._target is None:
            if self.reference is not None and self.reference.origin == "fallback":
                self.reference = None
                self.final_observed = False
                self._metrics.vision_status("unavailable", self._metrics.vision_app)
            return None
        self.reference = None
        self.final_observed = False
        try:
            frame = await asyncio.to_thread(window_frame, *fallback, *self._target, epoch=epoch, origin="fallback")
        except (OSError, ValueError, RuntimeError) as error:
            self._metrics.capture_failed("fallback", error)
            self._metrics.vision_status("unavailable", self._metrics.vision_app)
            return None
        return frame if self.current(frame) else None

    async def _release(self):
        while self._retired:
            await self._retired.pop().close()

    async def close(self):
        if self._source:
            self._retired.append(self._source)
            self._source = None
        self._epoch += 1
        self.reference = self._initial = self._fallback = None
        await self._release()

    async def capture(self, *, final=False):
        await self._release()
        if self._initial is not None:
            initial, self._initial = self._initial, None
            return initial
        source = self._source
        if source is None:
            return None
        epoch = self._epoch
        try:
            frame = await source.capture(final=final)
        except (ComputerUseError, OSError, RuntimeError, ValueError) as error:
            if source is self._source:
                # The first speech sample is the last chance to bind the initial
                # foreground target. Further recovery requires an SDK observation.
                if self._target is None and not source.window.bound:
                    self._source = None
                self._metrics.capture_failed(source.window.stage, error)
                if self.reference is not None and self.reference.origin == "fallback":
                    return None
                self.reference = None
                self.final_observed = False
                self._metrics.vision_status("unavailable", self._metrics.vision_app)
            return None
        if source is not self._source:
            return None
        return replace(frame, epoch=epoch)
