# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Desktop delegation cleanup owned by the plugin runtime."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from interface_adapter.plugins.jiuwenswarm.runtime import ReplRuntime, desktop_lane


def test_banner_failure_does_not_block_the_desktop():
    async def check():
        session = SimpleNamespace(close=AsyncMock(return_value={}))
        runtime = ReplRuntime(session=session)
        runtime._banner = SimpleNamespace(close=AsyncMock(side_effect=OSError("banner unavailable")))
        task = runtime.start_close()
        assert task is runtime.start_close()
        await runtime.close()
        session.close.assert_awaited_once()
        runtime._banner.close.assert_awaited_once()
        assert runtime.cleanup_error is None
        assert desktop_lane().blocker is None

    asyncio.run(check())


def test_native_cleanup_failure_still_blocks_the_desktop():
    async def check():
        session = SimpleNamespace(close=AsyncMock(side_effect=OSError("unconfirmed session cleanup")))
        runtime = ReplRuntime(session=session)
        runtime._banner = SimpleNamespace(close=AsyncMock(side_effect=OSError("banner unavailable")))
        with pytest.raises(RuntimeError, match="unconfirmed session cleanup"):
            await runtime.close()
        assert desktop_lane().blocker == "unconfirmed session cleanup"

    asyncio.run(check())
