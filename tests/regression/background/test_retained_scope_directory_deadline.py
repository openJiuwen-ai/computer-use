# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise a retained input after a bounded, read-only directory operation."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import ComputerUseError
from computer_use.interaction.read.acquisition.directory.service import NativeDirectory
from computer_use.interaction.write.request.observation import WriteWithObservation
from computer_use.native import lifecycle
from computer_use.protocol.session import failure_error
from computer_use.session.operations import OperationDeadlineExceeded, current_operation_budget

from regression.background.test_pointer_canvas_membership import _delivered_app, _member, _part


@pytest.mark.parametrize("kind", ["node", "pixel"])
@pytest.mark.parametrize("failure", [
    "driver-deadline", "local-deadline", "public-deadline", "cancelled", "partial", "cleanup",
    "permission", "disconnect", "transport-timeout",
])
def test_retained_click_after_directory_lease(monkeypatch, kind, failure):
    original = dict(_member("window"), node="root", accessibility=True)
    part = _part(original, 0, "red")
    app, _, _, _, write = _delivered_app(monkeypatch, [original], [part])
    node = replace(part.target, capture=None, node="original-node")
    app._instance.refs["41"] = {"binding": node, "scope_kind": "window"}
    connection = app._controller.transport
    directory = app._controller.reader.directory
    # Use the product read claim, request framing and cleanup. Replace only the driver endpoints.
    monkeypatch.setattr(directory, "scoped_surfaces", NativeDirectory.scoped_surfaces.__get__(directory))
    clock = [0.]
    monkeypatch.setattr(lifecycle, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    connection._hello["capabilities"].append("nativeDirectory")
    monkeypatch.setattr(connection, "connect", AsyncMock(return_value=connection._hello))
    calls = []

    async def request(method, params, options):
        calls.append(method)
        assert 0 < options["timeoutMs"] <= 30000
        if method == "begin":
            assert params["intent"]["kind"] == "read" and params["mode"] == "read"
            if failure == "local-deadline":
                clock[0] = 31.
            return {"operation": "read", "target": params["target"]}
        assert params["operation"] == "read"
        if method == "finish":
            return {"cleanup": "unknown" if failure == "cleanup" else "complete"}
        assert method == "inspect" and params["query"]["kind"] == "surfaces"
        if failure == "public-deadline":
            current_operation_budget().deadline = current_operation_budget().started
        if failure == "cancelled":
            raise asyncio.CancelledError()
        if failure == "disconnect":
            raise ConnectionError("driver disconnected")
        if failure == "transport-timeout":
            raise TimeoutError("reply unknown")
        code = "permission_required" if failure == "permission" else "deadline_exceeded"
        raise failure_error("inspect", {
            "code": code, "effect": "partial" if failure == "partial" else "none",
            "target": "directory", "detail": failure, "next": "refresh",
        })

    monkeypatch.setattr(connection, "request", request)

    async def no_related_observation(_service, _request, outcome, *_args):
        return outcome

    monkeypatch.setattr(WriteWithObservation, "observe", no_related_observation)
    click = app.element(41).click if kind == "node" else lambda: app.click(at=(1, 2))
    if failure in {"driver-deadline", "local-deadline"}:
        assert click()["status"] == "dispatched"
        write.assert_awaited_once()
        assert write.await_args.args[1] == (node if kind == "node" else part.target)
    else:
        expected = {
            "public-deadline": OperationDeadlineExceeded, "disconnect": ConnectionError,
            "cancelled": asyncio.CancelledError, "transport-timeout": TimeoutError,
        }.get(failure, ComputerUseError)
        with pytest.raises(expected) as caught:
            click()
        if failure == "permission":
            assert caught.value.code == "permission_required"
        if failure == "partial":
            assert caught.value.effect == "partial"
        if failure == "cleanup":
            assert caught.value.scope_cleanup == "unknown"
        write.assert_not_awaited()
    assert calls == (["begin", "finish"] if failure == "local-deadline" else ["begin", "inspect", "finish"])
