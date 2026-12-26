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
from contextvars import ContextVar
from threading import Event
from time import monotonic
from types import SimpleNamespace

import computer_use
import pytest
from computer_use.client import observation_feed as sdk_feed
from computer_use.interaction.read.acquisition.change_events import (
    element_baseline,
    index_source,
    remember_application,
    remember_window,
    window_events,
)
from computer_use.interaction.read.views import freshness
from computer_use.native.contracts import Binding
from observation_feed import (
    DeltaCursor,
    ObservationFeed,
    ObservedApp,
    RefreshPolicy,
    Snapshot,
    native_samples,
    read_tree,
)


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


def sample_tree(version, *, owner="Demo", changes=()):
    lines = [f"{index} button Item {index}" for index in range(30)]
    for index in changes:
        lines[index] += " selected"
    return Snapshot(version, 0, 1, "Window Demo\n" + "\n".join(lines), "event", owner)


def test_delta_uses_only_acknowledged_snapshot(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_PATCH", "1")
    cursor = DeltaCursor()
    first = cursor.prepare(sample_tree(1))
    assert first.mode == "full"
    cursor.acknowledge(first)
    failed = cursor.prepare(sample_tree(2, changes=(1,)))
    current = sample_tree(5, changes=(1, 2))
    update = cursor.prepare(current)
    assert (update.mode, update.base_version) == ("patch", 1)
    assert "~ 1 button" in update.text and "~ 2 button" in update.text
    assert DeltaCursor().prepare(current).mode == "full"
    with pytest.raises(ValueError, match="pending"):
        cursor.acknowledge(failed)
    cursor.acknowledge(update)
    assert cursor.prepare(sample_tree(6, changes=(1, 2))).mode == "unchanged"
    cursor.reset()
    assert cursor.prepare(current).mode == "full"


def test_delta_respects_sdk_fallbacks(monkeypatch):
    cursor = DeltaCursor()
    cursor.acknowledge(cursor.prepare(sample_tree(1)))
    assert cursor.prepare(sample_tree(2, owner="Other")).mode == "full"
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_PATCH", "1")
    assert cursor.prepare(sample_tree(3, changes=range(12))).mode == "patch"
    assert cursor.prepare(sample_tree(4, changes=range(13))).mode == "full"
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_PATCH", "0")
    assert cursor.prepare(sample_tree(4, changes=(1,))).mode == "full"
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_GATE", "0")
    assert cursor.prepare(sample_tree(5)).mode == "full"


def test_replay_summary_is_not_a_snapshot():
    app = SimpleNamespace(read=lambda **kwargs: freshness.UnchangedObservation("summary"))
    stamp = {"token": "inc:1"}
    assert read_tree(app, stamp, full=False) == (None, stamp)


def test_feed_inherits_execution_context():
    run = ContextVar("test_run", default=None)

    def source(name, stop, refresh):
        yield monotonic(), monotonic(), run.get(), "initial"
        stop.wait(2)

    token = run.set("current script")
    try:
        with ObservationFeed("test", source=source) as feed:
            assert feed.wait(timeout=1).text == "current script"
    finally:
        run.reset(token)


def test_script_returns_the_matching_read_without_recollecting():
    ready = SimpleNamespace(text="ready")
    results = iter([SimpleNamespace(text="loading"), ready])
    stamp = {"session": "s", "application": "a", "incarnation": "inc", "token": "inc:1"}
    waits = []

    def read(**kwargs):
        assert kwargs == {"view": "tree", "full": True}
        assert not sdk_feed.tree_cache.forced_generation()
        remember_application(stamp)
        return next(results)

    def wait(baseline, delay):
        assert baseline == stamp
        waits.append(delay)
        return freshness.Freshness(len(waits) == 2, "timeout" if len(waits) == 1 else "event")

    with sdk_feed.observe_app(SimpleNamespace(read=read), 5, wait) as observer:
        assert observer.wait_until("ready", timeout=1) is ready
    assert len(waits) == 2
    with pytest.raises(RuntimeError, match="ended"):
        observer.wait_until("ready")


def test_script_wait_timeout_and_cancellation(monkeypatch):
    app = SimpleNamespace(read=lambda **kw: SimpleNamespace(text="loading"))
    with sdk_feed.observe_app(app, 1, None) as observer:
        with pytest.raises(ValueError):
            observer.wait_until(" ")
        monkeypatch.setattr(sdk_feed, "host_cancelled", lambda: True)
        with pytest.raises(InterruptedError):
            observer.wait_until("ready")
        monkeypatch.setattr(sdk_feed, "host_cancelled", lambda: False)
        with pytest.raises(TimeoutError):
            observer.wait_until("ready", timeout=0.01)


def test_script_periodic_fallback_forces_a_fresh_read():
    flags = []

    def read(**kwargs):
        flags.append(sdk_feed.tree_cache.forced_generation())
        return SimpleNamespace(text="ready" if flags[-1] else "loading")

    with sdk_feed.observe_app(SimpleNamespace(read=read), 0.01, None) as observer:
        assert observer.wait_until("ready", timeout=1).text == "ready"
    assert flags == [False, True]


class BoundElement(computer_use.Element):
    def __init__(self, owner, binding=None):
        super().__init__(SimpleNamespace(_executor=object()), owner, {"binding": binding}, _internal=True)


def test_wait_in_bound_element(monkeypatch):
    app = object()
    element = BoundElement(app)
    seen = []

    def read(self, *, until_text, timeout_ms):
        assert self is element and until_text == "ready"
        assert 0 < timeout_ms <= 1000
        seen.append(self)
        return SimpleNamespace(text="ready")

    monkeypatch.setattr(computer_use.Element, "read", read)
    with sdk_feed.observe_app(app, 1, None) as observer:
        assert observer.wait_until("ready", element=element, timeout=1).text == "ready"
    assert seen == [element]


def test_element_wait_is_scoped_and_fails_closed(monkeypatch):
    app = SimpleNamespace(read=lambda **kwargs: pytest.fail("unexpected window read"))
    element = BoundElement(object())
    with sdk_feed.observe_app(app, 1, None) as observer:
        with pytest.raises(ValueError, match="this App"):
            observer.wait_until("ready", element=element)
        element = BoundElement(app)
        monkeypatch.setattr(element, "read", lambda **kwargs: SimpleNamespace(text="loading"))
        with pytest.raises(TimeoutError):
            observer.wait_until("ready", element=element)
        monkeypatch.setattr(sdk_feed, "host_cancelled", lambda: True)
        with pytest.raises(InterruptedError):
            observer.wait_until("ready", element=element)


def test_bound_wait_uses_application_events_only_for_matching_session():
    running = SimpleNamespace(session="a", application="test")
    target = SimpleNamespace(session="a")
    lease = SimpleNamespace(token="operation", target=target, remaining=lambda: 160)
    calls = SimpleNamespace(claim=nullcontext, operation=lambda *_: nullcontext(lease))
    capabilities = {"nativeAppChangeEvents"}

    async def sample(operation, scope, application, remaining):
        assert (operation, scope, application, remaining) == ("operation", target, "test", 160)
        return {"token": "sample"}

    controller = SimpleNamespace(
        transport=SimpleNamespace(capabilities=capabilities),
        state=lambda _: SimpleNamespace(running=running),
        port=SimpleNamespace(calls=calls, app_changes=sample),
    )

    def baseline():
        return asyncio.run(element_baseline(controller, None, target, 200))

    assert not baseline()
    with window_events():
        assert baseline() == {"token": "sample"}
        running.session = "b"
        assert not baseline()
        running.session = "a"
        capabilities.add("nativeReadEvents")
        assert not baseline()


@pytest.mark.parametrize("event", ["text", "property", "AXValueChanged"])
def test_event_routes_to_existing_reference_without_second_window_read(event):
    binding = Binding("s", "app", "root", "surface", "node")
    reads = []
    local = SimpleNamespace(text="ready")

    def read(**kwargs):
        reads.append(kwargs)
        index_source("7", binding)
        if event.startswith("AX"):
            remember_application({"session": "s", "application": "app", "incarnation": "inc", "token": "inc:1"})
        else:
            remember_window(binding, SimpleNamespace(session="s", surface="surface", change_token="t"))
        return SimpleNamespace(text="loading")

    def element(ref):
        assert ref == 7
        return SimpleNamespace(matches_binding=lambda target: target == binding, read=lambda **kwargs: local)

    def wait(stamp, delay):
        return freshness.Freshness(True, "event", (event,), source_node="node")

    with sdk_feed.observe_app(SimpleNamespace(read=read, element=element), 1, wait) as observer:
        assert observer.wait_until("ready", timeout=1) is local
    assert len(reads) == 1


@pytest.mark.parametrize("reason", ["structure", "missing", "wrong_surface", "rebound", "miss", "stale"])
def test_event_falls_back_to_window(reason):
    binding = Binding("s", "a", "r", "w", "node")
    other = Binding("s", "a", "r", "other", "node")
    reads = []

    def read(**kwargs):
        reads.append(sdk_feed.tree_cache.forced_generation())
        index_source("7", other if reason == "wrong_surface" else binding)
        remember_window(binding, SimpleNamespace(session="s", surface="w", change_token="t"))
        return SimpleNamespace(text="ready" if len(reads) > 1 else "loading")

    def element(ref):
        assert reason in ("rebound", "miss", "stale")
        if reason == "stale":
            raise sdk_feed.ComputerUseError(
                {"code": "stale_target", "effect": "none", "target": None, "detail": "retired"}
            )
        return SimpleNamespace(
            matches_binding=lambda target: target == (other if reason == "rebound" else binding),
            read=lambda **kwargs: SimpleNamespace(text="loading"),
        )

    def wait(stamp, delay):
        kind = "structure" if reason == "structure" else "text"
        return freshness.Freshness(True, "event", (kind,), source_node=None if reason == "missing" else "node")

    with sdk_feed.observe_app(SimpleNamespace(read=read, element=element), 1, wait) as observer:
        assert observer.wait_until("ready", timeout=1).text == "ready"
    assert reads == [False, True]


def test_region_stream_continues_from_event_token_and_never_diffs_subtrees():
    binding = Binding("s", "a", "r", "w", "node")
    tokens = []

    def wait(stamp, delay):
        tokens.append(stamp["token"])
        return freshness.Freshness(True, "event", ("property",), token=str(len(tokens)), source_node="node")

    element = SimpleNamespace(
        matches_binding=lambda target: target == binding,
        read=lambda **kwargs: SimpleNamespace(text="changed"),
    )
    with window_events() as stamp:
        index_source("5", binding)
        remember_window(binding, SimpleNamespace(session="s", surface="w", change_token="0"))
    app = SimpleNamespace(element=lambda ref: element)
    with sdk_feed.observe_app(app, 1, wait) as observer:
        stream = observer.changed_regions(stamp, "demo", Event(), monotonic() + 1)
        cursor = DeltaCursor()
        for version in (1, 2):
            sample = Snapshot(version, *next(stream))
            message = cursor.prepare(sample)
            assert message.mode == "subtree" and message.base_version is None
            cursor.acknowledge(message)
            assert cursor.previous is None
    assert tokens == ["0", "1"]


def test_missing_window_token_retries_once_then_returns_to_refresh_interval(monkeypatch):
    app = object.__new__(ObservedApp)
    monkeypatch.setattr(app, "supports_read_events", lambda: True)
    now = [0.0]
    monkeypatch.setattr(sdk_feed, "monotonic", lambda: now[0])
    monkeypatch.setattr(sdk_feed, "sleep", lambda delay: now.__setitem__(0, now[0] + delay))
    with sdk_feed.observe_app(app, 2, None) as observer:
        assert observer.wait_for_event({}, 4) is None
        assert now[0] == pytest.approx(0.1)
        assert observer.wait_for_event({}, 4) is None
        assert now[0] == pytest.approx(2.1)
