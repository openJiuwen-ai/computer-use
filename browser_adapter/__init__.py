# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Optional Chromium mechanism for the synchronous Computer Use engine."""

from .browser_driver import BrowserDriver
from .session import BrowserAdapter

__all__ = ["BrowserAdapter", "BrowserDriver"]
