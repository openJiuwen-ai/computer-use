# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Keep simulated realtime clients independent of the local deployment."""

import pytest


@pytest.fixture(autouse=True)
def _offline_profiles(isolated_realtime):
    pass
