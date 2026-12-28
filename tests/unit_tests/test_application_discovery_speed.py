# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Application discovery must retain live identity without unrelated installed scans."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use.interaction.agent.pipeline import AgentInterfacePipeline
from computer_use.protocol.directory import decode_directory
from computer_use.protocol.execution import decode_inspect_query


def test_window_alias_looks_up_live_processes_only():
    empty = {"session": "s", "appName": "Editor", "windows": [], "stopReasons": []}
    windows = [{"selector": "a"}, {"selector": "b"}]
    directory = SimpleNamespace(
        window_catalogue=AsyncMock(side_effect=[empty, dict(empty, windows=windows, appName="编辑器")]),
        applications=AsyncMock(
            return_value={
                "session": "s",
                "stopReasons": [],
                "applications": [
                    {"id": "a", "displayName": "编辑器", "isRunning": True, "aliases": ["Editor"]},
                    {"id": "b", "displayName": "编辑器", "isRunning": True, "aliases": []},
                ],
            }
        ),
    )
    controller = Mock()
    controller.reader.directory = directory
    controller.bindings.bound_running.return_value = None
    api = AgentInterfacePipeline(controller, Mock(), Mock())
    result = asyncio.run(api._window_catalogue("Editor"))
    assert result["windows"] == [windows[0]]
    directory.applications.assert_awaited_once_with(running_only=True)


def test_running_scope_cannot_mix_with_installed_or_cross_platform_results():
    query = {"kind": "applications", "runningOnly": True}
    assert decode_inspect_query(query) == query
    for other in ({"runningOnly": False}, {"windowSummary": True}, {"runningHint": "x"}, {"path": "/x.app"}):
        with pytest.raises(ValueError):
            decode_inspect_query({**query, **other})
    row = {"id": "instance:s:1", "isRunning": True, "displayName": "Test", "path": None, "identifier": None}
    result = dict(
        query,
        platform="macos",
        session="s",
        observed={"id": "o", "startedAt": 1, "completedAt": 2},
        applications=[row],
        stopReasons=[],
    )
    assert decode_directory(result)["applications"] == [row]
    for other in (
        {"platform": "windows"},
        {"runningOnly": False},
        {"applications": [dict(row, isRunning=False)]},
        {"path": "/x.app"},
        {"runningHint": "x"},
    ):
        with pytest.raises(ValueError):
            decode_directory({**result, **other})


def test_foreground_launch_is_an_explicit_launch_only_option():
    from computer_use.protocol.execution import decode_begin

    launch = {"kind": "launch", "parameters": {}, "activateOnLaunch": True}
    op = {"mode": "write", "intent": launch, "target": {"application": "installed", "session": "s"}}
    assert decode_begin(op) == op
    for invalid in ({"kind": "reopen"}, {"activateOnLaunch": False}, {"parameters": {"activates": True}}):
        with pytest.raises(ValueError):
            decode_begin(dict(op, intent={**launch, **invalid}))


def test_foreground_reopen_collects_the_same_window_with_the_visible_profile(monkeypatch):
    from computer_use.interaction import application_reopen
    from computer_use.native.queries import reading_foreground_tree

    controller = SimpleNamespace(
        input_mode="foreground",
        transport=SimpleNamespace(
            platform="macos",
            capabilities={"nativeForegroundTreeV1", "nativeBackgroundApplicationReopen"},
        ),
        state=lambda _: SimpleNamespace(running=None),
    )
    monkeypatch.setattr(application_reopen, "validate_session", lambda *_: None)
    monkeypatch.setattr(application_reopen, "action_completed", lambda *_: None)
    monkeypatch.setattr(application_reopen, "action_result", lambda receipt, **kw: receipt)
    readings = []

    async def resolve(*args, **kwargs):
        readings.append(reading_foreground_tree.get())
        return {"session": "s", "application": "a", "surfaces": [{"kind": "window"}]}, None

    async def collect(*args, **kwargs):
        readings.append(reading_foreground_tree.get())

    monkeypatch.setattr(application_reopen, "resolve", resolve)
    for mode in ("foreground", "default"):
        controller.input_mode = mode
        result = asyncio.run(application_reopen.reopen_application(controller, object(), collect))
        assert result["status"] == "verified"
        assert not reading_foreground_tree.get()
    assert readings == [True, True, False, False]


