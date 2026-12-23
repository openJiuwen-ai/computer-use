# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Controlled mobile snapshots use the same native read pipeline, without input."""

import json

import pytest
from computer_use.protocol.observation.adapters.wire import decode_query_facts

from regression.accessibility.test_read_work import traced_capture
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_provider_facts import property_row, provider_value, value

SOURCES = {
    "android": ("android.accessibility", "AccessibilityNodeInfo"),
    "ios": ("ios.xcui", "XCUIElementSnapshot"),
}


def node(platform, key, props, *, edges=None, actions=None):
    source, native = SOURCES[platform]
    fields = [property_row(source, k, provider_value(v)) for k, v in props.items()]
    for name, members in (edges or {}).items():
        info = {"relation": True, "certainty": "confirmed", "state": "complete", "total": len(members)}
        targets = value({"items": [value({"ref": ref}, native) for ref in members]}, "array")
        read = {"complete": True, "details": [[k, value(v)] for k, v in info.items()]}
        fields.append(property_row(source, name, targets, read=read))
    if actions is not None:
        fields.append(property_row("toolkit", "actions", provider_value(actions), read={"complete": True}))
    return {"id": key, "source": source, "nativeType": native, "kind": "element", "properties": fields}


def mobile(platform, nodes, **overrides):
    contract = {
        "version": 1, "mode": "observationOnly", "authorization": "test" if platform == "android" else "ownedAppTest",
        "device": "test-device", "osVersion": "fixture", "display": "primary", "orientation": 0, "space": "screen",
        **({"scene": "test-scene"} if platform == "ios" else {}), **overrides,
    }
    details = [["observation_id", value("capture")], ["surface", value("window")],
               ["mobile_snapshot", provider_value(contract)]]
    return {
        "kind": "observation", "platform": platform, "session": "session", "roots": ["root"], "nodes": nodes,
        "read": {"intervalNs": [10**16, 10**16 + 1_000_000], "details": details},
    }


def box(x=5, y=8):
    return {"x": x, "y": y, "width": 48, "height": 20}


def message(platform, name="Order A", **config):
    android = platform == "android"
    card = {"className": "android.view.View", "contentDescription": name} if android else {
        "elementType": "cell", "label": name,
    }
    button = {"className": "android.widget.Button", "text": "More", "boundsInScreen": box()} if android else {
        "elementType": "button", "label": "More", "frame": box(),
    }
    return mobile(platform, [
        node(platform, "root", card, edges={"children": ["more"]},
             actions=[{"name": "ACTION_CLICK"}] if android else None),
        node(platform, "more", {**button, "isEnabled": True}, edges={"children": []},
             actions=[{"name": "custom-73", "description": "Choose delivery"}] if android else None),
    ], **config)


@pytest.mark.parametrize("platform", SOURCES)
def test_same_native_capture_geometry_aliases_and_source_reports(native_read, platform):
    raw = message(platform)
    query = decode_query_facts(raw)
    snap, doc, root = trace_root(native_read, raw)
    actual = snap.capture.lookup_evidence(query["nodes"][0]["requestedFields"] + ["frame", "boundsInScreen"])
    assert actual["mobileSnapshot"] == query["mobileSnapshot"]
    assert actual["relations"] == query["relations"]
    assert snap.backend == platform and snap.source_tokens == ("root", "more")
    assert "Order A" in doc.text and "1 button More" in doc.text
    assert "Order A" in snap.numbered.element_details("0", [])
    assert "More" in snap.numbered.element_details("1", [])
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["relation_builds"] == counts["layout_builds"] == 1
    assert counts["atoms_before_layout"] == 0
    assert len(root["sources"]) == 2
    if platform == "android":
        assert "Choose delivery" in doc.text and "ACTION_CLICK" in doc.text


@pytest.mark.parametrize("platform", SOURCES)
@pytest.mark.parametrize("defect", ["version", "orientation", "source", "type", "permission", "mode", "missing", "edge"])
def test_mobile_protocol_errors_have_matching_python_and_native_boundaries(native_read, platform, defect):
    config = {"version": {"version": 2}, "orientation": {"orientation": False},
              "mode": {"mode": "execute"}, "permission": {"authorization": "none"}}
    raw = message(platform, **config.get(defect, {}))
    if defect == "source":
        raw["nodes"][0]["source"] = "linux.atspi"
    elif defect == "type":
        raw["nodes"][0]["nativeType"] = "AXUIElement"
    elif defect == "missing":
        raw["read"]["details"].pop()
    elif defect == "edge":
        raw["nodes"].pop()
    with pytest.raises(ValueError):
        decode_query_facts(raw)
    with pytest.raises(ValueError):
        traced_capture(native_read, raw)


