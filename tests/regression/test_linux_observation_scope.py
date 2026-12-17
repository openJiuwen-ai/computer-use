# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""AT-SPI ownership references remain queryable without expanding the requested tree."""

import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from computer_use.protocol.observation.adapters.wire import DriverWire, query_facts


@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "os_adapter/linux/src"))
    from computer_use_linux.objects.native_store import NativeStore
    from computer_use_linux.read.native_facts import NativeFacts
    from computer_use_linux.read.native_observation import encode_observation

    children = {"window": ["cell"]}
    parents = {"window": "application", "cell": "group"}
    accessible = SimpleNamespace(
        get_name=str,
        get_parent=parents.get,
        get_interfaces=lambda item: ["TableCell", "Selection"] if item == "cell" else [],
        get_child_count=lambda item: len(children.get(item, ())),
        get_child_at_index=lambda item, index: children[item][index],
        get_relation_set=lambda item: [],
    )
    atspi = SimpleNamespace(
        Accessible=accessible,
        TableCell=SimpleNamespace(get_table=lambda item: "table"),
        Selection=SimpleNamespace(get_n_selected_children=lambda item: 1, get_selected_child=lambda item, i: "group"),
        RelationType=SimpleNamespace(LABELLED_BY=1, LABEL_FOR=2),
    )
    ctx = SimpleNamespace(check=lambda: None, deadline=time.monotonic() + 10)
    ax = SimpleNamespace(
        ctx=ctx,
        native_key=str,
        pump=lambda: None,
        live=lambda item: None,
        glib=SimpleNamespace(Error=RuntimeError),
        atspi=atspi,
        call=lambda method, *args: method(*args),
    )
    store = NativeStore(ax)
    collector = NativeFacts(ax, store, "session")

    def read(root="window", *, token=None, **changes):
        query = {"fields": ["name"], "maxNodes": 10, "maxDepth": 3} | changes
        target = {"surface": "surface", "node": token if token is not None else store.keep("surface", root)}
        wire = encode_observation(collector.collect(target, query, ctx))
        return wire, query_facts(DriverWire(wire))

    return SimpleNamespace(read=read, store=store, children=children)


def test_ownership_references_are_not_missed_descendants(desktop):
    wire, facts = desktop.read()
    assert wire["read"]["complete"]
    assert not facts["stopReasons"]
    assert [item["values"]["name"] for item in facts["nodes"]] == ["window", "cell"]
    outside = {node["id"] for node in wire["nodes"] if node["properties"] is None}
    assert set(facts["unread"]) == outside
    assert {desktop.store.get(ref, "surface").obj for ref in outside} == {"application", "group", "table"}
    # Explicitly request the retained, previously unexpanded table on this surface.
    table = next(
        edge["targets"][0] for edge in facts["relations"] if edge["property"] == "TableCell.table" and edge["targets"]
    )
    assert desktop.read(token=table)[1]["nodes"][0]["values"]["name"] == "table"


@pytest.mark.parametrize("budget", [{"maxNodes": 1}, {"maxDepth": 0}])
def test_requested_child_still_marks_the_tree_partial(desktop, budget):
    wire, facts = desktop.read(**budget)
    assert not wire["read"]["complete"] and facts["stopReasons"]
    assert desktop.store.keep("surface", "cell") in facts["unread"]


def test_an_explicit_selection_edge_can_require_the_same_object_as_parent(desktop):
    query = {"followRelations": ["Selection.selectedChildren"]}
    wire, facts = desktop.read(maxDepth=1, **query)
    assert not wire["read"]["complete"] and facts["stopReasons"]
    assert desktop.store.keep("surface", "group") in facts["unread"]
    wire, facts = desktop.read(maxDepth=2, **query)
    assert wire["read"]["complete"] and not facts["stopReasons"]
    assert [item["values"]["name"] for item in facts["nodes"]] == ["window", "cell", "group"]


def test_explicit_parent_page_still_expands_its_target(desktop):
    page = {"property": "parent", "limit": 1, "cursor": None}
    wire, facts = desktop.read(root="cell", relationPage=page)
    assert [item["values"]["name"] for item in facts["nodes"]] == ["cell", "group"]
    assert wire["read"]["complete"] and not facts["stopReasons"]


