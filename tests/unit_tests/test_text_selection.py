# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Literal selection binds an element even in a foreground control session."""

from contextlib import nullcontext
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import directory, setup, surface
from computer_use import ComputerUseError, Element
from computer_use.native.contracts import Binding
from computer_use.native.transport import encode_target
from computer_use.protocol.execution import decode_begin
from computer_use.session.observation import CapturedTextDocument, lazy_observation


@pytest.fixture
def selection():
    controller, app = setup(surface("a"))
    controller.transport.retain_session = lambda _: nullcontext()
    controller.transport.capabilities = ("nativeTextSelectionV1",)
    controller.reader.directory._query = AsyncMock(return_value=directory(surface("a")))
    controller.interfaces.read = AsyncMock(return_value=lazy_observation(CapturedTextDocument("selected")))
    controller.engine.execute = AsyncMock(return_value={"status": "verified", "target": "field", "detail": "confirmed"})
    target = Binding("session", "owner:a", "a", "surface:a", node="node:a")
    element = Element(controller, app, {"binding": target}, _internal=True)
    return controller, element, target


@pytest.mark.parametrize("mode", ["default", "foreground"])
def test_public_literal_selection_preserves_the_exact_element_and_text(selection, mode):
    controller, element, target = selection
    controller.input_mode = mode
    value = "⚡️🎹  a\tb\n"
    result = element.select_text(" a\t", expected_value=value, observe=False)
    assert result.status == "verified" and result.observation_status == "not_requested"
    controller.interfaces.read.assert_not_awaited()
    controller.engine.execute.assert_awaited_once()
    intent, binding = controller.engine.execute.await_args.args
    assert binding == target and not intent.global_input
    assert intent.kind == "selectText" and intent.parameters == {"text": " a\t", "expectedValue": value}
    request = {
        "mode": "write",
        "target": encode_target(binding),
        "intent": {"kind": intent.kind, "parameters": dict(intent.parameters)},
    }
    assert decode_begin(request)["intent"]["kind"] == "selectText"


@pytest.mark.parametrize("text,value", [("", "ab"), ("absent", "ab"), ("aa", "aaa"), ("é", "e\u0301"), (3, "3")])
def test_invalid_or_ambiguous_text_has_no_effect(selection, text, value):
    controller, element, _ = selection
    with pytest.raises(ComputerUseError) as caught:
        element.select_text(text, expected_value=value)
    assert caught.value.effect == "none"
    controller.engine.execute.assert_not_awaited()


def test_unavailable_driver_does_not_degrade_to_key_input(selection):
    controller, element, _ = selection
    controller.transport.capabilities = ()
    with pytest.raises(ComputerUseError) as caught:
        element.select_text("doc", expected_value="document")
    assert caught.value.code == "unsupported_operation"
    controller.engine.execute.assert_not_awaited()


def test_selection_never_repeats_a_possible_effect(selection):
    controller, element, _ = selection
    controller.engine.execute.side_effect = ComputerUseError(
        {
            "code": "execution_unknown",
            "effect": "possible",
            "target": "field",
            "detail": "selection confirmation unavailable",
        }
    )
    with pytest.raises(ComputerUseError) as caught:
        element.select_text("doc", expected_value="document", observe=False)
    assert caught.value.effect == "possible"
    controller.engine.execute.assert_awaited_once()


@pytest.mark.parametrize("outcome", ["verified", "missing", "unknown"])
def test_execution_has_no_keyboard_fallback_or_second_attempt(outcome):
    import asyncio
    from dataclasses import replace

    from computer_use.interaction.write.engine import Engine
    from computer_use.native.contracts import Channel, Confirmation, Dispatch, Intent, StepResult
    from regression.test_text_input_routes import EDITOR, KEYS, TARGET, RecordingPort, observed

    intent = Intent("selectText", {"text": "a", "expectedValue": "ab"})
    route = replace(EDITOR, channel=Channel.OBJECT)
    facts = observed(KEYS) if outcome == "missing" else observed(KEYS, route)
    result = (
        StepResult(TARGET, Dispatch.DISPATCHED, "selected", confirmation=Confirmation.CONFIRMED)
        if outcome == "verified"
        else StepResult(TARGET, Dispatch.UNKNOWN, "no reply", error_code="execution_unknown")
    )
    port = RecordingPort([facts], [result])
    if outcome == "verified":
        assert asyncio.run(Engine(port).execute(intent, TARGET))["status"] == "verified"
    else:
        with pytest.raises(ComputerUseError):
            asyncio.run(Engine(port).execute(intent, TARGET))
    assert [cmd.primitive for cmd in port.commands] == ([] if outcome == "missing" else [route])
