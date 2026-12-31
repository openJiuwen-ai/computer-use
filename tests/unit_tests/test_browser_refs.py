# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Small synthetic AX trees exercise the same projection with no optional browser dependency."""

import asyncio
from time import monotonic
from unittest.mock import AsyncMock

import pytest

from computer_use_browser.page import BoundPage
from computer_use_browser.protocols import Attempt, Rejected


def _node(number, role, name, *, parent=None, children=(), **states):
    return {
        "nodeId": str(number),
        "backendDOMNodeId": number,
        "role": {"value": role},
        "name": {"value": name},
        "parentId": str(parent) if parent else None,
        "childIds": list(map(str, children)),
        "properties": [{"name": key, "value": {"value": value}} for key, value in states.items()],
    }


def _snapshot(nodes):
    session = AsyncMock()
    frame = {"frameTree": {"frame": {"loaderId": "doc", "id": "main"}}}
    info = {"targetInfo": {"targetId": "A", "title": "Form", "url": "https://example.test/"}}
    session.send.side_effect = [info, frame, {"nodes": nodes}, frame]
    tab = BoundPage(None, session, "A")
    return tab, asyncio.run(tab.snapshot())


def test_snapshot_uses_tree_order_and_skips_text_values_even_with_child_ids():
    _, view = _snapshot(
        [
            _node(1, "group", "First", children=[2, 5]),
            _node(6, "group", "Second", children=[7]),
            _node(2, "textbox", "Greeting", children=[3], parent=1, readonly=True),
            _node(3, "StaticText", "Do not export me", parent=2),
            _node(5, "button", "Choose", parent=1, expanded=False),
            _node(7, "button", "Choose", parent=6, pressed="mixed"),
        ]
    )
    assert view["text"].splitlines() == [
        "group First",
        "  [e1] textbox Greeting [readonly]",
        "  [e2] button Choose [expanded=false]",
        "group Second",
        "  [e3] button Choose [pressed=mixed]",
    ]
    assert view["snapshotId"] and not view["truncated"]


def test_truncation_does_not_publish_or_accept_an_unseen_number():
    tab, view = _snapshot([_node(1, "button", "Shown"), _node(2, "button", "x" * 24000)])
    assert view["truncated"] and view["text"] == "[e1] button Shown"
    action = {"kind": "click", "target": {"by": "ref", "snapshotId": view["snapshotId"], "ref": "e2"}}
    with pytest.raises(Rejected, match="stale_ref"):
        asyncio.run(tab.refs.interact(tab, action, Attempt(monotonic() + 1)))
    assert tab.session.send.await_count == 4


def test_reference_from_another_session_is_not_valid_even_for_the_same_tab_and_doc():
    nodes = [_node(1, "button", "Choose")]
    _, first = _snapshot(nodes)
    tab, second = _snapshot(nodes)
    assert first["snapshotId"] != second["snapshotId"]
    action = {"kind": "click", "target": {"by": "ref", "snapshotId": first["snapshotId"], "ref": "e1"}}
    with pytest.raises(Rejected, match="stale_ref"):
        asyncio.run(tab.refs.interact(tab, action, Attempt(monotonic() + 1)))
    assert tab.session.send.await_count == 4


@pytest.mark.parametrize("extra", [{"query": "Other"}, {"within": "Other"}, {"role": "link"}])
def test_reference_cannot_be_combined_with_a_second_locator(extra):
    tab, view = _snapshot([_node(1, "button", "Choose")])
    target = {"by": "ref", "snapshotId": view["snapshotId"], "ref": "e1", **extra}
    with pytest.raises(Rejected, match="invalid_target"):
        asyncio.run(tab.refs.interact(tab, {"kind": "click", "target": target}, Attempt(monotonic() + 1)))
    assert tab.session.send.await_count == 4


