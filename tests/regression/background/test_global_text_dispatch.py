# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from computer_use import Computer, ComputerUseError
from computer_use.client.execution import ExecutionCancellation, execution_scope
from computer_use.native.contracts import Confirmation, Dispatch, GlobalTarget, OpenedOperation, StepResult
from computer_use.session import events
from computer_use_mcp import runtime


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_advertised_raw_click_uses_screen_point_without_a_capture(monkeypatch, platform):
    scope = GlobalTarget("negotiated-pointer")
    step = StepResult(scope, Dispatch.DISPATCHED, "Click posted")
    execute = AsyncMock(return_value=step)

    @asynccontextmanager
    async def operation(target, remaining, *, intent):
        assert target == scope and remaining() > 0
        assert intent.global_input and (intent.parameters["x"], intent.parameters["y"]) == (-90, 25)
        assert "windowPoint" not in intent.parameters
        yield OpenedOperation("operation", target)

    with Computer() as computer:
        port = computer._controller.port
        monkeypatch.setattr(port.connection, "_hello", {
            "session": scope.session, "platform": platform,
            "capabilities": ["nativeGlobalInput", "nativeGlobalInputIntentsV1", "nativeGlobalInput:click"],
        })
        monkeypatch.setattr(port, "connect", AsyncMock(return_value=scope))
        monkeypatch.setattr(port.calls, "operation", operation)
        monkeypatch.setattr(port, "execute_global", execute)
        assert computer.click(at=(-90, 25)).status == "dispatched"
        execute.assert_awaited_once()
        with pytest.raises(ComputerUseError) as caught:
            computer.press_key("Return")
        assert caught.value.code == "unsupported_operation" and caught.value.effect == "none"
        execute.assert_awaited_once()


@pytest.mark.parametrize("method", ["type_text", "paste"])
@pytest.mark.parametrize("text", ["", "x"])
def test_global_text_accepts_confirmed_no_dispatch_only_for_empty_input(monkeypatch, method, text):
    scope = GlobalTarget("global-text")
    step = StepResult(scope, Dispatch.NOT_DISPATCHED, "No events sent.", confirmation=Confirmation.CONFIRMED)
    execute = AsyncMock(return_value=step)

    @asynccontextmanager
    async def operation(target, _remaining, *, intent):
        assert target == scope and intent.global_input and intent.parameters["text"] == text
        yield OpenedOperation("operation", target)

    with Computer(allow_global_input=False) as computer:
        port = computer._controller.port
        monkeypatch.setattr(port.connection, "_hello", {"session": scope.session, "platform": "macos", "capabilities": []})
        monkeypatch.setattr(port, "connect", AsyncMock(return_value=scope))
        monkeypatch.setattr(port.calls, "operation", operation)
        monkeypatch.setattr(port, "execute_global", execute)
        if text:
            with pytest.raises(ComputerUseError) as caught:
                getattr(computer, method)(text)
            assert caught.value.effect == "none"
        else:
            result = getattr(computer, method)(text)
            assert result.status == "verified" and result.observation_status == "not_requested"
            assert result.impact.global_input_allowed is False
            assert result.impact.attempts[0].dispatch == "notDispatched"
            assert result.impact.attempts[0].preparation == ()
        execute.assert_awaited_once()


@pytest.mark.parametrize("method", ["scroll", "press_key", "paste"])
@pytest.mark.parametrize(
    ("dispatch", "unit_cleanup", "scope_cleanup", "code"),
    [
        ("dispatched", "complete", "unknown", None),
        ("partial", "failed", "complete", "input_unavailable"),
        ("partial", "failed", "unknown", "input_unavailable"),
    ],
)
def test_global_scope_cleanup_preserves_the_exact_returned_step(
    monkeypatch, method, dispatch, unit_cleanup, scope_cleanup, code,
):
    target = {"session": "global-cleanup", "global": True}
    hello = {"session": target["session"], "platform": "macos", "capabilities": []}
    calls = []
    native_detail = "Native unit cleanup completed." if code is None else "Original release could not be delivered."

    async def wire(name, request, _metadata):
        calls.append(name)
        if name == "begin":
            assert request["target"] == target
            assert request["intent"]["globalInput"] is True
            return {"operation": "operation", "target": target}
        if name == "execute":
            assert request["command"] == {
                "kind": "global_input", "primitiveId": "global", "target": target, "foreground": False,
            }
            return {
                "target": target, "dispatch": dispatch, "detail": native_detail, "preparation": [],
                "confirmation": "notRequested", "cleanup": unit_cleanup, "errorCode": code,
                "retryReason": None, "context": None,
            }
        assert name == "finish"
        return {"cleanup": scope_cleanup}

    with Computer(allow_global_input=True) as computer:
        port = computer._controller.port
        connection = port.connection
        monkeypatch.setattr(connection, "_hello", hello)
        monkeypatch.setattr(connection, "connect", AsyncMock(return_value=hello))
        monkeypatch.setattr(connection, "request", wire)
        arguments, keywords = {
            "scroll": (("right",), {"at": (-124, 50), "pages": 0.25}),
            "press_key": (("Return",), {}),
            "paste": (("scratch",), {}),
        }[method]
        with pytest.raises(ComputerUseError) as caught:
            getattr(computer, method)(*arguments, **keywords)

        error = caught.value
        attempt, = error.impact["attempts"]
        assert error.impact.attempts[0].dispatch == dispatch
        with pytest.raises(TypeError):
            attempt["dispatch"] = "dispatched"
        assert calls == ["begin", "execute", "finish"]
        assert attempt["dispatch"] == dispatch
        assert attempt["cleanup"] == unit_cleanup
        assert error.scope_cleanup == ("unknown" if scope_cleanup == "unknown" else None)
        assert port.calls.retired == (scope_cleanup == "unknown")
        if code is None:
            assert (error.code, error.effect) == ("execution_unknown", "possible")
            assert error.action_receipt.status == "dispatched"
            assert error.action_receipt.detail == native_detail
            assert error.action_receipt.impact.attempts[0].cleanup == unit_cleanup
        else:
            assert (error.code, error.effect, error.detail) == (code, "partial", native_detail)
            assert error.action_receipt is None


