# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keys must round-trip through the retained element on every backend."""

import re
from dataclasses import replace

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.controller import SessionController
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.request.model import ActionPlan
from computer_use.interaction.write.routes.selection.candidates import resolve_action_semantics
from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
from computer_use.native.contracts import Binding, Intent
from computer_use.protocol.execution import decode_begin

from regression.accessibility.test_read_target_preservation import delta, document
from regression.background.test_macos_fixed_image_scope import _replay_element_click
from regression.compatibility.click_route_fixtures import click_route, facts
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def action_frame(platform, actions):
    raw = observation(platform)
    raw["nodes"][0]["properties"].append(
        property_row("toolkit", "actions", provider_value(actions), read={"complete": True})
    )
    return raw


def capture(engine, platform, actions):
    snap, display = document(engine, action_frame(platform, actions))
    target = Binding("session", None, None, "surface")
    rows = snap.retained(target)
    return display.text, SessionController._native_snapshots(target, "session", rows)["0"]


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_public_key_selects_only_its_original_native_command(native_read, platform):
    name = "Name:删除\nTarget:0x0\nSelector:(null)" if platform == "macos" else "删除"
    text, snapshot = capture(native_read, platform, [{"name": name, "description": "删除"}])
    assert re.search(r'Actions: Delete(?:,|$)', text, re.MULTILINE)
    request = ExecuteAction(None, Intent("action", {"action": "Delete"}), snapshot["binding"], snapshot=snapshot)
    intent = ActionPlan(request).native_intent()
    assert intent.parameters == {"action": name}
    assert request.intent.parameters == {"action": "Delete"}

    def select(*offers):
        current = facts(*offers, platform=platform)
        return resolve_action_semantics(CandidateSet(SelectionRequest(current, intent, None), offers))

    original = click_route("object_action", action=name)
    competitor = replace(original, id="other", action="Other", action_description=name)
    assert select(competitor, original).primitives == (original,)
    with pytest.raises(ComputerUseError, match="Delete") as missing:
        select(competitor)
    assert missing.value.effect == "none"


def test_opaque_actions_keep_distinct_keys_when_reordered(native_read):
    actions = [
        {"name": "Delete"},
        {"name": "名称甲", "description": "删除"},
        {"name": "名称乙", "description": "删除"},
        {"name": "自定义命令"},
    ]
    _, first = capture(native_read, "linux", actions)
    _, second = capture(native_read, "linux", list(reversed(actions)))
    aliases = first["action_aliases"]
    assert aliases == second["action_aliases"]
    assert aliases["Delete"] == "Delete" and all(alias.isascii() for alias in aliases)
    assert set(aliases.values()) == {"Delete", "名称甲", "名称乙", "自定义命令"}


def selected_command(snapshot, key, actions):
    request = ExecuteAction(None, Intent("action", {"action": key}), snapshot["binding"], snapshot=snapshot)
    intent = ActionPlan(request).native_intent()
    offers = tuple(
        replace(click_route("object_action", action=name), id=name, action_description=description)
        for name, description in actions
    )
    candidates = CandidateSet(SelectionRequest(facts(*offers), intent, None), offers)
    return resolve_action_semantics(candidates).primitives[0].action


@pytest.mark.parametrize("platform", ["macos", "linux", "windows"])
def test_generated_keys_preserve_existing_description_calls(native_read, platform):
    actions = [("RemoveFromList", "Delete"), ("删除", "永久删除")]
    keys = []
    for order in (actions, list(reversed(actions))):
        text, snapshot = capture(native_read, platform, [{"name": n, "description": d} for n, d in order])
        assert selected_command(snapshot, "Delete", order) == "RemoveFromList"
        key = re.search(r'\b(Delete_[a-f0-9]+)\b', text).group(1)
        assert selected_command(snapshot, key, order) == "删除"
        keys.append(key)
    assert keys[0] == keys[1]


