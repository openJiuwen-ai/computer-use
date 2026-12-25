# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window waits return when the title appears instead of sleeping out the budget."""

import asyncio
from types import SimpleNamespace

from computer_use.client.computer import Computer


class _Catalogue:
    def __init__(self, *titles):
        self.windows = tuple(SimpleNamespace(title=title) for title in titles)


def _wait():
    method = Computer.wait_for_window
    while hasattr(method, "__wrapped__"):
        method = method.__wrapped__
    return method


def test_wait_for_window_returns_as_soon_as_the_title_matches():
    computer = Computer.__new__(Computer)
    calls = {"n": 0}

    async def run(_request):
        calls["n"] += 1
        if calls["n"] < 3:
            return _Catalogue("Booking.com")
        return _Catalogue("冰岛酒店 - Booking.com")

    computer._controller = SimpleNamespace(run=run)
    catalogue = asyncio.run(_wait()(computer, app_name="chrome", title="冰岛", timeout_ms=3000))
    assert calls["n"] == 3
    assert catalogue.windows[0].title.startswith("冰岛")


def test_wait_for_window_rejects_an_unbounded_timeout():
    computer = Computer.__new__(Computer)
    computer._controller = SimpleNamespace()
    try:
        _wait()(computer, app_name="chrome", timeout_ms=10001)
    except Exception as error:  # noqa: BLE001 - the public call reports the rejected timeout
        assert "timeout_ms" in str(error)
    else:
        raise AssertionError("timeout above 10000 must be rejected")
