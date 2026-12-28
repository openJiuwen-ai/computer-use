# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from computer_use import Computer, ComputerUseError
from computer_use.client.targets import Target
from computer_use.native.contracts import Binding, Confirmation, Dispatch, GlobalTarget, OpenedOperation, StepResult
from computer_use.native.transport import encode_target


def macos_driver(monkeypatch, computer, scope, *, window_click):
    port = computer._controller.port
    capabilities = ["nativeGlobalInputIntentsV1", "nativeGlobalInput:click"]
    if window_click:
        capabilities.append("nativeGlobalWindowClickV1")
    monkeypatch.setattr(port.connection, "_hello", {
        "session": scope.session, "platform": "macos", "capabilities": capabilities,
    })
    monkeypatch.setattr(port, "connect", AsyncMock(return_value=scope))
    monkeypatch.setattr(port, "locate_point", AsyncMock(return_value=(900, 500)))
    monkeypatch.setattr(port, "execute_global", AsyncMock(return_value=StepResult(scope, Dispatch.DISPATCHED, "Click posted")))
    return port


def test_macos_window_click_keeps_original_window_until_global_dispatch(monkeypatch):
    scope = GlobalTarget("window-click")
    binding = Binding(scope.session, "instance", "window", "surface", capture="image")
    with Computer() as computer:
        port = macos_driver(monkeypatch, computer, scope, window_click=True)

        @asynccontextmanager
        async def operation(target, remaining, *, intent):
            assert target == scope and intent.global_input
            assert intent.parameters["windowPoint"] == {"target": encode_target(binding), "point": {"x": 15, "y": 23}}
            assert "x" not in intent.parameters
            yield OpenedOperation("operation", target)

        monkeypatch.setattr(port.calls, "operation", operation)
        point = Target(computer._controller, computer.app("original"), binding, _point=(15, 23), _internal=True)
        result = computer.click(target=point)
        assert result.status == "dispatched" and result.impact.attempts[0].foreground_requested
        port.locate_point.assert_not_awaited()
        port.execute_global.assert_awaited_once()


def test_macos_desktop_image_stays_positional_on_a_driver_without_window_click(monkeypatch):
    scope = GlobalTarget("desktop-click")
    binding = Binding(scope.session, None, None, None, capture="desktop-image")
    with Computer() as computer:
        port = macos_driver(monkeypatch, computer, scope, window_click=False)

        @asynccontextmanager
        async def operation(target, remaining, *, intent):
            assert target == scope and (intent.parameters["x"], intent.parameters["y"]) == (900, 500)
            assert "windowPoint" not in intent.parameters
            yield OpenedOperation("operation", target)

        monkeypatch.setattr(port.calls, "operation", operation)
        point = Target(computer._controller, None, binding, _point=(15, 23), _internal=True)
        result = computer.click(target=point)
        assert not result.impact.attempts[0].foreground_requested
        port.locate_point.assert_awaited_once()
        port.execute_global.assert_awaited_once()


def test_macos_old_driver_cannot_flatten_a_window_click_into_a_desktop_click(monkeypatch):
    scope = GlobalTarget("window-click")
    binding = Binding(scope.session, "instance", "window", "surface", capture="image")
    with Computer() as computer:
        port = macos_driver(monkeypatch, computer, scope, window_click=False)
        point = Target(computer._controller, computer.app("original"), binding, _point=(15, 23), _internal=True)
        with pytest.raises(ComputerUseError) as failure:
            computer.click(target=point)
        assert failure.value.code == "unsupported_operation" and failure.value.effect == "none"
        port.locate_point.assert_not_awaited()
        port.execute_global.assert_not_awaited()


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_window_foreground_request_preserves_exact_window_without_a_click(monkeypatch, platform):
    from computer_use.session.interfaces import WindowIdentity
    from computer_use.session.windows import WindowEntry

    scope = GlobalTarget("show-window")
    with Computer() as computer:
        port = macos_driver(monkeypatch, computer, scope, window_click=True)
        port.connection._hello["platform"] = platform
        identity = WindowIdentity("root", "surface", "instance")
        entry = WindowEntry(scope.session, "app", "Editor", identity, {})
        windows = computer._controller.interfaces.windows
        monkeypatch.setattr(windows, "resolve", lambda ref, session: entry if (ref, session) == (7, scope.session) else None)
        with pytest.raises(ComputerUseError) as unsupported:
            computer.show_window(window=7)
        assert unsupported.value.code == "unsupported_operation"
        port.execute_global.assert_not_awaited()
        port.connection._hello["capabilities"].append("nativeGlobalInput:showWindow")

        @asynccontextmanager
        async def operation(target, remaining, *, intent):
            assert target == scope and intent.kind == "showWindow" and intent.global_input
            assert intent.parameters == {"window": encode_target(Binding(scope.session, "instance", "root", "surface"))}
            yield OpenedOperation("operation", target)

        monkeypatch.setattr(port.calls, "operation", operation)
        port.execute_global.return_value = StepResult(
            scope, Dispatch.NOT_DISPATCHED, "Already visible", confirmation=Confirmation.CONFIRMED
        )
        result = computer.show_window(window=7)
        assert result.status == "verified"
        assert result.impact.attempts[0].foreground_requested
        port.locate_point.assert_not_awaited()
        port.execute_global.assert_awaited_once()


def test_missing_desktop_point_explains_window_binding():
    with Computer() as computer, pytest.raises(ComputerUseError) as failure:
        computer.point((350, 460))
    assert failure.value.effect == "none" and failure.value.code == "stale_target"
    assert "app.point" in str(failure.value) and "window=" in str(failure.value)


def test_show_window_rejects_unknown_window_before_native_dispatch(monkeypatch):
    with Computer() as computer:
        port = macos_driver(monkeypatch, computer, GlobalTarget("fresh-session"), window_click=True)
        port.connection._hello["capabilities"].append("nativeGlobalInput:showWindow")
        with pytest.raises(ComputerUseError) as failure:
            computer.show_window(window=7)
        assert failure.value.code == "stale_target" and failure.value.effect == "none"
        port.execute_global.assert_not_awaited()
