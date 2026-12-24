# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared unit test fixtures."""

from importlib.util import find_spec

import pytest
from computer_use.interaction.read.accessibility._native import require_read_engine


@pytest.fixture
def native_read():
    if find_spec("computer_use.interaction.read.accessibility._ax_read") is None:
        pytest.skip("requires the optional Rust accessibility extension")
    return require_read_engine()


@pytest.fixture
def isolated_realtime(tmp_path, monkeypatch):
    """Never select a real provider or credential from the developer's environment."""
    for key in ("JIUWEN_CUA_REALTIME_CONFIG", "DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID", "OPENAI_REALTIME_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    path = tmp_path / ".computer-use" / "agent" / "config.json"
    monkeypatch.setattr("computer_use_agent.cli.config.config_path", lambda: path)
