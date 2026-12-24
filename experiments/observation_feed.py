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
import sys
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from functools import partial
from threading import Condition, Event, Thread
from time import monotonic

import computer_use
from computer_use import App
from computer_use.interaction.read.acquisition.change_events import window_events
from computer_use.interaction.read.views import freshness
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
        self._thread = Thread(target=self._run, name="ObservationFeed", daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_):
        self.close()

    def close(self, timeout=35):
        self._stop.set()
        with self._condition:
            self._closed = True
            self._condition.notify_all()
        if self._thread.ident is not None:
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
        return baseline if "nativeReadEvents" in self._controller.port.capabilities else None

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


def read_tree(app, stamp):
    with window_events() as baseline:
        text = str(app.read(view="tree", full=True))
    if not stamp and baseline:
        stamp = app.window_generation(baseline)
    return text, stamp


def native_samples(name, stop, refresh, current=None, *, event_delay_ms=0):
    with computer_use.Computer(allow_global_input=False) as computer, display_read_results(lambda result: None):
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
                    reason = "window" if window else "initial"
                    events = ()
                    if target[:2] != window[:2]:
                        app = None
                    window = target
            owner = window[0] if window else name
            if app is None:
                app = computer.app(owner, app_class=ObservedApp)
            # Anchor before collection so a notification during a read triggers a follow-up.
            stamp = app.sample_generation() if reason != "initial" else None
            started = monotonic()
            text, stamp = read_tree(app, stamp)
            if current and current() != window:
                continue
            yield started, monotonic(), text, reason, owner, window, events
            events = ()
            if reason == "initial" and app.supports_events():
                reason = "baseline"
                continue
            reason, events = policy.wait(app, stamp, stop, window)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if len(sys.argv) != 2:
        raise SystemExit("Usage: observation_feed.py APP_NAME")
    with ObservationFeed(sys.argv[1]) as feed:
        for sample in feed.subscribe():
            elapsed = round(1000 * (sample.finished - sample.started))
            logging.getLogger(__name__).info("%d %s %d %d", sample.version, sample.reason, len(sample.text), elapsed)
