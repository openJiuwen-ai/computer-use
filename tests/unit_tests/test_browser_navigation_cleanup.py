# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from computer_use_browser import controls
from computer_use_browser.protocols import Attempt


@pytest.mark.parametrize("loader,ack", [("new", True), ("old", True), (None, True), ("new", False)])
def test_navigation_cleanup_requires_both_acks_and_new_document(loader, ack):
    asyncio.run(_check_cleanup(loader, ack))


async def _check_cleanup(loader, ack):
    events = []

    async def send(method, params):
        if method == "Page.createIsolatedWorld":
            return {"executionContextId": 1}
        if method == "DOM.resolveNode":
            return {"object": {"objectId": "old-handle"}}
        if method == "Input.dispatchMouseEvent":
            events.append(params["type"])
            if not ack and params["type"] == "mouseReleased":
                raise RuntimeError("lost release")
            return {}
        assert method == "Runtime.releaseObject"
        raise RuntimeError("disposed context")

    frames = AsyncMock(side_effect=[{"id": "a", "loaderId": "old"}, {"loaderId": loader}])
    tab = SimpleNamespace(frame=frames, session=SimpleNamespace(send=send))
    attempt = Attempt(monotonic() + 5)
    with patch.object(controls, "_inspect", AsyncMock(side_effect=[{}, {"x": 2, "y": 3}])):
        action = controls.interact_node(tab, {"kind": "click"}, attempt, 1)
        if loader == "new" and ack:
            await action
            assert attempt.dispatch == "dispatched"
        else:
            with pytest.raises(RuntimeError):
                await action
    assert events == ["mousePressed", "mouseReleased"]
    assert frames.await_count == (2 if ack else 1)
