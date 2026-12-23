# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An unchanged click result is observation evidence, not a wait/replay request."""

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from compat_read_fixtures import children, element, scalar, snapshot
from computer_use.interaction.query.instances.scope import adopt, member_target
from computer_use.interaction.read.model import AppObservation
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.related import RelatedRead
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.request.observation import selection_target
from computer_use.native.contracts import Intent
from computer_use.native.scopes import WorkingWindow
from computer_use.session.events import set_observation_handler
from computer_use.session.interfaces import WindowIdentity

from regression.test_compat_d34_read_contracts import directory, setup, window

pytestmark = pytest.mark.usefixtures("native_read")


@pytest.mark.parametrize("expanded", [False, True])
def test_postwrite_snapshot_is_delivered_once_without_sleeping_for_business_change(monkeypatch, expanded):
    a = window("A")
    catalog = directory(a, focused="A")
    controller, app, state = setup(catalog)
    original = member_target(state, a)
    root = element("node:A", "AXWindow", "Expanded" if expanded else "Closed")
    members = [element("button", "AXButton", "Duration")]
    if expanded:
        members.append(element("choice", "AXRow", "One hour"))
    root["properties"].append(children([item["id"] for item in members]))
    captured = snapshot(original, nodes=[root, *members], observation_id="actual-read")
    observed = AppObservation(
        selection=WorkingWindow("application", "Fixture", original), target=original,
        applications=None, source_directory=catalog, directory=catalog, tree=captured, image=None,
        document=DisplayDocument.join(()), refs={}, windows={}, gaps=(), scope_confirmed=True,
    )
    controller.reader.read = AsyncMock(return_value=observed)
    controller.reader.reader.wait_for_change = AsyncMock(side_effect=AssertionError("Unchanged is not pending"))
    pipeline = InterfaceReadPipeline(controller)
    resolve = AsyncMock(side_effect=AssertionError("No second full read"))
    monkeypatch.setattr("computer_use.interaction.read.views.pipeline.resolve", resolve)
    events = []
    set_observation_handler(events.append)
    try:
        result = asyncio.run(pipeline.collect_resolved(
            app, "tree", False, None, catalog, None, None,
            RelatedRead(original, (WindowIdentity.of(a),)),
        ))
    finally:
        set_observation_handler(None)
    assert ("Expanded" if expanded else "Closed") in result.text
    assert len(events) == 1 and events[0]["observation"]["state"] is result
    assert controller.reader.read.await_count == 1
    controller.reader.reader.wait_for_change.assert_not_awaited()
    resolve.assert_not_awaited()


def host_result(catalog, root, snapshot):
    return AppObservation(
        selection=WorkingWindow("application", "Fixture", root), target=root,
        applications=None, source_directory=catalog, directory=catalog, tree=snapshot, image=None,
        document=DisplayDocument.join(()), refs={}, windows={}, gaps=(), scope_confirmed=True,
    )


def local_detail(controller, target, fields, scope, issues=()):
    node = element(target.node, "AXUnknown", "")
    node["properties"] = [
        {"key": ["macos.ax", key], "value": scalar(value), **({"read": read} if read else {})}
        for key, value, read in fields
    ]
    return snapshot(target, nodes=[node], scope=scope, issues=issues,
                    references=controller.reader.reader.display_references(target.session))


def captured_detail(controller, target, properties, scope_kind, *, partial_selection=False):
    fields = [
        (key, value, {"complete": False} if partial_selection and key == "AXSelected" else None)
        for key, value in properties.items()
    ]
    return local_detail(controller, target, fields, scope_kind)