@pytest.mark.parametrize(
    ("platform", "capabilities", "requested", "sent"),
    [
        ("macos", {"nativeForegroundLaunchV1"}, True, True),
        ("macos", {"nativeForegroundLaunchV1"}, False, False),
        ("macos", set(), True, False),
        ("windows", {"nativeForegroundLaunchV1"}, True, False),
    ],
)
def test_activation_is_negotiated_independently_of_global_input(platform, capabilities, requested, sent):
    from computer_use.native.contracts import Intent
    from computer_use.native.transport import ConnectionPort

    port = SimpleNamespace(platform=platform, capabilities=capabilities)
    intent = Intent("launch", activate_on_launch=requested)
    payload = ConnectionPort._intent_payload(port, intent)
    assert ("activateOnLaunch" in payload) is sent
    assert not payload.get("globalInput")
    assert payload["parameters"] == {}
    with pytest.raises(ValueError):
        Intent("reopen", activate_on_launch=True)


@pytest.mark.parametrize(
    "platform, active, allowed, supported, expected",
    [
        ("macos", True, True, True, True),
        ("macos", True, False, True, False),
        ("macos", True, True, False, False),
        ("macos", False, True, True, False),
        ("windows", True, True, True, False),
    ],
)
def test_spotlight_requires_foreground_launch_and_authorized_session(platform, active, allowed, supported, expected):
    from computer_use.native.contracts import ApplicationBinding, Intent
    from computer_use.native.transport import ConnectionPort
    from computer_use.protocol.execution import decode_begin

    capabilities = {"nativeForegroundLaunchV1"}
    if supported:
        capabilities.add("nativeSpotlightLaunchV1")
    port = SimpleNamespace(
        platform=platform, capabilities=capabilities, policy=SimpleNamespace(allow_global_input=allowed)
    )
    target = ApplicationBinding("s", "installed")
    payload = ConnectionPort._intent_payload(port, Intent("launch", activate_on_launch=active), target)
    assert payload.get("preferSpotlight", False) is expected
    assert not payload.get("globalInput")
    begin = {"mode": "write", "intent": payload, "target": {"application": "installed", "session": "s"}}
    assert decode_begin(begin) == begin
    for invalid in (
        {"preferSpotlight": False},
        {"preferSpotlight": True, "activateOnLaunch": False},
        {"preferSpotlight": True, "kind": "reopen"},
    ):
        with pytest.raises(ValueError):
            decode_begin(dict(begin, intent={**payload, **invalid}))


def test_only_authorized_foreground_installation_can_use_spotlight_primitive():
    from computer_use.interaction.write.routes.selection.impact import global_input_denied
    from computer_use.native.contracts import ApplicationBinding, Intent, Knowledge

    target = ApplicationBinding("s", "installed")
    facts = SimpleNamespace(platform="macos", binding=target)
    policy = SimpleNamespace(allow_global_input=True)
    primitive = SimpleNamespace(unit="launch_application", global_input=Knowledge.YES, click=None)
    command = SimpleNamespace(primitive=primitive, target=target)
    request = SimpleNamespace(facts=facts, intent=Intent("launch", activate_on_launch=True), policy=policy)
    assert not global_input_denied(command, request)
    policy.allow_global_input = False
    assert global_input_denied(command, request)
    policy.allow_global_input = True
    request.intent = Intent("launch")
    assert global_input_denied(command, request)
    request.intent = Intent("launch", activate_on_launch=True)
    facts.platform = "windows"
    assert global_input_denied(command, request)
    facts.platform = "macos"
    primitive.unit = "key_sequence"
    assert global_input_denied(command, request)