def install_cancelled_global_wire(monkeypatch, computer, cancellation, cancel_at):
    target = {"session": "global-cancel", "global": True}
    hello = {"session": target["session"], "platform": "macos", "capabilities": []}
    calls, original = [], []

    async def wire(method, request, _metadata):
        calls.append(method)
        if method == cancel_at:
            asyncio.get_running_loop().call_soon(cancellation.cancel)
            try:
                await asyncio.Future()
            except asyncio.CancelledError as error:
                original.append(error)
                raise
        if method == "begin":
            assert request["target"] == target
            return {"operation": "operation", "target": target}
        if method == "execute":
            assert request["command"]["target"] == target
            return {
                "target": target, "dispatch": "dispatched", "detail": "Original wheel dispatched.", "preparation": [],
                "confirmation": "notRequested", "cleanup": "complete", "errorCode": None,
                "retryReason": None, "context": None,
            }
        assert method == "finish"
        return {"cleanup": "complete"}

    connection = computer._controller.port.connection
    monkeypatch.setattr(connection, "_hello", hello)
    monkeypatch.setattr(connection, "connect", AsyncMock(return_value=hello))
    monkeypatch.setattr(connection, "request", wire)
    return calls, original


@pytest.mark.parametrize(("cancel_at", "host_failure"), [("execute", False), ("finish", False), ("finish", True)])
def test_global_cancellation_preserves_only_a_returned_step(monkeypatch, cancel_at, host_failure):
    cancellation = ExecutionCancellation()
    published = []

    def publish(receipt):
        published.append(receipt)
        if host_failure:
            raise RuntimeError("Output transport closed")

    monkeypatch.setattr(events, "_action_handler", publish)
    with Computer(allow_global_input=True) as computer:
        calls, original = install_cancelled_global_wire(monkeypatch, computer, cancellation, cancel_at)
        with execution_scope(computer._executor, cancellation), pytest.raises(asyncio.CancelledError) as caught:
            computer.scroll("right", at=(-124, 50), pages=0.25)

    assert caught.value is original[0]
    assert calls == ["begin", "execute", "finish"]
    attempt, = caught.value.impact["attempts"]
    if cancel_at == "execute":
        assert attempt["dispatch"] == "unknown"
        assert not hasattr(caught.value, "action_receipt")
        assert not published
    else:
        assert attempt["dispatch"] == "dispatched" and attempt["cleanup"] == "complete"
        assert caught.value.action_receipt.detail == "Original wheel dispatched."
        assert caught.value.action_receipt.impact.attempts[0].cleanup == "complete"
        assert caught.value.scope_cleanup == "unknown"
        assert "Action already dispatched: Original wheel dispatched." in caught.value.__notes__
        assert ("Action receipt could not be published." in caught.value.__notes__) is host_failure
        assert len(published) == 1
        assert published[0] is caught.value.action_receipt
        assert published[0]["scope_cleanup"] == "unknown"


@pytest.mark.parametrize("cancel_at", ["execute", "finish"])
def test_mcp_global_cancellation_displays_only_a_returned_step(monkeypatch, cancel_at):
    # Keep the real action callback and tool execution. Other runtime callbacks
    # mutate process-wide observation state unrelated to an explicit global write.
    monkeypatch.setattr(events, "_action_handler", None)
    monkeypatch.setattr(runtime, "require_image_delivery", lambda: None)
    for name in ("set_execution_guard", "set_diagnostic_handler", "set_text_page_handler", "set_observation_handler"):
        monkeypatch.setattr(runtime, name, lambda _handler: None)

    async def scenario():
        cancellation = ExecutionCancellation()
        calls = []

        def factory():
            computer = Computer(allow_global_input=True)
            sequence, _ = install_cancelled_global_wire(monkeypatch, computer, cancellation, cancel_at)
            calls.append(sequence)
            return computer

        messages = []
        host = runtime.Runtime(messages.append, computer_factory=factory)
        try:
            message = {"code": "computer.scroll('right', at=(-124, 50), pages=.25)", "executionId": "global-cancel"}
            result = await host.execute(message, cancellation=cancellation)
        finally:
            await host.close()

        assert result["isError"] is True
        assert calls == [["begin", "execute", "finish"]]
        receipts = result["_meta"]["computer-use"]["receipts"]
        streamed = [message["receipt"] for message in messages if "receipt" in message]
        if cancel_at == "execute":
            assert receipts == streamed == [] and result["content"] == []
        else:
            receipt, = receipts
            assert receipt["status"] == "dispatched" and receipt["detail"] == "Original wheel dispatched."
            assert receipt["impact"]["attempts"][0]["cleanup"] == "complete"
            # The returned input unit completed its own cleanup. Cancellation
            # interrupted the later finish request for the enclosing scope.
            (prefix,) = streamed
            assert prefix["status"] == receipt["status"] and prefix["number"] == 1
            assert prefix["scope_cleanup"] == receipt["scope_cleanup"] == "unknown"
            text, = result["content"]
            assert text["text"].count("Action [dispatched]") == 1
            assert "Scope cleanup: unknown." in text["text"]

    asyncio.run(scenario())
