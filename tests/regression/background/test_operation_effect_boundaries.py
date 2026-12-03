# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Record native port effects across read, background startup and macOS object input."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from computer_use import ComputerUseError
from computer_use.client.factory import session_controller
from computer_use.diagnostics import local_failure


@pytest.mark.parametrize(("initially_running", "allow_launch"), [(True, True), (False, True), (False, False)])
def test_surface_read_limits_effects_to_an_authorized_background_startup(monkeypatch, initially_running, allow_launch):
    controller = session_controller(allow_global_input=True)
    transport = controller.transport
    hello = {
        "platform": "macos", "session": "session", "maxTimeoutMs": 5000, "globalInputAllowed": True,
        "capabilities": ["nativeOperations", "nativeDirectory", "nativeLaunch"],
    }
    monkeypatch.setattr(transport, "_hello", hello)
    monkeypatch.setattr(transport, "connect", AsyncMock(return_value=hello))
    app = {"id": "install", "displayName": "Fixture", "isRunning": initially_running, "identifier": "fixture",
           "path": "/Fixture.app", "matchKeys": ["path:/Fixture.app"]}
    running = {**app, "id": "running", "isRunning": True}
    events = []
    starts = []

    async def wire(method, params, _metadata):
        if method == "begin":
            intent = params.get("intent", {})
            events.append(("begin", params["mode"], intent.get("kind"), intent.get("globalInput", False)))
            return {"operation": str(len(events)), "target": params["target"]}
        if method == "finish":
            events.append(("finish",))
            return {"cleanup": "complete"}
        if method == "inspect":
            query = params["query"]
            events.append(("inspect", query["kind"]))
            if query["kind"] == "applications":
                return {
                    "kind": "applications", "platform": "macos", "session": "session",
                    "observed": {"id": "directory", "startedAt": 1, "completedAt": 2}, "stopReasons": [],
                    **{k: query[k] for k in ("installation", "path") if k in query},
                    "applications": [app, running] if starts else [app],
                }
            if query["kind"] == "launch":
                return {
                    "kind": "launch", "binding": params["target"], "observed": "launch-offer", "targetLabel": "Fixture",
                    "primitives": [{
                        "id": "start", "unit": "launch_application", "channel": "object", "supported": "yes",
                        "readiness": "yes", "pending": [], "globalInput": "no", "backgroundPreparation": "no",
                    }],
                }
            if query["kind"] == "surfaces":
                raise local_failure("injected surface read failure", "observation_incomplete")
        if method == "execute":
            command = params["command"]
            events.append(("execute", command["kind"], command["foreground"]))
            assert command["target"] == {"session": "session", "application": "install"}
            starts.append(command["target"])
            return {
                "target": command["target"], "dispatch": "dispatched", "confirmation": "confirmed",
                "cleanup": "complete", "detail": "started fixture", "application": running, "preparation": [],
                "errorCode": None, "retryReason": None, "context": None,
            }
        raise AssertionError(f"unexpected driver call: {method} {params}")

    monkeypatch.setattr(transport, "request", wire)
    with pytest.raises(ComputerUseError) as failed:
        asyncio.run(controller.reader.read("Fixture", view="tree", allow_launch=allow_launch))
    should_start = allow_launch and not initially_running
    assert len(starts) == int(should_start)
    assert failed.value.code == "observation_incomplete"
    receipt = getattr(failed.value, "launch", None)
    if should_start:
        assert receipt["dispatch"] == "dispatched" and receipt["application"]["id"] == running["id"]
    else:
        assert receipt is None
    writes = [event for event in events if event[:2] == ("begin", "write")]
    assert writes == ([("begin", "write", "launch", False)] if should_start else [])
    assert [event for event in events if event[0] == "execute"] == (
        [("execute", "launch_application", False)] if should_start else []
    )
    assert (("inspect", "surfaces") in events) == (initially_running or should_start)
    assert events[-1] == ("finish",)


def test_macos_object_click_ignores_global_only_offer_even_when_host_allows_global_input(monkeypatch):
    from computer_use import Computer

    from regression.background.test_macos_fixed_image_scope import _replay_element_click

    with Computer(allow_global_input=True) as computer:
        controller, resolve, methods, deliveries = _replay_element_click(monkeypatch, "reselect", computer)
        request = controller.transport.request

        async def global_only(method, params, metadata):
            reply = await request(method, params, metadata)
            if method == "inspect":
                pointer = next(p for p in reply["primitives"] if p["unit"] == "pointer_sequence")
                pointer["globalInput"] = "yes"
                pointer["click"]["delivery"] = "desktop_pointer"
                reply["primitives"] = [pointer]
            return reply

        monkeypatch.setattr(controller.transport, "request", global_only)
        with pytest.raises(ComputerUseError) as refused:
            resolve().click()

    assert methods == ["begin", "inspect", "finish"]
    assert deliveries == []
    assert refused.value.code == "input_unavailable" and refused.value.effect == "none"
