# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Available click semantics do not identify a command when there are two gestures."""

import asyncio
import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from manual.observation_replay import replay

from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_read_work import numbered
from regression.test_migrated_read_provider_facts import PROVIDERS, observation, property_row, provider_value


def wire(platform, role, commands, partial=False, enabled=True):
    raw = observation(platform)
    source = PROVIDERS[platform][0]
    fields = raw["nodes"][0]["properties"]
    fields[0]["value"] = provider_value(role)
    fields[1]["value"] = provider_value("Filters")
    enable = {"macos": "AXEnabled", "linux": "enabled", "windows": "IsEnabled"}[platform]
    fields.append(property_row(source, enable, provider_value(enabled)))
    fields.append(
        property_row(
            "toolkit",
            "actions",
            provider_value([{"name": n} if isinstance(n, str) else n for n in commands]),
            read={"complete": not partial},
        )
    )
    return json.dumps(raw).encode()


def reported(engine, platform, role, commands, *, partial=False, capabilities=("nativeActionIntents",), enabled=True):
    data = wire(platform, role, commands, partial, enabled)
    cap = engine.open_read_frame("json", data, len(data), trace=True).capture("window", list(capabilities))
    snap = numbered(cap)
    doc = DisplayDocument.tree(prepare_snapshot(snap, public_api=True, trace=True)).scoped(("window",))
    assert "Presentation fallback" not in doc.text
    return snap, doc


@pytest.mark.parametrize(
    "platform,role,invoke,menu",
    [
        ("macos", "AXPopUpButton", "AXPress", "AXShowMenu"),
        ("macos", "AXMenuButton", "AXPress", "AXShowMenu"),
        ("macos", "AXButton", "AXPress", "AXShowMenu"),
        ("macos", "AXLink", "AXPress", "AXShowMenu"),
        ("macos", "AXComboBox", "AXPress", "AXShowMenu"),
        ("linux", "push button", "click", "show-menu"),
        ("linux", "push button", "press", "showmenu"),
        ("windows", "ControlType.SplitButton", "Invoke.Invoke", "ExpandCollapse.Expand"),
    ],
)
def test_two_native_commands_keep_independent_spellings_even_when_click_is_available(
    native_read, platform, role, invoke, menu
):
    def render(actions, **options):
        return reported(native_read, platform, role, actions, **options)

    only = render([menu])
    both = render([menu, invoke])
    assert only[0].refs == both[0].refs
    assert menu in only[1].text and invoke not in only[1].text
    assert invoke in both[0].numbered.element_details("0", [])
    for text in [both[1].text, delta(only, both), render([menu, invoke], capabilities=())[1].text]:
        assert menu in text and invoke in text
    assert invoke not in delta(both, only) and menu in delta(both, only)
    assert delta(both, both) == "Tree: unchanged"


def test_partial_input_keeps_the_two_known_commands_and_the_local_warning(native_read):
    _, doc = reported(native_read, "macos", "AXPopUpButton", ["AXShowMenu", "AXPress"], partial=True)
    assert "Actions: AXPress, AXShowMenu" in doc.text and "Action list: incomplete" in doc.text


def test_ordinary_single_press_and_disabled_menu_keep_the_existing_delivery_contract(native_read):
    _, single = reported(native_read, "macos", "AXButton", ["AXPress"])
    assert "Actions: AXPress" not in single.text
    disabled, doc = reported(native_read, "macos", "AXButton", ["AXShowMenu", "AXPress"], enabled=False)
    assert "disabled" in doc.text and "Actions: AXPress" not in doc.text
    assert "AXPress" in disabled.numbered.element_details("0", [])


def test_naming_the_competing_press_does_not_displace_a_previously_visible_window_command(native_read):
    commands = ["AXShowMenu", {"name": "AXZoomWindow", "description": "Zoom this window"}]
    before = reported(native_read, "macos", "AXButton", commands)
    after = reported(native_read, "macos", "AXButton", ["AXPress", *commands])
    for text in (before[1].text, after[1].text, delta(before, after)):
        assert 'Zoom this window [name: "AXZoomWindow"]' in text and "AXShowMenu" in text
    assert "AXPress" in after[1].text


@pytest.mark.parametrize(
    "platform, role, key",
    [
        ("macos", "AXButton", "AXPress"),
        ("windows", "ControlType.Button", "Invoke.Invoke"),
        ("linux", "push button", "click"),
        ("linux", "push button", "press"),
        ("linux", "push button", "activate"),
    ],
)
def test_ordinary_button_keeps_a_compact_body_and_reports_a_changed_command(native_read, platform, role, key):
    from regression.accessibility.test_contextual_availability import spilled

    yes = reported(native_read, platform, role, [key])
    empty = reported(native_read, platform, role, [])
    assert yes[1].text == empty[1].text == "0 button Filters"
    for base in (yes, spilled(yes)):
        update = delta(base, empty)
        assert f"Element 0 no longer lists {key}." in update
        assert "disabled" not in update and "click unavailable" not in update
    assert f"Element 0 now lists {key}." in delta(spilled(empty), yes)
    assert delta(spilled(yes), yes) == delta(spilled(empty), empty) == "Tree: unchanged"


