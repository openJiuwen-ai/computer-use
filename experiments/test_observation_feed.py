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

import asyncio
from contextlib import nullcontext
from threading import Event
from time import monotonic
from types import SimpleNamespace

import computer_use
import pytest
from computer_use.interaction.read.acquisition.change_events import remember_window
from computer_use.interaction.read.views import freshness
from computer_use.native.contracts import Binding
from observation_feed import ObservationFeed, ObservedApp, RefreshPolicy, native_samples


def test_slow_subscriber_skips_old_samples():
    advance = Event()

    def source(name, stop, refresh):
        yield monotonic(), monotonic(), "first", "initial"
        advance.wait(2)
        for i in range(100):
            yield monotonic(), monotonic(), str(i), "event"
        stop.wait(2)

    with ObservationFeed("test", source=source) as feed:
        slow = feed.subscribe()
        assert next(slow).text == "first"
        assert feed.wait(timeout=1).version == 1
        with pytest.raises(TimeoutError):
            feed.wait(1, 0.01)
        advance.set()
        assert feed.wait(100, 1).text == "99"
        assert next(slow).version == 101
        assert feed.latest(max_age=0) is None
    assert feed.latest() is None
    assert list(slow) == []


def test_failure_reaches_agent():
    def source(*args):
        raise ValueError("driver failure")

    with ObservationFeed("test", source=source) as feed:
        with pytest.raises(RuntimeError) as exc:
            feed.wait(timeout=1)
        assert isinstance(exc.value.__cause__, ValueError)


def test_stop_wakes_source():
    done = Event()

    def source(name, stop, refresh):
        yield monotonic(), monotonic(), "tree", "initial"
        stop.wait()
        done.set()

    with ObservationFeed("test", source=source) as feed:
        assert feed.wait(timeout=1).text == "tree"
    assert done.is_set()


@pytest.mark.parametrize("options,expected", [({}, []), ({"event_delay_ms": 80}, [0.08])])
def test_event_then_idle_refresh(monkeypatch, options, expected):

    async def surfaces(application):
        return {"appChange": {"token": "v1"}}

    async def changed(controller, stamp, delay_ms):
        assert stamp["token"] == "v1"
        return SimpleNamespace(reason="event", changed=True)

    registered = []
    executor = SimpleNamespace(call=lambda fn: fn(), run=lambda fn: asyncio.run(fn()))
    state = SimpleNamespace(running=None)
    controller = SimpleNamespace(
        _executor=executor,
        port=SimpleNamespace(capabilities={"nativeAppChangeEvents"}),
        register=lambda app, scope: registered.append(app),
        state=lambda app: state,
        reader=SimpleNamespace(directory=SimpleNamespace(surfaces=surfaces)),
    )

    class FakeApp(ObservedApp):
        def read(self, **kwargs):
            return "tree"

    app = FakeApp(controller, {"selector": "test"}, _internal=True)
    assert registered == [app]
    state.running = SimpleNamespace(application="test")

    monkeypatch.setattr(
        computer_use, "Computer", lambda **kw: nullcontext(SimpleNamespace(app=lambda name, app_class: app))
    )
    monkeypatch.setattr(freshness, "await_changes", changed)
    stop = Event()
    waits = []
    with monkeypatch.context() as patch:
        patch.setattr(stop, "wait", waits.append)
        stream = native_samples("test", stop, 0.01, **options)
        assert [next(stream)[3] for _ in range(3)] == ["initial", "baseline", "event"]
        assert waits == expected
    state.running = None
    assert next(stream)[3] == "event"
    assert next(stream)[3] == "periodic"

    def denied_read(**kwargs):
        raise PermissionError("Access denied by driver")

    monkeypatch.setattr(app, "read", denied_read)
    with pytest.raises(PermissionError):
        next(stream)


def test_deadline_independent_of_periodic_read():
    def source(name, stop, refresh):
        yield monotonic(), monotonic(), "pending", "initial"
        stop.wait()

    with ObservationFeed("test", source=source) as feed:
        feed.wait(timeout=1)
        start = monotonic()
        with pytest.raises(TimeoutError):
            feed.wait_for(lambda item: item.text == "done", timeout=0.03)
        assert monotonic() - start < 0.5


