# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Background observation text for one running app. Use the checkout's SDK.

with ObservationFeed(app_name) as feed:
    for snapshot in feed.subscribe():
        agent.observe(snapshot.text)

Driver notifications trigger immediate reads by default. Pass event_delay_ms=80
to restore the previous settling delay. Custom sources own their timing.

References belong to this observer session only. Re-resolve actions in the
acting session. Version numbers identify samples, not guaranteed UI changes.
"""

import logging
from collections.abc import Callable
from contextlib import contextmanager, nullcontext
from contextvars import copy_context
from dataclasses import dataclass
from functools import partial
from threading import Condition, Event, Thread
from time import monotonic, sleep

import computer_use
from computer_use import App, Element
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.observations import independent_reads
from computer_use.interaction.read.acquisition.change_events import window_events
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.delivery import repeat
from computer_use.interaction.read.views import freshness
from computer_use.session.events import internal_read
from computer_use.session.operations import host_cancelled
from computer_use.session.results import display_read_results


@dataclass(frozen=True)
class Snapshot:
    version: int
    started: float
    finished: float
    text: str
    reason: str
    owner: str = ""
    window: tuple = ()
    events: tuple = ()


@dataclass(frozen=True)
class Delivery:
    version: int
    mode: str
    text: str
    base_version: int | None


class DeltaCursor:
    """Use one cursor per feed and model context. Acknowledge only retained messages."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.previous = None
        self.pending = None
        self.confirmed_at = 0.0

    def prepare(self, sample: Snapshot) -> Delivery:
        previous = self.previous
        if previous and sample.version <= previous.version:
            raise ValueError("Expected a newer snapshot")
        mode, text = "full", sample.text
        if sample.reason == "subtree":
            mode = "subtree"
        elif previous and (previous.owner, previous.window) == (sample.owner, sample.window):
            mode, text = repeat.from_baseline(previous.text, text, age=monotonic() - self.confirmed_at)
        base = previous.version if previous and mode not in ("full", "subtree") else None
        payload = Delivery(sample.version, mode, text, base)
        self.pending = payload, sample
        return payload

    def acknowledge(self, payload: Delivery):
        if self.pending is None or self.pending[0] is not payload:
            raise ValueError("Delivery is no longer pending")
        self.previous = None if payload.mode == "subtree" else self.pending[1]
        self.confirmed_at = monotonic()
        self.pending = None


class ObservationFeed:
    def __init__(self, name, *, refresh=5.0, source=None, event_delay_ms=0, window_provider=None):
        if not 0 < refresh < float("inf"):
            raise ValueError("refresh must be positive and finite")
        self.name = name
        self.refresh = refresh
        if not 0 <= event_delay_ms < float("inf"):
            raise ValueError("event_delay_ms must be nonnegative and finite")
        if source is not None and window_provider is not None:
            raise ValueError("A custom source manages its own window selection")
        self._source = source or partial(_samples, event_delay_ms=event_delay_ms, window_provider=window_provider)
        self._stop = Event()
        self._condition = Condition()
        self._latest = None
        self._error = None
        self._closed = False
        self._thread = None

    @classmethod
    def regions(cls, name, *, refresh=5.0):
        """Emit a full baseline, scoped changes and periodic full recovery snapshots."""
        return cls(name, refresh=refresh, source=_region_samples)

    def __enter__(self):
        if self._thread is not None or self._closed:
            raise RuntimeError("Cannot restart an observation feed")
        self._thread = Thread(target=copy_context().run, args=(self._run,), name="ObservationFeed", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_):
        self.close()

    def close(self, timeout=35):
        self._stop.set()
        with self._condition:
            self._closed = True
            self._condition.notify_all()
        if self._thread is not None and self._thread.ident is not None:
            self._thread.join(timeout)
            if self._thread.is_alive():
                raise TimeoutError("observation read still in flight")

    def _run(self):
        try:
            for version, sample in enumerate(self._source(self.name, self._stop, self.refresh), 1):
                with self._condition:
                    if self._closed:
                        break
                    self._latest = Snapshot(version, *sample)
                    self._condition.notify_all()
        except Exception as error:
            logging.getLogger(__name__).debug("observation producer terminated", exc_info=True)
            with self._condition:
                self._error = error
        finally:
            with self._condition:
                self._closed = True
                self._condition.notify_all()

    def latest(self, *, max_age=None):
        with self._condition:
            if self._error:
                raise RuntimeError("Observation feed failed") from self._error
            item = self._latest
            if self._closed or item is None:
                return None
            if max_age is not None and monotonic() - item.started > max_age:
                return None
            return item

    def wait(self, after=0, timeout=None):
        with self._condition:
            ready = self._condition.wait_for(
                lambda: self._closed or (self._latest is not None and self._latest.version > after), timeout
            )
            if not ready:
                raise TimeoutError("No new observation sample")
            return self.latest()

    def wait_for(self, predicate, *, after=0, timeout=None):
        """Use one deadline even when unrelated notifications keep arriving."""
        deadline = None if timeout is None else monotonic() + timeout
        while True:
            left = None if deadline is None else deadline - monotonic()
            if left is not None and left <= 0:
                raise TimeoutError("observation condition not observed")
            item = self.wait(after, left)
            if item is None or predicate(item):
                return item
            after = item.version

    def subscribe(self, after=0):
        while True:
            item = self.wait(after)
            if item is None:
                return
            after = item.version
            yield item


