# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from computer_use_agent.cli.config import initialize, load
from computer_use_agent.cli.live import settings_for
from computer_use_agent.cli.main import main


@pytest.fixture
def default_file(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for name in ("MODEL_NAME", "OPENAI_MODEL", "QWEN_BASE_URL", "API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path / ".computer-use" / "agent" / "config.yaml"


def test_init_yaml_and_explicit_json_templates(default_file):
    assert asyncio.run(main(["--init-config"])) == 0
    text = default_file.read_text(encoding="utf-8")
    assert "#" in text
    if os.name == "posix":
        assert default_file.stat().st_mode & 0o777 == 0o600
    explicit = default_file.with_suffix(".json")
    initialize(explicit)
    assert yaml.safe_load(text) == json.loads(explicit.read_text(encoding="utf-8"))


def test_both_entries_prefer_yaml_without_shadowing_existing_json(default_file):
    legacy = default_file.with_suffix(".json")
    legacy.parent.mkdir(parents=True)
    legacy.write_text('{"model":"existing"}', encoding="utf-8")
    args = SimpleNamespace(config=None)
    assert asyncio.run(main(["--init-config"])) == 0
    assert not default_file.exists()
    assert load()["model"] == settings_for(args)["model"] == "existing"
    default_file.write_text(
        'model: "new"  # shared\ncontinuous_observation: false\nmodel_request_config:\n  temperature: 0\n',
        encoding="utf-8",
    )
    assert load() == settings_for(args)
    assert load()["model"] == "new"
    assert load()["continuous_observation"] is False
    assert load()["model_request_config"] == {"temperature": 0}
    assert load(legacy)["model"] == "existing"


def test_agent_build_disables_reasoning_unless_the_config_sets_it(tmp_path):
    from computer_use_agent.cli.config import build

    model, _config = build(
        {"model": "demo", "provider": "OpenAI", "api_key": "local", "api_base": "http://127.0.0.1:9/v1"},
        workspace=tmp_path,
    )
    reasoning = model.model_config.reasoning
    mode = reasoning["mode"] if isinstance(reasoning, dict) else reasoning.mode
    assert mode == "disabled"
    assert model.model_config.enable_thinking is False
    enabled, _config = build(
        {
            "model": "demo",
            "provider": "OpenAI",
            "api_key": "local",
            "api_base": "http://127.0.0.1:9/v1",
            "model_request_config": {"reasoning": {"mode": "enabled"}},
        },
        workspace=tmp_path,
    )
    reasoning = enabled.model_config.reasoning
    mode = reasoning["mode"] if isinstance(reasoning, dict) else reasoning.mode
    assert mode == "enabled"
    assert getattr(enabled.model_config, "enable_thinking", None) is not False


def test_explicit_yml_preserves_override_order(tmp_path, monkeypatch):
    path = tmp_path / "custom.yml"
    initialize(path)
    path.write_text('model: "from file"\napi_key: "key #1"\n', encoding="utf-8")
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert load(path)["api_key"] == "key #1"
    monkeypatch.setenv("MODEL_NAME", "from environment")
    monkeypatch.setenv("API_KEY", "from environment")
    assert load(path)["model"] == "from environment"
    assert load(path)["api_key"] == "from environment"
    assert load(path, overrides={"model": "from CLI"})["model"] == "from CLI"


def test_invalid_yaml_does_not_fall_back_or_echo_credentials(default_file, capsys):
    default_file.parent.mkdir(parents=True)
    default_file.with_suffix(".json").write_text("{}", encoding="utf-8")
    default_file.write_text('model: "demo"\napi_key: sample: private-value\n', encoding="utf-8")
    assert asyncio.run(main(["test"])) == 1
    error = capsys.readouterr().err
    assert "config.yaml" in error
    assert "private-value" not in error


@pytest.mark.parametrize("text", ["- model: demo", "", "not a mapping"])
def test_yaml_requires_mapping(default_file, text):
    default_file.parent.mkdir(parents=True)
    default_file.write_text(text, encoding="utf-8")
    with pytest.raises(TypeError, match="mapping"):
        load()
