# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The same public intent on the isolated desktop retains its original object."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.client.factory import session_controller
from computer_use.errors import WINDOW_CLOSE_CONTROL_REPLACED, ComputerUseError
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.request.model import ActionPlan
from computer_use.native.contracts import (
    Binding,
    Cleanup,
    Confirmation,
    Dispatch,
    GlobalTarget,
    Intent,
    Knowledge,
    NativeImpact,
    StepResult,
)
from computer_use.pipeline.core import Control


@pytest.mark.parametrize(
    ("method", "parameters", "scope_kind"),
    [
        ("click", {"button": "left"}, "element"),
        ("scroll", {"direction": "down", "pages": 1}, "element"),
        ("replace", {"text": "confirmed"}, "element"),
        ("openMenu", {}, "element"),
        ("key", {"key": "Return"}, "window"),
        ("key", {"key": "super+n"}, "application"),
        ("paste", {"text": "payload"}, "container"),
        ("closeWindow", {}, "closeControl"),
    ],
)
def test_isolated_write_uses_session_global_transport_and_retains_recipient(method, parameters, scope_kind):
    receipt, sent, _ = dispatch_isolated(method, parameters, scope_kind)
    assert receipt["status"] == "dispatched"
    assert receipt["intent"] == method
    target = sent.parameters["isolatedTarget"]
    assert target["target"]["node"] == ("field" if scope_kind in ("element", "container", "closeControl") else None)
    assert target["target"]["rootWindow"] == (None if scope_kind == "application" else "root")
    assert target["scope"] == scope_kind
    assert sent.kind == ("click" if method == "closeWindow" else method)
    if method == "closeWindow":
        assert set(sent.parameters) == {"isolatedTarget"}


def dispatch_isolated(
    method, parameters, scope_kind, *, dispatch=Dispatch.DISPATCHED, confirmation=Confirmation.UNAVAILABLE,
    satisfied_intent=None,
):
    @asynccontextmanager
    async def operation(target, remaining, *, intent):
        assert isinstance(target, GlobalTarget)
        assert intent.global_input
        yield SimpleNamespace(token="op")

    has_node = scope_kind in ("element", "container", "closeControl")
    binding = Binding(
        "B", "pid", None if scope_kind == "application" else "root", "surface", "field" if has_node else None
    )
    result = SimpleNamespace(
        dispatch=dispatch,
        confirmation=confirmation,
        satisfied_intent=satisfied_intent,
        cleanup=Cleanup.COMPLETE,
        impact=None,
        error_code=None,
        detail="sent",
        preparation=(),
    )
    port = SimpleNamespace(
        calls=SimpleNamespace(operation=operation),
        execute_global=AsyncMock(return_value=result),
        policy=SimpleNamespace(allow_global_input=True),
    )
    controller = session_controller(isolated_driver={"isolatedUID": 502})
    controller.port = port
    request = ExecuteAction(
        None,
        Intent(method, parameters),
        binding,
        forward_current=scope_kind == "container",
        snapshot={"binding": binding} if scope_kind in ("element", "container") else None,
    )
    mechanism = Intent("click", {"windowCloseControl": True}) if method == "closeWindow" else None
    events = []
    receipt = asyncio.run(
        controller.pipeline.write.execute_native.arun(
            ActionPlan(request, target=binding, remaining=lambda: 5000, mechanism=mechanism),
            Control(diagnostic=events.append),
        )
    )
    assert "engine" not in vars(controller)
    return receipt, port.execute_global.await_args.args[2], events


@pytest.mark.parametrize(("method", "arguments"), [("openMenu", {}), ("action", {"action": "Show menu"})])
def test_already_open_menu_accepts_only_confirmed_native_menu_evidence(method, arguments):
    receipt, _, _ = dispatch_isolated(
        method, arguments, "element", dispatch=Dispatch.NOT_DISPATCHED,
        confirmation=Confirmation.CONFIRMED, satisfied_intent="openMenu",
    )
    assert receipt["status"] == "verified"
    assert receipt["impact"]["attempts"][0]["dispatch"] == "notDispatched"
    with pytest.raises(ComputerUseError):
        dispatch_isolated(method, arguments, "element", dispatch=Dispatch.NOT_DISPATCHED, satisfied_intent="openMenu")
    with pytest.raises(ComputerUseError):
        dispatch_isolated(method, arguments, "element", dispatch=Dispatch.NOT_DISPATCHED,
                          confirmation=Confirmation.CONFIRMED)
    with pytest.raises(ComputerUseError):
        dispatch_isolated("click", {}, "element", dispatch=Dispatch.NOT_DISPATCHED,
                          confirmation=Confirmation.CONFIRMED, satisfied_intent="openMenu")


def test_bound_write_traces_the_selected_isolated_route():
    _, _, events = dispatch_isolated("click", {}, "element")
    visited = [e.path[-1] for e in events if e.phase == "enter"]
    assert "IsolatedObjectWrite" in visited and "EngineCallPipeline" not in visited


@pytest.mark.parametrize("first_dispatch", [Dispatch.NOT_DISPATCHED, Dispatch.PARTIAL])
def test_isolated_close_only_rebinds_an_effect_free_replaced_control(first_dispatch):
    root = Binding("B", "pid", "window", "surface", "root-node")
    control = replace(root, node="old-close")
    scope = GlobalTarget(root.session)
    impact = NativeImpact("complete", (), Knowledge.NO, "notUsed")
    controller = session_controller(isolated_driver={"isolatedUID": 502})

    def remaining():
        return 770

    @asynccontextmanager
    async def operation(target, borrowed, *, intent):
        assert target == scope and borrowed is remaining
        yield SimpleNamespace(token="write")

    @asynccontextmanager
    async def opened(target, _timeout):
        assert target == root
        yield SimpleNamespace(token="read", remaining=remaining)

    query = AsyncMock(return_value={
        "session": "B", "surface": root.surface, "platform": "macos",
        "relation": {
            "source": root.node, "property": "AXCloseButton", "state": "complete",
            "certainty": "confirmed", "targets": ["new-close"],
        },
    })
    execute = AsyncMock(side_effect=[
        StepResult(scope, first_dispatch, "control replaced", error_code=WINDOW_CLOSE_CONTROL_REPLACED, impact=impact),
        StepResult(scope, Dispatch.DISPATCHED, "normal close", impact=impact),
    ])
    controller.port = SimpleNamespace(
        calls=SimpleNamespace(operation=operation, open=opened, retired=False),
        policy=SimpleNamespace(allow_global_input=True), query_relation=query, execute_global=execute,
    )
    request = ExecuteAction(None, Intent("closeWindow"), root)
    plan = ActionPlan(request, remaining=remaining, target=control, mechanism=Intent("click"), close_recovery_root=root)
    if first_dispatch == Dispatch.NOT_DISPATCHED:
        receipt = asyncio.run(controller.pipeline.write.execute_native.arun(plan))
        attempts = receipt["impact"]["attempts"]
        assert [attempt["dispatch"] for attempt in attempts] == ["notDispatched", "dispatched"]
        targets = [call.args[2].parameters["isolatedTarget"]["target"] for call in execute.await_args_list]
        assert [(t["rootWindow"], t["node"]) for t in targets] == [("window", "old-close"), ("window", "new-close")]
        query.assert_awaited_once_with("read", root, "AXCloseButton", None, 1, 770)
    else:
        with pytest.raises(ComputerUseError) as caught:
            asyncio.run(controller.pipeline.write.execute_native.arun(plan))
        assert caught.value.effect == "partial"
        execute.assert_awaited_once()
        query.assert_not_awaited()
