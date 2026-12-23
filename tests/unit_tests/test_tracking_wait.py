# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The model gets only the final tree, with the original capture and references."""

import asyncio
from types import SimpleNamespace

import pytest
from computer_use import App
from computer_use.session import events
from computer_use.session.results import display_read_results
from computer_use.visual.tracking import Target, wait_for
from computer_use.visual.tracking import wait as waiting


class _Reader(App):
    _controller = None
    _executor = SimpleNamespace(run=lambda call: asyncio.run(call()))

    def __init__(self, read):
        self._read = read


def _tree(frame, *, enabled, scope="jobs", duplicated=False):
    # Native readers may report an empty candidate rows relation on an ordinary leaf.
    button = {"role": "button", "name": "Preview", "states": {"enabled": enabled}}
    label = {
        "role": "static_text",
        "control_value": {"value": "A12"},
        "relations": {"rows": {"targets": [], "evidence": "candidate"}},
    }
    other = {"role": "group", "children": [dict(label) if duplicated else {"name": "A13"}, dict(button)]}
    nodes = {
        "jobs": {"role": "window", "children": [other, "row"]},
        "row": {"role": "group", "children": [label, button]},
    }
    capture = SimpleNamespace(id=frame, roots=("jobs",), node_view=nodes.get, collection_issues=list)
    snapshot = SimpleNamespace(capture=capture, source_tokens=tuple(nodes))
    part = SimpleNamespace(prepared=SimpleNamespace(snapshot=snapshot), scope=(scope, 1))
    return SimpleNamespace(parts=[part], screenshot=None)


def _exercise(monkeypatch, frames, delivered):
    monkeypatch.setattr(waiting, "observation_document", lambda value: value)
    monkeypatch.setattr(events, "_observation_handler", delivered.append)
    ticks = iter(range(0, 50000, 120))
    monkeypatch.setattr(waiting, "_now_ms", lambda: next(ticks))
    source = iter(frames)

    async def read():
        frame = next(source)
        events.explicit_observation_completed({"state": frame, "view": "window"})
        return frame

    target = Target(labels=("A12",), child=("button", "Preview"))
    return asyncio.run(waiting._observe(read, target, 4500))