def test_owner_change_during_read_discards_old_result(monkeypatch):

    primary = ("Example", 11, 21, 700, 400)
    helper = ("Renderer", 12, 22, 900, 600)
    target = [primary]
    calls = []

    def bind(name, *, app_class):
        assert app_class is ObservedApp

        def read(**kwargs):
            calls.append(name)
            target[0] = helper
            return name

        return SimpleNamespace(sample_generation=lambda: None, supports_events=lambda: False, read=read)

    monkeypatch.setattr(computer_use, "Computer", lambda **kw: nullcontext(SimpleNamespace(app=bind)))
    stream = native_samples("Example", Event(), 5, lambda: target[0])
    first = next(stream)
    assert calls == ["Example", "Renderer"]
    assert first[2:6] == ("Renderer", "window", "Renderer", helper)
    target[0] = ()
    assert next(stream)[2:4] == ("", "no_window")
    stream.close()


@pytest.mark.parametrize("delay", [-1, float("nan"), float("inf")])
def test_reject_invalid_event_delay(delay):
    with pytest.raises(ValueError, match="event_delay_ms"):
        ObservationFeed("test", event_delay_ms=delay)


@pytest.mark.parametrize("capabilities", [set(), {"nativeDirectory"}, {"otherDriverFeature"}])
def test_polling_needs_no_directory_or_notification_api(monkeypatch, capabilities):

    controller = SimpleNamespace(
        port=SimpleNamespace(capabilities=capabilities),
        state=lambda app: SimpleNamespace(running=None),
        register=lambda app, scope: None,
        _executor=SimpleNamespace(),
    )

    class PollingApp(ObservedApp):
        def read(self, *, view, full):
            assert view == "tree" and full
            return "observed"

    def bind(name, *, app_class):
        assert app_class is ObservedApp
        return PollingApp(controller, {"selector": name}, _internal=True)

    monkeypatch.setattr(computer_use, "Computer", lambda **kw: nullcontext(SimpleNamespace(app=bind)))
    with ObservationFeed("Example", refresh=0.03) as feed:
        item = feed.wait_for(lambda sample: sample.reason == "periodic", timeout=2)
        assert item.text == "observed"
        assert item.owner == "Example"
        assert not item.events


def test_reject_conflicting_providers():
    with pytest.raises(ValueError, match="custom source"):
        ObservationFeed("Example", source=object(), window_provider=object())


def test_window_event_during_read_triggers_immediate_refresh(monkeypatch):
    target = Binding("session", "instance", "window", "surface", "node")
    waits = []

    async def change(operation, binding, after, delay, remaining):
        waits.append((operation, binding, after))
        return {"reason": "event", "events": ["text"]}

    def operation(binding, remaining):
        return nullcontext(SimpleNamespace(target=binding, token="read", remaining=remaining))

    calls = SimpleNamespace(operation=operation, claim=lambda ms: nullcontext(lambda: ms))
    port = SimpleNamespace(capabilities={"nativeReadEvents"}, calls=calls, wait_for_change=change)
    controller = SimpleNamespace(
        state=lambda app: SimpleNamespace(running=None),
        port=port,
        register=lambda app, scope: None,
        _executor=SimpleNamespace(run=lambda fn: asyncio.run(fn())),
    )

    class WindowApp(ObservedApp):
        def read(self, **kwargs):
            for token in ("before", "after"):
                remember_window(target, SimpleNamespace(session="session", surface="surface", change_token=token))
            return "tree"

    app = WindowApp(controller, {"selector": "test"}, _internal=True)
    monkeypatch.setattr(
        computer_use, "Computer", lambda **kw: nullcontext(SimpleNamespace(app=lambda name, app_class: app))
    )
    samples = native_samples("test", Event(), 0.2)
    assert next(samples)[3] == "initial"
    assert next(samples)[3:] == ("event", "test", (), ("text",))
    assert waits == [("read", target, "before")]
    samples.close()


def test_insufficient_budget_parks_until_periodic_refresh():
    calls = []

    def wait(stamp, delay):
        calls.append(delay)
        return freshness.Freshness(changed=True, reason="insufficient_allowance")

    policy = RefreshPolicy(0.03, 0, None)
    result = policy.wait(SimpleNamespace(wait_for_change=wait), {"token": "t"}, Event(), ())
    assert result == ("periodic", ())
    assert len(calls) == 1


def test_immediate_event_skips_redundant_window_probe():
    def current():
        pytest.fail("Already checked the window before publishing the snapshot")

    app = SimpleNamespace(wait_for_change=lambda stamp, delay: freshness.Freshness(True, "event"))
    assert RefreshPolicy(1, 0, current).wait(app, {"token": "t"}, Event(), ()) == ("event", ())
