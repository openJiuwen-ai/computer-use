# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A delayed status is one explicit targeted read with no write or intermediate publication."""

import asyncio
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import setup
from compat_read_fixtures import children, element, scalar, snapshot
from computer_use import ComputerUseError
from computer_use.diagnostics import local_failure
from computer_use.interaction.read.accessibility.preparation import PreparedSnapshot
from computer_use.interaction.read.element import agent
from computer_use.native import lifecycle
from computer_use.native.contracts import Binding
from computer_use.session import events
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.operations import cancellation_scope


@pytest.fixture
def status(native_read, monkeypatch):
    controller, app = setup()
    controller.transport.retain_session = lambda _: nullcontext()
    controller.transport.capabilities = {"nativeElementReadVisibility"}
    controller.reader.directory.scoped_surfaces = AsyncMock(return_value=app._instance.directory)
    member = WindowIdentity.of(app._instance.members["a"])
    target = Binding("session", member.instance, member.window, member.surface, "receipt")
    app._instance.refs["0"] = {"binding": target, "window_identity": member, "scope_kind": "window", "container": False}
    selected = app.element(0)
    samples, reads, waits, publications = [], [], [], []
    clock = SimpleNamespace(now=100)
    monkeypatch.setattr(agent, "monotonic", lambda: clock.now)
    monkeypatch.setattr(lifecycle, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(events, "_observation_handler", publications.append)

    async def fetch(binding, **options):
        assert binding == target
        reads.append(options)
        text = samples.pop(0)
        if isinstance(text, BaseException):
            raise text
        if options.get("text_page"):
            assert options["max_nodes"] == 1
            root = element(binding.node, "AXTextField", "Receipt")
            root["properties"].append({"key": ["macos.ax", "AXValue"], "value": scalar(text)})
            return snapshot(binding, nodes=[root])
        root = element("receipt", "AXGroup", "Receipt")
        row = element(f"entry-{len(reads)}", "AXStaticText", text)
        root["properties"].append(children([row["id"]]))
        clock.now += 0.025
        return snapshot(target, nodes=[root, row], observation_id=f"read-{len(reads)}")

    async def wait(binding, tree, remaining, *, delay_ms=200):
        assert binding == target and tree.capture.contains_observed(target.node)
        waits.append(remaining())
        clock.now += min(delay_ms, remaining()) / 1000
        return "poll"

    reader = controller.reader.reader
    reader.read, reader.wait_for_change = fetch, wait
    controller.engine.execute = AsyncMock(side_effect=AssertionError("cannot retry any action"))
    return SimpleNamespace(
        control=selected,
        app=app,
        reader=reader,
        messages=samples,
        reads=reads,
        waits=waits,
        publications=publications,
        clock=clock,
    )


def test_until_uses_the_same_region_and_exports_only_the_last_sample(status):
    status.messages.extend(["Saved #19", "Pending", "Saved #20", "Already moved"])
    result = status.control.read(until_text="Saved #20", timeout_ms=1500)
    assert "Saved #20" in result.text and "Pending" not in result.text
    assert len(status.reads) == 3 and len(status.waits) == 2
    first, middle, last = [item["timeout_ms"] for item in status.reads]
    assert 0 < last < middle < first <= 1500
    assert all(item.get("window_visibility") for item in status.reads)
    (seen,) = status.publications
    assert seen["observation"]["explicitRead"] and seen["observation"]["state"] is result
    retained = {item["binding"].node for item in status.app._instance.refs.values()}
    assert retained == {"receipt", "entry-3"}


def test_match_in_first_sample_needs_no_wait_and_preserves_literal_text(status):
    status.messages.extend(["Saved #20", "Saved .*"])
    result = status.control.read(until_text="Saved #20")
    assert "Saved #20" in result.text and len(status.reads) == 1 and not status.waits
    current = status.control.read(until_text="Saved .*")
    assert "Saved .*" in current.text and not status.waits and len(status.publications) == 2


def test_no_match_returns_current_evidence_without_asserting_success(status):
    status.messages.extend(["Waiting"] * 10)
    result = status.control.read(until_text="Saved", timeout_ms=310)
    assert "Waiting" in result.text and "Saved" not in result.text
    assert 1 < len(status.reads) <= 4 and 100.15 < status.clock.now <= 100.311
    assert len(status.publications) == 1


def test_stale_target_can_never_be_replaced_by_matching_text(status):
    status.messages.extend(["Waiting", local_failure("element retired", "stale_target"), "Saved"])
    with pytest.raises(ComputerUseError) as exc:
        status.control.read(until_text="Saved")
    assert exc.value.code == "stale_target"
    assert len(status.reads) == 2 and not status.publications


@pytest.mark.parametrize("phase", ["plain", "response", "match"])
def test_stopping_before_retention_keeps_prior_delivery_only(status, monkeypatch, phase):
    status.messages.extend(["Old", "Saved"])
    first = status.control.read()
    previous = dict(status.app._instance.refs)
    stopped = Event()
    if phase == "match":
        matches = PreparedSnapshot.matches_until_text

        def stop_at_match(prepared):
            matched = matches(prepared)
            stopped.set()
            return matched

        monkeypatch.setattr(PreparedSnapshot, "matches_until_text", stop_at_match)
    else:
        read = status.reader.read

        async def stop_on_response(*args, **options):
            tree = await read(*args, **options)
            stopped.set()
            return tree

        status.reader.read = stop_on_response
    with cancellation_scope(stopped.is_set), pytest.raises(asyncio.CancelledError):
        status.control.read(until_text=None if phase == "plain" else "Saved")
    assert len(status.reads) == 2 and not status.waits
    assert status.app._instance.refs == previous
    (published,) = status.publications
    assert published["observation"]["state"] is first


def test_cancelled_fresh_text_does_not_replace_the_captured_field(status):
    stopped = Event()
    previous = status.app._instance.refs["0"]

    status.messages.extend(["Saved", "Saved"])
    fetch = status.reader.read

    async def read(binding, **options):
        tree = await fetch(binding, **options)
        stopped.set()
        return tree

    status.reader.read = read
    with cancellation_scope(stopped.is_set), pytest.raises(asyncio.CancelledError):
        status.control.read_text()
    assert status.app._instance.refs["0"] is previous
    assert status.control.read_text().text == "Saved"


def test_match_at_local_deadline_still_delivers_the_sample(status):
    status.messages.append("Saved")
    result = status.control.read(until_text="Saved", timeout_ms=25)
    assert "Saved" in result.text and len(status.publications) == len(status.reads) == 1
    assert not status.waits


def test_cancel_during_local_wait_does_not_publish_or_read_again(status):
    status.messages.extend(["Waiting", "Saved"])
    status.reader.wait_for_change = AsyncMock(side_effect=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        status.control.read(until_text="Saved")
    assert len(status.reads) == 1 and not status.publications


@pytest.mark.parametrize(
    "options",
    [
        {"until_text": ""},
        {"until_text": 1},
        {"until_text": True},
        {"until_text": "a", "cursor": "p1"},
        {"timeout_ms": True},
        {"timeout_ms": 0},
        {"timeout_ms": -1},
        {"timeout_ms": 1.5},
    ],
)
def test_invalid_observation_condition_does_not_open_a_read(status, options):
    with pytest.raises(ComputerUseError) as exc:
        status.control.read(**options)
    assert exc.value.code == "invalid_request" and not status.reads and not status.publications


def test_a_plain_single_read_keeps_its_boundaries(status):
    status.messages.extend(["Waiting", "Ready"])
    assert "Waiting" in status.control.read().text
    assert "Ready" in status.control.read().text
    assert len(status.publications) == 2 and not status.waits


def test_wait_keeps_the_original_target_when_handle_storage_changes(status):
    status.messages.extend(["Waiting", "Saved"])
    wait = status.reader.wait_for_change

    async def switched(binding, tree, remaining, **options):
        status.control._snapshot["binding"] = Binding(
            binding.session, binding.instance, binding.root_window, binding.surface, "unrelated"
        )
        status.control._snapshot["action_aliases"] = {"Delete": "other-command"}
        return await wait(binding, tree, remaining, **options)

    status.reader.wait_for_change = switched
    assert "Saved" in status.control.read(until_text="Saved").text
    assert len(status.reads) == 2 and len(status.publications) == 1
    assert status.control._snapshot["action_aliases"] == {"Delete": "other-command"}


def test_change_wait_uses_active_native_claim_and_same_deadline(status):
    status.messages.extend(["Waiting", "Saved"])
    wait = status.reader.wait_for_change
    calls = status.control._controller.port.calls

    async def admitted(binding, tree, remaining, **options):
        calls.validate_claim(remaining)
        return await wait(binding, tree, remaining, **options)

    status.reader.wait_for_change = admitted
    assert "Saved" in status.control.read(until_text="Saved").text
    assert not calls.busy and len(status.reads) == 2


def test_membership_refresh_spends_the_original_wait_budget(status, monkeypatch):
    from computer_use.interaction.agent import pipeline

    controller = status.control._controller
    monkeypatch.setattr(controller.interfaces, "_snapshot_needs_refresh", lambda *_: True)

    async def refresh(*_):
        status.clock.now += 0.38

    monkeypatch.setattr(pipeline, "refresh", refresh)
    status.messages.extend(["Waiting", "Saved"])
    assert "Waiting" in status.control.read(until_text="Saved", timeout_ms=450).text
    assert len(status.reads) == 1 and 0 < status.reads[0]["timeout_ms"] <= 71
    assert status.clock.now <= 100.451


@pytest.mark.parametrize("replacement", [None, "new session", "session"])
@pytest.mark.parametrize("timeout_ms", [110, 600])
def test_poll_does_not_reuse_a_sample_or_continue_on_a_retired_driver(status, replacement, timeout_ms):
    controller = status.control._controller
    wait = status.reader.wait_for_change

    async def disconnect(*args, **kwargs):
        outcome = await wait(*args, **kwargs)
        controller.transport.session = replacement
        controller.transport.session_identity = None if replacement is None else (2, replacement)
        controller.invalidate()
        status.clock.now += 0.010
        return outcome

    status.messages.extend(["Waiting", "Saved"])
    status.reader.wait_for_change = disconnect
    with pytest.raises(ComputerUseError) as exc:
        status.control.read(until_text="Saved", timeout_ms=timeout_ms)
    assert exc.value.code == "stale_target"
    assert len(status.reads) == len(status.waits) == 1
    assert not any(event["kind"] == "observed" for event in status.publications)
    assert not any(item["binding"].node == "entry-1" for item in status.app._instance.refs.values())


def test_last_poll_can_report_known_text_when_new_membership_evidence_is_missing(status):
    from computer_use.native.contracts import Knowledge
    from computer_use.session.interfaces import WindowEvidence

    wait = status.reader.wait_for_change

    async def uncertain(*args, **kwargs):
        outcome = await wait(*args, **kwargs)
        member = status.control._snapshot["window_identity"]
        status.app._instance.evidence[member] = WindowEvidence(member, Knowledge.UNKNOWN)
        status.clock.now += 0.010
        return outcome

    status.messages.extend(["Waiting", "Saved"])
    status.reader.wait_for_change = uncertain
    result = status.control.read(until_text="Saved", timeout_ms=110)
    assert "Waiting" in result.text and "Saved" not in result.text
    assert len(status.reads) == len(status.waits) == len(status.publications) == 1


@pytest.mark.parametrize("options", [None, {}, {"until_text": "Saved"}, {"until_text": "Waiting", "timeout_ms": 40}])
@pytest.mark.parametrize("replacement", [None, "session"])
def test_final_response_cannot_republish_an_expired_element(status, options, replacement):
    controller = status.control._controller
    read = status.reader.read

    async def final_response(*args, **kwargs):
        tree = await read(*args, **kwargs)
        # A complete finish reply can resolve its Future, then buffered EOF
        # closes the connection before the awaiting read gets its last sample.
        controller.transport.session = replacement
        controller.transport.session_identity = (2, replacement) if replacement else None
        controller.invalidate()
        return tree

    status.reader.read = final_response
    status.messages.append("Saved")
    original = status.app._instance.refs["0"]
    with pytest.raises(ComputerUseError) as exc:
        if options is None:
            status.control.read_text()
        else:
            status.control.read(**options)
    assert exc.value.code == "stale_target"
    assert status.app._instance.refs["0"] is original
    assert len(status.reads) == 1 and not status.waits
    assert not any(event["kind"] == "observed" for event in status.publications)
    assert not any(item["binding"].node == "entry-1" for item in status.app._instance.refs.values())


def long_value(status, value, *, partial=False):
    async def read(binding, **options):
        status.reads.append(options)
        status.clock.now += 0.025
        root = element(binding.node, "AXTextField", "Receipt")
        field = {"key": ["macos.ax", "AXValue"], "value": scalar(value)}
        if partial:
            field["read"] = {"complete": False, "issues": [{"reason": "truncated"}]}
        root["properties"].append(field)
        return snapshot(binding, nodes=[root])

    status.reader.read = read


@pytest.mark.parametrize("partial", [False, True])
def test_wait_keeps_a_middle_literal_in_the_delivered_excerpt(status, partial):
    needle = "🧩已保存 #20."
    value = "行" * 3600 + f"Box A {needle} Pending receipt" + "末" * 4000
    long_value(status, value, partial=partial)
    current = status.control.read(until_text=needle, timeout_ms=450)
    assert f"Box A {needle} Pending receipt" in current.text
    assert len(current.text) < 1000 and "excerpt:" in current.text
    assert ("partial capture" in current.text) == partial
    assert len(status.reads) == len(status.publications) == 1 and not status.waits
    assert value in current.read_details(element=0, length=16384).text
    assert needle not in status.control.read().text


@pytest.mark.parametrize("needle", ["absent", "🧩后缀", pytest.param("x" * 16000, id="oversized"), "\ud83e"])
def test_unavailable_or_oversized_literal_does_not_replace_the_excerpt(status, needle):
    long_value(status, "首" + "x" * 16000 + "🧩")
    ordinary = status.control.read()
    result = status.control.read(until_text=needle, timeout_ms=60)
    assert needle not in result.text
    assert len(result.text) < 1000 and result.text == ordinary.text


@pytest.mark.parametrize("relation", ["unlinked", "related", "child", "root-report"])
@pytest.mark.parametrize("excerpted", [False, True])
def test_wait_matches_only_the_requested_branch_and_keeps_related_facts(status, relation, excerpted):
    expected = "Saved #200."
    value = f"{'a' * 3600}{expected}{'b' * 2100}" if excerpted else expected

    async def read(binding, **options):
        status.reads.append(options)
        status.clock.now += 0.025
        root = element(binding.node, "AXGroup", "Receipt")
        if relation == "root-report" or len(status.reads) > 1:
            root["properties"].append({"key": ["macos.ax", "AXDescription"], "value": scalar("Here: " + expected)})
        link = children(["note"] if relation != "unlinked" else [])
        if relation in ("related", "root-report"):
            link["key"][1] = "AXLinkedUIElements"
        root["properties"].append(link)
        other = element("note", "AXTextField", "Context")
        other["properties"].append({"key": ["macos.ax", "AXValue"], "value": scalar(value)})
        return snapshot(binding, nodes=[root, other])

    status.reader.read = read
    result = status.control.read(until_text=expected, timeout_ms=450)
    assert len(status.reads) == (1 if relation in ("child", "root-report") else 2)
    assert "Context" in result.text and expected in result.text
    if relation != "child":
        assert "Here: " + expected in result.text
        if excerpted:
            assert result.text.count(expected) == 1
    assert len(result.text) < 1300 and len(status.publications) == 1
