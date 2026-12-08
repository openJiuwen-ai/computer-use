# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A later popup lifetime end can contradict a host captured in the same read."""

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from compat_read_fixtures import children, element, snapshot
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.requests import ResolveElement
from computer_use.interaction.query.instances.scope import adopt, member_target
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.related import RelatedRead
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import current_operation_budget, operation_budget

from regression.test_compat_d34_read_contracts import directory, setup, window
from regression.test_compat_dynamic_observation import parent_result

pytestmark = pytest.mark.usefixtures("native_read")


@pytest.mark.parametrize("entry", ["app", "window"])
@pytest.mark.parametrize("transition", [
    "ended", "late_end", "omitted", "other_menu", "budget", "session_ended", "old_capture", "same_controls",
    "second_closed",
])
def test_host_tree_tracks_menu_lifetime_in_same_read(monkeypatch, entry, transition):
    form, menu = window("Form"), window("Menu", parent="Form")
    menu["content"] = {"kind": "menu", "host": "Form", "hostNode": "menu-node", "evidence": "AXChildren"}
    before = directory(form, menu)
    ended_menu = {**menu, "instance": "another-menu-lifetime"} if transition == "other_menu" else menu
    after = directory(form, ended=() if transition == "omitted" else (ended_menu,))
    peer = window("Other")
    intermediate = directory(form, peer) if transition == "late_end" else after
    if transition == "second_closed":
        reopened = {**menu, "instance": "new-menu-lifetime"}
        intermediate = directory(form, reopened, ended=(menu,))
        after = directory(form, ended=(menu, reopened))
    controller, app, state = setup(before)
    adopt(controller, app, before)
    target = member_target(state, form)
    related = RelatedRead(target, (WindowIdentity.of(form), WindowIdentity.of(menu)))

    def host_tree(expanded, *, capture=None):
        root = element(form["node"], "AXWindow", "Form")
        label = "Choose a device" if expanded else "Selected projector"
        root["properties"].append(children(["field", "opener"]))
        opener = element("opener", "AXMenuButton", "Devices")
        opener["properties"].append(children(["menu-node"] if expanded else []))
        nodes = [root, opener, element("field", "AXStaticText", label)]
        if expanded:
            nodes.append(element("menu-node", "AXMenu", "Device options"))
        return snapshot(target, nodes=nodes, observation_id=capture or ("old" if expanded else "fresh"))

    # Use the real session numbering path for both the prior delivery and
    # the intermediate capture whose menu reference may never be delivered.
    old, = controller.reader.number_snapshots((host_tree(True),))
    if transition in {"budget", "old_capture", "second_closed"}:
        prior, = controller.reader.number_snapshots((host_tree(False, capture="previously-delivered"),))
        clean = directory(form)
        original = replace(parent_result(state, form, clean, clean), scope_confirmed=True, tree=prior)
        observation = asyncio.run(InterfaceReadPipeline(controller).collect_resolved(
            app, "tree", True, None, clean, original, None, None,
        ))
        assert "Selected projector" in str(observation.text)
        prior_ref = next(ref for ref, node in prior.refs.items() if node == "field")
        previous_binding = asyncio.run(controller.run(ResolveElement(app, int(prior_ref), 0)))
        adopt(controller, app, before)
    app._anchor = "Form" if entry == "window" else None
    initial = replace(parent_result(state, form, before, intermediate), scope_confirmed=True, tree=old)
    controller.reader.read = AsyncMock(return_value=initial)
    calls = []

    async def read_member(binding, **options):
        if binding.root_window == "Other":
            return snapshot(binding)
        assert binding == target
        calls.append(current_operation_budget())
        if entry == "window" and len(calls) == 1:
            return host_tree(True)
        if transition == "session_ended":
            controller.port.connection.session_identity = (2, "replacement")
            raise TimeoutError("worker generation ended")
        if transition == "budget":
            raise TimeoutError("host refresh timed out")
        if transition in {"old_capture", "same_controls", "second_closed"}:
            return host_tree(True, capture="old" if transition == "old_capture" else "new-observation")
        return host_tree(False)

    controller.reader.reader.read = read_member

    async def refresh(*args, **kwargs):
        current = intermediate if entry == "window" and state.directory is before else after
        adopt(controller, app, current)
        return current

    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)

    async def run():
        with operation_budget(5000) as budget:
            result = await InterfaceReadPipeline(controller).collect_resolved(
                app, "tree", True, None, before, None, None, related,
            )
            return result, budget

    if transition == "session_ended":
        with pytest.raises(TimeoutError, match="worker generation ended"):
            asyncio.run(run())
        return
    result, budget = asyncio.run(run())
    received = str(result.text)
    expected_reads = int(entry == "window") + int(transition not in {"omitted", "other_menu"})
    assert calls == [budget] * expected_reads
    if transition in {"ended", "late_end"}:
        assert "Selected projector" in received
        assert "Choose a device" not in received
    elif transition not in {"budget", "old_capture", "second_closed"}:
        assert "Choose a device" in received
    if transition in {"budget", "old_capture", "second_closed"}:
        assert "closed" in received and "historical" in received
        assert "Choose a device" not in received and "Menu contents observed" not in received
        coverage = next(row for row in observation_data(result)["window_coverage"] if row["window"] == "Form")
        assert coverage["missing"] == ("tree",)
        expected_capture = "new-observation" if transition == "second_closed" else "old"
        assert coverage["treeCollection"]["observation"] == expected_capture
        assert not observation_data(result)["refs"]
        assert any(source.facts is None and source.target.root_window == "Form"
                   for source in state.lookup_observations.values())
        assert asyncio.run(controller.run(ResolveElement(app, int(prior_ref), 0))) is previous_binding
        owner = controller.state(state.owners["Form"])
        assert owner.query_snapshot is None and owner.query_target == target
    if transition in {"budget", "old_capture", "second_closed", "ended", "late_end"}:
        menu_ref = next(ref for ref, node in old.refs.items() if node == "menu-node")
        with pytest.raises(ComputerUseError, match="was not observed") as failure:
            asyncio.run(controller.run(ResolveElement(app, int(menu_ref), 0)))
        assert failure.value.code == "stale_target"


