# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An uncertain enabled report must preserve the command and keep its readiness uncertain."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.session.observation import lazy_observation

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_captured_element_state import WINDOW, element
from regression.test_migrated_read_projection import keypad_observation
from regression.test_migrated_read_provider_facts import PROVIDERS, observation, property_row, provider_value

BUTTONS = {
    "macos": ("AXButton", "AXEnabled", "AXPress"),
    "windows": ("ControlType.Button", "IsEnabled", "Invoke.Invoke"),
    "linux": ("push button", "enabled", "click"),
}
FEATURES = ["nativeActionIntents", "nativeActuators", "nativeKeyboardIntents", "nativeTextInput"]


def control(
    engine,
    platform,
    enabled,
    report="",
    *,
    features=FEATURES,
    role=None,
    extra=(),
    scope="window",
    actions=True,
    title="Apply",
    partial_key=None,
):
    button, prop, command = BUTTONS[platform]
    source = PROVIDERS[platform][0]
    raw = observation(platform)
    fields = raw["nodes"][0]["properties"]
    fields[0]["value"] = provider_value(role or button)
    fields[1]["value"] = provider_value(title)
    if report in {"unsupported", "absent", "error"}:
        fields.append(property_row(source, prop, None, state=report))
    elif enabled is not None:
        current = property_row(source, prop, provider_value(enabled))
        fields.append(current)
        if report == "conflict":
            fields.append(property_row(source, prop, provider_value(not enabled)))
        elif report == "issue":
            current["read"] = {"issues": [{"reason": "partial", "detail": "Not fully read"}]}
        elif report == "partial":
            current["read"] = {"complete": False}
    for key, value in extra:
        prop = property_row(source, key, provider_value(value))
        if key == partial_key:
            prop["read"] = {"issues": [{"reason": "partial", "detail": "Not fully read"}]}
        fields.append(prop)
    if actions is not None:
        catalogue = [{"name": command if actions is True else actions}] if actions else []
        fields.append(property_row("toolkit", "actions", provider_value(catalogue), read={"complete": True}))
    frame = engine.open_read_frame("json", json.dumps(raw).encode(), 65536)
    snap = NativeSnapshot.number(frame.capture(scope, features), {"root": "0"})
    doc = DisplayDocument.tree(prepare_snapshot(snap)).scoped(
        (WINDOW.session, WINDOW.instance, WINDOW.root_window, WINDOW.surface, None)
    )
    return snap, doc


def state(pair):
    return element().state_in(lazy_observation(pair[1])).enabled


@pytest.mark.parametrize("platform", BUTTONS)
@pytest.mark.parametrize("features", [FEATURES, []])
def test_missing_enabled_report_changes_the_delivered_button_without_disabling_it(native_read, platform, features):
    yes = control(native_read, platform, True, features=features)
    missing = control(native_read, platform, None, features=features)
    no = control(native_read, platform, False, features=features)
    assert state(yes) is True and state(missing) is None and state(no) is False
    assert yes[0].refs == missing[0].refs == no[0].refs
    assert BUTTONS[platform][-1] in missing[0].numbered.element_details("0", [])
    for text in (missing[1].text, delta(yes, missing), delta(no, missing)):
        assert "Apply" in text and "Enabled: ?" in text
        assert "disabled" not in text and "Click: deferred" not in text
    assert "Apply" in delta(missing, yes) and "Enabled: ?" not in delta(missing, yes)
    assert "disabled" in delta(missing, no)
    assert delta(missing, missing) == "Tree: unchanged"


@pytest.mark.parametrize("platform", BUTTONS)
@pytest.mark.parametrize("report, value", [("unsupported", None), ("absent", None), ("error", None), ("", "false")])
def test_unread_or_mistyped_enablement_cannot_stand_in_for_the_previous_value(native_read, platform, report, value):
    yes = control(native_read, platform, True)
    missing = control(native_read, platform, value, report)
    assert state(missing) is None and state(yes) is True
    assert yes[0].refs == missing[0].refs
    for text in (missing[1].text, delta(yes, missing)):
        assert "Enabled: ?" in text and "disabled" not in text
    assert "Apply" in delta(missing, yes)
    assert BUTTONS[platform][-1] in missing[0].numbered.element_details("0", [])