@pytest.mark.parametrize("selected, partial, reasons", [
    (True, False, ()), (True, False, ("descendant discovery budget",)), (False, False, ()), (True, True, ()),
])
def test_click_related_read_uses_exact_selected_item_or_falls_back(monkeypatch, selected, partial, reasons):
    a = window("A")
    catalog = directory(a, focused="A", reasons=reasons)
    controller, app, state = setup(catalog)
    adopt(controller, app, catalog)
    root = member_target(state, a)
    target = replace(root, node="file-row")
    detail = captured_detail(
        controller, target, {"AXRole": "AXRow", "AXTitle": "selected file", "AXSelected": selected}, None,
        partial_selection=partial,
    )
    full = captured_detail(controller, root, {"AXRole": "AXWindow", "AXTitle": "host fallback"}, "window")
    controller.reader.reader.read = AsyncMock(return_value=detail)
    controller.reader.read = AsyncMock(return_value=host_result(catalog, root, full))
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", AsyncMock(return_value=catalog))
    result = asyncio.run(InterfaceReadPipeline(controller).collect_resolved(
        app, "tree", False, None, catalog, None, None,
        RelatedRead(target, (WindowIdentity.of(a),), selection_target=target),
    ))
    assert controller.reader.reader.read.call_args.args == (target,)
    assert controller.reader.reader.read.call_args.kwargs["max_nodes"] == 4
    narrow = selected and not partial
    assert controller.reader.read.await_count == (0 if narrow else 1)
    if narrow:
        assert "AX scope: selected item only." in result.text
        assert "(selected) selected file" in result.text
        assert controller.state(state.owners["A"]).query_target == root
        assert "selected file" in result.text
    else:
        assert "AX scope: selected item only." not in result.text
        assert "host fallback" in result.text
    if reasons:
        assert reasons[0] in result.text


@pytest.mark.parametrize("selected", [False, True])
def test_partial_selection_does_not_justify_narrowing_a_click_or_copy_read(selected):
    a = window("A")
    controller, app, state = setup(directory(a, focused="A"))
    root = member_target(state, a)
    target = replace(root, node="row")
    detail = captured_detail(controller, target, {"AXRole": "AXRow", "AXSelected": selected}, None,
                             partial_selection=True)
    action = (ExecuteAction(app, Intent("key", {"key": "super+c"}), root) if selected
              else ExecuteAction(app, Intent("click", {"button": "left", "count": 1}), target))
    assert selection_target(action, detail, root) is None


def test_click_caption_uses_the_confirmed_selectable_cell_only():
    a = window("A")
    _controller, app, state = setup(directory(a, focused="A"))
    root = member_target(state, a)
    target = replace(root, node="filename")
    cell_target = replace(root, node="cell")
    filename = element("filename", "AXTextField", "")
    filename["properties"].append({"key": ["macos.ax", "AXSelected"], "value": scalar(False)})
    cell = element("cell", "AXCell", "")
    cell["properties"].append(children(["filename"]))
    for selected, partial, expected in ((False, False, cell_target), (True, False, None), (False, True, None)):
        evidence = {"key": ["macos.ax", "AXSelected"], "value": scalar(selected)}
        if partial:
            evidence["read"] = {"complete": False}
        detail = snapshot(cell_target, nodes=[{**cell, "properties": [*cell["properties"], evidence]}, filename])
        click = ExecuteAction(app, Intent("click", {"button": "left", "count": 1}), target)
        assert selection_target(click, detail, root) == expected


def test_click_then_copy_checks_the_previous_selected_detail_within_its_own_window(monkeypatch):
    a = window("A")
    b = window("B")
    catalog = directory(a, b, focused="A")
    controller, app, state = setup(catalog)
    adopt(controller, app, catalog)
    root = member_target(state, a)
    target = replace(root, node="file-row")
    detail = captured_detail(controller, target, {
        "AXRole": "AXRow", "AXTitle": "selected file", "AXSelected": True,
    }, None)
    controller.reader.reader.read = AsyncMock(return_value=detail)
    controller.reader.read = AsyncMock(side_effect=AssertionError("The host tree is unnecessary"))
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", AsyncMock(return_value=catalog))
    read = InterfaceReadPipeline(controller)
    known = (WindowIdentity.of(a), WindowIdentity.of(b))
    asyncio.run(read.collect_resolved(
        app, "tree", False, None, catalog, None, None, RelatedRead(target, known, selection_target=target),
    ))

    copy = ExecuteAction(app, Intent("key", {"key": "super+c"}), root)
    captured = controller.state(state.owners["A"])
    selected = selection_target(copy, captured.query_snapshot, captured.query_target)
    assert selected == target
    assert selection_target(replace(copy, target=member_target(state, b)), captured.query_snapshot, root) is None
    result = asyncio.run(read.collect_resolved(
        app, "tree", False, None, catalog, None, None, RelatedRead(root, known, selection_target=selected),
    ))
    assert "AX scope: selected item only." in result.text
    assert "(selected) selected file" in result.text
    assert [call.args for call in controller.reader.reader.read.await_args_list] == [(target,), (target,)]
    controller.reader.read.assert_not_awaited()


