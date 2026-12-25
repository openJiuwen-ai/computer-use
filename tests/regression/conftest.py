# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared native and browser regression fixtures."""

import pytest
from unit_tests.conftest import native_read

__all__ = ["native_read"]


@pytest.fixture(params=[None, "msedge"], ids=["default", "edge"])
def browser_executable(request):
    """Exercise the normal selection and an explicit Edge installation, when present."""
    from computer_use_browser.chrome import chrome_binary

    try:
        chrome_binary(request.param)
    except FileNotFoundError as error:
        pytest.skip(str(error))
    return request.param
