# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A loading page can temporarily return its root as the hit receiver after scrolling."""

import asyncio
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use_browser.controls import interact_node
from computer_use_browser.disclosure import wait_for_disclosure
from computer_use_browser.protocols import Attempt, Rejected


def _tab(*checks, moved=False):
    observations = iter(({"moved": moved}, *checks))
    sent = []
    stages = []

    async def send(method, params):
        if method == "Page.createIsolatedWorld":
            return {"executionContextId": 1}
        if method == "DOM.resolveNode":
            assert params["backendNodeId"] == 7
            return {"object": {"objectId": "bound"}}
        if method == "Runtime.callFunctionOn":
            assert params["objectId"] == "bound"
            stages.append(params["arguments"][1]["value"])
            return {"result": {"value": next(observations)}}
        if method == "Input.dispatchMouseEvent":
            sent.append((params["type"], params["x"], params["y"]))
            return {}
        assert method == "Runtime.releaseObject"

    tab = SimpleNamespace(frame=AsyncMock(return_value={"id": "main"}), session=SimpleNamespace(send=send))
    tab.stages = stages
    return tab, sent


def _run(tab, attempt, verify):
    asyncio.run(interact_node(tab, {"kind": "click", "target": {}}, attempt, 7, verify=verify))


@pytest.mark.parametrize("moved", [False, True])
def test_loading_root_hit_is_rechecked_before_single_dispatch(moved):
    tab, sent = _tab({"reason": "target_obscured", "loading": True}, {"x": 15, "y": 16}, moved=moved)
    verify = AsyncMock()
    _run(tab, Attempt(monotonic() + 3), verify)
    assert verify.await_count == 3
    assert tab.stages == ["prepare"] + ["afterScroll" if moved else "input"] * 2
    assert sent == [("mousePressed", 15, 16), ("mouseReleased", 15, 16)]


def test_loading_click_cannot_follow_a_replacement():
    tab, sent = _tab({"reason": "target_not_visible", "loading": True})
    verify = AsyncMock(side_effect=[None, None, Rejected("target_changed")])
    with pytest.raises(Rejected, match="target_changed"):
        _run(tab, Attempt(monotonic() + 3), verify)
    assert sent == []


def test_loading_click_obeys_cancellation():
    tab, sent = _tab({"reason": "target_obscured", "loading": True})
    calls = 0

    def checkpoint():
        nonlocal calls
        calls += 1
        if calls > 1:
            raise asyncio.CancelledError

    with pytest.raises(Rejected, match="cancelled"):
        _run(tab, Attempt(monotonic() + 3, checkpoint=checkpoint), AsyncMock())
    assert sent == []


@pytest.mark.parametrize("loading,dispatch", [(False, "notDispatched"), (True, "partial"), (True, "unknown")])
def test_loading_click_never_retries_an_overlay_or_replays_input(loading, dispatch):
    tab, sent = _tab({"reason": "target_obscured", "loading": loading})
    verify = AsyncMock()
    with pytest.raises(Rejected, match="target_obscured"):
        _run(tab, Attempt(monotonic() + 3, dispatch=dispatch), verify)
    assert verify.await_count == 2
    assert sent == []


def test_loading_click_never_renews_an_exhausted_budget(monkeypatch):
    from computer_use_browser import controls

    tab, sent = _tab({"reason": "target_obscured", "loading": True}, moved=True)
    times = iter((0, 1.26))
    monkeypatch.setattr(controls, "monotonic", lambda: next(times))
    with pytest.raises(Rejected, match="target_obscured"):
        _run(tab, Attempt(monotonic() + 3), AsyncMock())
    assert sent == []


def _disclosure_tab(*results):
    replies = [{"listeners": [{"type": kind, "backendNodeId": node} for kind, node in row]} for row in results]
    listeners = AsyncMock(side_effect=replies)
    return SimpleNamespace(last_disclosure=None, session=SimpleNamespace(send=listeners))


def test_disclosure_waits_only_for_its_own_new_handler():
    state = {"state": [None, None, False], "loading": True, "inline": True}
    early = [("click", 7), ("click", 9), ("focus", 7)]
    tab = _disclosure_tab(early, [*early, ("click", 7)])
    probe = AsyncMock(return_value=state)
    asyncio.run(wait_for_disclosure(tab, "bound", ("doc", 7), state, Attempt(monotonic() + 3), probe))
    assert tab.session.send.await_count == 2
    tab.session.send.assert_awaited_with(
        "DOMDebugger.getEventListeners", {"objectId": "bound", "depth": 1, "pierce": True}
    )
    probe.assert_awaited_once()


def test_loading_disclosure_preserves_timeout_and_never_replays_unknown():
    state = {"state": [None, None, False], "loading": True, "inline": False}
    tab = _disclosure_tab([])
    probe = AsyncMock()
    for dispatch in ("partial", "unknown", "dispatched", "notDispatched"):
        attempt = Attempt(monotonic() + 0.5, dispatch=dispatch)
        with pytest.raises(Rejected, match="page_not_ready"):
            asyncio.run(wait_for_disclosure(tab, "bound", ("doc", 7), state, attempt, probe))
        assert attempt.dispatch == dispatch
    assert tab.session.send.await_count == 1
    probe.assert_not_awaited()


def test_disclosure_cannot_follow_an_expansion_during_wait():
    state = {"state": ["false", None, False], "loading": True, "inline": True}
    tab = _disclosure_tab([("click", 7)])
    probe = AsyncMock(return_value={**state, "state": ["true", None, True]})
    with pytest.raises(Rejected, match="target_changed"):
        asyncio.run(wait_for_disclosure(tab, "bound", ("doc", 7), state, Attempt(monotonic() + 3), probe))
