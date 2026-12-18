# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify opaque native delivery across complete, incremental, and spilled observations."""

import json
import sys
from types import SimpleNamespace

import pytest
from computer_use.identity import Record
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.delivery import coverage
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument, ComparisonTree
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.numbering.pipeline import number_snapshots
from computer_use.interaction.read.numbering.references import DisplayReferences
from computer_use.interaction.read.presentation.content import omit_public_details_hint
from computer_use.interaction.read.presentation.delta import RustDeltaPlan
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.accessibility.preparation import SnapshotRenderRequest
from computer_use.interaction.read.accessibility.preparation import PreparedSnapshot, prepare_snapshot
from computer_use.interaction.read.presentation.rendering.document import prepare_document, render_document
from computer_use.json import dumps, utf8
from computer_use.pipeline.core import Control
from computer_use.session.observation import lazy_observation
from computer_use.session.observation_data import retain_observation_data
from computer_use.session.operations import OperationDeadlineExceeded
from computer_use_mcp.baseline_store import DeliveredBaselineStore
from computer_use_mcp.output import ObservationOutput, ObservationPresenter


pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS native read delivery")


def _capture(
    extension, name, *, sibling=None, child=False, children_total=None,
    child_role="AXButton", child_value=("AXTitle", "Removed child"),
):
    def string(value):
        return {"nativeType": "CFString", "data": value}

    def element(token, title, role="AXWindow"):
        return {
            "id": token,
            "kind": "element",
            "nativeType": "AXUIElement",
            "source": "macos.ax",
            "properties": [
                {"key": ["macos.ax", "AXRole"], "value": string(role)},
                {"key": ["macos.ax", "AXTitle"], "value": string(title)},
            ],
        }

    raw = {
        "kind": "observation",
        "session": "session",
        "platform": "macos",
        "roots": ["root"],
        "nodes": [element("root", name)],
        "read": {
            "intervalNs": [1, 2],
            "details": [["surface", string("surface")], ["observation_id", string("capture")]],
        },
    }
    if sibling is not None:
        raw["roots"].append("sibling")
        raw["nodes"].append(element("sibling", sibling))
    if children_total is not None:
        items = []
        if child:
            native_child = element("child", child_value[1], child_role)
            native_child["properties"][1]["key"][1] = child_value[0]
            raw["nodes"].append(native_child)
            items.append({"nativeType": "AXUIElement", "data": {"ref": "child"}})
        complete = len(items) == children_total
        details = {
            "relation": True, "certainty": "confirmed", "state": "complete" if complete else "partial",
            "total": children_total,
        }
        raw["nodes"][0]["properties"].append({
            "key": ["macos.ax", "AXChildren"],
            "value": {"nativeType": "CFArray", "data": {"items": items}},
            "read": {
                "complete": complete,
                "details": [[key, {"nativeType": "provider", "data": value}] for key, value in details.items()],
            },
        })
    frame = extension.open_read_frame("json", json.dumps(raw).encode(), 8192)
    capture = frame.capture("window", [])
    return NativeSnapshot.number(capture, {token: str(ref) for ref, token in enumerate(capture.source_tokens)})


def _document(snapshot, *, details=False):
    return DisplayDocument.tree(prepare_snapshot(snapshot), details=details).scoped(
        ("session", None, None, "surface", None)
    )


