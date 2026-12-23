# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Paired narrow screens, accessibility font sizes and declared receivers."""

import pytest
from computer_use.interaction.read.accessibility.mobile import MobileSnapshotReader

from regression.accessibility.test_mobile_snapshot import SOURCES, box, mobile, node
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_provider_facts import property_row, provider_value


def settings(platform, style, *, orientation=0, width=280):
    android = platform == "android"
    bounds = "boundsInScreen" if android else "frame"
    name = "text" if android else "label"
    container = {"className": "android.view.ViewGroup"} if android else {"elementType": "other"}
    caption = {"className": "android.widget.TextView"} if android else {"elementType": "staticText"}
    switch = {"className": "android.widget.Switch"} if android else {"elementType": "switch"}
    row_height = 96 if style == "below" else 48
    rows = [node(platform, "root", {**container, bounds: {"x": 0, "y": 0, "width": width, "height": 2 * row_height}},
                 edges={"children": ["first", "second"]})]
    for i, (key, label) in enumerate([("first", "Night shift"), ("second", "Music alerts")]):
        y = i * row_height
        keys = [key + "-switch"] if style == "merged" else [key + "-label", key + "-switch"]
        rows.append(node(platform, key, {**container, bounds: {"x": 0, "y": y, "width": width, "height": row_height}},
                         edges={"children": keys}, actions=[]))
        motion = {"isChecked": not i} if android else {"value": "0" if i else "1"}
        control = {**switch, **motion, "isEnabled": True, bounds: box(width - 54, y + (62 if style == "below" else 10))}
        edges = {"children": []}
        if style == "merged":
            control[name] = label
        else:
            rect = {"x": 10, "y": y + 8, "width": width - (20 if style == "below" else 88),
                    "height": 42 if style == "below" else 24}
            words = label.replace(" ", "\n") if style == "below" else label
            title = {**caption, name: words, bounds: rect}
            relation = {"labelFor": [keys[1]]} if android else {}
            rows.append(node(platform, keys[0], title, edges={"children": [], **relation}, actions=[]))
            if android:
                edges["labeledBy"] = [keys[0]]
        actions = [{"name": "ACTION_CLICK"}] if android else None
        rows.append(node(platform, keys[-1], control, edges=edges, actions=actions))
    return mobile(platform, rows, orientation=orientation)

@pytest.mark.parametrize("platform", SOURCES)
@pytest.mark.parametrize(("style", "orientation", "width"), [
    ("merged", 0, 280), ("beside", 90, 480), ("below", 270, 154),
])
def test_two_settings_remain_distinct_when_labels_wrap_or_move(native_read, platform, style, orientation, width):
    raw = settings(platform, style, orientation=orientation, width=width)
    snap, doc, root = trace_root(native_read, raw)
    text = doc.text.replace("\\n", " ")
    assert text.count("Night shift") == text.count("Music alerts") == 1
    first = snap.aliases["first-switch"]
    second = snap.aliases["second-switch"]
    assert text.count("switch") == 2
    assert text.index("Night shift") < text.index("Music alerts")
    before, after = text.split(f"{second} switch")
    assert f"{first} switch" in before
    if platform == "android":
        assert "(on)" in before and "(off)" in after
        assert text.count("Reported actions: ACTION_CLICK") == 2
        if style == "below":
            assert [edge["position"] for edge in root["label_edges"]] == ["stacked", "stacked"]
            assert text.count("caption from label") == 2
    else:
        assert "Value: 1" in before and "Value: 0" in after
        assert not root["label_edges"] and "Reported actions:" not in text
    assert "Value: <unavailable>" not in text
    assert [entry["source"] for entry in root["sources"]] == list(snap.refs)
    assert {first, second} <= set(doc.parts[0].prepared.refs)


