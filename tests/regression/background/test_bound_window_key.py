# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep an explicit, delivered native root bound through the key write."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import directory, ref, setup, surface
from computer_use import ComputerUseError
from computer_use.interaction.agent.scope import window_scope
from computer_use.interaction.read.views.publication import publish
from computer_use.interaction.write.request.observation import WriteWithObservation
from computer_use.native.contracts import Binding, Cleanup, Knowledge, OpenedOperation

from regression.test_text_input_routes import KEYS, observed


def fixed_window(*, delivered="a", visual=False):
    root = surface("a", accessible=not visual)
    if visual:
        root["content"] = {"kind": "window", "evidence": "AXRole", "host": None, "hostNode": None}
    windows = [root, surface("b")]
    if delivered == "editor":
        windows.append(surface("editor", parent="a"))
    controller, app = setup(*windows)
    controller.transport.capabilities = ("nativeWindowScope", "nativeKeyboardIntents")
    window = ref(app, "a")
    if delivered:
        scope = window_scope(controller, app, window)
        scope._context = delivered
        publish(controller, scope, "Delivered content", directory=app._instance.directory)
    controller.reader.directory._query = AsyncMock(return_value=directory(*windows, focus="b"))
    return controller, app, window


@pytest.mark.parametrize("visual", [False, True])
def test_fixed_key_uses_original_window_without_an_extra_catalogue(visual):
    controller, app, window = fixed_window(visual=visual)
    writes = AsyncMock(return_value="dispatched")
    controller.interfaces.write = SimpleNamespace(arun=writes)

    assert app.press_key("Tab", window=window) == "dispatched"
    writes.assert_awaited_once()
    action = writes.await_args.args[0]
    assert action.target == Binding("session", "owner:a", "a", "surface:a")
    assert not action.intent.global_input
    controller.reader.directory._query.assert_not_awaited()


@pytest.mark.parametrize(
    "case",
    ["unobserved", "child", "other-platform", "old-driver", "shortcut", "text", "pixel-only", "first-opt-in"],
)
def test_fixed_key_preserves_other_directory_queries(case):
    delivered = {"unobserved": None, "child": "editor"}.get(case, "a")
    controller, app, window = fixed_window(delivered=delivered, visual=case in {"pixel-only", "first-opt-in"})
    if case == "other-platform":
        controller.transport.platform = "linux"
    if case == "old-driver":
        controller.transport.capabilities = ("nativeKeyboardIntents",)
    if case == "first-opt-in":
        app._instance.directory["provider"]["status"] = "notRequested"
    if case == "pixel-only":
        app._instance.members["a"].pop("content")
    writes = AsyncMock(return_value="dispatched")
    controller.interfaces.write = SimpleNamespace(arun=writes)

    if case == "text":
        app.type_text("x", window=window)
    else:
        app.press_key("super+a" if case == "shortcut" else "a", window=window)
    controller.reader.directory._query.assert_awaited_once()
    writes.assert_awaited_once()
    assert writes.await_args.args[0].target.root_window == (delivered or "a")


@pytest.mark.parametrize("failure", ["blocked_by_modal", "stale_target"])
def test_fixed_key_still_checks_the_live_receiver_before_dispatch(monkeypatch, failure):
    controller, app, window = fixed_window()
    original = Binding("session", "owner:a", "a", "surface:a")
    port = controller.port
    port.begin = AsyncMock(return_value=OpenedOperation("operation", original))
    changed = {"blocked_by": ("new-sheet",)} if failure == "blocked_by_modal" else {"within_scope": Knowledge.NO}
    port.inspect = AsyncMock(return_value=observed(KEYS, binding=original, **changed))
    port.execute = AsyncMock()
    port.finish = AsyncMock(return_value=Cleanup.COMPLETE)

    async def no_related_observation(_service, _request, outcome, *_args):
        return outcome

    monkeypatch.setattr(WriteWithObservation, "observe", no_related_observation)
    with pytest.raises(ComputerUseError) as caught:
        app.press_key("Tab", window=window)
    assert caught.value.code == failure
    port.begin.assert_awaited_once()
    assert port.begin.await_args.args[1] == original
    port.inspect.assert_awaited_once()
    assert port.inspect.await_args.args[1] == original
    port.execute.assert_not_awaited()
    port.finish.assert_awaited_once_with("operation")
    controller.reader.directory._query.assert_not_awaited()


def test_first_image_key_uses_native_provider_preparation_only_when_supported():
    controller, app, window = fixed_window(visual=True)
    app._instance.directory["provider"]["status"] = "notRequested"
    controller.transport.capabilities += ("nativeWindowKeyProviderV1",)
    writes = AsyncMock(return_value="dispatched")
    controller.interfaces.write = SimpleNamespace(arun=writes)

    app.press_key("a", window=window)
    controller.reader.directory._query.assert_not_awaited()
    writes.assert_awaited_once()
    assert writes.await_args.args[0].target == Binding("session", "owner:a", "a", "surface:a")


@pytest.mark.parametrize("method", ["shortcut", "insert", "paste"])
@pytest.mark.parametrize("scenario", ["direct", "child", "not-requested", "legacy"])
def test_keyboard_does_not_reselect_a_delivered_native_root(method, scenario):
    controller, app, window = fixed_window(delivered="editor" if scenario == "child" else "a")
    if scenario != "legacy":
        controller.transport.capabilities += ("nativeRetainedInputScopeV1",)
    if scenario == "not-requested":
        app._instance.directory["provider"]["status"] = "notRequested"
    writes = AsyncMock(return_value="dispatched")
    controller.interfaces.write = SimpleNamespace(arun=writes)
    if method == "shortcut":
        app.press_key("super+a", window=window)
    elif method == "insert":
        app.type_text("x", window=window)
    else:
        app.paste("x", window=window)
    assert controller.reader.directory._query.await_count == (0 if scenario == "direct" else 1)
    writes.assert_awaited_once()
    assert writes.await_args.args[0].target.root_window == ("editor" if scenario == "child" else "a")


@pytest.mark.parametrize("scenario", ["direct", "visual", "legacy", "child", "unobserved"])
def test_windows_key_and_text_keep_the_retained_root_and_native_receiver_checks(scenario):
    delivered = {"child": "editor", "unobserved": None}.get(scenario, "a")
    controller, app, window = fixed_window(delivered=delivered, visual=scenario == "visual")
    controller.transport.platform = app._instance.directory["platform"] = "windows"
    app._instance.directory.pop("provider", None)
    app._instance.members["a"].pop("content", None)
    if scenario != "legacy":
        controller.transport.capabilities += ("nativeRetainedInputScopeV1",)
    writes = AsyncMock(return_value="dispatched")
    controller.interfaces.write = SimpleNamespace(arun=writes)
    for operation in (lambda: app.press_key("ctrl+a", window=window), lambda: app.type_text("abc", window=window)):
        assert operation() == "dispatched"
        action = writes.await_args.args[0]
        assert action.target.root_window == ("editor" if scenario == "child" else "a")
        assert not action.intent.global_input
    assert controller.reader.directory._query.await_count == (0 if scenario in ("direct", "visual") else 2)
