# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit observation preparation keeps identity, effect evidence and read-only defaults."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.preparation import ObservationPreparationPipeline
from computer_use.native.contracts import Binding
from computer_use.native.scopes import FixedWindowInvalidated
from computer_use.protocol.execution import decode_execution_result, decode_observation_preparation_request

MODULE = "computer_use.interaction.read.views.pipeline"
TARGET = Binding("session", "instance", "root", "surface")
WIRE = {
    "session": "session",
    "instance": "instance",
    "rootWindow": "root",
    "surface": "surface",
    "node": None,
    "capture": None,
}
RECEIPT = {
    "kind": "observationPreparation",
    "binding": WIRE,
    "activation": "requested",
    "raiseStatus": "requested",
    "foreground": True,
    "redraw": "unknown",
}


def setup(monkeypatch):
    calls = []

    @asynccontextmanager
    async def open_scope(target, timeout):
        calls.append((target, timeout))
        yield SimpleNamespace(token="operation", target=target, remaining=lambda: 2800)

    port = SimpleNamespace(calls=SimpleNamespace(open=open_scope), prepare_observation=AsyncMock(return_value=RECEIPT))
    item = {"instance": "instance", "window": "root", "surface": "surface", "node": "node"}
    directory = {"platform": "windows", "session": "session", "application": "application", "surfaces": [item]}
    instance = SimpleNamespace(anchor=SimpleNamespace(root=TARGET), directory=directory)
    ui = SimpleNamespace(_instance=instance, _anchor=None)
    resolve = AsyncMock(return_value=(directory, None))
    monkeypatch.setattr(MODULE + ".resolve", resolve)
    monkeypatch.setattr("computer_use.interaction.read.views.preparation.allowed", lambda _: {"root": item})
    monkeypatch.setattr(
        "computer_use.interaction.read.views.preparation.select_surface",
        lambda *_: SimpleNamespace(surface="surface"),
    )
    pipeline = InterfaceReadPipeline(
        SimpleNamespace(port=port, transport=SimpleNamespace(platform="windows", capabilities=()))
    )
    pipeline.collect_resolved = AsyncMock(return_value="observation")
    return pipeline, ui, port, resolve, calls, directory


def test_default_observation_does_not_prepare_or_add_a_directory_query(monkeypatch):
    pipeline, ui, port, resolve, calls, _ = setup(monkeypatch)
    assert asyncio.run(pipeline.run(ui, "image", False, None)) == "observation"
    port.prepare_observation.assert_not_awaited()
    assert not calls and resolve.await_count == 1
    assert pipeline.collect_resolved.call_args.args[6] is None


def test_explicit_preparation_refreshes_original_scope_before_observing(monkeypatch):
    pipeline, ui, port, resolve, calls, original_directory = setup(monkeypatch)
    fresh_directory = {**original_directory, "observed": {"id": "fresh"}}
    resolve.side_effect = [(original_directory, "old pixels"), (fresh_directory, None)]
    assert asyncio.run(pipeline.run(ui, "both", False, None, allow_foreground=True)) == "observation"
    assert calls == [(TARGET, 3000)]
    port.prepare_observation.assert_awaited_once_with("operation", TARGET, 2800)
    args = pipeline.collect_resolved.call_args.args
    assert args[4] is fresh_directory and args[5] is None and args[6] is RECEIPT
    assert ui._instance.anchor.root == TARGET


def test_later_window_closure_preserves_lifetime_error_and_preparation_effect(monkeypatch):
    pipeline, ui, _, resolve, _, directory = setup(monkeypatch)
    error = FixedWindowInvalidated(TARGET, "root closed")
    resolve.side_effect = [(directory, None), error]
    with pytest.raises(FixedWindowInvalidated) as failure:
        asyncio.run(pipeline.run(ui, "image", False, None, allow_foreground=True))
    assert failure.value is error and error.binding == TARGET
    assert error.effect == "possible" and error.observation_preparation["redraw"] == "unknown"
    pipeline.collect_resolved.assert_not_awaited()


def test_cleanup_failure_keeps_returned_preparation_receipt():
    @asynccontextmanager
    async def failed_cleanup(target, timeout):
        yield SimpleNamespace(token="operation", target=target, remaining=lambda: 2000)
        raise RuntimeError("cleanup unconfirmed")

    port = SimpleNamespace(
        calls=SimpleNamespace(open=failed_cleanup), prepare_observation=AsyncMock(return_value=RECEIPT)
    )
    with pytest.raises(RuntimeError) as failure:
        asyncio.run(ObservationPreparationPipeline(port).arun(TARGET))
    assert failure.value.observation_preparation["activation"] == "requested"
    assert failure.value.observation_preparation["raiseStatus"] == "requested"
    assert failure.value.__notes__[0] == "Observation preparation: activation=requested; raise=requested."


def test_explicit_preparation_without_selected_root_stays_observation_only(monkeypatch):
    pipeline, ui, port, _, calls, _ = setup(monkeypatch)
    ui._instance.anchor = None
    asyncio.run(pipeline.run(ui, "image", False, None, allow_foreground=True))
    assert not calls
    port.prepare_observation.assert_not_awaited()


@pytest.mark.parametrize("field,value", [("surface", None), ("rootWindow", None), ("node", "node"), ("capture", "old")])
def test_preparation_wire_requires_original_window_scope(field, value):
    with pytest.raises(ValueError):
        decode_observation_preparation_request({"operation": "operation", "target": {**WIRE, field: value}})


