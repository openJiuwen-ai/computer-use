# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.background_click import BackgroundClick
from computer_use.interaction.write.routes.native_unit.dispatch import send_native_unit
from computer_use.native.contracts import (
    Binding,
    Channel,
    ClickOffer,
    Facts,
    InputContext,
    Intent,
    Knowledge,
    Primitive,
    UnitCommand,
)


def _plan():
    target = Binding("session", "process", "window", "surface", node="button")
    offer = ClickOffer(
        "macos.axAction.AXPress", "semantic", "object_action", "ready", equivalence="elementClick",
    )
    primitive = Primitive(
        "p", "native_action", Channel.OBJECT, Knowledge.YES, Knowledge.YES, action="AXPress",
        click=offer, global_input=Knowledge.NO,
    )
    facts = Facts(
        target, "observation", "control", Knowledge.YES, Knowledge.YES, Knowledge.YES, (), (primitive,),
        platform="macos", native_role="AXButton", application_menu=False,
    )
    return UnitCommand(primitive, target, Intent("click")), facts


def _send(command, facts, native):
    resolved = SimpleNamespace(bound=SimpleNamespace(operation="write"), target=SimpleNamespace(facts=facts))
    unit = SimpleNamespace(command=command, plan=SimpleNamespace(resolved=resolved))
    invocation = SimpleNamespace(unit=unit, budget=200)
    return asyncio.run(send_native_unit(invocation, native, SimpleNamespace(steps=[])))


def test_eligible_click_is_confined_to_one_attempt_even_on_replan():
    command, facts = _plan()
    native = SimpleNamespace(execute=AsyncMock(return_value=object()))
    with BackgroundClick(command.target).confined():
        _send(command, facts, native)
        with pytest.raises(ComputerUseError):
            _send(command, facts, native)
    native.execute.assert_awaited_once_with("write", 1, command, 200)
    _send(replace(command, foreground=True), facts, native)
    assert native.execute.await_count == 2


@pytest.mark.parametrize("change", [
    "prepare", "foreground", "wrong_target", "global", "unknown", "pointer", "not_ready", "menu", "role",
    "platform", "user_took_focus", "window_close", "capture",
])
def test_selected_native_route_is_checked_before_input(change):
    command, facts = _plan()
    native = SimpleNamespace(execute=AsyncMock())
    primitive = command.primitive
    offer = primitive.click
    if change in {"prepare", "foreground"}:
        command = replace(command, **{change: True})
    elif change == "wrong_target":
        command = replace(command, target=replace(command.target, node="other"))
    elif change == "global":
        command = replace(command, intent=Intent("click", global_input=True))
    elif change == "unknown":
        command = replace(command, primitive=replace(primitive, global_input=Knowledge.UNKNOWN))
    elif change == "pointer":
        pointer = ClickOffer("window", "pointer", "surface_pointer", "ready")
        command = replace(command, primitive=replace(
            primitive, unit="pointer_sequence", channel=Channel.POINTER, action=None, click=pointer,
        ))
    elif change == "not_ready":
        prepared = replace(offer, admission="preparationRequired", preparation_options=("background",))
        command = replace(command, primitive=replace(primitive, click=prepared))
    elif change == "menu":
        facts = replace(facts, application_menu=True)
    elif change == "role":
        facts = replace(facts, native_role="AXMenuItem")
    elif change == "platform":
        facts = replace(facts, platform="windows")
    elif change == "user_took_focus":
        facts = replace(facts, input=InputContext(foreground_surface="surface"))
    elif change == "capture":
        command = replace(command, target=replace(command.target, capture="image"))
    else:
        command = replace(command, primitive=replace(primitive, click=replace(offer, route_family="windowClose")))
    with BackgroundClick(facts.binding).confined(), pytest.raises(ComputerUseError):
        _send(command, facts, native)
    native.execute.assert_not_awaited()


@pytest.mark.parametrize("foreground", [None, True, False])
def test_background_must_be_positively_established_for_same_window(foreground):
    command, _ = _plan()
    guard = BackgroundClick(command.target)
    row = {"selector": "id", "window": {"instance": "process", "window": "window", "surface": "surface"},
           "appIsForeground": foreground}
    catalogue = {"session": "session", "platform": "macos", "windows": [row]}
    if foreground is False:
        guard.verify_owner(catalogue, "id")
    else:
        with pytest.raises(ComputerUseError):
            guard.verify_owner(catalogue, "id")
    with pytest.raises(ComputerUseError):
        guard.verify_owner(catalogue, "other")
    with pytest.raises(ComputerUseError):
        guard.verify_owner({**catalogue, "session": "other"}, "id")


def test_zero_element_cannot_launch_an_unbound_app(monkeypatch):
    from computer_use import Computer
    from computer_use_mcp.background_click import execute

    with Computer(allow_global_input=False) as computer:
        app = computer.app("Editor")
        run = {"backgroundClick": "deferred"}
        dispatch = AsyncMock(side_effect=AssertionError("unbound application"))
        monkeypatch.setattr(app._controller, "run", dispatch)
        with pytest.raises(ComputerUseError):
            execute("app.element(0).click()", {"app": app, "computer": computer}, computer, run)
        dispatch.assert_not_awaited()
        assert run["backgroundClick"] == "deferred"


@pytest.mark.parametrize("ref", [0, 42])
@pytest.mark.parametrize("foreground", [False, True])
def test_sync_worker_retains_constraint_on_sdk_session_thread(monkeypatch, foreground, ref):
    from computer_use import Computer
    from computer_use.interaction.agent.requests import ActOnElement, ResolveElement
    from computer_use.native.scopes import RunningApplication
    from computer_use_mcp.background_click import execute

    command, facts = _plan()
    window = {"instance": "process", "window": "window", "surface": "surface"}
    row = {"selector": "id", "window": window, "appIsForeground": False}
    catalogue = {"session": "session", "platform": "macos", "windows": [row]}
    if foreground:
        facts = replace(facts, input=InputContext(foreground_surface="surface"))
    native = SimpleNamespace(execute=AsyncMock(return_value=object()))

    async def respond(request):
        if isinstance(request, ResolveElement):
            assert type(request.target) is int and request.target == ref
            return {"binding": command.target}
        assert isinstance(request, ActOnElement)
        resolved = SimpleNamespace(bound=SimpleNamespace(operation="write"), target=SimpleNamespace(facts=facts))
        unit = SimpleNamespace(command=command, plan=SimpleNamespace(resolved=resolved))
        invocation = SimpleNamespace(unit=unit, budget=200)
        return await send_native_unit(invocation, native, SimpleNamespace(steps=[]))

    with Computer(allow_global_input=False) as computer:
        app = computer.app("Editor")
        controller = app._controller
        app._executor.call(setattr, controller.state(app), "running", RunningApplication("id", "Editor", "session"))
        monkeypatch.setattr(controller, "run", respond)
        monkeypatch.setattr(controller.reader.directory, "window_catalogue", AsyncMock(return_value=catalogue))
        scripted = (f"computer.app('Editor').element({ref}).click()", {"computer": computer}, computer)
        run = {"backgroundClick": "deferred"}
        if foreground:
            with pytest.raises(ComputerUseError):
                execute(*scripted, run)
            native.execute.assert_not_awaited()
            assert run["backgroundClick"] == "deferred"
        else:
            execute(*scripted, run)
            native.execute.assert_awaited_once()
            assert run["backgroundClick"] == "attempted"
