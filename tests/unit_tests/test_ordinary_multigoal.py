# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Check the experiment's scoring and simulated interface without a live model or computer."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "manual/live"))
    import ordinary_multigoal

    desktop = Mock(side_effect=AssertionError("Unexpected desktop access"))
    monkeypatch.setattr("computer_use_agent.ordinary.Computer", desktop)
    yield ordinary_multigoal
    desktop.assert_not_called()


def _trial(probe, case, commands):
    replies = iter([*commands, "done", "done"])

    async def stream(**kwargs):
        yield SimpleNamespace(content=next(replies))

    return asyncio.run(probe.trial(SimpleNamespace(stream=stream), case))


def test_an_intervening_observation_invalidates_window_numbers(probe):
    row = _trial(probe, "existing", ["windows", "read", "read 3"])
    assert not row["off_seen"] and row["errors"] == 1
    row = _trial(probe, "existing", ["windows", "read 3"])
    assert row["off_seen"] and not row["record_seen"] and row["writes"] == 0


def test_only_screens_delivered_in_model_input_count_as_evidence(probe):
    row = _trial(probe, "existing", ["windows", "read@w3|read@w1"])
    assert row["setting_off"] and not row["off_seen"]
    row = _trial(probe, "existing", ["windows", "read@w3", "read"])
    assert row["off_seen"] and row["record_seen"]
    row = _trial(probe, "existing", ["windows", "open@w3", "read"])
    assert row["off_seen"] and not row["record_seen"]


def test_booking_requires_every_saved_field_and_both_outcomes(probe):
    form = ['fill[14]"2026/12/28"|select[15]"10:00"|select[16]"1小时"|select[17]"每天"', 'fill[18]"2027/1/1"']
    end = ["click 24", "windows", "open@w3", "uncheck[31]"]
    row = _trial(probe, "booking", [*form, *end])
    assert row["correct"] and row["writes"] == 1 and row["record_seen"] and row["off_seen"]
    assert not _trial(probe, "booking", [form[0], *end])["correct"]
    assert not _trial(probe, "booking", [*form, "click 24", "click 70", *end])["correct"]


def test_unknown_result_is_not_confirmed_and_locked_toggle_does_not_move(probe):
    commands = ["click 24", "windows", "open@w3", "uncheck[31]"]
    unknown = _trial(probe, "unknown", commands)
    assert unknown["writes"] == 1 and not unknown["record_seen"] and unknown["off_seen"]
    locked = _trial(probe, "blocked", commands)
    assert locked["record_seen"] and not locked["setting_off"] and locked["errors"] == 1


def test_deep_comparison_replays_identical_messages_without_network(probe):
    import short_deep_ab as experiment

    from computer_use_agent.short_deep import DeepCommandAgent

    responses = iter(["read", "windows", "read@w3", "done", "done"] * 2)

    async def stream(**kwargs):
        yield SimpleNamespace(content=next(responses))

    async def run():
        agents = {"A": probe.OrdinaryAgent, "B": DeepCommandAgent}
        return [row async for row in experiment.compare(SimpleNamespace(stream=stream), agents, ["existing"], 5)]

    rows = asyncio.run(run())
    assert [r["arm"] for r in rows] == ["A", "B", "B", "A"]
    assert all(r["ok"] for r in rows)
    assert rows[1]["same_first_input"]
    for replay in rows[2:]:
        assert replay["mode"] == "replay" and replay["model_calls"] == replay["http_posts"] == 0
        assert replay["same_inputs"] and replay["same_actions"] and replay["same_streams"]
        assert replay["same_effects"] and replay["same_reply"]