@pytest.mark.parametrize("platform", BUTTONS)
def test_literal_caption_cannot_mimic_an_unnamed_buttons_enablement(native_read, platform):
    literal = control(native_read, platform, True, title="Enabled: ?")
    unknown = control(native_read, platform, None, title="")
    assert literal[0].refs == unknown[0].refs
    for text in (literal[1].text, delta(unknown, literal)):
        assert '0 button "Enabled: ?"' in text
    for text in (unknown[1].text, delta(literal, unknown)):
        assert "0 button Enabled: ?" in text and '"Enabled: ?"' not in text


def test_role_description_cannot_claim_an_unreported_control_state(native_read):
    group = control(
        native_read, "macos", None, title="", role="AXGroup", extra=[("AXRoleDescription", "button Enabled: ?")],
        actions=False,
    )
    button = control(native_read, "macos", None, title="", actions=False)
    assert '0 "button Enabled: ?"' in group[1].text
    assert "0 button Enabled: ?" in delta(group, button)
    assert '0 "button Enabled: ?"' in delta(button, group)


def test_missing_enabled_report_keeps_input_evidence_and_does_not_annotate_passive_text(native_read):
    field = {"role": "AXTextField", "actions": False, "extra": [("AXEditable", True), ("settable.AXFocused", True)]}
    yes = control(native_read, "macos", True, **field)
    missing = control(native_read, "macos", None, **field)
    assert state(yes) is True and state(missing) is None
    for text in (missing[1].text, delta(yes, missing)):
        assert "Enabled: ?" in text and "Apply" in text
        assert "text-input" in text and "deferred" not in text
    passive = control(native_read, "macos", None, role="AXStaticText", actions=False)
    assert "Enabled: ?" not in passive[1].text


def test_missing_enablement_of_adjacent_buttons_changes_the_declaration_members(native_read):
    def page(known):
        raw = keypad_observation({})
        if known is not None:
            node = next(n for n in raw["nodes"] if n["id"] == "4")
            node["properties"].append(property_row("windows.uia", "IsEnabled", provider_value(known)))
        return document(native_read, raw)

    unknown, yes, no = (page(x) for x in (None, True, False))
    assert unknown[0].refs == yes[0].refs == no[0].refs
    all_missing = "Enabled [elements 2–10]: <unknown>"
    some_missing = "Enabled [elements 2–4, 6–10]: <unknown>"
    assert all_missing in unknown[1].text and unknown[1].text.count("Enabled: ?") == 1
    for present in (yes, no):
        assert some_missing in present[1].text and some_missing in delta(unknown, present)
        assert all_missing in delta(present, unknown)
        assert "Key-4" in present[1].text and "Key-4" in unknown[1].text
    assert "disabled" in delta(unknown, no)
    assert "disabled" not in delta(unknown, yes)
    assert "Enabled [elements 5]: true" in delta(unknown, yes)
    assert "Enabled [elements 5]: true" not in delta(unknown, no)
    assert "Enabled [elements 5]: true" not in delta(yes, unknown)


