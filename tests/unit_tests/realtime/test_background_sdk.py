# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run the generated scripts in one real MCP namespace with an offline SDK."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import call, create_autospec

import pytest
from computer_use import App, ClickOption, Computer, Element
from computer_use_mcp import runtime

from computer_use_agent.realtime.background import BackgroundCommands
from computer_use_agent.realtime.session import FunctionCall
from computer_use_agent.script_policy import SDKScriptPolicy


def script(adapter, commands):
    (action,) = adapter.prepare((FunctionCall("batch", "computer_use", {"commands": commands}),))
    code = action.arguments["code"]
    assert SDKScriptPolicy().check(code) is None
    return code


@pytest.fixture
def desktop(monkeypatch):
    # The simulated SDK has no events. Leave process-wide SDK hooks of other tests untouched.
    for name in (
        "require_image_delivery",
        "set_execution_guard",
        "set_diagnostic_handler",
        "set_action_handler",
        "set_drag_result_handler",
        "set_text_page_handler",
        "set_observation_handler",
    ):
        monkeypatch.setattr(runtime, name, lambda *_: None)
    computer = create_autospec(Computer, instance=True)
    app = computer.app.return_value = create_autospec(App, instance=True)
    element = app.element.return_value = create_autospec(Element, instance=True)
    computer.list_apps.return_value = [SimpleNamespace(display_name="Editor", is_running=True, visible_window_count=2)]
    computer.list_windows.return_value = SimpleNamespace(
        windows=[SimpleNamespace(app_id=owner, window_ref=ref, title="Draft") for owner, ref in [(1, 12), (9, 0)]],
        stop_reasons=(),
    )

    async def run(*commands):
        worker = runtime.Runtime(lambda _: None, computer_factory=lambda: computer)
        adapter = BackgroundCommands(None)
        results = []
        try:
            for i, command in enumerate(commands, start=1):
                code = script(adapter, command)
                result = await worker.execute({"executionId": i, "code": code})
                results.append(result)
                # Simulate the binding emitted by a successful scoped SDK observation.
                meta = {"progress": {}}
                if result.get("isError"):
                    meta = {}
                elif app.read.called:
                    meta["observedWindow"] = {
                        "appId": computer.app.call_args.args[0],
                        "windowRef": app.read.call_args.kwargs["window"],
                    }
                adapter.observed(meta, reset=False)
            return results
        finally:
            await worker.close()

    return computer, app, element, run


def test_window_and_element_commands_retain_the_exact_owner_and_literal_input(desktop):
    computer, app, element, run = desktop
    text = '双引号 " 和换行\n\'); computer.press_key("Return") #'
    replies = asyncio.run(
        run(
            "list_windows",
            "open W0",
            f'click 12\ntype "你好"\ntype {json.dumps(text)}\nkey return\nread',
            'right_click "菜单"\ndouble 6\nscroll 7 down pages=0.5\nreplace 3 "新值"\npaste "原文"',
        )
    )
    assert not any(row.get("isError") for row in replies), replies
    assert "W0" in str(replies[0]["content"])
    assert computer.app.call_args_list == [call(9)] * 3
    assert app.read.call_args_list == [call(window=0, allow_foreground=False)] * 2
    assert app.element.call_args_list == [call(ref, window=0) for ref in (12, "菜单", 6, 7, 3)]
    assert element.click.call_args_list == [call(), call(ClickOption(button="right")), call(ClickOption(count=2))]
    element.scroll.assert_called_once_with("down", pages=0.5)
    element.type_text.assert_called_once_with("新值", replace=True)
    app.type_text.assert_called_once_with("你好", window=0)
    app.press_key.assert_called_once_with("enter", window=0)
    assert app.paste.call_args_list == [call(text, window=0), call("原文", window=0)]
    computer.show_window.assert_not_called()
    computer.press_key.assert_not_called()


def test_failed_rebind_never_sends_input_to_a_previous_or_unobserved_window(desktop):
    _, app, _, run = desktop
    app.read.side_effect = [None, RuntimeError("window closed")]
    with pytest.raises(ValueError, match="Bind"):
        asyncio.run(run('list_windows "Editor"', "open W0", "open W12", "key enter"))
    assert app.read.call_count == 2
    app.press_key.assert_not_called()


def test_name_binds_one_window_and_ambiguity_does_not_pick_the_first(desktop):
    computer, app, _, run = desktop
    listing = computer.list_windows.return_value
    computer.list_windows.side_effect = [SimpleNamespace(windows=listing.windows[:1], stop_reasons=()), listing]
    replies = asyncio.run(run('open "Editor"\nkey cmd+a', 'open "Editor"\nkey enter'))
    assert not replies[0].get("isError") and replies[1]["isError"]
    app.press_key.assert_called_once_with("cmd+a", window=12)
    computer.show_window.assert_not_called()


@pytest.mark.parametrize(
    "args",
    [
        {"commands": "click_xy 1 2"},
        {"commands": "key a\nfocus_window"},
        {"commands": "list_windows\nopen W0"},
        {"commands": "open W1", "code": "computer.list_apps()"},
        {"commands": "list_windows", "other": True},
        {"commands": 'open {"app":null}'},
        {"commands": "  "},
        {"commands": "list_apps", "title": 4},
    ],
)
def test_malformed_or_unsupported_calls_are_rejected_before_mcp(args):
    adapter = BackgroundCommands(None)
    adapter.observed({"observedWindow": {"appId": 7, "windowRef": 9}}, reset=False)
    with pytest.raises(ValueError):
        adapter.prepare((FunctionCall("bad", "computer_use", args),))


def test_commands_cannot_guess_a_window_in_the_same_decision_or_reuse_a_reset_handle():
    adapter = BackgroundCommands(None)
    adapter.observed({"observedWindow": {"appId": 3, "windowRef": 0}}, reset=False)
    with pytest.raises(ValueError):
        adapter.prepare(
            (
                FunctionCall("list", "computer_use", {"commands": "list_windows"}),
                FunctionCall("guess", "computer_use", {"commands": "open W0"}),
            )
        )
    adapter.observed({}, reset=True)
    with pytest.raises(ValueError):
        script(adapter, 'type "old window"')
