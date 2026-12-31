# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The extension shares the task's deadline even while waiting for user consent."""

import asyncio
import json
import os
from unittest.mock import AsyncMock

import pytest
from computer_use_browser import access as browser_access
from computer_use_browser import extension

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Native bridge requires POSIX")


def test_extension_shares_remaining_consent_lifetime(monkeypatch):
    now = 10
    monkeypatch.setattr(browser_access, "monotonic", lambda: now)
    monkeypatch.setattr(extension, "monotonic", lambda: now)
    monkeypatch.setattr(extension, "connected", lambda _: True)
    grant = browser_access.BrowserAccess(
        pages=("https://www.python.org/",), interactive=True, site_domain="python.org",
        extension="testing", ttl_seconds=60,
    )
    bridge = AsyncMock()
    bridge.recv.return_value = '{"approved":false}'
    monkeypatch.setattr(extension, "Bridge", lambda *_: bridge)
    connect = AsyncMock(return_value=(None, None))
    monkeypatch.setattr(asyncio, "open_unix_connection", connect)
    now = 53
    with pytest.raises(ValueError, match="extension_denied"):
        asyncio.run(extension.open_extension(grant))
    assert json.loads(bridge.send.await_args.args[0])["ttl"] == 17
    bridge.close.assert_awaited_once()
    now = 70
    with pytest.raises(ValueError, match="access_expired"):
        asyncio.run(extension.open_extension(grant))
    connect.assert_awaited_once()
