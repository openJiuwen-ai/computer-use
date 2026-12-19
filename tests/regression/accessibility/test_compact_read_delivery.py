# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import json
import sys

import pytest
from computer_use.interaction.read.accessibility.preparation import (
    prepare_snapshot,
)
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.rendering.document import render_document

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS native read delivery")


def _capture(
    extension,
    name,
    *,
    sibling=None,
    child=False,
    child_subrole=None,
    children_total=None,
    unavailable_slot=None,
    reason="Slot unavailable",
    actions_complete=None,
    actions=(),
    role="AXWindow",
    features=(),
    has_popup=None,
    menu_children=(),
):
    def string(value):
        return {"nativeType": "CFString", "data": value}

    def provider(value):
        if isinstance(value, list):
            return {"nativeType": "CFArray", "data": {"items": [provider(item) for item in value]}}
        return {"nativeType": "provider", "data": value}

    def action_catalogue(actions, complete):
        records = [
            {"nativeType": "record", "data": {"fields": [[key, string(value)] for key, value in action.items()]}}
            for action in actions
        ]
        return {
            "key": ["toolkit", "actions"],
            "value": {"nativeType": "CFArray", "data": {"items": records}},
            "read": {"complete": complete},
        }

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
        "nodes": [element("root", name, role)],
        "read": {
            "intervalNs": [1, 2],
            "details": [["surface", string("surface")], ["observation_id", string("capture")]],
        },
    }
    if sibling is not None:
        raw["roots"].append("sibling")
        raw["nodes"].append(element("sibling", sibling))
    if has_popup is not None:
        raw["nodes"][0]["properties"].append({
            "key": ["macos.ax", "AXHasPopup"],
            "value": {"nativeType": "CFBoolean", "data": has_popup},
        })
    if actions_complete is not None:
        raw["nodes"][0]["properties"].append(action_catalogue(actions, actions_complete))
    if menu_children:
        items = []
        for token, title in menu_children:
            menu = element(token, title, "AXMenuButton")
            menu["properties"].append(action_catalogue(actions, True))
            raw["nodes"].append(menu)
            items.append({"nativeType": "AXUIElement", "data": {"ref": token}})
        details = {"relation": True, "certainty": "confirmed", "state": "complete", "total": len(items)}
        raw["nodes"][0]["properties"].append({
            "key": ["macos.ax", "AXChildren"],
            "value": {"nativeType": "CFArray", "data": {"items": items}},
            "read": {"complete": True, "details": [[key, provider(item)] for key, item in details.items()]},
        })
    if children_total is not None:
        items = []
        if child:
            raw["nodes"].append(element("child", "Removed child", "AXButton"))
            if child_subrole is not None:
                raw["nodes"][-1]["properties"].extend((
                    {"key": ["macos.ax", "AXSubrole"], "value": string(child_subrole)},
                    {"key": ["macos.ax", "AXEnabled"], "value": {"nativeType": "CFBoolean", "data": True}},
                    action_catalogue([{"name": "AXPress"}], True),
                ))
            items.append({"nativeType": "AXUIElement", "data": {"ref": "child"}})
        complete = len(items) == children_total
        details = {
            "relation": True, "certainty": "confirmed", "state": "complete" if complete else "partial",
            "total": children_total,
        }
        if unavailable_slot is not None:
            details.update(
                offset=0, inspectedCount=len(items) + 1, unavailablePositions=[unavailable_slot],
                detail=reason,
            )
        raw["nodes"][0]["properties"].append({
            "key": ["macos.ax", "AXChildren"],
            "value": {"nativeType": "CFArray", "data": {"items": items}},
            "read": {
                "complete": complete,
                    "details": [[key, provider(value)] for key, value in details.items()],
            },
        })
    frame = extension.open_read_frame("json", json.dumps(raw).encode(), 8192)
    capture = frame.capture("window", list(features))
    return NativeSnapshot.number(capture, {token: str(ref) for ref, token in enumerate(capture.source_tokens)})