def _samples(name, stop, refresh, *, event_delay_ms, window_provider):
    scope = window_provider(name) if window_provider is not None else nullcontext()
    with scope as current:
        yield from native_samples(name, stop, refresh, current, event_delay_ms=event_delay_ms)


class ObservedApp(App):
    """Bind notification waits to the same session as this app's reads."""

    def supports_events(self):
        return "nativeAppChangeEvents" in self._controller.port.capabilities

    def window_generation(self, baseline):
        return baseline if self.supports_read_events() else None

    def sample_generation(self):
        if not self.supports_events():
            return None
        controller = self._controller
        running = self._executor.call(lambda: controller.state(self).running)
        if running is None:
            return None
        query = partial(controller.reader.directory.surfaces, running.application)
        return self._executor.run(query).get("appChange")

    def wait_for_change(self, stamp, delay_ms):
        wait = partial(freshness.await_changes, self._controller, stamp, delay_ms=delay_ms)
        return self._executor.run(wait)


@dataclass(frozen=True)
class RefreshPolicy:
    refresh: float
    event_delay_ms: float
    current: Callable[[], tuple] | None

    def wait(self, app, stamp, stop, window):
        deadline = monotonic() + self.refresh
        next_probe = monotonic() + 0.2
        while not stop.is_set():
            left = deadline - monotonic()
            if left <= 0:
                break
            if self.current and monotonic() >= next_probe:
                if self.current() != window:
                    return "window", ()
                next_probe = monotonic() + 0.2
            if not stamp or not stamp.get("token") or stamp.get("available") is False:
                stop.wait(min(left, 0.2) if self.current else left)
                continue
            delay = max(1, min(300, int(left * 1000)))
            verdict = app.wait_for_change(stamp, delay)
            if verdict.reason in ("unavailable", "insufficient_allowance"):
                stamp = None
            elif verdict.changed:
                if self.event_delay_ms:
                    stop.wait(self.event_delay_ms / 1000)
                return verdict.reason, tuple(getattr(verdict, "events", ()))
        return "periodic", ()


def read_tree(app, stamp, *, full=True):
    with window_events() as baseline:
        result = app.read(view="tree", full=full)
        text = None if isinstance(result, freshness.UnchangedObservation) else str(result)
    if not stamp and baseline:
        stamp = app.window_generation(baseline)
    return text, stamp


def _switch_window(target, window, app):
    if target[:2] != window[:2]:
        app = None
    return app, "window" if window else "initial"


def native_samples(name, stop, refresh, current=None, *, event_delay_ms=0):
    with (
        independent_reads(),
        internal_read(),
        computer_use.Computer(allow_global_input=False) as computer,
        display_read_results(lambda result: None),
    ):
        policy = RefreshPolicy(refresh, event_delay_ms, current)
        window = ()
        app = None
        events = ()
        reason = "initial"
        while not stop.is_set():
            if current:
                target = current()
                if not target:
                    if window:
                        window, app = (), None
                        yield monotonic(), monotonic(), "", "no_window", name, (), ()
                    stop.wait(0.2)
                    continue
                if target != window:
                    app, reason = _switch_window(target, window, app)
                    events = ()
                    window = target
            owner = window[0] if window else name
            if app is None:
                app = computer.app(owner, app_class=ObservedApp)
            # Anchor before collection so a notification during a read triggers a follow-up.
            stamp = app.sample_generation() if reason != "initial" else None
            started = monotonic()
            text, stamp = read_tree(app, stamp, full=reason not in ("baseline", "event"))
            if text is None:
                reason, events = policy.wait(app, stamp, stop, window)
                continue
            if current and current() != window:
                continue
            yield started, monotonic(), text, reason, owner, window, events
            events = ()
            if reason == "initial" and app.supports_events():
                reason = "baseline"
                continue
            reason, events = policy.wait(app, stamp, stop, window)


def _read_source(app, match, deadline):
    """Use only an existing reference. Event identity never grants action authority."""
    if not match or host_cancelled() or monotonic() >= deadline:
        return None
    ref, binding = match
    try:
        with internal_read(), display_read_results(lambda result: None), tree_cache.forced():
            element = app.element(int(ref))
            if not element.matches_binding(binding):
                return None
            budget = min(1000, int((deadline - monotonic()) * 1000))
            if budget > 0:
                return element.read(timeout_ms=budget)
    except ComputerUseError as error:
        if error.code not in ("stale_target", "observation_incomplete", "unsupported_operation"):
            raise
    return None


