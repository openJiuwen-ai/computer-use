# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Desktop SDK facts must not drift between normal and realtime model requests."""

from types import SimpleNamespace

import pytest

from computer_use_agent.cli.realtime import desktop_instructions
from computer_use_agent.prompt import system_prompt


def _streaming(*, global_input=False, app=None, auto=True):
    args = SimpleNamespace(app=app, window="Draft" if app else None, auto_window=auto, allow_global_input=global_input)
    return desktop_instructions(args)


@pytest.mark.parametrize("prompt", [system_prompt(), _streaming()], ids=["normal", "streaming"])
def test_sdk_identity_and_write_rules_apply_in_both_presentations(prompt):
    for field in ("list[AppInfo]", "info.display_name", "info.is_running", "computer.app(info.id)"):
        assert field in prompt
    for rule in (
        "computer.list_windows(app_name=display_name)",
        "computer.app(row.app_id)",
        "w=row.window_ref",
        'app.read(window=w, view="tree")',
        "app.element(observed_id, window=w).click()",
        "field.type_text(value, replace=True)",
        "Launch once and observe before launching again",
        "Retry only after evidence that the intended write did not occur",
    ):
        assert rule in prompt


def test_window_and_launch_guidance_retains_platform_scope():
    assert "On Windows, list_apps() covers running apps only" in system_prompt()
    assert "On macOS and Windows" in _streaming()
    assert "Default observation is accessibility-first" in system_prompt()
    assert "Use current frames for layout" in _streaming()
    assert "app.read(window=w)" in _streaming() and "foreground" in _streaming().lower()
    assert "No live window shared" in _streaming(auto=False)
    pinned = _streaming(app="Editor", auto=False)
    assert all(item in pinned for item in ("Draft", "Value", "URL", 'visual="always"', "app.read()", "Never guess"))
    assert "app.windows()" not in pinned and "[0]" not in pinned
    assert "route_task" not in _streaming()
    assert "route_task" in system_prompt(routing=True)


@pytest.mark.parametrize("allowed", [False, True])
def test_toolkit_and_streaming_present_the_same_configured_authorization(allowed):
    pytest.importorskip("openjiuwen")
    from computer_use_agent import AgentConfig, ComputerUseToolkit

    toolkit = ComputerUseToolkit(AgentConfig(allow_global_input=allowed))
    for prompt in (toolkit.system_prompt, _streaming(global_input=allowed)):
        assert ("Global input enabled" in prompt) == allowed
        assert ("No global input" in prompt) != allowed
        if not allowed:
            assert "computer.click(" not in prompt and "computer.show_window(" not in prompt