def test_wait_for_uses_first_capture_to_start_stability_and_displays_only_the_last(monkeypatch):
    delivered, shown = [], []
    clock = 0
    first, final = _tree("first", enabled=True), _tree("stable", enabled=True)
    source = iter([first, final])

    async def sleep(seconds):
        nonlocal clock
        clock += round(seconds * 1000)

    async def read(**kwargs):
        assert kwargs == {"view": "tree", "full": True, "window": 7}
        frame = next(source)
        events.explicit_observation_completed({"state": frame, "view": "window"})
        return frame

    monkeypatch.setattr(waiting, "asyncio", SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(waiting, "_now_ms", lambda: clock)
    monkeypatch.setattr(waiting, "observation_document", lambda value: value)
    monkeypatch.setattr(events, "_observation_handler", delivered.append)

    class WrappedReader(App):
        pass

    app = WrappedReader.from_app(_Reader(read))
    with display_read_results(shown.append):
        result = wait_for(app, labels=["A12"], button="Preview", window=7, timeout=0.25)
    assert result is final and shown == [final]
    assert [event["observation"]["state"] for event in delivered] == [final]


def test_first_capture_ambiguity_hands_off_without_polling_or_publication(monkeypatch):
    delivered = []
    with pytest.raises(ValueError, match="ambiguous"):
        _exercise(monkeypatch, [_tree("first", enabled=True, duplicated=True)], delivered)
    assert not delivered


def test_one_delivery_for_many_reads(monkeypatch):
    frames = [_tree("1", enabled=False), _tree("2", enabled=True), _tree("3", enabled=True)]
    delivered = []
    assert _exercise(monkeypatch, frames, delivered) is frames[-1]
    assert [event["observation"]["state"] for event in delivered] == [frames[-1]]
    assert delivered[0]["observation"]["explicitRead"] is True


def test_shared_first_read_keeps_its_previous_action_receipt(monkeypatch):
    delivered = []
    monkeypatch.setattr(events, "_observation_handler", delivered.append)
    receipt = object()
    first, middle, last = (_tree(str(i), enabled=True) for i in range(3))
    with events.final_tree_delivery():
        with events.observation_after_receipt(receipt, shared=True):
            events.explicit_observation_completed({"state": first, "view": "window"})
        events.explicit_observation_completed({"state": middle, "view": "window"})
        events.explicit_observation_completed({"state": last, "view": "window"})
    shared, final = (event["observation"] for event in delivered)
    assert shared["state"] is first and shared["afterReceipt"] is receipt and shared["sharedRead"]
    assert final["state"] is last and "afterReceipt" not in final


@pytest.mark.parametrize("reason", ["ambiguous", "window_changed"])
def test_invalidated_wait_leaks_no_refs_and_restores_normal_reads(monkeypatch, reason):
    delivered = []
    bad = (
        _tree("2", enabled=True, scope="changed")
        if reason == "window_changed"
        else _tree("2", enabled=True, duplicated=True)
    )
    with pytest.raises(ValueError, match=reason):
        _exercise(monkeypatch, [_tree("1", enabled=True), bad], delivered)
    events.explicit_observation_completed({"state": "independent", "view": "window"})
    assert [event["observation"]["state"] for event in delivered] == ["independent"]


@pytest.mark.parametrize(
    ("labels", "button", "timeout"),
    [
        ("A12", "Preview", 20),
        ([], "Preview", 10),
        ([""], "Preview", 10),
        (["A12"], "", 10),
        (["A12"], "Preview", 0),
        (["A12"], "Preview", float("nan")),
    ],
)
def test_invalid_wait_arguments_never_read(labels, button, timeout):
    with pytest.raises(ValueError):
        wait_for(_Reader(None), labels=labels, button=button, timeout=timeout)


@pytest.mark.parametrize("arrival_ms", [25, 30])
def test_timeout_discards_pending_delivery(monkeypatch, arrival_ms):
    delivered = []
    monkeypatch.setattr(events, "_observation_handler", delivered.append)
    monkeypatch.setattr(waiting, "observation_document", lambda state: state)
    ticks = iter([0, 0, arrival_ms])
    monkeypatch.setattr(waiting, "_now_ms", lambda: next(ticks))

    async def slow_read():
        state = _tree("late", enabled=True)
        events.explicit_observation_completed({"state": state, "view": "window"})
        return state

    with pytest.raises(TimeoutError):
        asyncio.run(waiting._observe(slow_read, Target(labels=("A12",), child=("button", "Preview")), 25))
    assert not delivered


def test_cancellation_preserves_unrelated_read_and_display_order(monkeypatch):
    delivered = []
    monkeypatch.setattr(events, "_observation_handler", delivered.append)

    picture = SimpleNamespace(screenshot=b"image")

    async def run():
        entered = asyncio.Event()

        async def pending():
            with events.final_tree_delivery():
                events.explicit_observation_completed({"state": SimpleNamespace(screenshot=None), "view": "window"})
                events.explicit_observation_completed({"state": picture, "view": "window"})
                entered.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(pending())
        await entered.wait()
        events.explicit_observation_completed({"state": "sibling", "view": "window"})
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert [event["observation"]["state"] for event in delivered] == [picture, "sibling"]


def test_tree_with_unconfirmed_button_cannot_become_ready(monkeypatch):
    monkeypatch.setattr(waiting, "observation_document", lambda value: value)
    unavailable = _tree("disabled", enabled=None)
    final = _tree("ready", enabled=True)
    delivered = []
    frames = [unavailable, _tree("first", enabled=True), final]
    assert _exercise(monkeypatch, frames, delivered) is final
    capture = unavailable.parts[0].prepared.snapshot.capture
    capture.collection_issues = lambda: [("nodes", "partial")]
    with pytest.raises(ValueError, match="incomplete"):
        _exercise(monkeypatch, [unavailable], [])