def test_native_delivery_keeps_exact_text_and_detached_baseline_through_spill(monkeypatch, native_read):
    extension = native_read

    before_native = _capture(extension, "原始标题")
    after_native = _capture(extension, "Updated")
    before, after = _document(before_native), _document(after_native)
    assert before.text == "0 window 原始标题, Action list: incomplete"
    assert before.estimated_bytes == len(utf8(dumps(before.to_data())))
    assert "Native read issues" in _document(before_native, details=True).text

    baseline = ComparisonDocument.capture(before)
    assert baseline.estimated_bytes == len(utf8(dumps(baseline.to_data())))

    store = DeliveredBaselineStore(max_bytes=0, max_scopes=0)
    try:
        def require_native(*_args):
            pytest.fail("native baseline spill attempted to materialize comparison rows in Python")

        with monkeypatch.context() as patch:
            patch.setattr(ComparisonTree, "to_data", require_native)
            store.publish("scope", {"document": baseline, "bytes": baseline.estimated_bytes})
            restored = store.get("scope")["document"]
    finally:
        store.close()
    assert isinstance(restored.trees[0], ComparisonTree)
    assert dumps(restored.to_data()) == dumps(baseline.to_data())

    previous_refs, current_refs = before_native.refs, after_native.refs
    draft = prepare_document(after, public_api=True)
    expected_diff = "Tree: diff\n~0 window Updated, Action list: incomplete"
    for prior in (baseline, restored):
        plan = plan_document_diff(prior, after, previous_refs, current_refs)
        assert isinstance(plan, RustDeltaPlan)
        assert render_document(after, plan, public_api=True, prepared=draft) == expected_diff

    unchanged = plan_document_diff(after, after, current_refs, current_refs)
    assert "Tree: unchanged" in render_document(after, unchanged, public_api=True, prepared=draft)

    unchanged_sibling = _document(_capture(extension, "Unchanged")).scoped(("other-scope",)).indented()
    grouped_before = DisplayDocument.join((before.indented(), unchanged_sibling))
    grouped_after = DisplayDocument.join((after.indented(), unchanged_sibling))
    grouped_plan = plan_document_diff(grouped_before, grouped_after, previous_refs, current_refs)
    assert "Updated" in render_document(grouped_after, grouped_plan)
    assert "Tree: diff" in render_document(grouped_after, grouped_plan)


def test_native_delivery_preserves_missing_reference_coverage_after_spill(native_read):
    extension = native_read

    source = Record()

    def observation(snapshot, *, partial=False):
        document = _document(snapshot)
        state = lazy_observation(document)
        retain_observation_data(state, (), snapshot.refs, partial=partial)
        return {
            "source": source, "scope": "window", "view": "window", "state": state,
            "document": document, "refs": snapshot.refs, "full": False, "publicApi": True,
            "coverage": coverage.document_coverage(document),
        }

    before = _capture(extension, "Form", child=True, children_total=1)
    complete = _capture(extension, "Updated", children_total=0)
    partial = _capture(extension, "Updated", children_total=1)
    missing = next(ref for ref, token in before.refs.items() if token == "child")

    def deliver():
        presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
        try:
            preceding = observation(before)
            presenter.delivered(preceding)
            complete_observation = observation(complete)
            partial_observation = observation(partial, partial=True)
            pending = ObservationOutput(presenter)
            incoming = {presenter.tree_key(partial_observation, partial_observation["document"].parts[0])}
            assert not pending.superseded(preceding, partial_observation, incoming)
            return presenter.text(complete_observation), presenter.text(partial_observation)
        finally:
            presenter.close()

    expected = deliver()
    assert f"Removed element IDs: {missing}" in expected[0]
    assert f"Not observed in this read: {missing}" in expected[1]