@pytest.mark.parametrize("authority", ["AXEditable", "settable.AXValue", "settable.AXSelectedText"])
def test_return_collects_new_attached_focused_editor_without_rereading_host(monkeypatch, authority):
    a = window("A")
    editor = {
        **window("Inline", parent="A"), "nativeWindow": False, "content": {"kind": "unknown"},
    }
    catalog = directory(a, editor, focused="A", reasons=("descendant discovery budget",))
    controller, app, state = setup(catalog)
    adopt(controller, app, catalog)
    root, target = member_target(state, a), member_target(state, editor)
    fields = [
        ("AXRole", "AXTextField", None), ("AXValue", "name to edit", None), ("AXFocused", True, None),
        (authority, True, None), ("AXSelectedText", "name", None),
    ]
    if authority == "settable.AXSelectedText":
        fields.append(("AXEditable", False, {"complete": False}))
    detail = local_detail(controller, target, fields, "window")
    controller.reader.reader.read = AsyncMock(return_value=detail)
    controller.reader.read = AsyncMock(side_effect=AssertionError("The host tree is unnecessary"))
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", AsyncMock(return_value=catalog))
    result = asyncio.run(InterfaceReadPipeline(controller).collect_resolved(
        app, "tree", False, None, catalog, None, None,
        RelatedRead(root, (WindowIdentity.of(a),), seek_editor=True),
    ))
    assert "name to edit" in result.text
    assert "Focused editor observed." in result.text
    assert "descendant discovery budget" in result.text
    assert controller.reader.reader.read.call_args.args == (target,)
    controller.reader.reader.read.assert_awaited_once()
    controller.reader.read.assert_not_awaited()
    assert any(ref["binding"] == target for ref in state.refs.values())


@pytest.mark.parametrize("disclosure, narrow", [
    ([], True), ([("AXExpanded", False, None)], True), ([("AXDisclosing", False, None)], True),
    ([("AXExpanded", True, None)], False), ([("AXDisclosing", True, None)], False),
    ([("AXExpanded", False, None), ("AXDisclosing", True, None)], False),
    ([("AXExpanded", True, None), ("AXDisclosing", False, None)], False),
    ([("AXExpanded", False, None), ("AXExpanded", True, None)], False),
    ([("AXDisclosing", False, None), ("AXDisclosing", True, None)], False),
    ([("AXExpanded", False, {"complete": False})], True),
    ([("AXExpanded", True, {"complete": False})], False),
    ([("AXDisclosing", True, {"complete": False})], False),
    ([("AXDisclosing", False, {"complete": False})], True),
])
def test_selected_item_may_not_hide_an_open_branch(monkeypatch, disclosure, narrow):
    a = window("A")
    catalog = directory(a, focused="A")
    controller, app, state = setup(catalog)
    adopt(controller, app, catalog)
    root = member_target(state, a)
    target = replace(root, node="folder")

    async def read_selected(binding, **options):
        fields = [("AXRole", "AXRow", None), ("AXTitle", "Folder", None), ("AXSelected", True, None), *disclosure]
        detail = local_detail(controller, binding, [row for row in fields if row[0] in options["fields"]], None)
        if len(disclosure) > 1:
            assert detail.capture.control_states(binding.node).get("expanded") is None
        return detail

    full = captured_detail(controller, root, {"AXRole": "AXWindow", "AXTitle": "Open branch"}, "window")
    controller.reader.reader.read = AsyncMock(side_effect=read_selected)
    controller.reader.read = AsyncMock(return_value=host_result(catalog, root, full))
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", AsyncMock(return_value=catalog))
    result = asyncio.run(InterfaceReadPipeline(controller).collect_resolved(
        app, "tree", False, None, catalog, None, None,
        RelatedRead(target, (WindowIdentity.of(a),), selection_target=target),
    ))
    assert ("AX scope: selected item only." in result.text) == narrow
    assert ("Open branch" in result.text) != narrow
    assert controller.reader.read.await_count == int(not narrow)
    controller.reader.reader.read.assert_awaited_once()