def test_preparation_receipt_never_claims_redraw_confirmation():
    assert decode_execution_result("prepareObservation", RECEIPT) == RECEIPT
    with pytest.raises(ValueError):
        decode_execution_result("prepareObservation", {**RECEIPT, "redraw": "confirmed"})


@pytest.mark.parametrize("platform", ["macos", "windows"])
@pytest.mark.parametrize("view", ["tree", "image", "both"])
def test_foreground_explicit_read_prepares_before_capture(monkeypatch, platform, view):
    pipeline, ui, port, resolve, calls, directory = setup(monkeypatch)
    pipeline.controller.input_mode = "foreground"
    pipeline.controller.transport.platform = directory["platform"] = platform
    fresh = {**directory, "observed": {"id": "after activation"}}
    resolve.side_effect = [(directory, "old pixels"), (fresh, None)]
    asyncio.run(pipeline.run(ui, view, False, None, explicit_read=True))
    assert calls == [(TARGET, 3000)]
    port.prepare_observation.assert_awaited_once_with("operation", TARGET, 2800)
    args = pipeline.collect_resolved.call_args.args
    assert args[4] is fresh and args[5] is None and args[6] is RECEIPT


@pytest.mark.parametrize("platform", ["macos", "windows"])
@pytest.mark.parametrize(("mode", "explicit"), [("default", True), ("foreground", False)])
def test_default_and_automatic_reads_do_not_switch_windows(monkeypatch, platform, mode, explicit):
    pipeline, ui, port, resolve, calls, directory = setup(monkeypatch)
    pipeline.controller.input_mode = mode
    pipeline.controller.transport.platform = directory["platform"] = platform
    asyncio.run(pipeline.run(ui, "tree", False, None, explicit_read=explicit))
    port.prepare_observation.assert_not_awaited()
    assert not calls and resolve.await_count == 1


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_foreground_read_of_already_active_window_skips_extra_directory(monkeypatch, platform):
    pipeline, ui, port, resolve, _, directory = setup(monkeypatch)
    pipeline.controller.input_mode = "foreground"
    pipeline.controller.transport.platform = directory["platform"] = platform
    prepared = {**RECEIPT, "activation": "notRequested", "raiseStatus": "notRequested"}
    port.prepare_observation.return_value = prepared
    asyncio.run(pipeline.run(ui, "image", False, None, explicit_read=True))
    assert resolve.await_count == 1
    assert pipeline.collect_resolved.call_args.args[6] is prepared


@pytest.mark.parametrize("platform", ["macos", "windows"])
@pytest.mark.parametrize("has_documents", [False, True])
def test_foreground_app_read_without_a_primary_only_uses_a_document(monkeypatch, platform, has_documents):
    pipeline, ui, port, _, calls, directory = setup(monkeypatch)
    pipeline.controller.input_mode = "foreground"
    pipeline.controller.transport.platform = directory["platform"] = platform
    ui._instance.anchor = None
    document = dict(directory["surfaces"][0], kind="window", nativeWindow=True, parentState="none")
    directory["surfaces"] = [
        dict(document, surface="popup", window="popup", kind="menu"),
        dict(document, surface="panel", window="panel", parentState="known", parent="root"),
    ]
    if has_documents:
        directory["surfaces"].extend([document, dict(document, surface="other", window="other")])
    selected = []

    def select(_, anchor):
        selected.append(anchor)
        return SimpleNamespace(surface=document["surface"])

    monkeypatch.setattr("computer_use.interaction.read.views.preparation.select_surface", select)
    asyncio.run(pipeline.run(ui, "tree", False, None, explicit_read=True))
    assert selected == (["root"] if has_documents else [])
    assert calls == ([(TARGET, 3000)] if has_documents else [])
    assert port.prepare_observation.await_count == int(has_documents)
    assert ui._instance.anchor is None


@pytest.mark.parametrize("platform", ["macos", "windows"])
@pytest.mark.parametrize(("view", "window"), [("tree", False), ("both", True), ("image", True)])
def test_passive_foreground_sample_preserves_attached_editor(monkeypatch, platform, view, window):
    pipeline, ui, port, resolve, calls, directory = setup(monkeypatch)
    pipeline.controller.input_mode = "foreground"
    pipeline.controller.transport.platform = directory["platform"] = platform
    directory["focusedWindow"] = None
    directory["surfaces"].append({"window": "editor", "parent": "root", "surface": "field"})
    monkeypatch.setattr(MODULE + ".connected_platform", AsyncMock(return_value=platform))
    asyncio.run(pipeline.run(ui, view, True, None, explicit_read=True, explicit_window=window, allow_foreground=False))
    port.prepare_observation.assert_not_awaited()
    assert not calls and resolve.await_count == 1
    assert resolve.await_args.kwargs["allow_startup"] is False
    assert pipeline.collect_resolved.call_args.args[4] is directory
    assert pipeline.collect_resolved.call_args.kwargs["explicit_read"] is True
    assert pipeline.collect_resolved.call_args.kwargs["explicit_window"] is window

    # Opening a target still has permission to bring it forward.
    asyncio.run(pipeline.run(ui, view, True, None, explicit_read=True, explicit_window=window))
    port.prepare_observation.assert_awaited_once()