@pytest.mark.parametrize("platform", ["macos", "linux", "windows"])
@pytest.mark.parametrize("name", ["删除", "Delete"])
def test_missing_observed_key_never_selects_another_commands_description(native_read, platform, name):
    _, snapshot = capture(native_read, platform, [{"name": name}])
    with pytest.raises(ComputerUseError, match="Delete") as missing:
        selected_command(snapshot, "Delete", [("Other", name)])
    assert missing.value.effect == "none"
    assert selected_command(snapshot, "Help", [("Other", "Help")]) == "Other"


@pytest.mark.parametrize("platform", ["macos", "linux", "windows"])
def test_same_key_reports_changed_action_meaning(native_read, platform):
    def frame(name, description):
        return document(native_read, action_frame(platform, [{"name": name, "description": description}]))

    before, after = frame("删除", "移入废纸篓"), frame("Delete", "永久删除")
    assert "移入废纸篓" in before[1].text
    for change in (delta(before, after), delta(frame("Delete", "移入废纸篓"), after)):
        assert "Tree: diff" in change and '"Delete"' in change and "永久删除" in change


@pytest.mark.parametrize("platform", ["macos", "linux", "windows"])
def test_action_change_without_a_description_is_visible_even_with_identical_text(native_read, platform):
    def frame(name):
        return document(native_read, action_frame(platform, [{"name": name}]))

    first, second = frame("删除"), frame("Delete")
    assert first[1].text == second[1].text
    for before, after in ((first, second), (second, first), (first, frame("削除"))):
        change = delta(before, after)
        assert "Tree: diff" in change and "element 0" in change and "action" in change.lower()
    assert "Tree: unchanged" in delta(first, frame("删除"))


def test_retained_element_uses_only_its_own_latest_read_keys(native_read, monkeypatch):
    controller, resolve, _, deliveries = _replay_element_click(monkeypatch, "press-only")
    element = resolve()
    binding = element._snapshot["binding"]
    root = binding.node
    catalogue = [{"name": "删除"}]
    dispatched = []
    original = controller.transport.request

    async def read(target, **_options):
        assert target == binding
        raw = action_frame("macos", catalogue)
        raw.update(session=target.session, roots=[root])
        raw["nodes"][0]["id"] = root
        raw["read"]["details"][1][1]["data"] = target.surface
        return document(native_read, raw)[0]

    async def request(method, params, budget):
        if method == "begin":
            begin = decode_begin(params)
            dispatched.append(begin["intent"]["parameters"]["action"])
            return {"operation": "one-click", "target": begin["target"]}
        if method == "execute":
            deliveries.append(params["command"]["primitiveId"])
            return {
                "target": params["command"]["target"], "dispatch": "dispatched", "detail": "ran",
                "preparation": [], "confirmation": "unavailable", "cleanup": "complete",
                "errorCode": None, "retryReason": None, "context": None,
            }
        result = await original(method, params, budget)
        if method == "inspect":
            primitive, = result["primitives"]
            primitive.pop("click")
            result["primitives"] = [dict(primitive, id=item["name"], action=item) for item in catalogue]
        return result

    monkeypatch.setattr(controller.reader.reader, "read", read)
    monkeypatch.setattr(controller.transport, "request", request)
    assert re.search(r'Actions: Delete(?:,|$)', element.read().text, re.MULTILINE)
    element.perform_action("Delete")
    catalogue.append({"name": "Delete"})
    root = "different-element"
    with pytest.raises(ComputerUseError, match="unconfirmed"):
        element.read()
    assert element._snapshot["action_aliases"]["Delete"] == "删除"
    root = binding.node
    text = element.read().text
    key = re.search(r'\b(Delete_[a-f0-9]+)\b', text).group(1)
    element.perform_action("Delete")
    element.perform_action(key)
    assert dispatched == deliveries == ["删除", "Delete", "删除"]
    catalogue.clear()
    element.read()
    assert not element._snapshot.get("action_aliases")
    assert element._snapshot["binding"] == binding
