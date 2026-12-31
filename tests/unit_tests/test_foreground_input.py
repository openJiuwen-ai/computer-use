# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Foreground mode must keep the original address all the way to the physical driver."""

import asyncio
from contextlib import asynccontextmanager, nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import directory, setup, surface
from computer_use import Computer, ComputerUseError, Element
from computer_use.client.targets import Target
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.request.model import ActionPlan
from computer_use.interaction.write.request.pipeline import ExecuteNativeWrite
from computer_use.native.contracts import (
    Binding,
    Dispatch,
    GlobalTarget,
    InputEffect,
    Intent,
    Knowledge,
    NativeImpact,
    OpenedOperation,
    StepResult,
)
from computer_use.native.transport import encode_target
from computer_use.pipeline import Control
from computer_use.protocol.execution import decode_begin

WINDOW = Binding("session", "app", "window", "surface")
ELEMENT = Binding("session", "app", "window", "surface", node="editor")
IMAGE = Binding("session", "app", "window", "surface", capture="capture")
SCOPE = GlobalTarget("session")


def setup_port(monkeypatch, computer, platform):
    port = computer._controller.port
    capabilities = ["nativeGlobalInputIntentsV1", "nativeGlobalWindowClickV1", "nativeForegroundInputV1",
                    "nativeGlobalInput:scroll", "nativeGlobalInput:drag", "nativeGlobalInput:click"]
    monkeypatch.setattr(port.connection, "_hello", {
        "session": "session", "platform": platform, "capabilities": capabilities,
    })
    monkeypatch.setattr(port, "connect", AsyncMock(return_value=SCOPE))
    monkeypatch.setattr(port, "locate_point", AsyncMock(side_effect=AssertionError("premature screen coordinates")))
    monkeypatch.setattr(port, "execute_global", AsyncMock(return_value=StepResult(SCOPE, Dispatch.DISPATCHED, "posted")))

    @asynccontextmanager
    async def operation(target, remaining, *, intent):
        assert target == SCOPE and intent.global_input
        decode_begin({"mode": "write", "target": encode_target(target), "intent": port._intent_payload(intent, target)})
        yield OpenedOperation("operation", target)

    monkeypatch.setattr(port.calls, "operation", operation)
    monkeypatch.setattr(computer._controller.engine, "execute", AsyncMock(side_effect=AssertionError("directed input")))
    return port


def write(computer, binding, kind, params):
    owner = SimpleNamespace()
    request = ExecuteAction(owner, Intent(kind, params), binding)
    plan = ActionPlan(request, target=binding, remaining=lambda: 1234)
    return asyncio.run(ExecuteNativeWrite(computer._controller, borrowed=True).arun(plan, Control()))


@pytest.mark.parametrize("platform", ["windows", "macos"])
@pytest.mark.parametrize(("kind", "target", "params", "point"), [
    ("click", ELEMENT, {"button": "right", "count": 2}, None),
    ("click", IMAGE, {"x": 40, "y": 23, "pointerOnly": True}, {"x": 40, "y": 23}),
    ("scroll", ELEMENT, {"direction": "down", "pages": 2}, None),
    ("drag", IMAGE, {"fromX": 10, "fromY": 3, "toX": 160, "toY": 4}, {"x": 10, "y": 3}),
    ("key", IMAGE, {"key": "Enter", "at": {"x": 4, "y": 8}}, {"x": 4, "y": 8}),
    ("insert", WINDOW, {"text": "你好"}, None),
    ("key", ELEMENT, {"key": "Home"}, None),
    ("paste", ELEMENT, {"text": "a"}, None),
    ("replace", ELEMENT, {"text": ""}, None),
    ("focus", ELEMENT, {}, None),
    ("openMenu", ELEMENT, {}, None),
    ("action", ELEMENT, {"action": "Action"}, None),
])
def test_foreground_bound_write(monkeypatch, platform, kind, target, params, point):
    with Computer(input_mode="foreground") as computer:
        port = setup_port(monkeypatch, computer, platform)
        result = write(computer, target, kind, params)
        port.execute_global.assert_awaited_once()
        _, scope, intent, timeout = port.execute_global.await_args.args
        assert (scope, intent.kind, timeout) == (SCOPE, kind, 1234)
        assert intent.parameters["windowPoint"] == {"target": encode_target(target), "point": point}
        if kind == "drag":
            assert intent.parameters["windowEnd"] == {"target": encode_target(IMAGE), "point": {"x": 160, "y": 4}}
        assert "pointerOnly" not in intent.parameters
        assert result["status"] == "dispatched" and result["intent"] == kind
        assert result["impact"]["attempts"][0]["foreground_requested"]


def test_foreground_does_not_override_permission_or_replay(monkeypatch):
    with Computer(allow_global_input=False, input_mode="foreground") as computer:
        port = setup_port(monkeypatch, computer, "windows")
        with pytest.raises(ComputerUseError) as error:
            write(computer, ELEMENT, "click", {})
        assert error.value.code == "permission_required"
        port.execute_global.assert_not_called()
    with Computer(input_mode="foreground") as computer:
        port = setup_port(monkeypatch, computer, "macos")
        port.execute_global.return_value = StepResult(SCOPE, Dispatch.PARTIAL, "a down was posted")
        with pytest.raises(ComputerUseError) as error:
            write(computer, ELEMENT, "replace", {"text": "change"})
        assert error.value.effect == "partial"
        port.execute_global.assert_awaited_once()