@pytest.mark.parametrize(
    "last, expected",
    [
        ("unknown", "10 button Key-9, Enabled: ?"),
        ("partial", "10 button (enabled unknown [partial report true]) Key-9"),
        ("passive", "10 static text Key-9"),
    ],
)
def test_dissolving_a_group_reports_only_the_missing_current_facts(native_read, last, expected):
    def page(changed):
        raw = keypad_observation({})
        for item in raw["nodes"][2:]:
            key, fields = item["id"], item["properties"]
            if key in "123456" or changed and key in "78":
                fields.append(property_row("windows.uia", "IsEnabled", provider_value(key != "8")))
            elif changed and key == "9":
                if last == "passive":
                    role = next(p for p in fields if p["key"][-1] == "ControlType")
                    role["value"] = provider_value("ControlType.Text")
                elif last == "partial":
                    fields.append(property_row("windows.uia", "IsEnabled", provider_value(True), read={"complete": False}))
        return document(native_read, raw)

    before, after = page(False), page(True)
    assert before[0].refs == after[0].refs
    assert "Enabled [elements 8–10]: <unknown>" in delta(after, before)
    update = delta(before, after)
    assert "Enabled [elements 8]: true" in update
    assert "9 button (reported disabled) Key-8, Click: deferred" in update and expected in update
    assert ("Enabled [elements 10]: no longer shared" in update) == (last == "passive")
    assert update.count("no longer shared") == int(last == "passive")


@pytest.mark.parametrize("platform", BUTTONS)
@pytest.mark.parametrize("report", ["conflict", "partial", "issue"])
@pytest.mark.parametrize("features", [FEATURES, []])
def test_unknown_enabled_state_and_native_action_survive_both_orders_and_diffs(native_read, platform, report, features):
    command = BUTTONS[platform][-1]
    for enabled in (False, True):
        resolved = control(native_read, platform, enabled, features=features)
        uncertain = control(native_read, platform, enabled, report, features=features)
        snap, doc = uncertain
        assert state(resolved) is enabled and state(uncertain) is None
        assert snap.capture.node_view("root")["states"]["enabled"] is enabled
        assert snap.refs == resolved[0].refs and snap.refs["0"] == "root"
        assert command in snap.numbered.element_details("0", [])
        reason = "conflicting reports" if report == "conflict" else f"partial report {str(enabled).lower()}"
        for text in (doc.text, delta(resolved, uncertain)):
            assert f"enabled unknown [{reason}]" in text and "Apply" in text
            assert command in text and "Click: deferred" in text
            assert "(disabled)" not in text and "clickable" not in text and "Click: unavailable" not in text
        restored = delta(uncertain, resolved)
        assert "Apply" in restored and "enabled unknown" not in restored
        assert delta(uncertain, uncertain) == "Tree: unchanged"


@pytest.mark.parametrize("platform", ["windows", "linux"])
def test_conflict_does_not_reopen_an_observation_only_scope(native_read, platform):
    for enabled in (False, True):
        snapshot, doc = control(native_read, platform, enabled, "conflict", scope="applicationContent")
        assert "enabled unknown [conflicting reports]" in doc.text
        assert "Click: unavailable" in doc.text and "Click: deferred" not in doc.text
        assert BUTTONS[platform][-1] in snapshot.numbered.element_details("0", [])


@pytest.mark.parametrize("actions", [None, False])
def test_conflicting_enabled_flags_do_not_invent_a_deferred_action(native_read, actions):
    _, doc = control(native_read, "macos", False, "conflict", actions=actions)
    assert "enabled unknown [conflicting reports]" in doc.text
    assert "AXPress" not in doc.text and "Click: deferred" not in doc.text
    assert ("Action list: incomplete" in doc.text) == (actions is None)


def test_enabled_conflicts_do_not_advertise_an_unconfirmed_editor(native_read):
    extra = [("AXEditable", True), ("settable.AXFocused", True)]
    for enabled in (False, True):
        _, doc = control(native_read, "macos", enabled, "conflict", role="AXTextField", extra=extra)
        assert "enabled unknown [conflicting reports]" in doc.text
        assert "AXPress" in doc.text and "Click: deferred" in doc.text
        assert "text-input" not in doc.text and "focusable" not in doc.text
    disabled = control(native_read, "macos", False, role="AXTextField", extra=extra)
    assert (
        state(disabled) is False and "reported disabled" in disabled[1].text and "Click: deferred" in disabled[1].text
    )
    active = control(native_read, "macos", True, role="AXTextField", extra=extra)
    assert state(active) is True and "text-input" in active[1].text


