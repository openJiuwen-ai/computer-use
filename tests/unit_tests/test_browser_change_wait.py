# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A DOM signal may wake a lookup, never certify a target."""

import asyncio
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from computer_use_browser.backends.cdp import locator
from computer_use_browser.protocols import Attempt, Rejected


@pytest.mark.parametrize("wake", [True, False])
def test_change_rechecks_target_or_uses_bounded_fallback(monkeypatch, wake):
    frame = {"id": "main", "loaderId": "doc"}
    replies = [{"executionContextId": 5}, {"result": {"value": wake}}]
    tab = SimpleNamespace(frame=AsyncMock(return_value=frame), session=SimpleNamespace(send=AsyncMock(side_effect=replies)))
    resolve = AsyncMock(side_effect=[Rejected("no_dom"), 12])
    monkeypatch.setattr(locator, "_resolve", resolve)
    monkeypatch.setattr(locator, "interact_node", AsyncMock(return_value="checked"))
    action = {"kind": "waitFor", "target": {"by": "role", "role": "button"}}
    assert asyncio.run(locator.interact(tab, action, Attempt(monotonic() + 2))) == "checked"
    assert resolve.await_count == 2
    assert tab.session.send.await_count == 2
    assert "MutationObserver" in tab.session.send.await_args.args[1]["expression"]


def test_navigation_during_wait_does_not_rebind_target(monkeypatch):
    frames = [{"id": "main", "loaderId": doc} for doc in ("first", "first", "second")]
    tab = SimpleNamespace(frame=AsyncMock(side_effect=frames), session=SimpleNamespace(send=AsyncMock()))
    tab.session.send.side_effect = RuntimeError("context unavailable")
    resolve = AsyncMock(side_effect=Rejected("no_dom"))
    monkeypatch.setattr(locator, "_resolve", resolve)
    action = {"kind": "waitFor", "target": {"by": "role", "role": "button"}}
    with pytest.raises(Rejected, match="document_changed"):
        asyncio.run(locator.interact(tab, action, Attempt(monotonic() + 2)))
    assert resolve.await_count == 1
