# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A checkbox glyph is a state assertion, not formatting for an arbitrary value."""

from types import SimpleNamespace

import pytest
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.session.observation import lazy_observation

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_captured_element_state import element
from regression.test_migrated_read_provider_facts import PROVIDERS, observation, property_row, provider_value

TOGGLES = {
    "macos": ("AXCheckBox", "AXValue", 1, 0, "AXPress"),
    "windows": ("ControlType.CheckBox", "Toggle.ToggleState", "On", "Off", "Toggle.Toggle"),
    "linux": ("check box", "checked", True, False, "toggle"),
}


def choice(engine, provider, *, role=None, report=None, value=None, extra=()):
    default, prop, on, off, action = TOGGLES[provider]
    source = PROVIDERS[provider][0]
    raw = observation(provider)
    fields = raw["nodes"][0]["properties"]
    fields[0]["value"] = provider_value(role or default)
    fields[1]["value"] = provider_value("Choice")
    current = property_row(source, prop, provider_value(on if value is None else value))
    fields.append(current)
    if report == "conflict":
        fields.append(property_row(source, prop, provider_value(off)))
    elif report == "issue":
        current["read"] = {"issues": [{"reason": "truncated", "detail": "Only a prefix was read"}]}
    elif report == "partial":
        current["read"] = {"complete": False}
    fields.extend(property_row(source, key, provider_value(data)) for key, data in extra)
    fields.append(property_row("toolkit", "actions", provider_value([{"name": action}]), read={"complete": True}))
    return document(engine, raw)


def toggle(snapshot):
    frame = lazy_observation(DisplayDocument((DisplayTree(SimpleNamespace(snapshot=snapshot)),)))
    return element().state_in(frame).toggle


@pytest.mark.parametrize(("provider", "value", "state"), [
    ("windows", "On", "on"), ("windows", "Off", "off"), ("windows", "Indeterminate", "mixed"),
    ("linux", True, "on"), ("linux", False, "off"),
])
def test_a_checked_report_is_sufficient_without_an_independent_value(native_read, provider, value, state):
    ready = choice(native_read, provider, value=value)
    snap, doc = ready
    assert toggle(snap) == state
    assert f"({state})" in doc.text and TOGGLES[provider][-1] in doc.text
    assert "Value: <unavailable>" not in doc.text
    uncertain = choice(native_read, provider, value=value, report="partial")
    assert "checked unknown" in delta(ready, uncertain)
    assert f"({state})" in delta(uncertain, ready)


def test_a_real_value_loss_must_not_be_hidden_by_a_confirmed_toggle(native_read):
    ready = choice(native_read, "windows", extra=[("Value.Value", "independent")])
    assert "(on)" in ready[1].text and "Value: independent" in ready[1].text
    raw = observation("windows")
    props = raw["nodes"][0]["properties"]
    props[0]["value"] = provider_value("ControlType.CheckBox")
    props[1]["value"] = provider_value("Choice")
    props.append(property_row("windows.uia", "Toggle.ToggleState", provider_value("On")))
    read = {"complete": False, "issues": [{"reason": "partial"}]}
    props.append(property_row("windows.uia", "Value.Value", provider_value(None), read=read))
    failed = document(native_read, raw)
    assert "(on)" in failed[1].text and "Value: <unavailable>" in failed[1].text
    assert "Choice" in delta(ready, failed) and "independent" in delta(failed, ready)


@pytest.mark.parametrize("state", ["unsupported", "error", "timeout", "not_read"])
def test_a_provider_without_a_value_pattern_differs_from_a_failed_value_read(native_read, state):
    raw = observation("windows")
    props = raw["nodes"][0]["properties"]
    props[0]["value"] = provider_value("ControlType.CheckBox")
    props.append(property_row("windows.uia", "Toggle.ToggleState", provider_value("Off")))
    props.append(property_row("windows.uia", "Value.Value", None, state=state))
    snap, doc = document(native_read, raw)
    assert "(off)" in doc.text
    assert ("Value: <unavailable>" in doc.text) is (state != "unsupported")
    assert state in snap.numbered.element_details("0", [])


