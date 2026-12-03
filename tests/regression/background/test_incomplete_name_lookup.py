# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep the file-panel lookup incomplete while exposing usable numbered alternatives."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import Computer, ComputerUseError
from computer_use.interaction.query.pipeline import FindElementPipeline
from computer_use.native.contracts import Binding
from computer_use.native.query.path import resolve_path
from computer_use.session import events
from computer_use.session.interfaces import InstanceState, WindowIdentity
from computer_use.session.observed_lookup import captured_lookup_scopes, publish_lookup_scopes
from computer_use_mcp import runtime

from regression.background.test_macos_fixed_image_scope import _replay_element_click

ROOT = Binding("session", "app", "sheet", "surface", "root")
GAP = "offscreen row cells not expanded"
PATH = [{"role": "button", "name": "Cancel", "identifier": "dismiss"}]


async def incomplete_lookup(root=ROOT, path=PATH, *, paged=False):
    def node(token, role, name, identifier="dismiss"):
        values = {"AXTitle": name, "AXRole": role, "AXIdentifier": identifier}
        return {"node": token, "values": values, "requestedFields": list(values), "fieldStatus": {}}

    def children(source, targets, **extra):
        return {"source": source, "property": "AXChildren", "certainty": "confirmed",
                "state": "complete", "targets": targets, **extra}

    batch = {
        "session": root.session, "surface": root.surface, "platform": "macos", "roots": [root.node],
        "observed": {"id": "live-1"}, "outsideWindowNodes": ["outside"],
        "nodes": [
            node("root", "AXSheet", "Open"), node("row", "AXRow", "Files"),
            node("one", "AXButton", "Cancel"), node("two", "AXButton", "Cancel"),
            node("changed", "AXButton", "Retry"), node("label", "AXStaticText", "Cancel"),
            node("secondary", "AXButton", "Cancel", "other"), node("outside", "AXButton", "Cancel"),
        ],
        "relations": [children("root", ["row", "one", "two", "changed", "label", "secondary", "outside"]),
                      children("row", [], state="partial", unavailablePositions=[0], detail=GAP)],
    }
    if paged:
        page = {**batch, "nodes": [batch["nodes"][0], batch["nodes"][2]], "relations": [
            children("root", ["one"], state="partial", offset=0, total=2, unavailablePositions=[1], detail=GAP),
        ]}
        first = {**batch, "nodes": batch["nodes"][:1], "relations": [children("root", [], state="partial", total=2)]}
        port = SimpleNamespace(platform="macos", capabilities=("nativeRelationPages",),
                               query_nodes=AsyncMock(side_effect=[first, page]))
    else:
        port = SimpleNamespace(platform="macos", query_nodes=AsyncMock(return_value=batch))
    with pytest.raises(ComputerUseError) as caught:
        await resolve_path(port, "read-only", root, lambda: 800, path, strict_window=True)
    assert caught.value.code == "observation_incomplete" and caught.value.effect == "none"
    assert GAP in str(caught.value)
    assert port.query_nodes.await_count == (2 if paged else 1)
    return caught.value


def delivered_source(state, root, aliases, displayed):
    capture = object()
    tree = SimpleNamespace(capture=capture, refs=aliases)
    for ref, token in aliases.items():
        state.refs[ref] = {"binding": replace(root, node=token)}
    sources = captured_lookup_scopes(
        state, ((root, tree),), (capture,), 1, (), displayed_refs={id(capture): tuple(displayed)},
    )
    publish_lookup_scopes(state, sources)


def test_incomplete_relation_page_keeps_already_collected_matching_button_for_recovery():
    from computer_use.session.observed_lookup import describe_published_name_candidates

    error = asyncio.run(incomplete_lookup(paged=True))
    state = InstanceState(selector="probe", session=ROOT.session, windows={4: ROOT.root_window})
    delivered_source(state, ROOT, {"17": "one"}, ["17"])
    describe_published_name_candidates(state, error)
    assert "Window 4's delivered observation has matching numbered elements: 17." in str(error)


@pytest.mark.parametrize(("condition", "expected"), [
    ("no-observation", ""), ("other-window", ""), ("none-displayed", ""), ("retired", ""),
    ("replaced", ""), ("one", "17."), ("multiple", "17, 25."),
])
def test_incomplete_lookup_reports_only_current_matches_published_in_the_same_window(condition, expected):
    error = asyncio.run(incomplete_lookup())
    from computer_use.session.observed_lookup import describe_published_name_candidates

    state = InstanceState(selector="probe", session=ROOT.session, windows={4: ROOT.root_window})
    aliases = {"17": "one", "25": "two", "26": "changed", "27": "label", "28": "secondary", "29": "outside"}
    displayed = ["17", "26", "27", "28", "29"]
    scope = replace(ROOT, root_window="other", surface="other-surface") if condition == "other-window" else ROOT
    if condition == "multiple":
        displayed.append("25")
    if condition != "no-observation":
        delivered_source(state, scope, aliases, [] if condition == "none-displayed" else displayed)
    if condition == "retired":
        state.release_retired_content({WindowIdentity(scope.root_window, scope.surface, scope.instance)})
    if condition == "replaced":
        state.refs["17"] = {"binding": replace(scope, node="different")}
    describe_published_name_candidates(state, error)
    assert "use its number" in str(error) if expected else "matching numbered elements" not in str(error)
    if expected:
        assert f"Window 4's delivered observation has matching numbered elements: {expected}" in str(error)
    assert error.code == "observation_incomplete" and error.effect == "none"


def test_mcp_returns_numbered_recovery_and_no_input_receipt(monkeypatch):
    monkeypatch.setattr(events, "_action_handler", None)
    monkeypatch.setattr(runtime, "require_image_delivery", lambda: None)
    for name in ("set_execution_guard", "set_diagnostic_handler", "set_text_page_handler", "set_observation_handler"):
        monkeypatch.setattr(runtime, name, lambda _handler: None)

    async def scenario():
        def factory():
            computer = Computer(allow_global_input=False)
            controller, resolve, _, _ = _replay_element_click(monkeypatch, "press-only", computer)

            def prepare():
                original = resolve()
                app = original._owner
                state = app._instance
                root = replace(original._snapshot["binding"], node="root")
                controller.state(state.owners[root.root_window]).query_target = root
                delivered_source(state, root, {"17": "one"}, ["17"])
                computer.fixture_window = next(iter(state.windows))
                computer.app = lambda _: app

                async def replay(_pipeline, request, _control):
                    raise await incomplete_lookup(root, [dict(step) for step in request.path])

                monkeypatch.setattr(FindElementPipeline, "arun", replay)

            computer.prepare_fixture = prepare
            return computer

        host = runtime.Runtime(lambda _message: None, computer_factory=factory)
        try:
            result = await host.execute({
                "code": 'computer.prepare_fixture()\ncomputer.app("probe").element("Cancel", '
                        'window=computer.fixture_window, fresh=True).click()',
                "executionId": "visible-cancel",
            })
        finally:
            await host.close()
        assert result["isError"]
        assert result["_meta"]["computer-use"]["receipts"] == []
        assert result["_meta"]["computer-use"]["failure"]["effect"] == "none"
        reply = result["content"][-1]["text"]
        assert GAP in reply and "delivered observation has matching numbered elements: 17." in reply
        assert "Effect: none" in reply

    asyncio.run(scenario())
