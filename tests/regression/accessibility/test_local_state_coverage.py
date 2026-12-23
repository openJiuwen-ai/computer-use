# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local state reports, independent window focus and positive loading evidence."""

from types import SimpleNamespace

import pytest
from computer_use.interaction.read.acquisition.model import AcquiredObservation, Refresh
from computer_use.interaction.read.acquisition.passes.classify_read_attempt import classify_read_attempt
from computer_use.interaction.read.numbering.observation.passes.annotate_busy_content import add_busy_gap
from computer_use.interaction.read.views.publication import window_focus_summary
from computer_use.session.observation import lazy_observation, peek_observation_text

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_captured_element_state import WINDOW, element
from regression.test_migrated_read_projection import macos_node
from regression.test_migrated_read_provider_facts import PROVIDERS, observation, property_row, provider_value, value


def state_in(view):
    frame = lazy_observation(view.scoped(("session", "app", "w1", "surface", None)))
    state = element().state_in(frame)
    assert peek_observation_text(frame) is None
    return state


def report(fields, source, prop, current, issue, *, other=None):
    field = property_row(source, prop, provider_value(current))
    fields.append(field)
    if issue == "partial":
        field["read"] = {"complete": False}
    elif issue == "issue":
        field["read"] = {"complete": True, "issues": [{"reason": "partial"}]}
    elif issue == "conflict":
        fields.append(property_row(source, prop, provider_value(not current if other is None else other)))


def control(provider):
    raw = observation(provider)
    fields = raw["nodes"][0]["properties"]
    fields[0]["value"] = provider_value(
        {"macos": "AXRow", "windows": "ControlType.TreeItem", "linux": "tree item"}[provider]
    )
    fields[1]["value"] = provider_value("Choice")
    return raw, fields


@pytest.mark.parametrize(
    ("provider", "prop", "state", "label"),
    [
        ("macos", "AXFocused", "focused", "focus flag"),
        ("windows", "HasKeyboardFocus", "focused", "focus flag"),
        ("linux", "focused", "focused", "focus flag"),
        ("macos", "AXElementBusy", "busy", "busy"),
        ("linux", "busy", "busy", "busy"),
    ],
)
@pytest.mark.parametrize("current", [False, True])
@pytest.mark.parametrize("issue", ["partial", "issue", "conflict"])
def test_local_reports_and_recovery_stay_on_their_source(native_read, provider, prop, state, label, current, issue):
    def capture(condition):
        raw, fields = control(provider)
        report(fields, PROVIDERS[provider][0], prop, current, condition)
        return document(native_read, raw)

    certain = capture(None)
    uncertain = capture(issue)
    snapshot = uncertain[0]
    assert getattr(state_in(uncertain[1]), state) is None
    assert snapshot.capture.node_view("root")["states"][state] is current
    assert snapshot.refs == certain[0].refs
    reason = "conflicting reports" if issue == "conflict" else f"partial report {str(current).lower()}"
    for text in (uncertain[1].text, delta(certain, uncertain)):
        assert f"{label} unknown [{reason}]" in text and "Choice" in text
        assert "reports focus" not in text and "(busy)" not in text
    restored = delta(uncertain, certain)
    assert "Choice" in restored and "unknown [" not in restored
    assert getattr(state_in(certain[1]), state) is current


@pytest.mark.parametrize(
    ("current", "issue", "shown"),
    [
        (False, None, False),
        (False, "partial", True),
        (False, "conflict", True),
        (True, "partial", True),
    ],
)
def test_only_a_confirmed_negative_can_contradict_the_independent_focus_sample(native_read, current, issue, shown):
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Window", children=["editor"])
    seed = property_row(
        "toolkit",
        "focused_read_seed",
        value({"ref": "editor"}, "AXUIElement"),
        read={
            "complete": True,
            "details": [
                ["source", value("application")],
                ["attribute", value("AXFocusedUIElement")],
                ["state", value("confirmed")],
            ],
        },
    )
    root["properties"].append(seed)
    editor = macos_node("editor", "AXTextField", "Choice", children=[])
    report(editor["properties"], "macos.ax", "AXFocused", current, issue)
    raw["nodes"] = [root, editor]
    snapshot, view = document(native_read, raw)
    assert snapshot.capture.focused_element == "editor"
    assert (window_focus_summary(WINDOW, view.parts[0].prepared, 0) is not None) == shown
    seed["read"]["complete"] = False
    _, view = document(native_read, raw)
    assert window_focus_summary(WINDOW, view.parts[0].prepared, 0) is None


@pytest.mark.parametrize(("provider", "prop"), [("macos", "AXElementBusy"), ("linux", "busy")])
@pytest.mark.parametrize("issue", [None, "partial", "conflict", "issue"])
def test_only_confirmed_busy_elements_trigger_refresh_and_a_gap(native_read, provider, prop, issue):
    raw, fields = control(provider)
    report(fields, PROVIDERS[provider][0], prop, True, issue)
    tree, _ = document(native_read, raw)
    target = SimpleNamespace(node="root")
    # A field-limited read need not wait for an unexposed window.
    plan = SimpleNamespace(limits={"fields": [prop], "max_depth": 1})
    components = SimpleNamespace(tree=tree, image=None, gaps=())
    collected = SimpleNamespace(state=SimpleNamespace(plan=plan, attempt=0), components=components)
    attempt = SimpleNamespace(collected=collected, target=target, current=target, scope_confirmed=True)
    decision = classify_read_attempt(attempt, SimpleNamespace(remaining=lambda: 5000))
    known = issue is None
    assert decision.refresh == (Refresh.TREE if known else Refresh.KEEP)
    acquired = AcquiredObservation(plan, target, None, components, (), True)
    assert bool(add_busy_gap(acquired, None).gaps) == known