@pytest.mark.parametrize(
    ("provider", "options", "mark"),
    [
        ("macos", {}, "[x]"),
        ("macos", {"extra": [("AXMinValue", 0), ("AXMaxValue", 1)]}, "[x]"),
        ("macos", {"role": "AXButton", "extra": [("AXSubrole", "AXSwitch")]}, "[x]"),
        ("macos", {"role": "AXRadioButton"}, "(*)"),
        ("windows", {}, "(on)"),
        ("linux", {}, "(on)"),
    ],
)
@pytest.mark.parametrize("issue", ["partial", "issue", "conflict"])
def test_unconfirmed_report_cannot_give_an_actionable_control_a_checkmark(native_read, provider, options, mark, issue):
    ready = choice(native_read, provider, **options)
    uncertain = choice(native_read, provider, report=issue, **options)
    snapshot, _ = uncertain
    assert toggle(ready[0]) == "on"
    assert toggle(snapshot) is None
    assert snapshot.capture.node_view("root")["states"]["checked"] == "on"
    ref = snapshot.aliases["root"]
    assert ref == ready[0].aliases["root"] and snapshot.refs[ref] == "root"
    action = TOGGLES[provider][-1]
    assert action in snapshot.numbered.element_details(ref, [])
    reason = "conflicting reports" if issue == "conflict" else "partial report on"
    for text in (uncertain[1].text, delta(ready, uncertain)):
        assert f"checked unknown [{reason}]" in text
        assert mark not in text and "Choice" in text and action in text
        if provider == "macos":
            assert "Value: 1" in text
    assert mark in delta(uncertain, ready)


@pytest.mark.parametrize("caption", ["1", "0", "true", "false", "on", "off", "mixed"])
def test_text_that_resembles_a_mark_remains_literal_even_when_a_separate_toggle_exists(native_read, caption):
    for provider, extra, expected in (("macos", [], None), ("windows", [("Value.Value", caption)], "on")):
        snapshot, view = choice(native_read, provider, value=caption if provider == "macos" else None, extra=extra)
        assert toggle(snapshot) == expected
        assert f"Value: {caption}" in view.text
        assert not any(mark in view.text for mark in ("[ ]", "[x]", "[-]"))
        assert ("(on)" in view.text) == (provider == "windows")


def test_mixed_state_supersedes_the_checked_field_only_when_it_is_reliable(native_read):
    certain = choice(native_read, "linux", report="partial", extra=[("indeterminate", True)])
    assert toggle(certain[0]) == "mixed" and "(mixed)" in certain[1].text
    assert "checked unknown" not in certain[1].text


@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize("report", ["partial", "issue", "conflict"])
def test_indeterminate_report_can_change_the_meaning_of_checked(native_read, mixed, report):
    source = "linux.atspi"
    raw = observation("linux")
    fields = raw["nodes"][0]["properties"]
    fields[0]["value"] = provider_value("check box")
    fields.append(property_row(source, "checked", provider_value(True)))
    flag = property_row(source, "indeterminate", provider_value(mixed))
    fields.append(flag)
    certain = document(native_read, raw)
    if report == "conflict":
        fields.append(property_row(source, "indeterminate", provider_value(not mixed)))
    else:
        flag["read"] = {"complete": False} if report == "partial" else {"issues": [{"reason": "partial"}]}
    uncertain = document(native_read, raw)
    assert toggle(certain[0]) == ("mixed" if mixed else "on")
    assert toggle(uncertain[0]) is None
    assert "checked unknown" in delta(certain, uncertain)
    assert ("(mixed)" if mixed else "(on)") in delta(uncertain, certain)


@pytest.mark.parametrize("issue", ["partial", "conflict"])
def test_a_range_limit_cannot_make_a_valid_toggle_unknown(native_read, issue):
    raw = observation("macos")
    fields = raw["nodes"][0]["properties"]
    fields[0]["value"] = provider_value("AXCheckBox")
    fields.append(property_row("macos.ax", "AXValue", provider_value(True)))
    low = property_row("macos.ax", "AXMinValue", provider_value(0))
    fields.append(low)
    if issue == "partial":
        low["read"] = {"complete": False}
    else:
        fields.append(property_row("macos.ax", "AXMinValue", provider_value(-1)))
    snapshot, view = document(native_read, raw)
    assert toggle(snapshot) == "on" and "[x]" in view.text
