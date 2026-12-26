# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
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

"""Verify the native generation wait decides sameness from events, never from absence of them."""

import asyncio
from contextlib import asynccontextmanager, contextmanager
from types import SimpleNamespace

import pytest
from computer_use.interaction.read.views import freshness

SAMPLE = {
    "available": True,
    "session": "session",
    "application": "Example",
    "incarnation": "inc",
    "token": "inc:7",
}


def _waited(**overrides):
    base = {
        **SAMPLE,
        "reason": "timeout",
        "events": (),
        "elapsedMs": 120,
    }
    base.update(overrides)
    return base


def test_timeout_proves_the_generation_did_not_move():
    verdict = freshness.classify(SAMPLE, _waited())

    assert verdict.changed is False
    assert verdict.reason == "timeout"
    assert verdict.token == "inc:7"
    assert verdict.epoch == 7


def test_event_means_the_tree_must_be_read_again():
    verdict = freshness.classify(SAMPLE, _waited(reason="event", events=("valueChanged", "titleChanged")))

    assert verdict.changed is True
    assert verdict.events == ("valueChanged", "titleChanged")


def test_driver_specific_event_names_are_preserved():
    verdict = freshness.classify(SAMPLE, _waited(reason="event", events=("driverSpecificChange",)))

    assert verdict.changed is True
    assert verdict.events == ("driverSpecificChange",)


@pytest.mark.parametrize("key", ["session", "application", "incarnation"])
def test_another_observer_or_application_cannot_be_compared(key):
    verdict = freshness.classify(SAMPLE, _waited(**{key: "other"}))

    assert verdict.changed is True
    assert verdict.reason == f"different_{key}"


def test_unavailable_generation_is_not_evidence_of_sameness():
    verdict = freshness.classify(SAMPLE, {"available": False, "reason": "unsupported"})

    assert verdict.changed is True
    assert verdict.reason == "unavailable"


def test_an_event_without_kinds_still_counts_as_change():
    verdict = freshness.classify(SAMPLE, _waited(reason="event", events=()))

    assert verdict.changed is True
    assert verdict.reason == "event"


def test_an_unknown_wake_reason_is_not_trusted():
    verdict = freshness.classify(SAMPLE, _waited(reason="something-new"))

    assert verdict.changed is True
    assert verdict.reason == "something-new"


class _Calls:
    """Stand-in for the native call lease, enough to admit one app-changes query."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    @contextmanager
    def claim(self, timeout_ms):
        self.calls.append(("claim", timeout_ms))
        yield lambda: timeout_ms

    @asynccontextmanager
    async def operation(self, target, remaining, **_):
        yield SimpleNamespace(token="operation", target=target, remaining=remaining)


class _Controller:
    def __init__(self, reply):
        self.reply = reply
        self.calls = _Calls(reply)
        self.port = SimpleNamespace(calls=self.calls, app_changes=self._app_changes)
        self.requests = []

    async def _app_changes(self, operation, target, application, timeout_ms, **options):
        self.requests.append(
            {
                "operation": operation,
                "application": application,
                "timeout_ms": timeout_ms,
                "after": options["after"],
                "delay_ms": options["delay_ms"],
            }
        )
        return self.reply


def test_wait_continues_the_sampled_token_within_the_protocol_limit():
    controller = _Controller(_waited())

    verdict = asyncio.run(freshness.await_changes(controller, SAMPLE, delay_ms=400))

    assert controller.requests == [
        {
            "operation": "operation",
            "application": "Example",
            "timeout_ms": 700,
            "after": "inc:7",
            "delay_ms": 400,
        }
    ]
    assert verdict.changed is False
    assert verdict.elapsed_ms >= 0


def test_wait_refuses_a_delay_the_protocol_would_reject():
    controller = _Controller(_waited())

    asyncio.run(freshness.await_changes(controller, SAMPLE, delay_ms=900))

    assert controller.requests[0]["delay_ms"] == 400


def test_follow_stops_at_the_first_change():
    replies = [_waited(), _waited(reason="event", events=("valueChanged",))]
    controller = _Controller(_waited())

    async def scenario():
        gate = iter(replies)

        async def next_reply(*args, **kwargs):
            return next(gate)

        controller.port.app_changes = next_reply
        return [verdict async for verdict in freshness.follow(controller, SAMPLE, limit=4)]

    verdicts = asyncio.run(scenario())

    assert [verdict.changed for verdict in verdicts] == [False, True]


def test_insufficient_budget_stops_follow_without_reusing_the_tree(monkeypatch):
    controller = _Controller(_waited())
    budget = SimpleNamespace(target_available_ms=lambda: 50)
    monkeypatch.setattr(freshness, "current_operation_budget", lambda: budget)

    async def collect():
        return [item async for item in freshness.follow(controller, SAMPLE)]

    assert asyncio.run(collect()) == [freshness.Freshness(changed=True, reason="insufficient_allowance")]
    assert not controller.requests


@pytest.mark.parametrize("key", ["application", "session", "incarnation", "token"])
def test_missing_baseline_does_not_start_a_wait(key):
    controller = _Controller(_waited())
    sample = SAMPLE.copy()
    del sample[key]
    assert asyncio.run(freshness.await_changes(controller, sample)).changed
    assert not controller.requests


@pytest.mark.parametrize("overrides", [{"token": None}, {"token": "inc:8"}, {"events": ["focus"]}])
def test_inconsistent_timeout_requires_a_new_read(overrides):
    assert freshness.classify(SAMPLE, _waited(**overrides)).changed
