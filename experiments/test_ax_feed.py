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

from threading import Event
from time import monotonic

import pytest
from ax_feed import AXFeed, ObservedApp


def test_slow_subscriber_skips_old_samples():
    advance = Event()

    def source(name, stop, refresh):
        yield monotonic(), monotonic(), "first", "initial"
        advance.wait(2)
        for i in range(100):
            yield monotonic(), monotonic(), str(i), "event"
        stop.wait(2)

    with AXFeed("test", source=source) as feed:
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

    with AXFeed("test", source=source) as feed:
        with pytest.raises(RuntimeError) as exc:
            feed.wait(timeout=1)
        assert isinstance(exc.value.__cause__, ValueError)


def test_stop_wakes_source():
    done = Event()

    def source(name, stop, refresh):
        yield monotonic(), monotonic(), "tree", "initial"
        stop.wait()
        done.set()

    with AXFeed("test", source=source) as feed:
        assert feed.wait(timeout=1).text == "tree"
    assert done.is_set()


@pytest.mark.parametrize("options,expected", [({}, []), ({"event_delay_ms": 80}, [0.08])])
def test_event_then_idle_refresh(monkeypatch, options, expected):
    import asyncio
    from types import SimpleNamespace as NS

    import computer_use
    from ax_feed import native_samples
    from computer_use.interaction.read.views import freshness

    async def surfaces(application):
        return {"appChange": {"token": "v1"}}

    async def changed(controller, stamp, delay_ms):
        assert stamp["token"] == "v1"
        return NS(reason="event", changed=True)

    registered = []
    executor = NS(call=lambda fn: fn(), run=lambda fn: asyncio.run(fn()))
    state = NS(running=None)
    controller = NS(
        _executor=executor,
        register=lambda app, scope: registered.append(app),
        state=lambda app: state,
        reader=NS(directory=NS(surfaces=surfaces)),
    )

    class FakeApp(ObservedApp):
        def read(self, **kwargs):
            return "tree"

    app = FakeApp(controller, {"selector": "test"}, _internal=True)
    assert registered == [app]
    state.running = NS(application="test")
    from contextlib import nullcontext

    monkeypatch.setattr(computer_use, "Computer", lambda **kw: nullcontext(NS(app=lambda name, app_class: app)))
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
        return "Directory partial: accessibility permission unavailable"

    monkeypatch.setattr(app, "read", denied_read)
    with pytest.raises(PermissionError):
        next(stream)


def test_deadline_independent_of_periodic_read():
    def source(name, stop, refresh):
        yield monotonic(), monotonic(), "pending", "initial"
        stop.wait()

    with AXFeed("test", source=source) as feed:
        feed.wait(timeout=1)
        start = monotonic()
        with pytest.raises(TimeoutError):
            feed.wait_for(lambda item: item.text == "done", timeout=0.03)
        assert monotonic() - start < 0.5


def test_owner_change_during_read_discards_old_result(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace as NS

    import computer_use
    from ax_feed import native_samples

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

        return NS(sample_generation=lambda: None, read=read)

    monkeypatch.setattr(computer_use, "Computer", lambda **kw: nullcontext(NS(app=bind)))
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
        AXFeed("test", event_delay_ms=delay)