def _document(snapshot, *, details=False):
    return DisplayDocument.tree(prepare_snapshot(snapshot), details=details).scoped(
        ("session", None, None, "surface", None)
    )


def test_window_frame_delivers_the_click_expression_for_the_native_close_button(native_read):
    options = {"child": True, "children_total": 1, "features": ("nativeActionIntents",)}
    frame = _capture(native_read, "Document", child_subrole="AXCloseButton", **options)
    document = _document(frame)
    full = render_document(document, public_api=True)
    assert "Only the window frame" in full and "app.element(1).click()" in full
    delta = plan_document_diff(document, document, frame.refs, frame.refs)
    assert "app.element(1).click()" in render_document(document, delta, public_api=True)
    content = _capture(native_read, "Document", **options)
    assert "Only the window frame" not in render_document(_document(content), public_api=True)


def test_compact_tree_exposes_menu_open_action_for_its_control(native_read):
    primary = {"name": "AXPress", "description": "Triggers the action"}
    show_menu = {"name": "AXShowMenu", "description": "Shows the menu"}
    scroll_into_view = {"name": "AXScrollToVisible", "description": "Scroll to visible"}
    options = {"role": "AXMenuButton", "actions_complete": True, "features": ("nativeActionIntents",)}
    before_native = _capture(native_read, "Repeat", actions=(primary, scroll_into_view), **options)
    after_native = _capture(native_read, "Repeat", actions=(primary, show_menu, scroll_into_view), **options)
    before, after = _document(before_native), _document(after_native)

    expected = '0 menu button Repeat, Actions: AXPress, AXShowMenu, Enabled: ?'
    assert expected in after.text.splitlines()
    assert "Triggers the action" not in after.text
    assert "Scroll to visible" not in after.text
    plan = plan_document_diff(before, after, before_native.refs, after_native.refs)
    assert plan.mode == "diff"
    assert f"~{expected}" in render_document(after, plan, public_api=True).splitlines()


def test_named_menu_command_is_visible_without_a_popup_flag(native_read):
    options = {
        "role": "AXButton",
        "actions_complete": True,
        "features": ("nativeActionIntents",),
        "actions": ({"name": "AXPress"}, {"name": "AXShowMenu", "description": "Shows the menu"}),
    }
    plain = _capture(native_read, "Button", **options)
    with_popup = _capture(native_read, "Button", has_popup=True, **options)

    for snapshot in (plain, with_popup):
        assert "Actions: AXPress, AXShowMenu" in _document(snapshot).text
    assert "AXShowMenu" in plain.numbered.element_details("0", ("session", None, None, "surface", None))


def test_repeated_menu_action_is_shown_on_each_control(native_read):
    frame = _capture(
        native_read, "Schedule", features=("nativeActionIntents",),
        actions=({"name": "AXShowMenu", "description": "Shows the menu"},),
        menu_children=(("repeat", "Repeat"), ("zone", "Time zone"), ("duration", "Duration")),
    )
    lines = _document(frame).text.splitlines()
    for number, name in enumerate(("Repeat", "Time zone", "Duration"), start=1):
        assert any(line.strip() == f'{number} menu button {name}, Actions: AXShowMenu' for line in lines)


def test_compact_tree_defers_bare_hover_actions_to_element_details(native_read):
    menu_action = {"name": "AXShowMenu", "description": "Shows the menu"}
    hover_actions = ({"name": "AXShowDefaultUI"}, {"name": "AXShowAlternateUI"})
    other_action = {"name": "AppSpecificAction"}
    options = {"role": "AXMenuButton", "actions_complete": True, "features": ("nativeActionIntents",)}
    snapshot = _capture(native_read, "Repeat", actions=(menu_action, *hover_actions, other_action), **options)
    text = _document(snapshot).text

    assert "AXShowDefaultUI" not in text
    assert "AXShowAlternateUI" not in text
    assert "AXShowMenu" in text
    assert "AppSpecificAction" in text
    details = snapshot.numbered.element_details("0", ("session", None, None, "surface", None))
    assert all(action["name"] in details for action in hover_actions)

    described = {"name": "AXShowAlternateUI", "description": "Reveal the edit controls"}
    with_description = _capture(native_read, "Repeat", actions=(menu_action, described), **options)
    assert '"AXShowAlternateUI"' in _document(with_description).text
    details = with_description.numbered.element_details("0", ("session", None, None, "surface", None))
    assert "Reveal the edit controls" in details