@pytest.mark.parametrize(
    ("provider", "prop", "current", "state"),
    [
        ("macos", "AXExpanded", True, "expanded"),
        ("macos", "AXExpanded", False, "collapsed"),
        ("macos", "AXDisclosing", True, "expanded"),
        ("macos", "AXDisclosing", False, "collapsed"),
        ("windows", "ExpandCollapse.ExpandCollapseState", "PartiallyExpanded", "partial"),
        ("windows", "ExpandCollapse.ExpandCollapseState", "LeafNode", "leaf"),
        ("windows", "ExpandCollapse.ExpandCollapseState", "Collapsed", "collapsed"),
        ("windows", "ExpandCollapse.ExpandCollapseState", "Expanded", "expanded"),
        ("linux", "expanded", True, "expanded"),
        ("linux", "expanded", False, "collapsed"),
    ],
)
@pytest.mark.parametrize("issue", ["partial", "issue", "conflict"])
def test_expansion_value_and_coverage_are_different_facts(native_read, provider, prop, current, state, issue):
    def capture(condition):
        raw, fields = control(provider)
        other = ("Collapsed" if current == "Expanded" else "Expanded") if provider == "windows" else None
        report(fields, PROVIDERS[provider][0], prop, current, condition, other=other)
        return document(native_read, raw)

    known = capture(None)
    uncertain = capture(issue)
    assert state_in(known[1]).expansion == state
    assert state_in(uncertain[1]).expansion is None
    if prop != "AXDisclosing":
        assert uncertain[0].capture.node_view("root")["states"]["expanded"] == state
    label = "partially expanded" if state == "partial" else state
    if prop != "AXDisclosing" or current:
        assert f"({label})" in known[1].text
    for text in (uncertain[1].text, delta(known, uncertain)):
        assert "Choice" in text and "expansion unknown [" in text
        assert ("conflicting" if issue == "conflict" else label) in text
        assert f"({label})" not in text
    restored = delta(uncertain, known)
    assert "Choice" in restored and "unknown [" not in restored


@pytest.mark.parametrize(
    ("role", "direct", "row", "expected"),
    [
        ("AXRow", None, None, None),
        ("AXRow", "partial", None, None),
        ("AXRow", None, "conflict", None),
        ("AXRow", None, "partial", "expanded"),
        ("AXRow", "unsupported", None, "collapsed"),
        ("AXButton", None, None, "expanded"),
        ("AXRadioButton", None, "conflict", "expanded"),
    ],
)
def test_disclosure_evidence_belongs_only_to_a_row(native_read, role, direct, row, expected):
    raw, fields = control("macos")
    fields[0]["value"] = provider_value(role)
    report(fields, "macos.ax", "AXExpanded", True, direct)
    if direct == "unsupported":
        fields[-1].update(state="unsupported", value=None)
    report(fields, "macos.ax", "AXDisclosing", False, row)
    report(fields, "macos.ax", "AXEnabled", True, None)
    snapshot, view = document(native_read, raw)
    states = snapshot.capture.control_states("root")
    assert states.get("expanded") == expected and states["enabled"] is True
    assert ("expansion unknown [" in view.text) == (expected is None)
    if expected is None:
        assert "(expanded)" not in view.text and "expanded" in view.text
        assert ("conflicting disclosure" if row == "conflict" else "disclosure reports collapsed") in view.text


@pytest.mark.parametrize("issue", ["partial", "conflict"])
def test_conflicting_row_disclosure_cannot_corroborate_a_disputed_flag(native_read, issue):
    raw, fields = control("macos")
    report(fields, "macos.ax", "AXExpanded", True, issue)
    report(fields, "macos.ax", "AXDisclosing", False, "conflict")
    snapshot, view = document(native_read, raw)
    assert snapshot.capture.control_states("root").get("expanded") is None
    assert "conflicting disclosure reports" in view.text and "disclosure reports collapsed" not in view.text
    assert ("partial report expanded" if issue == "partial" else "conflicting reports") in view.text


@pytest.mark.parametrize("issue", ["partial", "issue"])
def test_weak_menu_default_does_not_become_a_useful_disclosure_when_partial(native_read, issue):
    raw = observation("macos")
    target = macos_node("root", "AXButton", "Choice", children=[], action="AXShowMenu")
    fields = target["properties"]
    report(fields, "macos.ax", "AXExpanded", False, issue)
    fields.append(
        property_row("toolkit", "attribute_names", provider_value(["AXRole", "AXTitle"]), read={"complete": True})
    )
    raw["nodes"] = [target]
    snapshot, view = document(native_read, raw)
    assert snapshot.capture.control_states("root").get("expanded") is None
    assert snapshot.capture.node_view("root")["states"]["expanded"] == "collapsed"
    assert "AXShowMenu" in view.text and "collapsed" not in view.text and "expansion unknown" not in view.text