def test_expanded_historical_host_keeps_numbered_element_binding(monkeypatch):
    form, menu = window("Form"), window("Menu", parent="Form")
    menu["content"] = {"kind": "menu", "host": "Form", "hostNode": "menu-node", "evidence": "AXChildren"}
    before = directory(form, menu)
    controller, app, state = setup(before)
    adopt(controller, app, before)
    app._anchor = None
    target = member_target(state, form)
    root = element(form["node"], "AXWindow", "Form")
    root["properties"].append(children(["field", "menu-node"]))
    tree, = controller.reader.number_snapshots((snapshot(target, nodes=[
        root, element("field", "AXButton", "Choose device"), element("menu-node", "AXMenu", "Options"),
    ]),))
    initial = replace(parent_result(state, form, before, before), scope_confirmed=False, tree=tree)
    controller.reader.read = AsyncMock(return_value=initial)

    async def read_member(binding, **options):
        return snapshot(binding)

    async def refresh(*args, **kwargs):
        partial = directory(reasons=("unconfirmed",))
        adopt(controller, app, partial)
        return partial

    controller.reader.reader.read = read_member
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", refresh)
    related = RelatedRead(target, (WindowIdentity.of(form), WindowIdentity.of(menu)))
    result = asyncio.run(InterfaceReadPipeline(controller).collect_resolved(
        app, "tree", True, None, before, None, None, related,
    ))
    assert "Choose device" in str(result.text)
    assert not state.members and state.input_context is None
    assert controller.state(state.owners["Form"]).query_snapshot is None
    assert any(source.target == target and source.facts is None for source in state.lookup_observations.values())
    ref = next(ref for ref, node in tree.refs.items() if node == "field")
    assert ref in observation_data(result)["refs"]
    adopt(controller, app, before)
    observed = asyncio.run(controller.run(ResolveElement(app, int(ref), 0)))
    assert observed["binding"] == replace(target, node="field")
    assert observed["window_identity"] == WindowIdentity.of(form)
