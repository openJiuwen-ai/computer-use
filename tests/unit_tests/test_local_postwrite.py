# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.


"""Only a fresh, unambiguous result for the original control can replace a window read."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use.interaction.read.views.changes import InputResponse
from computer_use.interaction.read.views.freshness import Freshness
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.request import local_edit
from computer_use.interaction.write.request.observation import result_view
from computer_use.native.contracts import Binding, Intent
from computer_use.protocol.execution import decode_execution_result


@pytest.fixture
def edit(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOCAL_POSTWRITE", "1")
    target = Binding("s", "app", "w", "surface", "field")
    item = {"window": "w", "surface": "surface", "instance": "app", "modal": False}
    prior = {"application": "a", "session": "s", "focusedWindow": "w", "surfaces": [item]}
    request = SimpleNamespace(
        intent=Intent("replace", {"text": "new"}),
        snapshot={"scope_kind": "window", "binding": target},
        owner=SimpleNamespace(_instance=SimpleNamespace(directory=prior)),
        target=target,
    )
    related = SimpleNamespace(original=target, result_view="tree", context_root=None, visual_target=None)
    return request, related, {"status": "verified"}


@pytest.mark.parametrize("case", ["disabled", "click", "unverified", "visual", "strict", "unbound"])
def test_unqualified_edits_keep_normal_suffix(edit, case, monkeypatch):
    request, related, receipt = edit
    assert local_edit.local_edit(*edit) is not None
    if case == "disabled":
        monkeypatch.setenv("COMPUTER_USE_LOCAL_POSTWRITE", "0")
    elif case == "click":
        request.intent = Intent("click")
    elif case == "unverified":
        receipt["status"] = "dispatched"
    elif case == "visual":
        related.result_view = "image"
    elif case == "strict":
        request.owner._strict_window = True
    else:
        request.snapshot = None
    assert local_edit.local_edit(*edit) is None


@pytest.mark.parametrize("case", ["popup", "modal", "navigation", "session", "focus", "incomplete"])
def test_changed_window_needs_recovery(edit, case):
    probe = local_edit.local_edit(*edit)
    directory = {**probe.prior, "surfaces": [probe.prior["surfaces"][0].copy()]}
    if case == "popup":
        directory["surfaces"].append({})
    elif case == "modal":
        directory["surfaces"][0]["modal"] = True
    elif case == "navigation":
        directory["surfaces"][0]["document"] = "new"
    elif case == "session":
        directory["session"] = "other"
    elif case == "focus":
        directory["focusedWindow"] = "other"
    else:
        directory["rootDiscoveryComplete"] = False
    assert not local_edit.stable_window(directory, probe.target, probe.prior)


def test_requires_exact_unprotected_value(edit):
    probe = local_edit.local_edit(*edit)
    facts = {"role": "text_field", "states": {"focused": True}, "control_value": {"value": "new"}}
    capture = Mock()
    capture.collection_issues.return_value = []
    capture.focused_editor.return_value = True
    capture.node_view.return_value = facts
    tree = SimpleNamespace(roots=("field",), session="s", surface="surface", capture=capture)
    assert local_edit.confirms(tree, probe.target, "new")
    assert not local_edit.confirms(tree, probe.target, "ne")
    facts["states"]["protected"] = True
    assert not local_edit.confirms(tree, probe.target, "new")
    facts["states"]["protected"] = False
    tree.roots = ("sibling",)
    assert not local_edit.confirms(tree, probe.target, "new")


@pytest.mark.parametrize("changed", [True, False])
def test_only_unchanged_generation_reuses_the_same_sample(monkeypatch, edit, changed):
    probe = local_edit.local_edit(*edit)
    cached = object()
    probe.sample = (cached, {"token": "v1", "target": probe.target})
    controller = Mock()
    read = controller.reader.reader.read = AsyncMock()
    verdict = Freshness(changed, "event" if changed else "timeout")
    monkeypatch.setattr(local_edit.freshness, "await_changes", AsyncMock(return_value=verdict))
    result = asyncio.run(probe.collect(controller, edit[0]))
    assert read.await_count == int(changed)
    assert (result is cached) == (not changed)


def toggle_tree(role, detail, checked, *, enabled=True, busy=False):
    capture = Mock()
    capture.collection_issues.return_value = []
    capture.node_view.return_value = {"role": role, "role_detail": detail}
    capture.control_states.return_value = {"checked": checked, "enabled": enabled, "busy": busy}
    return SimpleNamespace(roots=("field",), session="s", surface="surface", capture=capture)


def click_request(edit, tree):
    request, related, receipt = edit
    request.intent = Intent("click", {"button": "left", "count": 1})
    receipt["status"] = "dispatched"
    related.changes = SimpleNamespace(before_tree=tree, response=None)
    related.checked = None


@pytest.mark.parametrize("role,detail", [
    ("checkbox", None), ("checkbox", "switch"), ("button", "switch"), ("switch", None),
])
@pytest.mark.parametrize("before,after", [("off", "on"), ("on", "off")])
def test_click_needs_a_binary_transition_on_the_same_control(edit, role, detail, before, after):
    original = toggle_tree(role, detail, before)
    click_request(edit, original)
    probe = local_edit.local_edit(*edit)
    assert probe.toggle is not None
    changed = toggle_tree(role, detail, after)
    assert local_edit.confirms(changed, probe.target, None, toggle=probe.toggle)
    assert not local_edit.confirms(original, probe.target, None, toggle=probe.toggle)
    changed.surface = "other"
    assert not local_edit.confirms(changed, probe.target, None, toggle=probe.toggle)


@pytest.mark.parametrize("case", [
    "button", "mixed", "unknown", "disabled", "busy", "popup", "role", "another", "incomplete", "conflict",
])
def test_uncertain_click_needs_original_observation(edit, case):
    original = toggle_tree("checkbox", None, "off")
    click_request(edit, original)
    if case == "popup":
        edit[1].changes.response = object()
    if case == "conflict":
        edit[1].checked = "off"
    if case in ("popup", "conflict"):
        assert local_edit.local_edit(*edit) is None
        return
    changed = toggle_tree(
        "button" if case == "button" else "switch" if case == "role" else "checkbox",
        None, {"mixed": "mixed", "unknown": None}.get(case, "on"), enabled=case != "disabled", busy=case == "busy",
    )
    if case == "another":
        changed.roots = ("sibling",)
    if case == "incomplete":
        changed.capture.collection_issues.return_value = [("partial", "budget")]
    probe = local_edit.local_edit(*edit)
    assert not local_edit.confirms(changed, probe.target, None, toggle=probe.toggle)


@pytest.mark.parametrize("parameters", [
    {"button": "left", "count": 2}, {"button": "right", "count": 1}, {"button": "left", "count": 1},
])
def test_skip_unrelated_clicks(edit, parameters):
    role = "button" if parameters == {"button": "left", "count": 1} else "checkbox"
    click_request(edit, toggle_tree(role, None, "off"))
    edit[0].intent = Intent("click", parameters)
    assert local_edit.local_edit(*edit) is None


@pytest.mark.parametrize("case", ["unique", "mixed", "redirected", "layout", "old", "focus_only"])
def test_button_requires_one_attributable_value_event(edit, case):
    tree = toggle_tree("button", None, "off")
    click_request(edit, tree)
    edit[1].changes.baseline = {"session": "s", "application": "a", "incarnation": "i", "token": "i:2"}
    probe = local_edit.local_edit(*edit).button
    events = ["AXFocusedUIElementChanged"]
    if case != "focus_only":
        events.append("AXValueChanged")
    if case == "layout":
        events.append("AXLayoutChanged")
    hint = Freshness(
        True, "event", events=tuple(events), epoch=2 if case == "old" else 3,
        focus_source="other" if case == "redirected" else "field",
        value_source=None if case == "mixed" else "counter",
    )
    assert probe.source(hint, "field") == ("counter" if case == "unique" else None)


@pytest.mark.parametrize("case", ["updated", "unchanged", "protected", "renamed", "password"])
def test_changed_field_needs_matching_identity_and_a_new_value(edit, case):
    tree = toggle_tree("text_field", None, "off")
    tree.capture.node_view.return_value = {
        "role": "text_field", "name": "Other" if case == "renamed" else "Counter",
        "states": {"protected": case == "protected"}, "role_detail": "password" if case == "password" else None,
        "control_value": {"value": "1" if case == "unchanged" else "2"},
    }
    change = local_edit.ValueChange(("text_field", "Counter", None, "1"), {})
    assert change.confirms(tree, edit[0].target) == (case == "updated")


def windows_button(edit):
    request, related, _ = edit
    request.owner._instance.directory["platform"] = "windows"
    tree = toggle_tree("button", None, None)
    tree.change_token = "subscription:0"
    click_request(edit, tree)
    related.result_view = result_view("windows", request.intent, target=request.target)
    related.changes.response = InputResponse.native_visual()
    return related


@pytest.mark.parametrize("case", ["unique", "focus", "mixed", "expired", "structure", "missing", "guard"])
def test_windows_button_uses_tree_and_keeps_foreground_guard(edit, case):
    related = windows_button(edit)
    if case == "missing":
        related.changes.before_tree.change_token = None
    if case == "guard":
        related.changes.response.wait = True
    candidate = local_edit.local_edit(*edit)
    assert related.result_view == "tree"
    if case in ("missing", "guard"):
        assert candidate is None
        return
    events = ("focus", "property", "text") + (("structure",) if case == "structure" else ())
    hint = Freshness(
        True, "event", events=events, token="subscription:0" if case == "expired" else "subscription:3",
        value_source=None if case == "mixed" else "counter",
        focus_source="other" if case == "focus" else "field",
    )
    assert candidate.button.source(hint, "field") == ("counter" if case == "unique" else None)


@pytest.mark.parametrize("case", ["valid", "wrong_focus", "wrong_value", "unadvanced", "conflict"])
def test_windows_event_sources_require_matching_evidence(case):
    result = {
        "kind": "readChange", "session": "s", "surface": "w", "reason": "event", "events": ["focus", "property"],
        "after": "a", "nextToken": "b", "focusSourceNode": "button", "valueSourceNode": "field", "elapsedMs": 0,
    }
    if case == "valid":
        assert decode_execution_result("inspect", result)["valueSourceNode"] == "field"
        return
    changes = {
        "wrong_focus": {"events": ["property"]}, "wrong_value": {"events": ["focus"]},
        "unadvanced": {"nextToken": "a"}, "conflict": {"sourceNode": "button"},
    }
    with pytest.raises(ValueError):
        decode_execution_result("inspect", {**result, **changes[case]})


@pytest.mark.parametrize("role", ["static_text", "text_field"])
def test_static_result_requires_a_stable_role(edit, role):
    tree = toggle_tree(role, None, None)
    tree.capture.node_view.return_value = {"role": role, "control_value": {"value": "175"}}
    change = local_edit.ValueChange(("static_text", None, None, "128"), {})
    assert change.confirms(tree, edit[0].target) == (role == "static_text")


@pytest.mark.parametrize("case", ["stable", "late_event", "other_surface", "old_driver"])
def test_windows_observation_reads_only_linked_source_and_checks_again(edit, case, monkeypatch):
    related = windows_button(edit)
    request = ExecuteAction(**vars(edit[0]))
    candidate = local_edit.local_edit(request, related, edit[2])
    before = related.changes.before_tree
    before.aliases = {"counter": 2}
    before.capture.node_view.return_value = {"role": "text_field", "control_value": {"value": "1"}}
    surface = "other" if case == "other_surface" else "surface"
    field = Binding("s", "app", "w", surface, "counter")
    request.owner._instance.refs = {"2": {"binding": field, "scope_kind": "window"}}
    after = toggle_tree("text_field", None, None)
    after.roots = ("counter",)
    after.capture.node_view.return_value = {"role": "text_field", "control_value": {"value": "2"}}
    controller = Mock()
    controller.port.capabilities = set() if case == "old_driver" else {"nativeReadEvents"}
    controller.transport.session_identity = "s"
    controller.reader.reader.read = AsyncMock(return_value=after)
    controller.reader.number_snapshots.return_value = (after,)
    first = Freshness(True, "event", events=("text",), value_source="counter", token="subscription:2")
    second = Freshness(True, "event") if case == "late_event" else Freshness(False, "timeout")
    wait = AsyncMock(side_effect=[first, second])
    monkeypatch.setattr(local_edit.freshness, "await_changes", wait)
    monkeypatch.setattr(local_edit, "sample_directory", AsyncMock(return_value=candidate.prior))
    monkeypatch.setattr(local_edit, "prepare_snapshot", Mock())
    monkeypatch.setattr(local_edit, "tree_document", Mock(return_value="counter 2"))
    publication = Mock(return_value="published")
    monkeypatch.setattr(local_edit, "publish", publication)
    result = asyncio.run(candidate.observe(controller, request, "s"))
    assert request.target.node == "field"
    assert (result == "published") == (case == "stable")
    if case in ("old_driver", "other_surface"):
        controller.reader.reader.read.assert_not_awaited()
    else:
        assert controller.reader.reader.read.await_args.args[0] == field
        assert wait.await_args.args[1]["token"] == first.token
    if case == "stable":
        assert publication.call_args.kwargs["partial"]


@pytest.mark.parametrize("view", ["image", "both"])
def test_windows_local_feedback_never_replaces_requested_pixels(edit, view):
    related = windows_button(edit)
    related.result_view = view
    assert local_edit.local_edit(*edit) is None