def test_native_diff_overrides_action_catalogue_coverage_for_one_reference(native_read):
    before_native = _capture(native_read, "Window", sibling="Unchanged", actions_complete=False)
    after_native = _capture(native_read, "Window", sibling="Unchanged", actions_complete=True)
    before, after = _document(before_native), _document(after_native)
    assert "0 window Window, Action list: incomplete" in before.text
    baseline = ComparisonDocument.from_spill_data(ComparisonDocument.capture(before).spill_data())
    plan = plan_document_diff(baseline, after, before_native.refs, after_native.refs)
    delivered = render_document(after, plan, public_api=True)
    assert plan.mode == "diff"
    assert [line for line in delivered.splitlines() if line.startswith("~")] == ["~0 window Window"]
    assert "Element 0: Action list complete." in delivered
    assert "Unchanged" not in delivered


def test_partial_read_diff_only_replays_changed_coverage(native_read):
    def capture(slot, reason="Slot unavailable"):
        return _capture(native_read, "Form", child=True, children_total=2, unavailable_slot=slot, reason=reason)

    before = capture(0)
    baseline = ComparisonDocument.capture(_document(before))
    unchanged = capture(0)
    document = _document(unchanged)
    plan = plan_document_diff(baseline, document, before.refs, unchanged.refs)
    assert "0 window Form" in document.text
    assert "Read notes:" not in document.text
    assert "sampled targets; complete collection membership is unknown." not in document.text
    details = _document(unchanged, details=True).text
    assert "Read notes:" not in details
    assert "Native read issues" in details
    assert "sampled targets; complete collection membership is unknown." in details
    text = render_document(document, plan, public_api=True)
    assert "Tree: unchanged" in text
    assert "Read notes:" not in text
    assert "Child coverage remains incomplete for elements 0" in text
    assert "0 window Form" not in text
    assert "Children:" not in text

    for captured in (capture(1), capture(0, "Provider timed out")):
        document = _document(captured)
        plan = plan_document_diff(baseline, document, before.refs, captured.refs)
        text = render_document(document, plan, public_api=True)
        assert "Tree: diff" in text
        assert "Read notes:" not in text
        assert "~0 window Form" in text
        assert "Children:" in text
        assert "Collection coverage changed" in text
        assert "Child coverage remains incomplete for elements 0" not in text
        assert "+1 " not in text and "~1 " not in text

    complete = _capture(native_read, "Form", child=True, children_total=1)
    document = _document(complete)
    restored = ComparisonDocument.from_spill_data(baseline.spill_data())
    plan = plan_document_diff(restored, document, before.refs, complete.refs)
    text = render_document(document, plan, public_api=True)
    assert "Tree: diff" in text
    assert "Collection coverage changed" in text
    assert "Child coverage remains incomplete" not in text


def test_application_content_appends_to_rendered_windows_without_losing_source_bindings(monkeypatch):
    from types import SimpleNamespace

    from computer_use.interaction.read.presentation.document import DisplayDocument
    from computer_use.interaction.read.views import window_delivery
    from computer_use.interaction.read.views.collection import CollectionPlan
    from computer_use.interaction.read.views.window_parts import (
        CollectedWindowScope,
        ViewImages,
        ViewRequest,
        WindowBatch,
    )
    from computer_use.native.contracts import Binding

    directory = {"application": "original", "session": "s", "surfaces": [], "stopReasons": []}
    ui = SimpleNamespace(_instance=SimpleNamespace(content_presentations={}, windows={}), _anchor=None)
    batch = WindowBatch(CollectedWindowScope(directory, {}, None, None), CollectionPlan(None, "tree"), [], [], None)
    request = ViewRequest("tree", True, None, None, None, True, False)
    document = window_delivery.RenderedWindowTrees(["Tree: unavailable"], [], {}, (), frozenset(), 0)
    binding, tree, owner = Binding("s", "app-content", None, "root", "node"), object(), object()
    content = (binding, tree, DisplayDocument.join(["Background application content"]), owner)
    monkeypatch.setattr(window_delivery, "publish", lambda _c, _ui, text, _img, **fields: {"text": text.text, **fields})
    result = window_delivery.deliver_windows(
        None, ui, request, batch, [], ViewImages(None, (), [], False), document, (content, None), [],
    )
    assert result["text"].startswith("Tree: full\n")
    assert result["trees"] == ((binding, tree),)
    assert result["content_owner"] is owner
    assert result["captured_trees"] == ()