def test_paged_viewport_shape_change_with_full_count_is_not_complete(desktop, monkeypatch):
    from computer_use_linux.read.native_table_viewport import TableViewport, TableViewportRead

    gap = "Native table geometry or dimensions changed during sampling."
    partial = TableViewportRead(["cell"], 1, gap, ((1, 1), (0, 0, 40, 16), (0, 0, 0, 0)), "Sampled viewport.")
    monkeypatch.setattr(TableViewport, "read", lambda *args: partial)
    page = {"property": "Table.viewportCandidates", "limit": 1, "cursor": None}
    wire, facts = desktop.read(root="table", relationPage=page)
    edge = next(item for item in facts["relations"] if item["property"] == page["property"])
    assert edge["state"] == "partial" and gap in edge["detail"]
    assert not wire["read"]["complete"] and facts["stopReasons"]


@pytest.mark.parametrize("reason", ["invalid", "exception"])
def test_child_count_error_is_not_an_empty_tree(desktop, monkeypatch, reason):
    def count(item):
        if reason == "invalid":
            return -1
        raise RuntimeError("Child count unavailable.")

    monkeypatch.setattr(desktop.store.ax.atspi.Accessible, "get_child_count", count)
    wire, facts = desktop.read()
    edge = next(item for item in facts["relations"] if item["property"] == "children")
    assert edge["state"] == "error" and edge["detail"] and not edge["targets"]
    assert not wire["read"]["complete"] and facts["stopReasons"]


def test_parent_error_only_marks_an_explicit_page_incomplete(desktop, monkeypatch):
    def parent(item):
        raise RuntimeError("Parent unavailable.")

    monkeypatch.setattr(desktop.store.ax.atspi.Accessible, "get_parent", parent)
    wire, facts = desktop.read()
    edge = next(item for item in facts["relations"] if item["property"] == "parent")
    assert edge["state"] == "error" and "Parent unavailable" in edge["detail"]
    assert wire["read"]["complete"] and not facts["stopReasons"]
    wire, facts = desktop.read(relationPage={"property": "parent", "limit": 1, "cursor": None})
    assert not wire["read"]["complete"] and facts["stopReasons"]


def test_reference_budget_exhaustion_is_reported_even_if_no_child_token_fits(desktop):
    desktop.store.pins.update(range(7999))
    wire, facts = desktop.read()
    assert not wire["read"]["complete"]
    assert "Native graph reference budget exhausted." in facts["stopReasons"]
    children = next(edge for edge in facts["relations"] if edge["property"] == "children")
    assert children["state"] == "partial" and not children["targets"]


@pytest.mark.parametrize("children", [[None], [f"item {i}" for i in range(129)]], ids=["missing", "page-boundary"])
def test_a_gap_in_requested_children_needs_no_missing_token_to_be_partial(desktop, children):
    desktop.children["orphan"] = children
    wire, facts = desktop.read(root="orphan", maxNodes=140)
    edge = next(edge for edge in facts["relations"] if edge["property"] == "children")
    assert edge["state"] == "partial" and edge["total"] == len(children)
    assert not wire["read"]["complete"] and facts["stopReasons"]


def test_a_requested_page_does_not_require_targets_on_other_pages(desktop):
    desktop.children["orphan"] = ["one", "two"]
    cursor = None
    for name in ("one", "two"):
        page = {"property": "children", "limit": 1, "cursor": cursor}
        wire, facts = desktop.read(root="orphan", relationPage=page)
        assert wire["read"]["complete"] and not facts["stopReasons"]
        edge = next(edge for edge in facts["relations"] if edge["property"] == "children")
        assert edge["state"] == "partial" and edge["targets"] == [desktop.store.keep("surface", name)]
        cursor = edge.get("cursor")
    assert cursor is None
    desktop.children["orphan"] = [None, "two"]
    wire, facts = desktop.read(root="orphan", childrenPage={"limit": 1, "cursor": None})
    assert not wire["read"]["complete"] and facts["stopReasons"]


def test_pending_sibling_is_the_missing_target_after_the_node_limit(desktop):
    desktop.children["orphan"] = ["seen", "pending"]
    wire, facts = desktop.read(root="orphan", maxNodes=2, maxDepth=4)
    assert not wire["read"]["complete"] and facts["stopReasons"]
    assert [row["values"]["name"] for row in facts["nodes"]] == ["orphan", "seen"]
    assert facts["unread"] == [desktop.store.keep("surface", "pending")]