@pytest.mark.parametrize("key, issue", [
    ("AXFocused", "partial"), ("AXFocused", "conflict"), ("AXFocused", "issue"),
    ("AXEditable", "partial"), ("AXEditable", "conflict"), ("AXEditable", "issue"),
    ("AXFocused", "budget"),
    ("settable.AXValue", "partial"), ("settable.AXValue", "issue"), ("settable.AXValue", "conflict"),
    ("settable.AXSelectedText", "partial"), ("settable.AXSelectedText", "issue"),
    ("settable.AXSelectedText", "conflict"),
    ("settable.AXValue", "read_only"), ("settable.AXSelectedText", "read_only"),
])
def test_an_unconfirmed_or_read_only_editor_does_not_replace_its_host(monkeypatch, key, issue):
    a = window("A")
    editor = {**window("Inline", parent="A"), "nativeWindow": False, "content": {"kind": "unknown"}}
    catalog = directory(a, editor, focused="A")
    controller, app, state = setup(catalog)
    adopt(controller, app, catalog)
    root, target = member_target(state, a), member_target(state, editor)
    fields = [("AXRole", "AXTextField", None), ("AXValue", "Name to edit", None)]
    read = {"complete": False} if issue in ("partial", "budget") else None
    if issue == "issue":
        read = {"issues": [{"reason": "partial"}]}
    authority = key if key.startswith("settable.") else "AXEditable"
    fields.extend((name, True, read if name == key else None) for name in ("AXFocused", authority))
    if issue == "conflict":
        fields.append((key, False, None))
    if issue == "read_only":
        fields.append(("AXEditable", False, None))
    issues = [{"reason": "partial", "path": ["nodes"], "detail": "collection time budget"}] if issue == "budget" else []
    detail = local_detail(controller, target, fields, "window", issues)
    if issue == "read_only":
        node = detail.capture.node_view(target.node)
        assert node["states"]["editable"] is False
        assert any(action.get("available") is True for action in node["actions"])
    full = captured_detail(controller, root, {"AXRole": "AXWindow", "AXTitle": "Host retained"}, "window")

    async def read_member(binding, **options):
        if binding == root:
            return full
        if options["max_nodes"] == 4:
            return detail
        return captured_detail(controller, target, {"AXRole": "AXTextField", "AXValue": "Recovered editor"}, "window")

    controller.reader.reader.read = AsyncMock(side_effect=read_member)
    controller.reader.read = AsyncMock(return_value=host_result(catalog, root, full))
    monkeypatch.setattr("computer_use.interaction.read.views.window_collection.refresh", AsyncMock(return_value=catalog))
    result = asyncio.run(InterfaceReadPipeline(controller).collect_resolved(
        app, "tree", False, None, catalog, None, None,
        RelatedRead(root, (WindowIdentity.of(a),), seek_editor=True),
    ))
    assert "Focused editor observed." not in result.text
    assert "Host retained" in result.text
    assert ("Recovered editor" if issues else "Name to edit") in result.text
    probes = [call.args[0] for call in controller.reader.reader.read.await_args_list]
    assert probes.count(target) == (2 if issues else 1)
    assert probes.count(root) + controller.reader.read.await_count == 1
    assert any(ref["binding"] == target for ref in state.refs.values())


def test_unrelated_disclosure_does_not_hide_a_confirmed_button_selection():
    a = window("A")
    controller, _, state = setup(directory(a, focused="A"))
    target = replace(member_target(state, a), node="choice")
    detail = captured_detail(controller, target, {
        "AXRole": "AXRadioButton", "AXSelected": True, "AXDisclosing": True,
    }, None)
    assert detail.capture.selected_item_only(target.node)
