# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Keep simulated realtime clients independent of the local deployment."""

import pytest


@pytest.fixture(autouse=True)
def _offline_profiles(isolated_realtime, tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
