# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A receipt label names the actual bound object, never a replacement slot."""

from types import SimpleNamespace

import pytest
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.request.pipeline import _target_label
from computer_use.native.contracts import Binding, Intent
from computer_use.session.interfaces import WindowIdentity


@pytest.mark.parametrize("changed", [None, "surface", "instance", "missing"])
def test_receipt_label_does_not_borrow_a_replacement_windows_public_reference(changed):
    target = Binding("session", "original-app-instance", "root", "original-surface", "button")
    snapshot = {"binding": target}
    member = {"window": target.root_window, "instance": target.instance, "surface": target.surface}
    if changed in ("surface", "instance"):
        member[changed] = "replacement"
    instance = SimpleNamespace(
        members={} if changed == "missing" else {"root": member},
        windows={7: "root"},
        refs={3: snapshot},
    )
    request = ExecuteAction(SimpleNamespace(_instance=instance), Intent("click", {}), target, snapshot=snapshot)
    assert _target_label(request, target) == ("Window 7 / Element 3" if changed is None else None)
    assert request.target is target and request.snapshot is snapshot


@pytest.mark.parametrize("changed", [None, "surface", "instance", "missing"])
def test_image_receipt_alias_never_borrows_a_replacement_host(changed):
    target = Binding("session", "popup-instance", "popup", "popup-surface", capture="menu-image")
    host = {"window": "host", "surface": "host-surface", "instance": "host-instance"}
    displayed = WindowIdentity.of(host)
    if changed in ("surface", "instance"):
        host[changed] = "replacement"
    members = {"popup": {"window": "popup", "surface": target.surface, "instance": target.instance}}
    if changed != "missing":
        members["host"] = host
    instance = SimpleNamespace(members=members, windows={0: "host", 1: "popup"})
    request = ExecuteAction(SimpleNamespace(_instance=instance), Intent("click", {}), target, display_window=displayed)
    assert _target_label(request, target) == ("Window 0" if changed is None else "Window 1")
    assert request.target is target and request.target.root_window == "popup"
    # Computer input still describes the global operation, not this optional
    # display alias or the App's captured native receiver.
    global_request = ExecuteAction(None, Intent("click", {}, True), target, display_window=displayed)
    assert _target_label(global_request, target) == "Computer"


@pytest.mark.parametrize("borrowed", [False, True])
@pytest.mark.parametrize("failed", [False, True])
@pytest.mark.parametrize("numbered", [False, True])
def test_addressed_write_preserves_caller_task_and_input_effect_when_labeling_result(borrowed, failed, numbered):
    import asyncio
    from contextvars import ContextVar

    from computer_use.errors import ComputerUseError
    from computer_use.identity import FrozenRecord
    from computer_use.interaction.write.request.model import ActionPlan
    from computer_use.interaction.write.request.pipeline import ExecuteNativeWrite
    from computer_use.pipeline import Control
    from computer_use.session.observed_lookup import ObservedLookupScope
    from computer_use_mcp.receipts import receipt_evidence

    target = Binding("session", "instance", "root", "surface", "button")
    owner = SimpleNamespace(_instance=SimpleNamespace(
        members={"root": {"surface": "surface", "instance": "instance"}}, windows={0: "root"},
    ))
    snapshot = {"binding": target} if numbered else None
    expected_control = {"role": "button", "identifier": "close-document"}
    capture = SimpleNamespace(node_view=lambda _token, _fields: expected_control)
    scope = ObservedLookupScope(target, SimpleNamespace(capture=capture), {"button": snapshot}, 1, ())
    owner._instance.refs = {5: snapshot} if numbered else {}
    owner._instance.lookup_captures = {scope}
    expected_label = "Window 0 / Element 5" if numbered else "Window 0"
    request = ExecuteAction(
        owner, Intent("closeWindow"), target, snapshot=snapshot, query_timeout_ms=57, forward_current=True
    )
    mechanism, control = Intent("click"), Control(call_id="call")

    def remaining():
        return 125

    plan = ActionPlan(request, remaining=remaining, target=target, mechanism=mechanism)
    receipt = {"status": "dispatched", "detail": "sent exactly once", "target": "raw", "intent": "click"}
    cause = RuntimeError("transport ended after dispatch")
    error = ComputerUseError({
        "code": "execution_unknown", "effect": "possible", "target": "raw", "detail": "input may have arrived",
    }, cause=cause)
    error.action_receipt = FrozenRecord(receipt)
    context = ContextVar("input-context")
    calls = []
    pipeline = object()

    async def run():
        caller = asyncio.current_task()
        context.set("same-write")

        async def dispatch(*args, **kwargs):
            assert asyncio.current_task() is caller and context.get() == "same-write"
            assert node.children == (pipeline,)
            calls.append((args, kwargs))
            scope.release()
            await asyncio.sleep(0)
            if failed:
                raise error
            return receipt

        engine = SimpleNamespace(pipeline=pipeline)
        setattr(engine, "execute_in_call" if borrowed else "execute", dispatch)
        node = ExecuteNativeWrite(SimpleNamespace(engine=engine), borrowed=borrowed)
        if failed:
            with pytest.raises(ComputerUseError) as caught:
                await node.arun(plan, control)
            assert caught.value is error and error.__cause__ is cause and error.effect == "possible"
            assert error._method == "closeWindow" and error.target == expected_label + " / raw"
            result = error.action_receipt
        else:
            result = await node.arun(plan, control)
            assert result is receipt
        expected = {
            "status": "dispatched", "detail": "sent exactly once", "target": expected_label, "intent": "closeWindow",
        }
        if numbered:
            expected["observed_control"] = expected_control
        assert dict(result) == expected
        assert receipt_evidence(result) == {**expected, "impact": None}
        assert node.children == ()
        (args, kwargs), = calls
        assert args == ((mechanism, target, remaining) if borrowed else (mechanism, target))
        assert kwargs["path"] is None and kwargs["query_timeout_ms"] == 57 and kwargs["forward_current"] is True
        assert kwargs["_control"].call_id == "call"

    asyncio.run(run())


@pytest.mark.parametrize("changed", [None, "node", "window", "session", "missing"])
def test_retained_label_follows_a_refreshed_snapshot_only_for_the_same_number_and_identity(changed):
    from dataclasses import replace

    target = Binding("session", "app", "root", "surface", "control")
    lifetime = WindowIdentity("root", "surface", "app")
    original = {"binding": target, "source": {"ref": "0"}, "window_identity": lifetime}
    latest = {**original, "source": {"ref": "0", "observed": 2}}
    if changed in {"session", "node"}:
        latest["binding"] = replace(target, **{changed: "replacement"})
    if changed == "window":
        latest["window_identity"] = WindowIdentity("root", "replacement", "app")
    instance = SimpleNamespace(
        members={"root": {"instance": "app", "surface": "surface"}}, windows={7: "root"},
        refs={"0": latest} if changed != "missing" else {"3": latest},
    )
    request = ExecuteAction(SimpleNamespace(_instance=instance), Intent("click", {}), target, snapshot=original)
    assert _target_label(request, target) == ("Window 7 / Element 0" if changed is None else "Window 7")
    assert request.snapshot is original
