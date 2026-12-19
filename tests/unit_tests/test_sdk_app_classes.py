# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind application-specific methods to an existing SDK receiver."""

from unittest.mock import Mock

import pytest
from computer_use import App, Computer, ComputerUseError
from computer_use.session.interfaces import ApplicationEntry


class Calculator(App):
    def enter(self):
        return self.press_key("Return")


class LoggedApp(App):
    def press_key(self, key):
        return "logged " + super().press_key(key)


def test_nested_from_app_preserves_the_selected_window_and_session(monkeypatch):
    with Computer(allow_global_input=False) as computer:
        window = computer.app(window_title="My document")
        requests = []

        async def record(request):
            requests.append(request)
            return request.method

        monkeypatch.setattr(window._controller, "run", record)
        calculator = Calculator.from_app(LoggedApp.from_app(window))
        assert Calculator.from_app(calculator) is calculator
        assert not requests
        assert calculator.enter() == "logged press_key"
        (request,) = requests
        assert request.owner is window
        with pytest.raises(ComputerUseError, match="application scope"):
            calculator.reopen()
        with pytest.raises(TypeError, match="App"):
            Calculator.from_app("My document")
    with pytest.raises(RuntimeError, match="closed"):
        calculator.enter()


def test_explicit_app_class_and_provider_share_only_handles_of_the_same_type():
    provider = Mock(return_value=Calculator)
    with Computer(app_provider=provider) as computer:
        base = computer.app("test.calc", app_class=App)
        provider.assert_not_called()
        typed = computer.app("test.calc")
        assert type(base) is App
        assert type(typed) is Calculator
        assert computer.app("test.calc", app_class=Calculator) is typed
        provider.assert_called_once_with("test.calc")
        provider.return_value = None
        assert computer.app("test.calc") is base
        provider.return_value = str
        with pytest.raises(TypeError, match="App"):
            computer.app("test.calc")


def test_provider_receives_stable_app_identifier_after_directory_refresh():
    provider = Mock(return_value=Calculator)
    with Computer(app_provider=provider) as computer:
        controller = computer._controller
        publish = controller.interfaces.references.publish
        session = controller.transport.session
        reference = publish(ApplicationEntry(session, "instance:1", "计算器", True, "test.calc"))
        assert publish(ApplicationEntry(session, "instance:1", "计算器", True)) == reference
        assert isinstance(computer.app(reference), Calculator)
        provider.assert_called_once_with("test.calc")