@pytest.mark.parametrize("platform", BUTTONS)
def test_resolved_disabled_and_missing_values_keep_separate_meanings(native_read, platform):
    _, prop, command = BUTTONS[platform]
    extra = [("sensitive", False)] if platform == "linux" else []
    disabled = control(native_read, platform, False, extra=extra)
    repeated = control(native_read, platform, False, extra=[*extra, (prop, 0 if platform == "macos" else False)])
    assert state(disabled) is False and state(repeated) is False
    expected = "0 button (disabled) Apply"
    if platform == "windows":
        expected = f"0 button (reported disabled) Apply, Click: deferred, Secondary Actions: {command}"
    assert disabled[1].text == repeated[1].text == expected
    assert command in disabled[0].numbered.element_details("0", [])
    missing = control(native_read, platform, None)
    assert state(missing) is None and "disabled" not in missing[1].text and "conflict" not in missing[1].text


@pytest.mark.parametrize("role, deferred", [("AXButton", False), ("AXPopUpButton", True)])
def test_show_menu_is_only_a_deferred_click_on_an_observed_click_route(native_read, role, deferred):
    for enabled in (True, False):
        _, doc = control(native_read, "macos", enabled, "conflict", role=role, actions="AXShowMenu")
        assert "enabled unknown [conflicting reports]" in doc.text and "AXShowMenu" in doc.text
        assert ("Click: deferred" in doc.text) == deferred


@pytest.mark.parametrize("report", ["conflict", "partial"])
@pytest.mark.parametrize(
    "platform,role,extra,expected",
    [
        ("macos", "AXGroup", [("AXEditable", True)], "reported editable"),
        ("macos", "AXGroup", [("settable.AXFocused", True)], "Focus: deferred"),
        ("macos", "AXRow", [("settable.AXSelected", True), ("AXSelected", False)], "reported selectable"),
        ("macos", "AXTextField", [("AXEditable", True), ("settable.AXFocused", True)], "Input: deferred"),
        ("windows", "ControlType.Group", [("IsKeyboardFocusable", True)], "reported focusable"),
        (
            "windows",
            "ControlType.Group",
            [("SupportedPatterns", ["SelectionItemPatternIdentifiers.Pattern"])],
            "reported selectable",
        ),
        (
            "windows",
            "ControlType.Group",
            [("SupportedPatterns", ["ValuePatternIdentifiers.Pattern"]), ("Value.IsReadOnly", False)],
            "Replace: deferred",
        ),
        ("linux", "panel", [("editable", True)], "reported editable"),
        ("linux", "panel", [("selectable", True)], "reported selectable"),
        ("linux", "panel", [("focusable", True)], "reported focusable"),
    ],
)
def test_unconfirmed_enabled_keeps_independent_hints_on_unnamed_controls(
    native_read, report, platform, role, extra, expected
):
    options = {"role": role, "title": "", "actions": False, "features": [*FEATURES, "nativeTextReplacement"]}
    for enabled in (True, False):
        plain = control(native_read, platform, enabled, report, **options)
        hinted = control(native_read, platform, enabled, report, extra=extra, **options)
        for text in (hinted[1].text, delta(plain, hinted)):
            assert "enabled unknown" in text and expected in text
            assert "Click: deferred" not in text and "text-input" not in text and "replace-only" not in text
            assert "supports text replacement" not in text
        assert expected not in delta(hinted, plain)
        assert delta(hinted, hinted) == "Tree: unchanged"


