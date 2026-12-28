# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify a repeated observation asks the text delivery to print an unchanged summary."""

import asyncio
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.read.acquisition.change_events import window_events
from computer_use.interaction.read.delivery import repeat, screenshot
from computer_use.interaction.read.views import freshness, pipeline
from computer_use.session import events
from computer_use.session.results import _observation_text

FIRST = 'Window 0: "Calculator"; computer.app(id).read(window=0).\nTree: full\n\t12 button 7'
SECOND = 'Window 0: "Calculator"; computer.app(id).read(window=0).\nTree: full\n\t12 button 8'


@pytest.fixture(autouse=True)
def clean_gate(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_GATE", "1")
    repeat._LAST.clear()
    yield
    repeat._LAST.clear()
    repeat._SUMMARY.clear()


class Observation:
    """A collected observation: weak-referenceable, like the one the reader returns."""

    __slots__ = ("__weakref__", "preparation", "screenshot", "text", "visual")

    def __init__(self, text):
        self.text, self.screenshot, self.preparation, self.visual = text, b"png", None, None


def observation(text):
    return Observation(text)


def controller(session="S1"):
    return SimpleNamespace(transport=SimpleNamespace(session=session))


def app(selector="instance:1"):
    return SimpleNamespace(selector=selector)


@pytest.mark.parametrize("view", ["tree", "both"])
def test_identical_tree_prints_a_summary_and_keeps_the_collected_observation(view):
    controller_state, instance = controller(), app()
    first = observation(FIRST)
    repeat.note(controller_state, instance, view, first)

    # The collected observation keeps its own text: internal decisions, write receipts and the
    # MCP renderer must all see what was actually captured.
    assert repeat.summary_for(first) is None
    assert first.text == FIRST

    collapsed = observation(FIRST)
    repeat.note(controller_state, instance, view, collapsed)

    assert collapsed is not first
    assert collapsed.text == FIRST
    summary = repeat.summary_for(collapsed)
    assert "Tree: unchanged" in summary
    assert summary.startswith('Window 0: "Calculator"')
    # The text delivery prints the summary; everything else stays the collected observation.
    assert "Tree: unchanged" in _observation_text(collapsed)
    assert collapsed.screenshot == b"png"


def test_a_changed_tree_is_printed_in_full_again():
    controller_state, instance = controller(), app()
    repeat.note(controller_state, instance, "tree", observation(FIRST))

    changed = observation(SECOND)
    repeat.note(controller_state, instance, "tree", changed)

    assert repeat.summary_for(changed) is None
    assert _observation_text(changed) == SECOND + "\nScreenshot: PNG (3 bytes)"


def test_another_application_or_view_never_reuses_a_summary():
    controller_state = controller()
    repeat.note(controller_state, app("instance:1"), "tree", observation(FIRST))

    other_app = observation(FIRST)
    other_view = observation(FIRST)
    repeat.note(controller_state, app("instance:2"), "tree", other_app)
    repeat.note(controller_state, app("instance:1"), "image", other_view)

    assert repeat.summary_for(other_app) is None
    assert repeat.summary_for(other_view) is None


def test_summary_expires():
    controller_state, instance = controller(), app()
    repeat.note(controller_state, instance, "tree", observation(FIRST))
    # Age the retained entry beyond its lifetime instead of sleeping.
    key = next(iter(repeat._LAST))
    retained = repeat._LAST[key]
    repeat._LAST[key] = (0.0, retained[1], retained[2], retained[3])

    expired = observation(FIRST)
    repeat.note(controller_state, instance, "tree", expired)

    assert repeat.summary_for(expired) is None


def test_switch_off_never_summarizes(monkeypatch):
    controller_state, instance = controller(), app()
    repeat.note(controller_state, instance, "tree", observation(FIRST))
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_GATE", "0")

    switched_off = observation(FIRST)
    repeat.note(controller_state, instance, "tree", switched_off)

    assert repeat.summary_for(switched_off) is None
    assert _observation_text(switched_off) == FIRST + "\nScreenshot: PNG (3 bytes)"


def test_full_request_is_never_summarized():
    controller_state, instance = controller(), app()
    repeat.note(controller_state, instance, "tree", observation(FIRST), full=True)

    explicit = observation(FIRST)
    repeat.note(controller_state, instance, "tree", explicit, full=True)

    assert repeat.summary_for(explicit) is None
    # A full request is delivered verbatim and becomes the baseline a later plain read compares
    # against, so the caller never sees a summary standing in for text it has not received.
    assert repeat._LAST[next(iter(repeat._LAST))][2] == FIRST


def test_a_full_read_replaces_the_baseline_a_plain_read_compares_against():
    controller_state, instance = controller(), app()
    first, changed = observation(FIRST), observation(SECOND)

    repeat.note(controller_state, instance, "tree", first)
    # A -> full(B): delivered verbatim, and B is now what the caller last saw.
    repeat.note(controller_state, instance, "tree", changed, full=True)
    # The window returns to A: this is a real change from the delivered B, so A must arrive whole.
    restored = observation(FIRST)
    repeat.note(controller_state, instance, "tree", restored)

    assert repeat.summary_for(restored) is None
    assert _observation_text(restored).startswith(FIRST)


def test_only_the_reported_capture_interval_is_normalized():
    controller_state, instance = controller(), app()
    historical = (
        'Window 0: "Preview"; computer.app(id).read(window=0).\n'
        "Window 0 image: historical capture (1.0–2.0 native ns); current scope unconfirmed.\n"
        "\t12 button Duration 1.0 native ns"
    )
    later = historical.replace("(1.0–2.0 native ns)", "(3.5–4.5 native ns)")

    repeat.note(controller_state, instance, "both", observation(historical))
    # The capture interval alone changed: still the same observation, so it prints a summary.
    repeated = observation(later)
    repeat.note(controller_state, instance, "both", repeated)

    assert "Tree: unchanged" in repeat.summary_for(repeated)


def test_a_control_title_that_reads_like_a_timestamp_is_still_compared_exactly():
    controller_state, instance = controller(), app()
    titled = 'Window 0: "Preview"; computer.app(id).read(window=0).\n\t12 button Duration 1.0 native ns'

    repeat.note(controller_state, instance, "tree", observation(titled))
    retitled = titled.replace("Duration 1.0 native ns", "Duration 2.0 native ns")
    delivered = observation(retitled)
    repeat.note(controller_state, instance, "tree", delivered)

    # The button's own title changed; normalizing timestamps over the whole text hid that.
    assert repeat.summary_for(delivered) is None
    assert _observation_text(delivered).startswith(retitled)


def test_retained_keys_are_bounded():
    controller_state = controller()
    for index in range(repeat._MAX_KEYS + 4):
        repeat.note(controller_state, app(f"instance:{index}"), "tree", observation(FIRST))

    assert len(repeat._LAST) <= repeat._MAX_KEYS


def test_replay_requires_a_verified_timeout(monkeypatch):
    state, instance = controller(), app()
    monkeypatch.setenv("COMPUTER_USE_TREE_FRESHNESS", "1")
    stamp = {"token": "inc:1", "incarnation": "inc", "session": "S1", "application": "test"}
    repeat.note(state, instance, "tree", observation(FIRST), full=True, generation=stamp)
    verdicts = iter(
        [
            freshness.Freshness(True, "event"),
            freshness.Freshness(True, "insufficient_allowance"),
            freshness.Freshness(False, "timeout", token="inc:1"),
        ]
    )

    async def wait(controller, sampled):
        assert sampled == stamp
        return next(verdicts)

    monkeypatch.setattr(freshness, "await_changes", wait)
    assert asyncio.run(repeat.replay(state, instance, "tree", full=True)) is None
    assert asyncio.run(repeat.replay(state, instance, "tree", full=False)) is None
    assert asyncio.run(repeat.replay(state, instance, "tree", full=False)) is None
    result = asyncio.run(repeat.replay(state, instance, "tree", full=False))
    assert isinstance(result, freshness.UnchangedObservation)
    assert result.retained_token == "inc:1"


@pytest.mark.parametrize("mode", ["sdk", "host", "internal", "partial", "window"])
def test_only_sdk_full_scope_updates_repeat_baseline(mode, monkeypatch):
    monkeypatch.setattr(events, "_observation_handler", print if mode == "host" else None)
    reader = pipeline.InterfaceReadPipeline(controller())
    instance = app()
    request = SimpleNamespace(view="tree", full=False, explicit_window=mode == "window")
    published = observation(FIRST)
    data = {"directory": {"appChange": {"token": "latest"}}, "partial": mode == "partial"}
    monkeypatch.setattr(pipeline, "observation_data", lambda _: data)
    scope = events.internal_read() if mode == "internal" else nullcontext()
    with scope, window_events() as baseline:
        assert reader._deliver_text(instance, request, published) is published
        assert baseline == data["directory"]["appChange"]
    assert bool(repeat._LAST) == (mode == "sdk")


def test_non_launch_read_keeps_observation_lazy():
    class Lazy:
        @property
        def text(self):
            raise AssertionError("A regular read should not render text to check startup readiness")

    reader = pipeline.InterfaceReadPipeline(controller())
    source = SimpleNamespace(launch_receipt=lambda _: None)
    sample = Lazy()
    result = asyncio.run(reader._settle_launched_view(None, None, None, None, source, "tree", None, None, sample))
    assert result is sample


def test_summary_page_counts_unicode_characters():
    summary = freshness.UnchangedObservation("窗口未变化 ✅")
    page = summary.read_details()
    assert page.total == len(summary.text)
    assert page.text == summary.text
    assert page.next is None


@pytest.mark.parametrize("hosted", [False, True])
def test_internal_read_skips_all_delivery_paths(monkeypatch, hosted):
    host, present, commit = Mock(), Mock(), Mock()
    monkeypatch.setattr(events, "_observation_handler", host if hosted else None)
    monkeypatch.setattr(screenshot, "present_sdk_screenshot", present)
    state = observation(FIRST)
    events.register_observation_delivery(state, commit)
    with events.internal_read():
        events.observation_completed({"state": state})
    host.assert_not_called()
    present.assert_not_called()
    commit.assert_not_called()
    events.observation_completed({"state": state})
    assert host.call_count == int(hosted)
    assert present.call_count == commit.call_count == int(not hosted)


def test_replay_error_reconciles_closed_window(monkeypatch):
    runtime = controller()
    runtime.transport.platform = "macos"
    reader = pipeline.InterfaceReadPipeline(runtime)
    instance = SimpleNamespace(directory={"session": "S1"})
    ui = SimpleNamespace(_instance=instance)
    error = ComputerUseError({"code": "stale_target", "effect": "none", "target": None, "detail": "closed"})
    source = SimpleNamespace(reconcile_close=AsyncMock())
    monkeypatch.setattr(events, "_observation_handler", None)
    monkeypatch.setattr(pipeline, "observation_source", lambda platform: source)
    monkeypatch.setattr(repeat, "replay", AsyncMock(side_effect=error))
    with pytest.raises(ComputerUseError) as raised:
        asyncio.run(reader.run(ui, "tree", False, None))
    assert raised.value is error
    source.reconcile_close.assert_awaited_once_with(runtime, None, instance.directory, error)


def test_application_replay_rejects_write_during_probe(monkeypatch):
    from computer_use.interaction.read.acquisition.facts import tree_cache

    monkeypatch.setenv("COMPUTER_USE_TREE_FRESHNESS", "1")
    state, instance = controller(), app()
    stamp = {"token": "inc:1", "incarnation": "inc", "session": "S1", "application": "test"}
    repeat.note(state, instance, "tree", observation(FIRST), generation=stamp)

    async def wait(controller, sampled):
        tree_cache.forget_target(SimpleNamespace(session="writer", instance="other"))
        return freshness.Freshness(False, "timeout", token="inc:1")

    probe = AsyncMock(side_effect=wait)
    monkeypatch.setattr(freshness, "await_changes", probe)
    for _ in range(2):
        assert asyncio.run(repeat.replay(state, instance, "tree", full=False)) is None
    probe.assert_awaited_once()