@pytest.mark.parametrize("platform", SOURCES)
def test_protected_mobile_value_cannot_enter_raw_diagnostics(native_read, platform):
    secret = "private-input-123"
    props = {"className": "android.widget.EditText", "isPassword": True, "text": secret} if platform == "android" else {
        "elementType": "secureTextField", "value": secret,
    }
    raw = mobile(platform, [node(platform, "root", props)])
    for open_frame in [decode_query_facts, lambda data: traced_capture(native_read, data)]:
        with pytest.raises(ValueError, match="protected") as exc:
            open_frame(raw)
        assert secret not in str(exc.value)


def test_distinguish_reader_focus_from_input_focus_and_preserve_values(native_read):
    p = "android"
    raw = mobile(p, [
        node(p, "root", {"className": "android.view.ViewGroup"}, edges={"children": ["a", "b"]}),
        node(p, "a", {"className": "android.widget.EditText", "contentDescription": "Search", "text": "abc😀def",
                      "hintText": "News", "isFocused": True, "isAccessibilityFocused": False, "isEditable": True,
                      "textSelection": {"start": 3, "end": 5}, "error": "Try again", "stateDescription": "Draft"},
             edges={"children": []}, actions=[{"name": "ACTION_SET_TEXT"}]),
        node(p, "b", {"className": "android.widget.Switch", "isChecked": False, "text": "Bluetooth",
                      "isAccessibilityFocused": True, "isFocused": False}, edges={"children": []}),
    ])
    snap, doc, _ = trace_root(native_read, raw)
    a = snap.capture.node_view("a")
    b = snap.capture.node_view("b")
    assert a["states"]["focused"] and a["states"]["accessibility_focused"] is False
    assert b["states"]["focused"] is False and b["states"]["accessibility_focused"] and b["states"]["checked"] == "off"
    entry = next(line for line in doc.text.splitlines() if "Search" in line)
    switch = next(line for line in doc.text.splitlines() if "Bluetooth" in line)
    assert "reports focus" in entry and "accessibility focus" not in entry
    assert "accessibility focus" in switch and "reports focus" not in switch
    assert "(off," in switch or ", off)" in switch or "(off)" in switch
    assert "Value: <unavailable>" not in switch
    assert all(field in doc.text for field in ("abc😀def", "News", "Try again", "Draft", "[3, 5) UTF-16"))


@pytest.mark.parametrize(("platform", "role", "expected"), [
    ("android", "android.app.Dialog", "dialog"), ("android", "android.app.AlertDialog", "alert"),
    ("ios", "alert", "alert"), ("ios", "sheet", "dialog"),
])
def test_dialogs_keep_their_own_window_kind_without_assuming_modality(native_read, platform, role, expected):
    provider = {"className": role, "contentDescription": "Confirm"} if platform == "android" else {
        "elementType": role, "label": "Confirm",
    }
    snap, view, _ = trace_root(native_read, mobile(platform, [node(platform, "root", provider)]))
    assert snap.capture.node_view("root")["role"] == expected
    assert f"0 {expected} Confirm" in view.text
    assert "modal" not in view.text


@pytest.mark.parametrize("platform", SOURCES)
def test_offline_view_has_no_live_binding_or_repeated_operation_instructions(native_read, platform):
    snap, doc, _ = trace_root(native_read, message(platform))
    assert "Click: unavailable" not in doc.text and "Action list: incomplete" not in doc.text
    assert snap.numbered.retained_bindings(("session", "instance", None, "window", None), True) == ([], [])


@pytest.mark.parametrize("platform", SOURCES)
def test_snapshot_reader_retains_old_details_without_retargeting_a_reused_row(native_read, platform):
    from computer_use.interaction.read.accessibility.mobile import MobileSnapshotReader

    reader = MobileSnapshotReader()
    before = reader.read(message(platform))
    after = reader.read(message(platform, "Order B", orientation=90))
    assert "observation only" in before.text and "Order B" in after.text
    assert before.refs and after.refs and set(before.refs).isdisjoint(after.refs)
    assert "Order A" in before.detail(before.refs[0]) and "Order B" not in before.detail(before.refs[0])
    assert "Order B" in after.detail(after.refs[0])
    with pytest.raises(KeyError):
        after.detail(before.refs[0])
    assert after.platform == platform and after.surface == before.surface == "window"
    assert before.observation_id == "capture"