@pytest.mark.parametrize(
    "platform,role,scope,extra",
    [
        ("macos", "AXGroup", "window", [("AXEditable", False), ("settable.AXFocused", False)]),
        ("macos", "AXGroup", "applicationContent", [("AXEditable", True), ("settable.AXFocused", True)]),
        ("linux", "panel", "window", [("editable", True), ("readOnly", True)]),
        ("linux", "panel", "window", [("editable", True), ("editable", False)]),
        (
            "windows",
            "ControlType.Group",
            "window",
            [("SupportedPatterns", ["ValuePatternIdentifiers.Pattern"]), ("Value.IsReadOnly", True)],
        ),
    ],
)
def test_unknown_enabled_does_not_reopen_read_only_or_unavailable_hints(native_read, platform, role, scope, extra):
    for enabled in (False, True):
        _, doc = control(
            native_read,
            platform,
            enabled,
            "conflict",
            title="",
            actions=False,
            role=role,
            scope=scope,
            extra=extra,
            features=[*FEATURES, "nativeTextReplacement"],
        )
        assert "enabled unknown" in doc.text and "deferred" not in doc.text
        assert "reported editable" not in doc.text and "reported focusable" not in doc.text


@pytest.mark.parametrize(
    "platform, role, extra, forbidden",
    [
        (
            "macos",
            "AXTextField",
            [("AXEditable", True), ("AXEditable", False), ("settable.AXFocused", True)],
            "Input: deferred",
        ),
        (
            "windows",
            "ControlType.Group",
            [("IsKeyboardFocusable", True), ("IsKeyboardFocusable", False)],
            "Focus: deferred",
        ),
        (
            "linux",
            "panel",
            [("focusable", True), ("focusable", False), ("interfaces", ["Component"])],
            "Focus: deferred",
        ),
    ],
)
def test_disputed_capability_cannot_return_as_a_deferred_operation(native_read, platform, role, extra, forbidden):
    for enabled in (False, True):
        _, doc = control(native_read, platform, enabled, "conflict", role=role, title="", actions=False, extra=extra)
        assert "enabled unknown" in doc.text and forbidden not in doc.text
        assert "reported focusable" not in doc.text and "reported editable" not in doc.text


VALUE = "ValuePatternIdentifiers.Pattern"
SELECTION = "SelectionItemPatternIdentifiers.Pattern"
TEXT = "TextPatternIdentifiers.Pattern"


@pytest.mark.parametrize(
    "platform,role,key,value,other,hint",
    [
        ("macos", "AXGroup", "AXEditable", True, [], "reported editable"),
        ("macos", "AXGroup", "settable.AXFocused", True, [], "Focus: deferred"),
        ("macos", "AXRow", "settable.AXSelected", True, [], "reported selectable"),
        ("windows", "ControlType.Group", "IsKeyboardFocusable", True, [], "reported focusable"),
        (
            "windows",
            "ControlType.Group",
            "SupportedPatterns",
            ["SelectionItemPatternIdentifiers.Pattern"],
            [],
            "reported selectable",
        ),
        (
            "windows",
            "ControlType.Group",
            "Value.IsReadOnly",
            False,
            [("SupportedPatterns", ["ValuePatternIdentifiers.Pattern"])],
            "Replace: deferred",
        ),
        ("linux", "panel", "editable", True, [], "reported editable"),
        ("linux", "panel", "focusable", True, [], "reported focusable"),
        ("linux", "panel", "selectable", True, [], "reported selectable"),
        ("macos", "AXWebArea", "settable.AXSelectedText", True, [], "Input: deferred"),
        ("macos", "AXWebArea", "settable.AXValue", True, [], "Input: deferred"),
        (
            "windows",
            "ControlType.Edit",
            "Text.IsReadOnly",
            False,
            [("SupportedPatterns", [TEXT]), ("IsKeyboardFocusable", True)],
            "Input: deferred",
        ),
        ("linux", "text", "interfaces", ["EditableText", "Text"], [("editable", True)], "Input: deferred"),
        (
            "linux",
            "text",
            "readOnly",
            False,
            [("editable", True), ("interfaces", ["EditableText", "Text"])],
            "Input: deferred",
        ),
    ],
)
def test_ability_with_its_own_partial_issue_is_not_an_independent_report(
    native_read, platform, role, key, value, other, hint
):
    def capture(partial):
        return control(
            native_read,
            platform,
            True,
            "conflict",
            extra=[(key, value), *other],
            title="",
            role=role,
            partial_key=partial,
            actions=False,
            features=[*FEATURES, "nativeTextReplacement"],
        )

    known, incomplete = capture(None), capture(key)
    assert hint in known[1].text and hint not in incomplete[1].text
    assert "enabled unknown" in incomplete[1].text and "deferred" not in incomplete[1].text
    assert hint in delta(incomplete, known)


