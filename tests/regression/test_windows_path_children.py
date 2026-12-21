# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A UIA node can be the last readable object before its child enumeration times out."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import ComputerUseError
from computer_use.native.contracts import Binding
from computer_use.native.query.path import TargetQuery

ROOT = Binding("session", "app", "window", "surface", "root")
PATH = [{"identifier": "filter"}, {"role": "textField"}]


def children(source, *tokens, **extra):
    edge = {
        "source": source,
        "property": "RawViewChildren",
        "targets": list(tokens),
        "certainty": "confirmed",
        "state": "complete",
    }
    return {**edge, **extra}


def query_with_tail(reply, *, budget=8, operation="op", **tail):
    def node(token):
        role = "Edit" if token == "input" else "Group"
        values = {"ControlType": f"ControlType.{role}", "AutomationId": "filter" if token == "parent" else ""}
        return {
            "node": token,
            "values": values,
            "requestedFields": list(values),
            "fieldStatus": {},
            "actions": {"state": "complete", "items": []},
        }

    scope = {"session": "session", "platform": "windows", "surface": "surface"}
    gap = {"state": "timeout", "certainty": "unknown"}
    batch = dict(
        **scope,
        observed={"id": "batch"},
        roots=["root"],
        nodes=[node(k) for k in ("root", "parent", "input", "tail")],
        relations=[
            children("root", "parent", "tail"),
            children("parent", "input"),
            children("input"),
            children("tail", **{**gap, **tail}),
        ],
    )
    page = dict(**scope, observed={"id": "page"}, relation=reply)
    port = SimpleNamespace(
        platform="windows", query_nodes=AsyncMock(return_value=batch), query_relation=AsyncMock(return_value=page)
    )
    return TargetQuery(port, operation, ROOT, lambda: 650, strict_window=True, max_nodes=budget)


def test_windows_unread_children_continue_in_the_same_lookup():
    query = query_with_tail(children("tail"))
    assert asyncio.run(query.resolve(PATH)).node == "input"
    assert query.within == ("root", "parent")
    query.port.query_nodes.assert_awaited_once()
    target = Binding("session", "app", "window", "surface", "tail")
    query.port.query_relation.assert_awaited_once_with("op", target, "RawViewChildren", None, 8, 650)
    deps = [(dep.observed, dep.node) for dep in query.basis if "RawViewChildren" in dep.relations]
    assert ("page", "tail") in deps and ("batch", "tail") not in deps


@pytest.mark.parametrize(
    "reply",
    [children("tail", state="timeout", certainty="unknown"), children("tail", "root"), children("tail", "other")],
)
def test_windows_child_supplement_stays_bounded(reply):
    query = query_with_tail(reply, budget=4)
    with pytest.raises(ComputerUseError) as failure:
        asyncio.run(query.resolve(PATH))
    assert failure.value.code == "observation_incomplete" and failure.value.effect == "none"
    query.port.query_relation.assert_awaited_once()
    query.port.query_nodes.assert_awaited_once()


@pytest.mark.parametrize("tail", [{"state": "error"}, {"state": "partial"}, {"total": 1}, {"certainty": "conflicting"}])
def test_windows_other_gaps_do_not_lose_their_evidence(tail):
    query = query_with_tail(children("tail"), **tail)
    with pytest.raises(ComputerUseError) as failure:
        asyncio.run(query.resolve(PATH))
    assert failure.value.code == "observation_incomplete"
    query.port.query_relation.assert_not_awaited()


def test_windows_supplement_can_disprove_unique_match():
    query = query_with_tail(children("tail", "duplicate"))
    batch = query.port.query_nodes.return_value
    duplicate = {**batch["nodes"][1], "node": "duplicate"}
    query.port.query_nodes.side_effect = [
        batch,
        {
            **batch,
            "observed": {"id": "next"},
            "roots": ["duplicate"],
            "nodes": [duplicate],
            "relations": [children("duplicate")],
        },
    ]
    with pytest.raises(ComputerUseError) as failure:
        asyncio.run(query.resolve(PATH))
    assert failure.value.code == "ambiguous_target"
    query.port.query_relation.assert_awaited_once()


def test_windows_children_cannot_come_from_another_node():
    query = query_with_tail(children("parent"))
    with pytest.raises(ValueError, match="source or scope"):
        asyncio.run(query.resolve(PATH))


def test_captured_lookup_does_not_request_live_children():
    query = query_with_tail(children("tail"), operation=None)
    with pytest.raises(ComputerUseError) as failure:
        asyncio.run(query.resolve(PATH))
    assert failure.value.code == "observation_incomplete"
    query.port.query_relation.assert_not_awaited()


def menu_query(*names, kind="MenuItem", accelerator="Ctrl+S"):
    query = query_with_tail(children("tail"))
    rows = query.port.query_nodes.return_value["nodes"]
    for row in rows:
        row["values"]["Name"] = ""
        row["requestedFields"].append("Name")
    for row, name in zip(rows[1:], names, strict=False):
        row["values"].update(ControlType="ControlType." + kind, Name=name, AcceleratorKey=accelerator)
        row["requestedFields"].append("AcceleratorKey")
    return query