def test_role_lookup_uses_the_snapshot_name_and_preserves_ambiguity():
    from computer_use_browser.backends.cdp.locator import _resolve

    # OSChina exposes a trailing space in its AX tree; the snapshot has trimmed it.
    nodes = [_node(1, "button", "URL编码 "), _node(2, "button", " URL解码"), _node(3, "link", "URL编码")]
    tab, view = _snapshot(nodes)
    assert "[e1] button URL编码\n" in view["text"]
    tab.session.send = AsyncMock(return_value={"nodes": nodes})
    target = {"by": "role", "role": "button", "name": "URL编码"}
    assert asyncio.run(_resolve(tab, target)) == 1
    assert asyncio.run(_resolve(tab, {**target, "name": " URL解码\n"})) == 2
    with pytest.raises(Rejected, match="no_dom"):
        asyncio.run(_resolve(tab, {**target, "name": "URL"}))

    with pytest.raises(Rejected, match="invalid_target"):
        asyncio.run(_resolve(tab, {**target, "name": "  "}))
    nodes.append(_node(4, "button", "URL编码"))
    with pytest.raises(Rejected, match="target_not_unique"):
        asyncio.run(_resolve(tab, target))


@pytest.mark.parametrize("value,expected", [("dark", "dark"), ("normal", "normal"), ("sensitive-token", None)])
@pytest.mark.parametrize("use_dom", [True, False])
def test_color_scheme_only_returns_known_values_from_isolated_world(value, expected, use_dom):
    session = AsyncMock()
    frame = {"frameTree": {"frame": {"id": "main", "loaderId": "doc", "url": "https://example.test/"}}}
    session.send.side_effect = [
        {"targetInfo": {"targetId": "A", "title": "Page", "url": "https://example.test/"}},
        frame, {"executionContextId": 19}, {"result": {"value": {"active": True}}},
        {"result": {"value": {"rows": [], "appearance": value} if use_dom else None}},
        *([] if use_dom else [{"nodes": []}, {"executionContextId": 19}, {"result": {"value": value}}]),
        frame,
    ]
    result = asyncio.run(BoundPage(None, session, "A").snapshot())
    assert result.get("rootColorScheme") == expected
    assert "sensitive-token" not in str(result)
    assert session.send.await_args_list[-2].args[1]["contextId"] == 19
    commands = [call.args[0] for call in session.send.await_args_list]
    assert commands.count("Accessibility.getFullAXTree") == int(not use_dom)


def test_editor_uses_live_value_after_classification_not_raw_ax_or_its_descendants():
    session = AsyncMock()
    frame = {"frameTree": {"frame": {"id": "main", "loaderId": "doc"}}}
    nodes = [
        {**_node(1, "textbox", "Search", children=[3]), "value": {"value": "old"}},
        {**_node(2, "textbox", "Code"), "value": {"value": "secret"}},
        _node(3, "StaticText", "protected child", parent=1),
        {**_node(4, "textbox", "Replaced"), "value": {"value": "private"}},
    ]
    session.send.side_effect = [
        {"targetInfo": {"targetId": "A", "title": "Page", "url": "about:blank"}},
        frame, {"nodes": nodes}, {"executionContextId": 12},
        {"object": {"objectId": "h1"}}, {"result": {"value": "冰岛"}}, {},
        {"object": {"objectId": "h2"}}, {"result": {"value": None}}, {},
        RuntimeError("gone"), frame,
    ]
    result = asyncio.run(BoundPage(None, session, "A").snapshot())
    assert result["text"].splitlines() == [
        '[e1] textbox Search [value="冰岛"]', "[e2] textbox Code", "[e3] textbox Replaced",
    ]
    requests = [call.args for call in session.send.await_args_list]
    assert [data["backendNodeId"] for method, *args in requests for data in args if method == "DOM.resolveNode"] == [
        1, 2, 4,
    ]
    assert requests.count(("Runtime.releaseObject", {"objectId": "h1"})) == 1
    assert requests.count(("Runtime.releaseObject", {"objectId": "h2"})) == 1


def test_navigation_while_classifying_fields_invalidates_the_observation():
    session = AsyncMock()
    nodes = [{**_node(1, "textbox", "Where"), "value": {"value": "old"}}]
    session.send.side_effect = [
        {"targetInfo": {"targetId": "A", "title": "Page", "url": "about:blank"}},
        {"frameTree": {"frame": {"id": "main", "loaderId": "before"}}},
        {"nodes": nodes},
        {"executionContextId": 12},
        {"object": {"objectId": "form"}},
        {"result": {"value": "old"}}, {},
        {"frameTree": {"frame": {"id": "main", "loaderId": "after"}}},
    ]
    with pytest.raises(Rejected, match="document_changed"):
        asyncio.run(BoundPage(None, session, "A").snapshot())