@pytest.mark.parametrize("change", ["command", "outside", "no-parent-frame", "missing-edge", "unknown-actions"])
def test_only_a_proven_stacked_pair_can_drop_its_passive_title(native_read, change):
    raw = settings("android", "below", width=154)
    by_id = {row["id"]: row["properties"] for row in raw["nodes"]}
    title = by_id["first-label"]
    if change == "command":
        title[-1]["value"] = provider_value([{"name": "show-help"}])
    elif change == "outside":
        title[2]["value"] = provider_value(box(9, 112))
    elif change == "no-parent-frame":
        by_id["first"].pop(1)
    elif change == "missing-edge":
        title[:] = [p for p in title if p["key"][1] != "labelFor"]
    else:
        title.pop()
    snap, doc, root = trace_root(native_read, raw)
    assert snap.aliases["first-label"] in doc.parts[0].prepared.refs
    assert snap.aliases["second-label"] not in doc.parts[0].prepared.refs
    assert "ACTION_CLICK" in doc.text
    if change == "command":
        assert "show-help" in doc.text
    assert root["label_edges"][0]["separate"] and not root["label_edges"][1]["separate"]
    assert doc.text.count("Music") == 1
    assert doc.text.count("switch") == 2


def panel(platform, kind, label, y):
    android = platform == "android"
    android_type = {
        "window": "android.view.ViewGroup", "alert": "android.app.AlertDialog", "button": "android.widget.Button",
        "secureTextField": "android.widget.EditText", "keyboard": "android.inputmethodservice.KeyboardView",
        "key": "android.widget.Button",
    }
    role = {"className": android_type[kind], "contentDescription": label} if android else {
        "elementType": kind, "label": label,
    }
    bounds = "boundsInScreen" if android else "frame"
    return {**role, bounds: box(6, y), "isEnabled": True}


def overlay(p):
    rows = []
    for root, role, caption in (("root", "window", "Settings"), ("prompt", "alert", "Confirm")):
        key = root + "-save"
        rows += [
            node(p, root, panel(p, role, caption, 10), edges={"children": [key]}),
            node(p, key, panel(p, "button", "Save", 10), edges={"children": []},
                 actions=[{"name": "ACTION_CLICK"}] if p == "android" else None),
        ]
    raw = mobile(p, rows)
    raw["roots"].append("prompt")
    return raw


def password_window(p, secret):
    secure = panel(p, "secureTextField", "Login", 80)
    if p == "android":
        secure.update(isPassword=True, isFocused=True, isAccessibilityFocused=False, text=secret)
    else:
        secure["value"] = secret
    raw = mobile(p, [
        node(p, "root", panel(p, "window", "Credentials", 0), edges={"children": ["login"]}),
        node(p, "login", secure, edges={"children": []}),
        node(p, "keyboard", panel(p, "keyboard", "Input", 80), edges={"children": ["key"]}),
        node(p, "key", panel(p, "key", "Next", 80), edges={"children": []}),
    ])
    raw["roots"].append("keyboard")
    return raw


@pytest.mark.parametrize("platform", SOURCES)
def test_coincident_windows_do_not_turn_an_unread_parent_catalogue_into_an_empty_one(native_read, platform):
    reader = MobileSnapshotReader()
    raw = overlay(platform)
    view = reader.read(raw)
    assert "alert Confirm" in view.text and "Settings" in view.text
    assert view.text.count("button Save") == 2 and len(view.refs) == 4
    assert "none listed" not in view.text
    for i in (1, 3):
        assert f"{view.refs[i]} button Save" in view.text
        assert "Save" in view.detail(view.refs[i])
    if platform == "android":
        raw["nodes"][0]["properties"].append(
            property_row("toolkit", "actions", provider_value([]), read={"complete": True})
        )
        assert "Actions: <none listed>" in reader.read(raw).text
        raw["nodes"][0]["properties"][-1] = property_row(
            "toolkit", "actions", provider_value([{"name": "open-help"}]), read={"complete": False}
        )
        partial = reader.read(raw)
        assert "Reported actions: open-help" in partial.text and "Action list: incomplete" in partial.text
        assert "none listed" not in partial.text


@pytest.mark.parametrize("platform", SOURCES)
def test_keyboard_cannot_cover_or_acquire_a_secure_entry(native_read, platform):
    secret = "secret-for-regression-only"
    raw = password_window(platform, secret)
    view = MobileSnapshotReader().read(raw)
    assert "Protected: true" in view.text
    assert "keyboard Input" in view.text and "button Next" in view.text
    assert secret not in view.text and all(secret not in view.detail(ref) for ref in view.refs)
    if platform == "android":
        assert "reports focus" in view.text and "accessibility focus" not in view.text