def test_details_only_action_does_not_add_a_compact_diff(native_read):
    options = {"role": "AXButton", "actions_complete": True, "features": ("nativeActionIntents",)}
    press = {"name": "AXPress", "description": "Triggers the action"}
    hover = {"name": "AXShowDefaultUI"}
    other = {"name": "AppSpecificAction"}
    before = _capture(native_read, "Button", actions=(press,), **options)
    deferred = _capture(native_read, "Button", actions=(press, hover), **options)
    visible = _capture(native_read, "Button", actions=(press, hover, other), **options)

    baseline = _document(before)
    assert plan_document_diff(baseline, _document(deferred), before.refs, deferred.refs).mode == "unchanged"
    details = deferred.numbered.element_details("0", ("session", None, None, "surface", None))
    assert hover["name"] in details

    document = _document(visible)
    plan = plan_document_diff(baseline, document, before.refs, visible.refs)
    assert plan.mode == "diff"
    expected = "0 button Button, Secondary Actions: AppSpecificAction, Enabled: ?"
    assert expected in document.text.splitlines()
    assert f"~{expected}" in render_document(document, plan, public_api=True).splitlines()


def test_folded_caption_identity_does_not_refresh_its_row(native_read):
    def typed(kind, data):
        return {"nativeType": kind, "data": data}

    def node(token, role, *, child=None, value=None):
        properties = [
            {"key": ["macos.ax", "AXRole"], "value": typed("CFString", role)},
            {"key": ["toolkit", "actions"], "value": typed("CFArray", {"items": []}), "read": {"complete": True}},
        ]
        if child is not None:
            details = {"relation": True, "certainty": "confirmed", "state": "complete", "total": 1}
            properties.append({
                "key": ["macos.ax", "AXChildren"],
                "value": typed("CFArray", {"items": [typed("AXUIElement", {"ref": child})]}),
                "read": {
                    "complete": True,
                    "details": [[key, typed("provider", item)] for key, item in details.items()],
                },
            })
        if value is not None:
            properties.append({"key": ["macos.ax", "AXValue"], "value": typed("CFString", value)})
        return {"id": token, "kind": "element", "source": "macos.ax", "nativeType": "AXUIElement", "properties": properties}

    def capture(label_token, ref, value="Choice"):
        raw = {
            "kind": "observation", "session": "session", "platform": "macos", "roots": ["root"],
            "nodes": [
                node("root", "AXWindow", child="row"), node("row", "AXRow", child="cell"),
                node("cell", "AXCell", child=label_token), node(label_token, "AXStaticText", value=value),
            ],
            "read": {
                "intervalNs": [1, 2],
                "details": [["surface", typed("CFString", "surface")], ["observation_id", typed("CFString", "capture")]],
            },
        }
        wire = json.dumps(raw).encode()
        frame = native_read.open_read_frame("json", wire, len(wire)).capture("window", [])
        return NativeSnapshot.number(frame, {"root": "0", "row": "1", "cell": "2", label_token: ref})

    before = capture("label", "3")
    replaced = capture("replacement", "4")
    baseline = _document(before)
    assert prepare_snapshot(replaced).refs == ("0", "1")
    assert "static_text" in replaced.numbered.element_details("4", ("session", None, None, "surface", None))
    unchanged = _document(replaced)
    assert unchanged.text == baseline.text
    assert plan_document_diff(baseline, unchanged, before.refs, replaced.refs).mode == "unchanged"

    renamed = capture("replacement", "4", "New choice")
    document = _document(renamed)
    plan = plan_document_diff(baseline, document, before.refs, renamed.refs)
    assert plan.mode == "diff"
    assert "~\t1 row New choice" in render_document(document, plan, public_api=True).splitlines()


