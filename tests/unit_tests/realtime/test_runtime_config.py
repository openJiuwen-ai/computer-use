# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One realtime runtime, independent of profile format or entry point."""

import pytest

from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.cli.realtime_config import ProfileError, load_profile


@pytest.mark.parametrize(
    ("argument", "data"),
    [
        ("path", '{"interaction_mode":"manual"}'),
        ("unified", "protocol: realtime\nmodel: voice\ninteraction_mode: continuous"),
        ("unified", "models:\n  voice:\n    protocol: realtime\n    model: voice\n    interaction_mode: incremental"),
    ],
)
def test_legacy_modes_require_explicit_migration(tmp_path, argument, data):
    path = tmp_path / ("config.yaml" if argument == "unified" else "realtime.json")
    path.write_text(data, encoding="utf-8")
    with pytest.raises(ProfileError, match="删除.*interaction_mode.*提前执行"):
        load_profile(**{argument: path})


def test_removed_interaction_option_does_not_enable_execution():
    with pytest.raises(SystemExit):
        realtime.parse_args(["--task", "text", "--mode", "execute", "--interaction-mode", "manual"])
    args = realtime.parse_args(["--audio", "-"])
    assert args.mode == "observe" and not args.allow_global_input
    assert "interaction_mode" not in vars(args) and "interaction_mode" not in vars(args.profile)


@pytest.mark.parametrize(("provider", "early"), [("dashscope", True), ("openai", False)])
def test_panel_reports_adapter_capability_without_a_mode(monkeypatch, provider, early):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "fake")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "workspace")
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "fake")
    stream = realtime_ui.Stream.prepare(None, None, entry={"provider": provider})
    assert not stream.config_error
    assert stream.configuration["canActEarly"] is early
    assert "interactionMode" not in stream.configuration


def test_panel_rejects_legacy_profile_before_authorizing_tasks(tmp_path):
    path = tmp_path / "voice.json"
    path.write_text('{"interaction_mode":"private-value"}', encoding="utf-8")
    stream = realtime_ui.Stream.prepare(None, path)
    assert stream.profile is None and not stream.configuration["canActEarly"]
    assert "interaction_mode" in stream.config_error and "提前执行" in stream.config_error
    assert "private-value" not in stream.config_error