def test_native_root_lifecycle_keeps_the_originating_control_and_budget(native_read):
    extension = native_read

    snapshot = _capture(extension, "Lifecycle fixture")
    events, budget_checks = [], []

    def remaining():
        budget_checks.append(events[-1].path)
        return 30000

    control = Control(
        remaining=remaining, diagnostic=events.append, path=("Read",), call_id="existing-call", attempt=2,
        branch="selected",
    )
    prepared = prepare_snapshot(snapshot, _control=control)
    assert budget_checks and all(path == ("Read", "PrepareSnapshotRoots") for path in budget_checks)
    assert [(event.path, event.phase) for event in events] == [
        (("Read", "PrepareSnapshotRoots"), "enter"),
        (("Read", "PrepareSnapshotRoots"), "exit"),
    ]

    document = DisplayDocument.tree(prepared)
    events.clear()
    prepare_document(document, control=control)
    root_events = [event for event in events if event.path[-1] == "RenderPreparedRoots"]
    assert [event.phase for event in root_events] == ["enter", "exit"]
    assert root_events[0].path == (
        "Read", "PrepareDocumentRenderingPipeline", "RenderDocumentSnapshotSources",
        "RenderPreparedSnapshotPipeline", "RenderPreparedRoots",
    )
    assert all(
        event.call_id == "existing-call" and event.attempt == 2 and event.branch == "selected"
        for event in events
    )
    assert budget_checks[-1] == root_events[0].path

    events.clear()
    prepare_document(document, control=control)
    assert not any(event.path[-1] == "RenderPreparedRoots" for event in events)

    events.clear()
    number_snapshots((snapshot,), DisplayReferences("session"), _control=control)
    preview_events = [event for event in events if event.path[-1] == "PrepareSnapshotRoots"]
    assert [event.phase for event in preview_events] == ["enter", "exit"]
    assert preview_events[0].path[-2:] == ("PreviewSnapshot", "PrepareSnapshotRoots")
    assert preview_events[0].call_id == control.call_id
    assert preview_events[0].path in budget_checks
    # The public preparation already completed the compatible projection.
    # Its preview still pays the budget, but has no traversal to report.
    assert not any("CompressionTraversal" in event.path for event in events)

    events.clear()
    budget_checks.clear()
    cold = _capture(extension, "Unprepared fixture")
    number_snapshots((cold,), DisplayReferences("session"), _control=control)
    rules = [
        event for event in events
        if event.path[-2:] == ("CompressionTraversal", "promote_description")
    ]
    assert [event.phase for event in rules] == ["enter", "exit"]
    assert all(event.call_id == control.call_id and event.timestamp.endswith("Z") for event in rules)
    # NumberSnapshotsPipeline selects the nonempty branch for both snapshots.
    assert all(event.attempt == control.attempt and event.branch == preview_events[0].branch for event in rules)
    assert preview_events[0].path in budget_checks
    events.clear()
    checks = 0

    def expire_in_native_preparation():
        nonlocal checks
        checks += 1
        if checks == 2:
            raise OperationDeadlineExceeded("original deadline")
        return 30000

    with pytest.raises(OperationDeadlineExceeded, match="original deadline"):
        prepare_snapshot(snapshot, _control=control.with_remaining(expire_in_native_preparation))
    assert checks == 2
    assert [(event.path[-1], event.phase, event.error_type) for event in events] == [
        ("PrepareSnapshotRoots", "enter", None),
        ("PrepareSnapshotRoots", "error", "OperationDeadlineExceeded"),
    ]


def test_native_preparation_fallback_keeps_the_details_hint():
    snapshot = object()
    request = SnapshotRenderRequest(snapshot, compact=True, public_api=True)
    successful = SimpleNamespace(has_uncompressed_preparation=lambda: False)
    fallback = SimpleNamespace(has_uncompressed_preparation=lambda: True)
    assert omit_public_details_hint(PreparedSnapshot(request, snapshot, successful))
    assert not omit_public_details_hint(PreparedSnapshot(request, snapshot, fallback))


def test_visual_text_filter_compares_only_visible_control_names_without_rendering(native_read):
    snapshot = _capture(native_read, "Window title", child=True, children_total=1)
    assert snapshot.capture.visual_text_needed()
    prepared = prepare_snapshot(snapshot)
    assert prepared.handle.visual_names(["Window title", "Removed child", "Removed"]) == ["Removed child"]


@pytest.mark.parametrize(
    ("role", "value", "label", "match"),
    [
        ("AXStaticText", "Item 0007  |  Package 0", "Item 0007| Package 0", True),
        ("AXStaticText", "Item 0007  |  Package 0", "Item 0007 Package 0", False),
        ("AXStaticText", "Item 0007  |  Package 0", "Item 0007 | Package 6", False),
        ("AXStaticText", "Item 0007", "Item0007", False),
        ("AXTextField", "5", "5", True),
        ("AXTextArea", "Export", "Export", False),
    ],
)
def test_visual_names_compare_short_display_values_and_ignore_only_layout_spacing(native_read, role, value, label, match):
    snapshot = _capture(
        native_read, "Window", child=True, children_total=1, child_role=role, child_value=("AXValue", value),
    )
    assert prepare_snapshot(snapshot).handle.visual_names([label]) == ([label] if match else [])


@pytest.mark.parametrize("notice", ["Tree: full", "Header\nTree: changelog\nFooter"])
def test_unmarked_lines_cannot_be_used_as_tree_headings(native_read, notice):
    old = _capture(native_read, "First")
    new = _capture(native_read, "Second")
    before, current = (_document(tree) for tree in (old, new))
    after = DisplayDocument.join((notice, current, "Tree: unchanged\nTail"))
    initial = after.text
    for baseline, mode in ((before, "diff"), (after, "unchanged")):
        plan = plan_document_diff(baseline, after, old.refs, new.refs)
        delivered = render_document(after, plan, public_api=True)
        assert delivered.startswith(f"Tree: {mode}\n{notice}\n")
        assert delivered.endswith("Tree: unchanged\nTail")
        assert ("Second" in delivered) == (mode == "diff")
    assert after.text == initial