def test_short_action_list_keeps_the_complete_captured_catalogue(native_read):
    options = {"role": "AXButton", "features": ("nativeActionIntents",)}
    actions = [{"name": f"Custom{n}", "description": "Command"} for n in (3, 1, 2, 4)]
    for complete, hint in [(True, "2 more actions"), (False, "more action details")]:
        snap = _capture(native_read, "Tasks", actions=actions, actions_complete=complete, **options)
        document = _document(snap)
        assert 'Command [name: "Custom1"], Command [name: "Custom2"]' in document.text
        assert f"{hint} (details: element 0)" in document.text
        details = snap.numbered.element_details("0", ("session", None, None, "surface", None))
        assert all(action["name"] in details for action in actions)
        assert plan_document_diff(document, document, snap.refs, snap.refs).mode == "unchanged"


def test_dense_menus_keep_each_command_on_its_owner_in_full_and_diff(native_read):
    def page(status):
        items = tuple((f"slot{k}", f"Sort {status if k == 3 else k}") for k in range(9))
        return _capture(
            native_read, "Tasks", features=("nativeActionIntents",),
            actions=({"name": "AXShowMenu", "description": "Shows the menu"},), menu_children=items,
        )

    old, new = page("before"), page("after")
    document = _document(new)
    legend = "+menu means this element lists AXShowMenu."
    assert legend not in document.text
    assert "+menu" not in document.text
    for index in range(9):
        ref = new.aliases[f"slot{index}"]
        title = f"Sort {'after' if index == 3 else index}"
        assert f"{ref} menu button {title}, Actions: AXShowMenu" in document.text
        assert "AXShowMenu" in new.numbered.element_details(ref, ("session", None, None, "surface", None))
    assert 'Shows the menu [name: "AXShowMenu"]' in _document(new, details=True).text
    delta = plan_document_diff(_document(old), document, old.refs, new.refs)
    delivered = render_document(document, delta, public_api=True)
    assert delta.mode == "diff"
    assert legend not in delivered
    assert f'{new.aliases["slot3"]} menu button Sort after, Actions: AXShowMenu' in delivered
    assert "Sort 7" not in delivered


def test_dense_menus_never_rename_custom_commands_or_hide_the_other_action(native_read):
    items = tuple((f"slot{k}", f"Sort {k}") for k in range(9))
    commands = ({"name": "AXShowMenu"}, {"name": "Pin", "description": "Keep in tray"})
    snapshot = _capture(native_read, "Tasks", actions=commands, menu_children=items, features=("nativeActionIntents",))
    body = _document(snapshot).text
    assert "+menu" not in body
    for k in range(9):
        row = next(line for line in body.splitlines() if f"Sort {k}" in line)
        assert "Pin" in row and "AXShowMenu" in row


def test_localized_action_has_one_callable_english_key_on_the_original_element(native_read):
    raw = "Name:删除\nTarget:0x0\nSelector:(null)"
    actions = [{"name": "AXShowMenu", "description": "显示菜单"}, {"name": raw, "description": "删除"}]
    snap = _capture(native_read, "Note", actions=actions, actions_complete=True, role="AXCell",
                    features=("nativeActionIntents",))
    scope = ("session", None, None, "surface", None)
    document = _document(snap)
    assert "Actions: AXShowMenu, Delete" in document.text
    assert "Target:" not in document.text
    rows, _ = snap.numbered.retained_bindings(scope, False)
    assert rows[0]["action_aliases"] == {"AXShowMenu": "AXShowMenu", "Delete": raw}
    details = snap.numbered.element_details("0", scope)
    assert '"Delete"' in details and "Target:" not in details