@pytest.mark.parametrize("native,requested", [("Save", "Save\tCtrl+S"), ("Save\tCtrl+S", "Save")])
def test_windows_menu_display_name_has_an_optional_shortcut(native, requested):
    query = menu_query(native)
    assert asyncio.run(query.resolve([{"name": requested}])).node == "parent"


def test_windows_shortcut_never_overrides_exact_or_ambiguous_bindings():
    path = [{"name": "Save"}]
    assert asyncio.run(menu_query("Save\tCtrl+S", "Save").resolve(path)).node == "input"
    with pytest.raises(ComputerUseError) as conflict:
        asyncio.run(menu_query("Save\tCtrl+S", "Save\tF2").resolve(path))
    assert conflict.value.code == "ambiguous_target"
    for query in (menu_query("Save", kind="Button"), menu_query("Save", accelerator="Ctrl+X")):
        with pytest.raises(ComputerUseError) as missing:
            asyncio.run(query.resolve([{"name": "Save\tCtrl+S"}]))
        assert missing.value.code == "element_not_found"


@pytest.mark.parametrize(
    "identifier, code", [("", None), ("filter", "ambiguous_target"), (None, "observation_incomplete")]
)
def test_prefetch_with_no_readable_body_defers_only_that_node(identifier, code):
    query = query_with_tail(children("tail"), budget=4)
    batch = query.port.query_nodes.return_value
    last = batch["nodes"][-1]
    unread = {
        **last,
        "values": {},
        "fieldStatus": {key: {"state": "timeout"} for key in last["requestedFields"]},
        "actions": {"items": [], "state": "unavailable"},
    }
    first = {**batch, "nodes": [*batch["nodes"][:-1], unread]}
    tail = {**last, "values": {**last["values"], "AutomationId": identifier}}
    second = {
        **batch,
        "observed": {"id": "tail-only"},
        "roots": ["tail"],
        "nodes": [unread if identifier is None else tail],
        "relations": [children("tail")],
    }
    query.port.query_nodes.side_effect = [first, second]
    if code:
        with pytest.raises(ComputerUseError) as error:
            asyncio.run(query.resolve(PATH))
        assert error.value.code == code
    else:
        assert asyncio.run(query.resolve(PATH)).node == "input"
        assert query.within == ("root", "parent")
    calls = query.port.query_nodes.await_args_list
    assert [call.args[1].node for call in calls] == ["root", "tail"]
    assert calls[-1].args[3] == 1 and calls[-1].kwargs["strict_window"]
    assert query.node_sources["tail"] == "tail-only"
    query.port.query_relation.assert_not_awaited()

def test_duplicate_menu_body_keeps_working_window_only_for_two_confirmed_paths():
    from computer_use.interaction.query.instances.scope import coalesce_menu_matches
    from computer_use.native.query.path import resolve_path

    menu = Binding("session", "app", "popup", "popup-surface", "popup-root")
    members = {
        t.root_window: {"instance": t.instance, "window": t.root_window, "surface": t.surface, "node": t.node}
        for t in (ROOT, menu)
    }
    members["popup"]["content"] = {
        "kind": "menu", "host": "window", "hostNode": "parent", "evidence": "UIA.ControlType.Menu"
    }
    instance = SimpleNamespace(directory={"platform": "windows", "session": "session"}, members=members)
    calls = query_with_tail(children("tail"))
    rows = calls.port.query_nodes.return_value["nodes"]
    rows[1]["values"]["ControlType"] = "ControlType.Menu"
    rows[2]["values"]["AutomationId"] = "command"

    def lookup(command):
        menus = set()
        binding, _ = asyncio.run(resolve_path(
            calls.port, "op", ROOT, lambda: 1000, [{"identifier": command}], menu_nodes=menus,
        ))
        return {"binding": binding, "lookup_menu_nodes": frozenset(menus)}

    host = lookup("command")
    assert host["lookup_menu_nodes"] == {"parent"}
    popup = {"binding": menu, "lookup_menu_nodes": {"popup-root"}}

    def reconcile(a, b, targets=(ROOT, menu)):
        matched = {1: a, 2: b}
        coalesce_menu_matches(instance, matched, targets)
        return list(matched)

    assert reconcile(host, popup) == [1]
    assert reconcile(popup, host) == [2]
    assert reconcile(host, popup, [ROOT]) == [1, 2]
    assert reconcile(host, popup, [ROOT, Binding("session", "app", "popup", "replaced", "popup-root")]) == [1, 2]
    assert reconcile(host, popup, [ROOT, Binding("session", "app", "popup", "popup-surface", "old")]) == [1, 2]
    assert reconcile(host, {"binding": menu}) == [1, 2]
    rows[3]["values"]["AutomationId"] = "another"
    assert reconcile(lookup("another"), popup) == [1, 2]
    rows[1]["values"]["ControlType"] = "ControlType.Group"
    assert reconcile(lookup("command"), popup) == [1, 2]
    rows[3]["values"]["AutomationId"] = "command"
    with pytest.raises(ComputerUseError) as ambiguous:
        lookup("command")
    assert ambiguous.value.code == "ambiguous_target"
