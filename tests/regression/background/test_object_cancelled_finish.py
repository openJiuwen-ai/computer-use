# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A returned object action survives cancellation while the native scope is closing."""

import asyncio
import threading

import pytest
from computer_use import Computer
from computer_use.client.execution import ExecutionCancellation, execution_scope
from computer_use.interaction.write.request.observation import WriteWithObservation
from computer_use.session import events
from computer_use_mcp import runtime

from regression.background.test_macos_fixed_image_scope import _replay_element_click


async def cancel_from_other_thread(cancellation, original):
    caller = threading.Thread(target=cancellation.cancel)
    caller.start()
    try:
        await asyncio.Future()
    except asyncio.CancelledError as error:
        original.append(error)
        raise
    finally:
        caller.join()


def cancelled_click(monkeypatch, computer, cancellation, original):
    controller, resolve, methods, deliveries = _replay_element_click(monkeypatch, "press-only", computer)
    request = controller.transport.request

    async def wire(method, params, metadata):
        if method != "finish":
            return await request(method, params, metadata)
        methods.append(method)
        assert methods == ["begin", "inspect", "execute", "finish"] and deliveries == ["press"]
        await cancel_from_other_thread(cancellation, original)

    monkeypatch.setattr(controller.transport, "request", wire)
    return resolve


def test_object_cancelled_finish_preserves_the_returned_step(monkeypatch):
    published, original = [], []
    cancellation = ExecutionCancellation()
    monkeypatch.setattr(events, "_action_handler", published.append)
    with Computer(allow_global_input=False) as computer:
        resolve = cancelled_click(monkeypatch, computer, cancellation, original)
        with execution_scope(computer._executor, cancellation), pytest.raises(asyncio.CancelledError) as caught:
            resolve().click()

    assert caught.value is original[0]
    attempt, = caught.value.impact["attempts"]
    assert (attempt.dispatch, attempt.cleanup) == ("dispatched", "complete")
    receipt = caught.value.action_receipt
    assert receipt.impact == caught.value.impact and receipt.intent == "click"
    assert receipt.target == "Window 0 / Element 15" and receipt.detail == "Input dispatched"
    assert caught.value.scope_cleanup == "unknown"
    assert caught.value.__notes__ == ["Action already dispatched: Input dispatched", "Scope cleanup: unknown."]
    assert published == [{**receipt, "scope_cleanup": "unknown"}]


def test_mcp_object_cancelled_finish_publishes_the_returned_step_once(monkeypatch):
    monkeypatch.setattr(events, "_action_handler", None)
    monkeypatch.setattr(runtime, "require_image_delivery", lambda: None)
    for name in ("set_execution_guard", "set_diagnostic_handler", "set_text_page_handler", "set_observation_handler"):
        monkeypatch.setattr(runtime, name, lambda _handler: None)

    async def scenario():
        cancellation, original = ExecutionCancellation(), []

        def factory():
            computer = Computer(allow_global_input=False)
            computer.fixture_element = cancelled_click(monkeypatch, computer, cancellation, original)
            return computer

        host = runtime.Runtime(lambda _message: None, computer_factory=factory)
        try:
            result = await host.execute(
                {"code": "computer.fixture_element().click()", "executionId": "click-finish"}, cancellation=cancellation
            )
        finally:
            await host.close()
        assert len(original) == 1 and result["isError"] is True
        receipt, = result["_meta"]["computer-use"]["receipts"]
        assert (receipt["intent"], receipt["target"]) == ("click", "Window 0 / Element 15")
        assert receipt["status"] == "dispatched" and receipt["impact"]["attempts"][0]["cleanup"] == "complete"
        text, = result["content"]
        assert text["text"].count("Action [dispatched]") == 1 and "Scope cleanup: unknown." in text["text"]

    asyncio.run(scenario())


def test_later_cancelled_inspection_does_not_republish_the_previous_click(monkeypatch):
    cancellation, original, published = ExecutionCancellation(), [], []
    monkeypatch.setattr(events, "_action_handler", published.append)

    async def no_followup(_pipeline, _request, observed, *_args, **_kwargs):
        return observed

    monkeypatch.setattr(WriteWithObservation, "observe", no_followup)
    with Computer(allow_global_input=False) as computer:
        controller, resolve, methods, deliveries = _replay_element_click(monkeypatch, "press-only", computer)
        element = resolve()
        assert element.click().status == "dispatched"
        assert len(published) == 1 and deliveries == ["press"]
        request = controller.transport.request

        async def wire(method, params, metadata):
            if method == "inspect":
                methods.append(method)
                await cancel_from_other_thread(cancellation, original)
            if method == "finish":
                methods.append(method)
                return {"cleanup": "unknown"}
            return await request(method, params, metadata)

        monkeypatch.setattr(controller.transport, "request", wire)
        with execution_scope(computer._executor, cancellation), pytest.raises(asyncio.CancelledError) as caught:
            element.click()

    assert controller.port.calls.retired
    assert caught.value is original[0] and not hasattr(caught.value, "action_receipt")
    assert methods == ["begin", "inspect", "execute", "finish", "begin", "inspect", "finish"]
    assert deliveries == ["press"] and len(published) == 1