@pytest.mark.parametrize("platform", SOURCES)
def test_password_data_is_scrubbed_before_encoding_without_mutating_source(native_read, platform):
    from computer_use.interaction.read.accessibility.mobile import MobileSnapshotReader
    from computer_use.protocol.observation.adapters.mobile import protect_snapshot

    secret = "never-encode-this"
    props = {"className": "android.widget.EditText", "isPassword": True, "text": secret} if platform == "android" else {
        "elementType": "secureTextField", "value": secret,
    }
    raw = message(platform)
    raw["nodes"][0]["properties"].extend(node(platform, "input", {**props, "echo": secret})["properties"])
    raw["nodes"][0]["identity"] = value(secret)
    raw["nodes"][0]["read"] = {"issues": [{"reason": "sensitive", "detail": secret}]}
    original = json.dumps(raw)
    clean = protect_snapshot(raw)
    assert secret not in json.dumps(clean)
    assert "redacted" in json.dumps(decode_query_facts(clean))
    snap = MobileSnapshotReader().read(raw)
    assert original == json.dumps(raw)
    assert "Protected: true" in snap.text and "More" in snap.text
    assert secret not in repr(snap) + snap.text + "".join(snap.detail(ref) for ref in snap.refs)
    capture = traced_capture(native_read, clean)
    assert secret not in repr((capture.read_evidence(), capture.read_work(details=True)))


@pytest.mark.parametrize("platform", SOURCES)
@pytest.mark.parametrize("carrier", ["raw", "metadata", "argument", "read", "nested", "boolean", "relation"])
def test_structural_fields_on_protected_entries_do_not_carry_free_text(native_read, platform, carrier):
    import base64

    from computer_use.interaction.read.accessibility.mobile import MobileSnapshotReader
    from computer_use.protocol.observation.adapters.mobile import protect_snapshot

    secret = "value-never-visible"
    encoded = base64.b64encode(secret.encode()).decode()
    props = {"className": "android.widget.EditText", "isPassword": True, "boundsInScreen": box()} if (
        platform == "android"
    ) else {"elementType": "secureTextField", "frame": box()}
    root = node(platform, "root", {**props, "isEnabled": True}, edges={"children": ["more"]})
    raw = mobile(platform, [root, message(platform)["nodes"][1]])
    fields = {p["key"][1]: p for p in root["properties"]}
    enabled = fields["isEnabled"]
    if carrier == "raw":
        enabled["value"]["raw"] = encoded
    elif carrier == "metadata":
        enabled["value"]["metadata"] = [["echo", value(secret)]]
    elif carrier == "argument":
        enabled["arguments"] = [value(secret)]
    elif carrier == "read":
        enabled["read"] = {"issues": [{"reason": "error", "detail": secret}]}
    elif carrier == "nested":
        bounds = fields["boundsInScreen" if platform == "android" else "frame"]
        bounds["value"]["data"]["fields"][0][1]["raw"] = encoded
    elif carrier == "relation":
        fields["children"]["read"]["details"].append(["echo", value(secret)])
    else:
        enabled["value"] = value(secret)
    for open_frame in [decode_query_facts, lambda data: traced_capture(native_read, data)]:
        with pytest.raises(ValueError, match="protected"):
            open_frame(raw)
    clean = protect_snapshot(raw)
    assert clean == protect_snapshot(clean)
    assert secret not in json.dumps(clean) and encoded not in json.dumps(clean)
    assert decode_query_facts(clean)["relations"]
    view = MobileSnapshotReader().read(raw)
    assert "Protected: true" in view.text and "button More" in view.text
    detail = view.detail(view.refs[0])
    assert "geometry.bounds" in detail and 'Relation "children"' in detail
    assert secret not in detail and encoded not in detail


def test_mobile_focus_field_does_not_change_existing_positional_state_arguments():
    from computer_use.protocol.observation.model import States

    state = States(True, True, False, True, False)
    assert state.selectable is True and state.selected is False
    assert state.accessibility_focused is None


@pytest.mark.parametrize("platform", SOURCES)
def test_incomplete_snapshot_explains_gaps_without_offering_live_pages(native_read, platform):
    from computer_use.interaction.read.accessibility.mobile import MobileSnapshotReader

    raw = message(platform)
    raw["nodes"][1]["properties"] = None
    raw["read"]["issues"] = [{"reason": "permission_denied"}]
    reader = MobileSnapshotReader()
    doc = reader.read(raw)
    assert "Order A" in doc.text and "partial" in doc.text and "permission_denied" in doc.text
    assert "app.element(" not in doc.text and "read()" not in doc.text and "cursor below" not in doc.text
    assert doc.stop_reasons == ("permission_denied",)
    raw["nodes"] = []
    raw["roots"] = []
    empty = reader.read(raw)
    assert empty.refs == () and "No accessible roots" in empty.text and "permission_denied" in empty.text