@pytest.mark.parametrize("report", ["conflict", "partial"])
@pytest.mark.parametrize(
    "platform,role,key,a,b,independent,keep",
    [
        ("macos", "AXGroup", "settable.AXFocused", True, False, [], ""),
        ("macos", "AXWebArea", "settable.AXSelectedText", True, False, [], ""),
        ("macos", "AXWebArea", "settable.AXValue", True, False, [], ""),
        ("macos", "AXTextField", "AXEditable", True, False, [("settable.AXFocused", True)], "Focus: deferred"),
        ("windows", "ControlType.Group", "SupportedPatterns", [VALUE], [], [("Value.IsReadOnly", False)], ""),
        (
            "windows",
            "ControlType.Group",
            "SupportedPatterns",
            [VALUE, SELECTION],
            [SELECTION],
            [("Value.IsReadOnly", False)],
            "reported selectable",
        ),
        (
            "windows",
            "ControlType.Edit",
            "IsKeyboardFocusable",
            True,
            False,
            [("SupportedPatterns", [VALUE]), ("Value.IsReadOnly", False)],
            "Replace: deferred",
        ),
        (
            "windows",
            "ControlType.Edit",
            "Value.IsReadOnly",
            True,
            False,
            [("SupportedPatterns", [VALUE]), ("IsKeyboardFocusable", True)],
            "reported focusable",
        ),
        (
            "windows",
            "ControlType.Edit",
            "Text.IsReadOnly",
            True,
            False,
            [("SupportedPatterns", [TEXT]), ("IsKeyboardFocusable", True)],
            "reported focusable",
        ),
        (
            "linux",
            "text",
            "interfaces",
            ["Component", "EditableText", "Text"],
            [],
            [("editable", True)],
            "reported editable",
        ),
        (
            "linux",
            "text",
            "readOnly",
            True,
            False,
            [("editable", True), ("focusable", True), ("interfaces", ["Component", "EditableText", "Text"])],
            "reported focusable",
        ),
    ],
)
def test_conflicting_operation_witnesses_never_prove_or_rule_out_input(
    native_read, report, platform, role, key, a, b, independent, keep
):
    def capture(*values):
        return control(
            native_read,
            platform,
            True,
            report,
            role=role,
            title="",
            actions=False,
            extra=[*independent, *((key, item) for item in values)],
            features=[*FEATURES, "nativeTextReplacement"],
        )

    first, second = capture(a, b), capture(b, a)
    assert first[1].text == second[1].text
    for text in (first[1].text, second[1].text):
        assert "enabled unknown" in text and keep in text
        assert "read-only" not in text and "Input: " not in text
        for hint in ("Focus: deferred", "Replace: deferred"):
            assert (hint in text) == (hint == keep)
    assert delta(first, second) == "Tree: unchanged"


def test_action_membership_is_independent_of_catalogue_order(native_read):
    options = {
        "role": "ControlType.Group",
        "title": "",
        "actions": False,
        "features": [*FEATURES, "nativeTextReplacement"],
    }
    supported = [("Value.IsReadOnly", False), ("SupportedPatterns", [VALUE, SELECTION])]
    base = control(native_read, "windows", True, "conflict", extra=supported, **options)
    reordered = control(
        native_read,
        "windows",
        True,
        "conflict",
        extra=[*supported, ("SupportedPatterns", [SELECTION, VALUE])],
        **options,
    )
    assert "reported selectable" in base[1].text and "Replace: deferred" in base[1].text
    assert base[1].text == reordered[1].text
    assert delta(base, reordered) == "Tree: unchanged"