def test_window_heading_cannot_be_claimed_by_captured_launch_details(native_read):
    from compat_application_fixtures import directory, surface
    from computer_use.interaction.read.app import NativeAppReader
    from computer_use.native.contracts import Binding

    old = _capture(native_read, "First")
    new = _capture(native_read, "Second")
    scope = directory(surface("a"))
    launch = {"detail": "Opened\nTree: connected\nKeep this"}
    document = NativeAppReader._document(
        SimpleNamespace(name="Reader"),
        Binding("session", "owner:a", "a", "surface:a"),
        scope,
        scope,
        {"0": "a"},
        _document(new),
        None,
        (),
        True,
        launch,
    )
    header = 'Window: "same title", App: "Reader".\nLaunch: Opened\nTree: connected\nKeep this\n'
    assert document.text.startswith(header + "Tree: full\nScreenshot: unavailable")
    for baseline, mode in ((_document(old), "diff"), (document, "unchanged")):
        plan = plan_document_diff(baseline, document, old.refs, new.refs)
        delivered = render_document(document, plan, public_api=True)
        assert delivered.startswith(header + f"Tree: {mode}\nScreenshot: unavailable")
        assert "Tree: full" not in delivered


def test_menu_without_generated_heading_keeps_the_complete_directory_first(native_read):
    from computer_use.interaction.read.presentation.content import DisplayText, render_text
    from computer_use.interaction.read.presentation.headers import InterfaceHeader

    header = InterfaceHeader("Mail", "application", None, None, None, "unknown", (), ("Note\nTree: saved",), {})
    field = DisplayText("interface_header", (header,))
    snapshot = _capture(native_read, "Same")
    doc = DisplayDocument.join((field, "Scope: application menu.", _document(snapshot)))
    plan = plan_document_diff(doc, doc, snapshot.refs, snapshot.refs)
    assert render_document(doc, plan).startswith(render_text(field) + "\nTree: unchanged\nScope: application menu.")


def test_incremental_heading_retains_the_declared_menu_scope(native_read):
    from computer_use.interaction.read.delivery.menu.model import MenuTextDraft
    from computer_use.interaction.read.delivery.menu.passes.format_menu_header import format_menu_header

    request = SimpleNamespace(application={"displayName": "Mail"}, selection=None, path=(), launch=None)
    observed = SimpleNamespace(
        request=request,
        menu=SimpleNamespace(scope_kind="applicationMenu"),
        directory={"surfaces": [], "stopReasons": []},
    )
    lines = format_menu_header(MenuTextDraft(observed, {}), None).lines
    old = _capture(native_read, "First")
    new = _capture(native_read, "Second")
    doc = DisplayDocument.join((*lines, _document(new)))
    assert 'App: "Mail".\nTree: full (application menu only)\nMenu: menu bar' in doc.text
    plan = plan_document_diff(_document(old), doc, old.refs, new.refs)
    assert 'App: "Mail".\nTree: diff (application menu only)\nMenu: menu bar' in render_document(doc, plan)


def test_multiple_parts_keep_one_details_catalogue_and_the_partial_coverage_note(native_read):
    from computer_use.interaction.read.presentation.content import tree_heading
    from computer_use.interaction.read.presentation.rendering.document.formatting import format_document
    from computer_use.interaction.read.presentation.rendering.document.model import RustRenderedTree

    snapshot = _capture(native_read, "Same")
    tree = _document(snapshot, details=True)
    doc = DisplayDocument.join((tree_heading("budget exhausted", partial=True), tree, tree.indented()))
    draft = prepare_document(doc)
    ((key, source),) = draft.snapshots.items()
    handle = SimpleNamespace(content_directory=lambda: ("Directory", "Payload"), part=source.handle.part)
    snapshots = {key: RustRenderedTree(handle, True)}
    full = format_document(doc, snapshots)
    assert full.startswith("Directory\n\nPayload\n\nTree: partial (budget exhausted)\n")
    assert full.count("Payload") == 1 and full.count("Native read issues") == 2
    current = DisplayDocument.join((doc.parts[0], tree))
    plan = plan_document_diff(current, current, snapshot.refs, snapshot.refs)
    delta = format_document(current, snapshots, plan)
    assert "Payload" not in delta
    assert delta.startswith("Tree: unchanged (partial, budget exhausted)\n")
