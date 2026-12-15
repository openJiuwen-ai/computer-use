# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keys must round-trip through the retained element on every backend."""

from dataclasses import replace

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.controller import SessionController
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.request.model import ActionPlan
from computer_use.interaction.write.routes.selection.candidates import resolve_action_semantics
from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
from computer_use.native.contracts import Binding, Intent

from regression.accessibility.test_read_target_preservation import document
from regression.compatibility.click_route_fixtures import click_route, facts
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def capture(engine, platform, actions):
    raw = observation(platform)
    raw["nodes"][0]["properties"].append(
        property_row("toolkit", "actions", provider_value(actions), read={"complete": True})
    )
    snap, display = document(engine, raw)
    target = Binding("session", None, None, "surface")
    rows = snap.retained(target)
    return display.text, SessionController._native_snapshots(target, "session", rows)["0"]


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_public_key_selects_only_its_original_native_command(native_read, platform):
    name = "Name:删除\nTarget:0x0\nSelector:(null)" if platform == "macos" else "删除"
    text, snapshot = capture(native_read, platform, [{"name": name, "description": "删除"}])
    assert '"Delete"' in text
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
    assert "Delete" not in aliases and all(alias.isascii() for alias in aliases)
    assert set(aliases.values()) == {"名称甲", "名称乙", "自定义命令"}
