# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Round-trip exported selectors through the SDK's ordinary native path matcher."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace

import pytest
from compat_application_fixtures import ref, setup, surface
from computer_use import ComputerUseError
from computer_use.interaction.query.instances.scope import member_target
from computer_use.native.contracts import Binding
from computer_use.native.query.export import export_element_path
from computer_use.native.query.path import resolve_path


class Controls:
    platform = "macos"
    capabilities = ()

    def __init__(self):
        self.root = Binding("session", "app", "win", "surface", "root")
        self.calls = self
        # Native token, parent, role, accessible name, identifier, current value.
        self.rows = [
            ("root", None, "AXWindow", "Document", "", ""),
            ("tcp", "root", "AXRadioButton", "TCP", "tabs", False),
            ("udp", "root", "AXRadioButton", "UDP", "tabs", False),
            ("filter", "root", "AXCheckBox", "Limit to display filter", "limit", False),
            ("start", "root", "AXGroup", "Start", "start", ""),
            ("end", "root", "AXGroup", "End", "end", ""),
            ("first", "start", "AXTextField", "09:30", "", "09:30"),
            ("second", "end", "AXTextField", "09:30", "", "09:30"),
        ]

    @asynccontextmanager
    async def open(self, _binding, _timeout):
        yield SimpleNamespace(token="query", remaining=lambda: 1000)

    async def query_nodes(self, _op, binding, fields, _limit, _depth, _timeout, **_options):
        nodes, edges = [], []
        for token, parent, role, name, identifier, value in self.rows:
            raw = {"AXRole": role, "AXTitle": name, "AXIdentifier": identifier, "AXValue": value}
            nodes.append(
                {
                    "node": token,
                    "requestedFields": fields,
                    "values": {f: raw.get(f) for f in fields},
                    "fieldStatus": {},
                    "actions": {"state": "complete", "items": []},
                }
            )
            children = [r[0] for r in self.rows if r[1] == token]
            for prop, targets in (
                ("AXChildren", children),
                ("AXTitleUIElement", []),
                ("AXParent", [parent] if parent else []),
            ):
                edges.append(
                    {
                        "source": token,
                        "property": prop,
                        "targets": targets,
                        "state": "complete",
                        "certainty": "confirmed",
                        "total": len(targets),
                    }
                )
        return {
            "session": binding.session,
            "surface": binding.surface,
            "platform": self.platform,
            "roots": [binding.node],
            "nodes": nodes,
            "relations": edges,
            "observed": {"id": "now"},
        }

    async def find(self, path):
        result, _ = await resolve_path(self, "query", self.root, lambda: 1000, path)
        return result


def test_public_export_reuses_the_original_window_lookup(monkeypatch):
    controller, app = setup(surface("a"), surface("b"))
    window = ref(app, "b")
    ui = Controls()
    scope = member_target(app._instance, app._instance.members["b"])
    ui.root = replace(scope, node="root")
    target = replace(scope, node="filter")
    snapshot = {"binding": target, "scope_kind": "window"}
    app._instance.refs["42"] = snapshot
    element = app.element(42, window=window)
    calls = []

    async def lookup(owner, path, timeout, _control, *, fresh):
        calls.append((owner.identity.window, timeout, fresh))
        return {"binding": await ui.find(path)}

    monkeypatch.setattr(controller.interfaces, "element", lookup)
    monkeypatch.setattr(controller.port.calls, "open", ui.open)
    monkeypatch.setattr(controller.port, "query_nodes", ui.query_nodes)
    assert element.get_path() == [{"role": "checkBox", "identifier": "limit"}]
    assert calls == [("b", 0, True)]


@pytest.mark.parametrize("node", ["tcp", "filter", "first"])
def test_export_round_trips_with_duplicate_identifiers_and_changing_values(node):
    async def run():
        ui = Controls()
        binding = replace(ui.root, node=node)
        path = await export_element_path(ui, binding, ui.find)
        if node == "filter":
            assert path[0]["role"] == "checkBox"
        if node == "first":
            assert "09:30" not in str(path) and len(path) == 2
        ui.rows = [
            (k, p, r, "11:45" if n == "09:30" else n, i, "11:45" if v == "09:30" else v) for k, p, r, n, i, v in ui.rows
        ]
        assert await ui.find(path) == binding

    asyncio.run(run())


def test_identical_siblings_are_not_exported_as_a_unique_path():
    ui = Controls()
    ui.rows.append(("other", *ui.rows[1][1:]))
    with pytest.raises(ComputerUseError) as error:
        asyncio.run(export_element_path(ui, replace(ui.root, node="tcp"), ui.find))
    assert error.value.code == "ambiguous_target"


def test_unique_match_to_another_object_is_never_exported():
    ui = Controls()

    async def replaced(_path):
        return replace(ui.root, node="replacement")

    with pytest.raises(ComputerUseError) as error:
        asyncio.run(export_element_path(ui, replace(ui.root, node="filter"), replaced))
    assert error.value.code == "element_not_found"


def test_export_preserves_fatal_lookup_error_without_trying_another_selector():
    ui = Controls()
    failure = ComputerUseError(
        {"code": "permission_denied", "effect": "none", "target": "test window", "detail": "Accessibility denied"}
    )
    attempted = []

    async def denied(path):
        attempted.append(path)
        raise failure

    with pytest.raises(ComputerUseError) as raised:
        asyncio.run(export_element_path(ui, replace(ui.root, node="tcp"), denied))
    assert raised.value is failure
    assert len(attempted) == 1


def test_combines_name_and_identifier_when_neither_is_unique_on_its_own():
    ui = Controls()
    ui.rows.append(("other-tabs", "root", "AXRadioButton", "TCP", "other", False))
    path = asyncio.run(export_element_path(ui, replace(ui.root, node="tcp"), ui.find))
    assert path == [{"role": "radioButton", "identifier": "tabs", "name": "TCP"}]