def test_command_visibility_and_incomplete_read_do_not_invent_changes(native_read):
    def button(*commands, **options):
        return reported(native_read, "macos", "AXButton", commands, **options)

    implicit = button("AXPress")
    both = button("AXPress", "AXShowMenu")
    partial = button(partial=True)
    for old, new in [(implicit, both), (both, implicit), (implicit, partial), (partial, implicit)]:
        change = delta(old, new)
        assert "lists AXPress" not in change
        assert change != "Tree: unchanged"
    assert "Action list: incomplete" in delta(implicit, partial)
    assert "lists AXPress" not in delta(button("AXPress", enabled=False), button(enabled=False))


def test_an_implicit_default_can_change_its_actual_spelling(native_read):
    old = reported(native_read, "linux", "push button", ["click"])
    new = reported(native_read, "linux", "push button", ["press"])
    update = delta(old, new)
    assert "Element 0 no longer lists click." in update and "Element 0 now lists press." in update


@pytest.mark.parametrize(
    "platform, role, key, menu",
    [
        ("macos", "AXButton", "AXPress", "AXShowMenu"),
        ("windows", "ControlType.Button", "Invoke.Invoke", "ExpandCollapse.Expand"),
        ("linux", "push button", "click", "show-menu"),
    ],
)
def test_disabled_commands_are_still_observed_without_advertising_a_current_route(
    native_read, platform, role, key, menu
):
    from regression.accessibility.test_contextual_availability import spilled

    def disabled(*keys, **options):
        return reported(native_read, platform, role, keys, enabled=False, **options)

    both = disabled(key, menu)
    for old, new in [
        (both, disabled(menu)),
        (both, disabled(key)),
        (disabled(key), disabled()),
        (disabled({"name": key, "description": "Apply"}), disabled({"name": key, "description": "Apply all"})),
    ]:
        for base, current in [(old, new), (new, old)]:
            change = delta(spilled(base), current)
            # An AT-SPI button can lose its last direct route here. Its
            # click report becomes deferred and its menu becomes explicit.
            # The visible transition already accounts for the change.
            if platform == "windows":
                # UIA can report a disabled peer with a live command. The
                # selected mechanism determines availability at dispatch.
                assert "(reported disabled) Filters, Click: deferred" in change
                assert current[1].text in change
                assert "Action list changed for disabled" not in change
                continue
            if platform == "linux" and new[1].text != old[1].text:
                assert "Click: deferred" in new[1].text
                assert current[1].text in change
                assert "Action list changed for disabled" not in change
                continue
            assert "Action list changed for disabled element 0 (see captured details)." in change
            assert "(disabled) Filters" in change
            assert "now lists" not in change and "no longer lists" not in change
            assert f"Actions: {key}" not in current[1].text
    assert delta(spilled(both), disabled(menu, key, menu)) == "Tree: unchanged"
    for other in [disabled(partial=True), reported(native_read, platform, role, [key, menu])]:
        for base, current in [(both, other), (other, both)]:
            assert "Action list changed for disabled" not in delta(spilled(base), current)


@pytest.mark.parametrize(
    "platform, role, key",
    [
        ("macos", "AXButton", "AXPress"),
        ("windows", "ControlType.Button", "Invoke.Invoke"),
        ("linux", "push button", "click"),
    ],
)
def test_two_descriptions_for_one_default_command_are_not_interchangeable(native_read, platform, role, key):
    def button(second):
        actions = [{"name": key, "description": text} for text in ("Activate", second)]
        return reported(native_read, platform, role, actions)

    both = button("Use previous filter")
    for text in (both[1].text, delta(button("Activate"), both)):
        assert "Activate" in text and "Use previous filter" in text and key in text
    assert "Use previous filter" not in delta(both, button("Activate"))


def test_default_command_transition_reaches_the_retained_client_history(tmp_path):
    files = []
    for i, actions in enumerate([["AXPress"], [], [], ["AXPress"]]):
        path = tmp_path / f"frame-{i}.json"
        path.write_bytes(wire("macos", "AXButton", actions))
        files.append(path)
    rows = asyncio.run(replay(files, capabilities=["nativeActionIntents"], detail_digests=True))
    assert len({r["full"] for r in rows}) == 1
    assert [r["context"][0]["mode"] for r in rows] == ["full", "diff", "unchanged", "diff"]
    assert "Element 0 no longer lists AXPress." in rows[1]["client"]
    assert "Element 0 now lists AXPress." in rows[-1]["client"]
    assert rows[0]["detail_sha256"] == rows[-1]["detail_sha256"] != rows[1]["detail_sha256"]
    assert rows[-1]["retained"] == [r["client"] for r in rows]


def test_one_large_catalogue_stays_local_and_its_last_action_survives_the_summary(native_read):
    from manual.observation_work import command_list

    from regression.accessibility.test_source_layout import trace_root

    snap, doc, _ = trace_root(native_read, command_list(257))
    assert "AXPress" in doc.text and "details: element 0" in doc.text
    assert "Feature_256" not in doc.text and "Feature_256" in snap.numbered.element_details("0", [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"
