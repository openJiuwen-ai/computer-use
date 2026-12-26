# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""`load()` must reject a model that is not a non-empty string."""

import json

import pytest

from computer_use_agent.cli.config import load

# str() used to decide validity, so each of these became non-empty text such as
# "None", "False", "[]" or "7" and reached the model request unchanged.
NOT_A_MODEL_NAME = [
    pytest.param({}, id="missing"),
    pytest.param({"model": ""}, id="empty-string"),
    pytest.param({"model": " \t "}, id="whitespace-string"),
    pytest.param({"model": None}, id="null"),
    pytest.param({"model": False}, id="false"),
    pytest.param({"model": True}, id="true"),
    pytest.param({"model": []}, id="empty-list"),
    pytest.param({"model": ["demo"]}, id="list"),
    pytest.param({"model": {}}, id="object"),
    pytest.param({"model": 0}, id="zero"),
    pytest.param({"model": 7}, id="integer"),
    pytest.param({"model": 1.5}, id="float"),
]


@pytest.fixture
def config_file(tmp_path, monkeypatch):
    for key in ("MODEL_NAME", "OPENAI_MODEL"):
        monkeypatch.delenv(key, raising=False)
    path = tmp_path / "config.json"

    def write(content):
        path.write_text(json.dumps(content), encoding="utf-8")
        return path

    return write


@pytest.mark.parametrize("content", NOT_A_MODEL_NAME)
def test_load_rejects_model_that_is_not_a_non_empty_string(config_file, content):
    path = config_file(content)
    with pytest.raises(ValueError) as error:
        load(path)
    assert str(error.value) == f"Set model in {path}, pass --model, or set MODEL_NAME."


def test_load_accepts_non_empty_string_model(config_file):
    path = config_file({"model": "demo"})
    assert load(path)["model"] == "demo"


def test_environment_or_override_model_replaces_invalid_file_value(config_file, monkeypatch):
    path = config_file({"model": None})
    monkeypatch.setenv("MODEL_NAME", "from-environment")
    assert load(path)["model"] == "from-environment"
    monkeypatch.delenv("MODEL_NAME")
    assert load(path, overrides={"model": "from-override"})["model"] == "from-override"
