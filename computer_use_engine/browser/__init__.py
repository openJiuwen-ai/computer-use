# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Optional, synchronous browser entry point. Importing this module does not start Chrome."""

from computer_use_browser.access import BrowserAccess

from .session import BrowserSession

__all__ = ["BrowserAccess", "BrowserSession"]