def test_mode_is_per_session_and_original_screen_input_is_unchanged(monkeypatch):
    with pytest.raises(ValueError):
        Computer(input_mode="maybe")
    with Computer(input_mode="foreground") as foreground, Computer() as default:
        assert default._controller.input_mode == "default"
        port = setup_port(monkeypatch, foreground, "macos")
        foreground.click(at=(-12, 9))
        intent = port.execute_global.await_args.args[2]
        assert (intent.parameters["x"], intent.parameters["y"]) == (-12, 9)
        point = Target(foreground._controller, foreground.app("window"), IMAGE, _point=(12, 9), _internal=True)
        foreground.scroll("down", at=point)
        assert port.execute_global.await_args.args[2].parameters["windowPoint"]["target"] == encode_target(IMAGE)


@pytest.mark.parametrize("platform", ["linux", "macos", "windows"])
def test_incompatible_driver_never_uses_object_fallback(monkeypatch, platform):
    with Computer(input_mode="foreground") as computer:
        port = setup_port(monkeypatch, computer, platform)
        if platform != "linux":
            port.connection._hello["capabilities"].remove("nativeForegroundInputV1")
        with pytest.raises(ComputerUseError) as error:
            write(computer, ELEMENT, "key", {"key": "Left"})
        assert error.value.code == "unsupported_operation"
        port.execute_global.assert_not_called()
        computer._controller.engine.execute.assert_not_called()


def test_agent_mode_reaches_mcp():
    from computer_use_mcp.instructions import input_description

    from computer_use_agent.config import AgentConfig

    instructions = input_description("foreground")
    assert "Foreground mode is enabled" in instructions
    assert "app.read() brings" in instructions
    assert "allow_foreground=False" in instructions
    assert "Reads do not select a window" not in instructions
    assert "macOS reads in the background" not in instructions
    assert "Foundation" in instructions and "field.type_text(value, replace=True)" in instructions
    assert "Only Computer requests global" not in input_description("foreground")
    assert "Only Computer requests global" in input_description("default")
    assert AgentConfig(input_mode="foreground").mcp_config().args[-2:] == ("--input-mode", "foreground")


@pytest.mark.parametrize("available,method,pressed", [
    (True, "activate", True),
    (True, "activate", False),
    (True, "click", False),
    (True, "pointer_first", True),
    (True, "pointer_first", False),
    (False, "pointer_first", False),
    (False, "activate", False),
])
def test_activation_is_an_opt_in_on_the_original_element(available, method, pressed):
    controller, app = setup(surface("a"))
    controller.input_mode = "foreground"
    controller.transport.retain_session = lambda _: nullcontext()
    controller.transport.capabilities = ["nativeGlobalWindowClickV1"]
    if available:
        controller.transport.capabilities.extend(["nativeForegroundElementActivationV1", "nativePointerFirstActivationV1"])
    controller.reader.directory._query = AsyncMock(return_value=directory(surface("a")))
    controller.interfaces.read = AsyncMock(side_effect=AssertionError("unexpected observation"))
    port = controller.port
    port.connect = AsyncMock(return_value="session")
    mechanism = (
        ("element", "accessibility", "AXPress") if pressed else ("mouse", "globalHID", "CGEvent.post.cghidEventTap")
    )
    effect = InputEffect("input", *mechanism, "invoked")
    impact = NativeImpact("complete", (effect,), Knowledge.NO, "notUsed")
    port.execute_global = AsyncMock(return_value=StepResult(SCOPE, Dispatch.DISPATCHED, "sent", impact=impact))

    @asynccontextmanager
    async def operation(target, remaining, *, intent):
        assert target == SCOPE and intent.global_input
        decode_begin({"mode": "write", "target": encode_target(target), "intent": port._intent_payload(intent, target)})
        yield OpenedOperation("operation", target)

    port.calls.operation = operation
    target = Binding("session", "owner:a", "a", "surface:a", node="node:a")
    element = Element(controller, app, {"binding": target}, _internal=True)
    if method == "pointer_first":
        result = element.activate(observe=False, pointer_first=True)
    else:
        result = getattr(element, method)(observe=False)
    port.execute_global.assert_awaited_once()
    intent = port.execute_global.await_args.args[2]
    assert intent.kind == "click"
    expected = {"button": "left", "count": 1, "windowPoint": {"target": encode_target(target), "point": None}}
    if available and method != "click":
        expected["preferPress"] = method == "activate"
    assert intent.parameters == expected
    assert result.status == "dispatched" and result.observation_status == "not_requested"
    controller.interfaces.read.assert_not_awaited()
    actual, = result.impact.attempts[0].actual.effects
    assert (actual.device, actual.transport, actual.mechanism) == mechanism
    assert actual.stage == "input" and actual.state == "invoked"


def test_activation_does_not_repeat_an_uncertain_axpress(monkeypatch):
    with Computer(input_mode="foreground") as computer:
        port = setup_port(monkeypatch, computer, "macos")
        port.execute_global.return_value = StepResult(
            SCOPE, Dispatch.UNKNOWN, "foreground action returned AX error", error_code="input_unavailable"
        )
        with pytest.raises(ComputerUseError) as error:
            write(computer, ELEMENT, "click", {"button": "left", "count": 1, "preferPress": True})
        assert error.value.effect == "possible"
        port.execute_global.assert_awaited_once()