class ScriptObserver:
    """Serialize event waits, tree reads and actions on one application session."""

    def __init__(self, app, refresh, wait_change):
        if not 0 < refresh < float("inf"):
            raise ValueError("Expected a finite positive refresh interval")
        self._app = app
        self._refresh = refresh
        self._wait_change = wait_change
        self._active = True
        self._cold_retry = True

    def close(self):
        self._active = False

    def wait_for_event(self, stamp, deadline, stop=None):
        """Return the event hint or None for a periodic forced refresh."""
        limit = min(deadline, monotonic() + self._refresh)
        available = freshness.valid_baseline(stamp)
        # Give a cold asynchronous UIA registration one early retry.
        # An unsupported provider must not turn this into a 10 Hz window poll.
        if available:
            self._cold_retry = True
        elif self._cold_retry and isinstance(self._app, App):
            self._cold_retry = False
            if self._app.supports_read_events():
                limit = min(limit, monotonic() + 0.1)
        while monotonic() < limit and (stop is None or not stop.is_set()):
            if host_cancelled():
                raise InterruptedError("Observation wait cancelled")
            remaining = max(0, limit - monotonic())
            if not available:
                sleep(min(0.2, remaining))
                continue
            verdict = self._wait_change(stamp, max(1, min(300, int(remaining * 1000))))
            if verdict.reason in ("unavailable", "insufficient_allowance"):
                available = False
            elif verdict.changed:
                return verdict
        return None

    def _wait_element(self, element, text, deadline):
        """Keep the original binding even when another control has the same label."""
        if not isinstance(element, Element) or not element.belongs_to(self._app):
            raise ValueError("Expected an element bound to this App")
        while monotonic() < deadline:
            if host_cancelled():
                raise InterruptedError("Observation wait cancelled")
            # Element.read bounds native waits to 30s and may return the last
            # sample on timeout. A sample alone does not establish a match.
            budget = max(1, int(1000 * min(30, deadline - monotonic())))
            with window_events(), internal_read(), display_read_results(lambda result: None):
                result = element.read(until_text=text, timeout_ms=budget)
            if host_cancelled():
                raise InterruptedError("Observation wait cancelled")
            if monotonic() <= deadline and text in result.text:
                return result
            if budget < 30000:
                break
        raise TimeoutError("Expected text was not confirmed in the bound element")

    def wait_until(self, text: str, *, timeout: float = 10, element: Element | None = None):
        """Wait for literal text in the app or in a previously bound element's subtree."""
        if not self._active:
            raise RuntimeError("Observation context has ended")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Expected nonempty text")
        if not 0 < timeout < float("inf"):
            raise ValueError("Expected a finite positive timeout")
        deadline = monotonic() + timeout
        if element is not None:
            return self._wait_element(element, text, deadline)
        return self._wait_app(text, deadline)

    def _wait_app(self, text, deadline):
        recover = False
        while monotonic() < deadline:
            if host_cancelled():
                raise InterruptedError("Observation wait cancelled")
            # full requests complete text, still allowing the native tree cache.
            with (
                window_events() as stamp,
                tree_cache.forced() if recover else nullcontext(),
                internal_read(),
                display_read_results(lambda result: None),
            ):
                observation = self._app.read(view="tree", full=True)
            if monotonic() <= deadline and text in observation.text:
                return observation
            verdict = self.wait_for_event(stamp, deadline)
            match = stamp.resolve(verdict) if verdict else None
            local = _read_source(self._app, match, deadline)
            if local is not None and monotonic() <= deadline and text in local.text:
                return local
            recover = verdict is None or bool(verdict.events)
        raise TimeoutError("Expected text was not confirmed before the deadline")

    def changed_regions(self, stamp, name, stop, deadline):
        """Continue from the exact event epoch, including events during the local read."""
        while not stop.is_set() and monotonic() < deadline:
            verdict = self.wait_for_event(stamp, deadline, stop)
            if verdict is None or stop.is_set():
                return "periodic"
            match = stamp.resolve(verdict)
            if not match or not verdict.token or verdict.token == stamp["token"]:
                return "recovery"
            started = monotonic()
            result = _read_source(self._app, match, deadline)
            if result is None:
                return "recovery"
            stamp["token"] = verdict.token
            yield started, monotonic(), result.text, "subtree", name, (), verdict.events
        return "periodic"


@contextmanager
def observe_app(app, refresh, wait_change):
    """No independent driver or concurrent SDK calls during a script wait."""
    observer = ScriptObserver(app, refresh, wait_change)
    try:
        yield observer
    finally:
        observer.close()


def _region_samples(name, stop, refresh):
    with (
        independent_reads(),
        internal_read(),
        computer_use.Computer(allow_global_input=False) as computer,
        display_read_results(lambda result: None),
    ):
        app = computer.app(name, app_class=ObservedApp)
        observer = ScriptObserver(app, refresh, app.wait_for_change)
        reason = "initial"
        while not stop.is_set():
            started = monotonic()
            with window_events() as stamp, tree_cache.forced():
                full = app.read(view="tree", full=True)
            yield started, monotonic(), full.text, reason, name
            reason = yield from observer.changed_regions(stamp, name, stop, monotonic() + refresh)
