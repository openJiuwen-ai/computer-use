# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared unit test fixtures."""

import tarfile
from functools import partial
from importlib import import_module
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


@pytest.fixture
def sensevoice_probe(monkeypatch):
    """Stand in for the native decoder in tests using miniature model/word list pairs."""
    from computer_use_agent.voice import model

    def probe(weights, tokens, python):
        return (weights.read_bytes(), tokens.read_bytes()) in {
            (b"model.int8.onnx", b"tokens.txt"),
            (b"valid", b"valid"),
            (b"custom model", b"custom tokens"),
        }

    monkeypatch.setattr(model, "_probe_sensevoice", probe)
    return probe


@pytest.fixture
def voice_archive(monkeypatch):
    """Keep archive extraction and path checks active on Python builds without bz2."""
    try:
        import_module("bz2")
    except ImportError:
        # Use plain tar for both writing and reading this fixture only.
        monkeypatch.setattr(tarfile.TarFile, "bz2open", tarfile.TarFile.taropen)
    return partial(tarfile.open, mode="w:bz2")