@pytest.mark.parametrize("matrix,conversion", [
    (None, "Direct"), ([2, 0, 0, 2, 100, 50], "Transformed"),
    ([0, 2, -2, 0, 120, 0], "Transformed"), ([1, 1, 1, 0, 1, 1], "Direct"),
])
def test_window_bounds_are_used_once_and_keep_original_geometry(native_read, matrix, conversion):
    p = "android"
    row = node(p, "root", {"className": "android.widget.Button", "text": "Open",
                           "boundsInWindow": box(), "boundsInScreen": box(123, 456)})
    config = {"space": "window", **({"windowToScreen": matrix} if matrix is not None else {})}
    win, doc, _ = trace_root(native_read, mobile(p, [row], **config))
    bounds = win.capture.node_view("root")["geometry"]["bounds"]
    assert bounds["space"].endswith(":window") and (bounds["x"], bounds["y"]) == (5, 8)
    assert win.capture.read_evidence()["root"]["conversion"] == conversion and "Open" in doc.text
    screen, _, _ = trace_root(native_read, mobile(p, [row]))
    original = screen.capture.node_view("root")["geometry"]["bounds"]
    assert original["space"].endswith(":screen") and (original["x"], original["y"]) == (123, 456)
    assert screen.capture.read_evidence()["root"]["conversion"] == "Direct"
    rotated, _, _ = trace_root(native_read, mobile(p, [row], orientation=90))
    assert rotated.capture.node_view("root")["geometry"]["bounds"]["space"] != original["space"]


def test_source_action_arguments_are_local_evidence_without_callable_keys(native_read):
    p = "android"
    declared = {"name": "CUSTOM", "description": "Deliver", "id": 73, "arguments": ["option"]}
    raw = mobile(p, [node(p, "root", {"className": "android.widget.Button", "text": "Order", "isEnabled": False},
                          actions=[declared, {"name": "ACTION_LONG_CLICK"}])])
    snap, doc, _ = trace_root(native_read, raw)
    actions = snap.capture.node_view("root")["actions"]
    assert "Deliver" in doc.text and "disabled" in doc.text and "ACTION_LONG_CLICK" in doc.text
    assert all("key" not in item for item in actions)
    assert [(item["reported_key"], item["kind"]) for item in actions] == [
        ("CUSTOM", "custom"), ("ACTION_LONG_CLICK", "long_click"),
    ]
    assert actions[0]["provider_id"] == 73 and actions[0]["arguments"] == ["option"]
    assert "option" in snap.numbered.element_details("0", [])
    assert snap.capture.read_evidence()["root"]["direct_commands"] == 2


def test_android_split_label_and_merged_semantics_do_not_require_identical_trees(native_read):
    p = "android"
    control = {"className": "android.widget.Switch", "isChecked": True, "isEnabled": True, "boundsInScreen": box(120)}
    click = [{"name": "ACTION_CLICK"}]
    split = mobile(p, [
        node(p, "root", {"className": "android.view.ViewGroup"}, edges={"children": ["label", "toggle"]}),
        node(p, "label", {"className": "android.widget.TextView", "text": "Wi-Fi", "boundsInScreen": box()},
             edges={"labelFor": ["toggle"], "children": []}, actions=[]),
        node(p, "toggle", control, edges={"labeledBy": ["label"], "children": []}, actions=click),
    ])
    merged = mobile(p, [node(p, "root", {**control, "contentDescription": "Wi-Fi"}, actions=click)])
    for raw, ref in ((merged, "0"), (split, "2")):
        snap, doc, root = trace_root(native_read, raw)
        assert "Wi-Fi" in doc.text and f"{ref} switch" in doc.text and "(on)" in doc.text
        assert "ACTION_CLICK" in snap.numbered.element_details(ref, [])
        if raw is split:
            edge, = root["label_edges"]
            assert edge["from_title"] and edge["from_label"] and edge["position"] == "same-row"
        else:
            assert len(snap.refs) == 1 and not root["label_edges"]


def test_mobile_virtualization_and_missing_bounds_do_not_hide_the_only_target(native_read):
    raw = message("android")
    raw["nodes"][0]["properties"].append(property_row("android.accessibility", "isVirtualized", value(True)))
    snap, doc, _ = trace_root(native_read, raw)
    assert "virtualized" in doc.text and "More" in doc.text
    assert snap.capture.read_evidence()["root"]["shape"] == "Missing"


def test_ios_label_value_placeholder_and_identifier_remain_distinct(native_read):
    p = "ios"
    fields = {"elementType": "textField", "label": "Name", "value": "林", "identifier": "test.name",
              "isEnabled": True, "placeholderValue": "Enter name"}
    snap, doc, _ = trace_root(native_read, mobile(p, [node(p, "root", fields)]))
    assert all(text in doc.text for text in ("Name", "林", "Enter name"))
    assert "test.name" in snap.numbered.element_details("0", [])
    assert snap.capture.read_evidence()["root"]["catalogue"] == "not_read"
