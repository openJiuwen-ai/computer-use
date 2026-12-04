# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.client.computer import computer_for_controller
from computer_use.client.factory import session_controller
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.scope import request_scope


@pytest.mark.parametrize("named_app_first", [False, True])
def test_window_caption_cannot_alias_an_application_name(monkeypatch, named_app_first):
    controller = session_controller()
    controller._executor = SimpleNamespace(call=lambda fn: fn())
    computer = computer_for_controller(controller)
    session, caption = "session", "Writer"
    monkeypatch.setattr(controller.transport, "_hello", {"session": session, "platform": "windows", "capabilities": []})
    window = {
        "window": "mail-window", "surface": "mail-surface", "instance": "mail-window-instance",
        "title": caption, "node": None, "kind": "window", "parent": None, "parentState": "none",
        "nativeWindow": True, "accessibility": False, "modal": False,
    }
    directory = {"session": session, "application": "mail-process", "platform": "windows",
                 "surfaces": [window], "stopReasons": []}
    caption_result = {"session": session, "windowTitle": {"title": caption, "complete": True}, "applications": [{
        "id": "mail-process", "displayName": "Mail",
        "windows": [{"window": window["window"], "selector": window["instance"]}],
    }]}
    named_result = {"session": session, "stopReasons": [], "applications": [{
        "id": "writer-process", "displayName": caption, "isRunning": True, "identifier": None, "path": None,
    }]}
    monkeypatch.setattr(controller.reader.directory, "applications_for_window_title", AsyncMock(return_value=caption_result))
    monkeypatch.setattr(controller.reader.directory, "scoped_surfaces", AsyncMock(return_value=directory))
    monkeypatch.setattr(controller.reader.directory, "applications", AsyncMock(return_value=named_result))
    if named_app_first:
        registry = controller.interfaces.windows
        registry.remember_application_selector(caption, registry.application(session, "writer-process", caption))

    titled = computer.app(window_title=caption)
    assert controller.state(titled).running is None
    selected = asyncio.run(request_scope(controller, titled, None, discover_title=True))
    assert selected.identity.window == window["window"]
    named = computer.app(caption)
    with pytest.raises(ComputerUseError) as wrong_owner:
        asyncio.run(request_scope(controller, named, titled._title_window_ref))
    assert wrong_owner.value.code == "stale_target"
    assert controller.state(named).running.application == "writer-process"
