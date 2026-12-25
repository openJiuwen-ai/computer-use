# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""AX can retain a genuinely interactive canvas as an uninteresting DOM node."""

import asyncio
import re
from unittest.mock import AsyncMock

import pytest
from computer_use_browser.page import BoundPage
from computer_use_browser.protocols import Rejected


def _ignored(node_id, reason):
    return {
        "nodeId": str(node_id),
        "backendDOMNodeId": node_id,
        "role": {"value": "none"},
        "ignored": True,
        "ignoredReasons": [{"name": reason}],
    }


def _snapshot(*, detached=False):
    # Only #2 denotes an actual canvas available for interaction. #1 is not a
    # canvas, #3 is in an aria-hidden subtree and #4 is suppressed by the page.
    nodes = [
        _ignored(1, "uninteresting"),
        _ignored(2, "uninteresting"),
        _ignored(3, "ariaHiddenSubtree"),
        _ignored(4, "notRendered"),
        {"nodeId": "5", "backendDOMNodeId": 5, "role": {"value": "button"}, "name": {"value": "Done"}},
    ]
    tab = BoundPage(None, AsyncMock(), "tab")
    frame = {"frameTree": {"frame": {"loaderId": "doc", "id": "main"}}}
    tab.session.send.side_effect = [
        {"targetInfo": {"targetId": "tab", "title": "A", "url": "https://example.test"}},
        frame,
        {"nodes": nodes},
        {"root": {"nodeId": 7}},
        {"nodeIds": [102, 103, 104]},
        *(
            [RuntimeError("DOM.describeNode failed.")]
            if detached
            else [{"node": {"nodeName": "CANVAS", "backendNodeId": i}} for i in (2, 3, 4)]
        ),
        frame,
    ]
    return tab, nodes, asyncio.run(tab.snapshot())


def test_unlabelled_canvas_requires_both_dom_and_ax_evidence():
    tab, nodes, view = _snapshot()
    tokens = re.findall(r"Canvas \[within=(canvas-[a-f0-9]+)\]", view["text"])
    assert len(tokens) == 1 and "[e1] button Done" in view["text"]
    tab.session.send.side_effect = [{"frameTree": {"frame": {"loaderId": "doc", "id": "main"}}}]
    assert asyncio.run(tab.refs.canvas(tab, tokens[0], nodes))["backendDOMNodeId"] == 2
    tab.session.send.side_effect = [{"frameTree": {"frame": {"loaderId": "other", "id": "main"}}}]
    with pytest.raises(Rejected, match="stale_ref"):
        asyncio.run(tab.refs.canvas(tab, tokens[0], nodes))


def test_detached_canvas_does_not_break_structured_snapshot():
    _, _, view = _snapshot(detached=True)
    assert view["text"] == "[e1] button Done"
