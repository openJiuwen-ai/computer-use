# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public read diffs retain the delivered scope, references and interpretation of changed rows."""

import pytest
from computer_use.identity import Record
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.delivery.coverage import document_coverage
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.session.observation import lazy_observation
from computer_use.session.observation_data import retain_observation_data
from computer_use_mcp.output import ObservationPresenter

from regression.accessibility.test_table_record_presentation import field, grid
from regression.test_migrated_read_projection import ax_field, macos_node
from regression.test_migrated_read_provider_facts import observation, open_capture, property_row, provider_value, value


def captured(engine, source, raw, aliases, *, partial=False, full=False, scope=("window",)):
    snapshot = NativeSnapshot.number(open_capture(engine, raw), aliases)
    document = DisplayDocument.tree(prepare_snapshot(snapshot)).scoped(scope)
    state = lazy_observation(document)
    retain_observation_data(state, (), snapshot.refs, partial=partial)
    return {
        "source": source,
        "scope": "window",
        "view": "window",
        "state": state,
        "document": document,
        "refs": snapshot.refs,
        "full": full,
        "publicApi": True,
        "coverage": document_coverage(document),
    }


@pytest.fixture
def presenter():
    out = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        yield out
    finally:
        out.close()


def test_client_context_follows_delivered_native_scopes_through_spill_and_explicit_refresh(native_read, presenter):
    first, other = Record(), Record()

    def send(source, *, full=False, change=None, deliver=True):
        obs = presenter.prepare(dict(keypad(native_read, source, rename=change), full=full))
        context = {}
        text = presenter.text(obs, context=context)
        if deliver:
            presenter.delivered(obs, context=context)
        assert "Keypad" not in repr(context) and set(context) == {"id", "mode", "requires"}
        return context, text

    one, _ = send(first)
    two, _ = send(other)
    assert one["mode"] == two["mode"] == "full" and one["id"] != two["id"]
    assert one["requires"] == two["requires"] == []
    candidate, _ = send(first, change=3, deliver=False)
    update, body = send(first, change=3)
    assert update["mode"] == "diff" and "Tree: diff" in body
    assert candidate["requires"] == update["requires"] == [one["id"]]
    for _ in range(3):
        same, body = send(first, change=3)
        assert same["mode"] == "unchanged" and "Tree: unchanged" in body
        assert same["requires"] == [update["id"]]
    assert send(other)[0]["requires"] == [two["id"]]
    renewed, _ = send(first, full=True)
    assert renewed["requires"] == [] and renewed["mode"] == "full"
    assert send(first)[0]["requires"] == [renewed["id"]]


def test_a_multi_window_update_does_not_reparent_an_unchanged_window(native_read, presenter):
    source = Record()

    def component(name, start, label):
        raw = observation("macos")
        raw["nodes"] = [
            macos_node("root", "AXWindow", name, children=["button"]),
            macos_node("button", "AXButton", label, children=[], action="AXPress"),
        ]
        return captured(
            native_read, source, raw, {"root": str(start), "button": str(start + 1)}, scope=("window", name)
        )

    def send(*parts):
        document = DisplayDocument.join(part["document"] for part in parts)
        state = lazy_observation(document)
        refs = {ref: key for part in parts for ref, key in part["refs"].items()}
        retain_observation_data(state, (), refs)
        output = presenter.prepare(dict(
            parts[0], document=document, state=state, refs=refs, coverage=document_coverage(document)
        ))
        context = {}
        presenter.text(output, context=context)
        presenter.delivered(output, context=context)
        return context

    a, b, changed = component("A", 0, "Open"), component("B", 3, "Open"), component("A", 0, "Next")
    first, second = send(a), send(b)
    parents = [first["id"], second["id"]]
    assert send(a, b)["requires"] == parents
    assert send(a, b)["requires"] == parents
    update = send(changed, b)
    assert update["mode"] == "diff" and update["requires"] == parents
    assert send(b)["requires"] == [second["id"]]
    assert send(changed)["requires"] == [update["id"]]


@pytest.mark.parametrize("partial", [False, True])
def test_missing_reference_runs_keep_order_and_scope_after_spill(native_read, presenter, partial):
    source = Record()
    ids = (21, 7, 8, 9, 16, 12)
    names = {f"b{i}": str(i) for i in ids}
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "Panel", children=list(names))]
    raw["nodes"].extend(macos_node(name, "AXButton", name, children=[], action="AXPress") for name in names)
    before = captured(native_read, source, raw, {"root": "0", **names})
    presenter.delivered(before)
    root = macos_node("root", "AXWindow", "Panel", children=[])
    if partial:
        root["properties"][-1]["read"].update(
            complete=False,
            details=[
                ["relation", value(True)],
                ["certainty", value("confirmed")],
                ["state", value("partial")],
                ["total", value(len(ids))],
            ],
        )
    raw["nodes"] = [root]
    after = captured(native_read, source, raw, {"root": "0"}, partial=partial)
    delta = presenter.text(after)
    label = "Not observed in this read" if partial else "Removed element IDs"
    assert f"{label}: 21, 7–9, 16, 12" in delta
    assert ("Removed element IDs" in delta) is not partial
    assert before["refs"] == {v: k for k, v in {"root": "0", **names}.items()}
    assert after["refs"] == {"0": "root"}
    assert label not in after["state"].text
    assert "Tree: unchanged" in presenter.text(before)
    presenter.delivered(after)
    assert "Tree: unchanged" in presenter.text(after)


def keypad(engine, source, *, help_text=True, rename=None, title="Keypad", actions=True, exception=None, field=None):
    raw = observation("macos")
    keys = [f"key{i}" for i in range(9)]
    aliases = {"root": "0", **{key: str(i) for i, key in enumerate(keys, 1)}}
    raw["nodes"] = [macos_node("root", "AXWindow", title, children=keys)]
    for i, token in enumerate(keys):
        label = f"Key-{i}" if rename != i else "Clear"
        button = macos_node(
            token,
            "AXButton",
            label,
            box=(96 * (i % 3), 56 * (i // 3), 92, 54),
            children=[],
            action="AXPress" if actions else None,
        )
        if field:
            common = "" if field == "AXValue" else "Each key inserts a digit"
            button["properties"].append(ax_field(field, "Pending" if i == exception else common))
        elif help_text:
            button["properties"].append(
                ax_field("AXHelp", "Shortcut unavailable" if i == exception else "Press to enter a digit")
            )
        raw["nodes"].append(button)
    return captured(engine, source, raw, aliases)


def test_disappearing_declaration_preserves_field_and_scope_without_replaying_old_value(native_read, presenter):
    source = Record()
    before = keypad(native_read, source)
    assert "Elements 1–9 all have Help: Press to enter a digit" in before["state"].text
    presenter.delivered(before)
    after = keypad(native_read, source, help_text=False)
    delta = presenter.text(after)
    assert "Help [elements 1–9]: no longer shared" in delta
    assert "Press to enter a digit" not in delta and "Removed element IDs" not in delta
    assert "Tree: unchanged" in presenter.text(before)
    presenter.delivered(after)
    assert "Tree: unchanged" in presenter.text(after)


def test_changed_member_gets_only_its_current_declaration_and_packed_row(native_read, presenter):
    source = Record()
    presenter.delivered(keypad(native_read, source))
    delta = presenter.text(keypad(native_read, source, rename=4))
    assert delta.count("Elements 1–9 all have Help: Press to enter a digit") == 1
    assert "5 button Clear" in delta and "4 button Key-3" in delta
    assert "Key-0" not in delta and "Key-8" not in delta
    unrelated = presenter.text(keypad(native_read, source, title="Other keypad"))
    assert "Other keypad" in unrelated and "Press to enter a digit" not in unrelated


def test_declaration_only_change_does_not_repeat_other_shared_fields(native_read, presenter):
    source = Record()
    first = keypad(native_read, source, actions=False)
    assert "Action list [elements 1–9]: incomplete" in first["state"].text
    presenter.delivered(first)
    no_help = keypad(native_read, source, actions=False, help_text=False)
    delta = presenter.text(no_help)
    assert "Help [elements 1–9]" in delta
    assert "Action list [elements" not in delta
    presenter.delivered(no_help)
    restored = presenter.text(first)
    assert "Elements 1–9 all have Help:" in restored and "Action list [elements" not in restored


def test_dense_body_preserves_absent_ids_and_does_not_advance_explicit_full(native_read, presenter):
    source = Record()

    def controls(count, title, full=False):
        raw = observation("macos")
        names = {f"key{i}": str(i) for i in range(1, count + 1)}
        raw["nodes"] = [macos_node("root", "AXWindow", title, children=list(names))]
        raw["nodes"].extend(
            macos_node(key, "AXButton", f"{title} {i}", children=[], action="AXPress") for key, i in names.items()
        )
        return captured(native_read, source, raw, {"root": "0", **names}, full=full)

    before = controls(44, "Old")
    presenter.delivered(before)
    current = controls(32, "Current")
    full = controls(32, "Current", full=True)
    delta = presenter.text(current)
    assert "Tree: diff" in delta
    assert "Removed element IDs: 33–44" in delta
    assert "Current lines 1–34 replace 1–46:" in delta
    assert current["state"].text in delta
    assert "Tree: diff" not in presenter.text(full)
    assert "Tree: unchanged" in presenter.text(before)
    presenter.delivered(current)
    assert "Tree: unchanged" in presenter.text(current)


def test_replaced_selection_notes_preserve_retirements_without_displacing_current_evidence(native_read, presenter):
    source = Record()

    def form(selected):
        raw = observation("macos")
        tokens = "abcdef"
        raw["nodes"] = [macos_node("root", "AXWindow", "Form", children=list(tokens))]
        for token in tokens:
            node = macos_node(token, "AXTextField", token, children=[])
            node["properties"].append(ax_field("AXValue", "word"))
            if token in selected:
                node["properties"].extend(
                    [ax_field("AXSelectedText", "word"), ax_field("AXSelectedTextRange", {"location": 0, "length": 4})]
                )
            raw["nodes"].append(node)
        return captured(native_read, source, raw, {"root": "0", **{k: str(i) for i, k in enumerate(tokens, 1)}})

    first = form("abc")
    presenter.delivered(first)
    current = form("def")
    delta = presenter.text(current)
    assert "Text selection [1], Text selection [2], Text selection [3]: no longer reported." in delta
    visible = [line for line in current["state"].text.splitlines() if "Text selection [" in line]
    assert len(visible) == 3 and all(line in delta for line in visible)
    assert "More in captured details." not in delta
    presenter.delivered(current)
    assert "Tree: unchanged" in presenter.text(current)


def test_shared_context_does_not_store_one_extra_fingerprint_per_key(native_read):
    source = Record()
    before = keypad(native_read, source)
    baseline = ComparisonDocument.capture(before["document"])
    data = baseline.to_data()["trees"][0]
    assert sorted(entry[1] for entry in data["shared"]) == ["Enabled", "Help"]
    assert all(entry[2] == [str(i) for i in range(1, 10)] for entry in data["shared"])
    assert all(not node["signature"] for node in data["nodes"])
    spill = baseline.spill_data()
    assert "Press to enter a digit" not in str(spill) and "Key-4" not in str(spill)
    assert ComparisonDocument.from_spill_data(spill).to_data() == baseline.to_data()


def test_completed_action_catalogues_do_not_expand_packed_controls_twice(native_read, presenter):
    source = Record()
    presenter.delivered(keypad(native_read, source, actions=False))
    current = keypad(native_read, source)
    delta = presenter.text(current)
    assert "Elements 1–9: Action lists complete." in delta
    assert "no longer shared" not in delta
    assert delta.count("button Key-") == delta.count("Actions: AXPress") == 9
    assert delta.count("Press to enter a digit") == 1
    assert "Current lines 3–5 replace 3–6." in delta
    assert current["state"].text in delta
    presenter.delivered(current)
    assert "Tree: unchanged" in presenter.text(current)


def test_one_help_exception_under_a_packed_row_names_its_owner_not_neighboring_controls(native_read, presenter):
    source = Record()
    presenter.delivered(keypad(native_read, source))
    change = presenter.text(keypad(native_read, source, exception=4))
    assert "Elements 1–4, 6–9 all have Help: Press to enter a digit" in change
    assert "5 button Key-4, Actions: AXPress" in change and "Help: Shortcut unavailable" in change
    assert "Key-3" not in change and "Key-5" not in change


@pytest.mark.parametrize(("field", "label"), [("AXDescription", "Description"), ("AXValue", "Value")])
def test_single_inline_field_uses_a_smaller_row_only_if_the_delivered_neighbors_match(
    native_read, presenter, field, label
):
    source = Record()
    presenter.delivered(keypad(native_read, source, field=field))
    changed = presenter.text(keypad(native_read, source, field=field, exception=4))
    assert f"5 button Key-4, {label}: Pending, Actions: AXPress" in changed
    assert "Key-3" not in changed and "Key-5" not in changed

    together = presenter.text(keypad(native_read, source, field=field, exception=4, rename=3))
    assert f"5 button Key-4, {label}: Pending" in together
    assert "4 button Clear" in together and "6 button Key-5" in together


@pytest.mark.parametrize("target", ["more1", "r1c1"])
def test_table_member_detail_keeps_its_record_with_the_column_and_control(native_read, presenter, target):
    source = Record()
    for index, help_text in enumerate(("Request refund", "Refund unavailable", "Request refund")):
        raw = grid(indexed=True)
        for i in range(3):
            field(raw, f"more{i}", "Name", "Details")
        field(raw, target, "HelpText", help_text)
        aliases = {item["id"]: str(i) for i, item in enumerate(raw["nodes"])}
        frame = captured(native_read, source, raw, aliases)
        text = presenter.text(frame)
        presenter.delivered(frame)
        assert text.count("Cedar") == 1 and "Amount" in text and "23" in text
        assert f"Help: {help_text}" in text
        if index:
            assert "Orchid" not in text and "Maple" not in text
            if target == "more1":
                assert text.count("button Details") == 1 and f"{aliases[target]} button Details" in text
            else:
                assert f"{aliases[target]}:" in text


def action_window(engine, source, name, *, local=False, reverse=False, description=None, complete=True):
    keys = [{"name": f"Custom command for document {i:03}"} for i in range(20)]
    keys.append({"name": name, "description": description})
    if reverse:
        keys.reverse()
    owner = macos_node("owner", "AXButton", "Commands", children=[])
    owner["properties"].append(property_row("toolkit", "actions", provider_value(keys), read={"complete": complete}))
    raw = observation("macos")
    if local:
        raw.update(roots=["owner"], nodes=[owner])
        return captured(engine, source, raw, {"owner": "7"}, scope=("window", "owner"))
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Panel", children=["other", "owner"]),
        macos_node("other", "AXButton", "Other", children=[], action="AXPress"),
        owner,
    ]
    return captured(engine, source, raw, {"root": "0", "other": "2", "owner": "7"})


def test_changed_summarized_action_keys_keep_the_owner_after_spill_and_local_reads(native_read, presenter):
    source = Record()
    old, new = "Send current document", "Share current document"
    initial = action_window(native_read, source, old)
    notice = "Additional action names changed for element 7"
    assert "19 more actions (details: element 7)" in presenter.text(initial)
    detached = ComparisonDocument.capture(initial["document"])
    assert old not in str(detached.to_data()) and old not in str(detached.spill_data())
    presenter.delivered(initial)

    local = action_window(native_read, source, new, local=True)
    assert "Tree: diff" not in presenter.text(local)
    presenter.delivered(local)
    for name in (new, old):
        frame = presenter.prepare(action_window(native_read, source, name))
        text = presenter.text(frame)
        assert "Tree: diff" in text and notice in text
        assert "7 button Commands" in text and "details: element 7" in text and "Other" not in text
        assert old not in text and new not in text
        assert name in frame["document"].parts[0].prepared.snapshot.numbered.element_details("7", [])
        presenter.delivered(frame)
        assert presenter.text(action_window(native_read, source, name, reverse=True)) == "Tree: unchanged"
        assert presenter.text(action_window(native_read, source, name, description="Hidden note")) == "Tree: unchanged"
    assert presenter.text(local) == "Tree: unchanged"


def test_incomplete_action_read_does_not_claim_a_known_tail_changed(native_read, presenter):
    source = Record()
    before = action_window(native_read, source, "Send current document", complete=False)
    after = action_window(native_read, source, "Share current document", complete=False)
    assert "more action details (details: element 7)" in presenter.text(before)
    presenter.delivered(before)
    assert "Additional action names changed" not in presenter.text(after)
    presenter.delivered(after)
    restored = presenter.text(action_window(native_read, source, "Send current document"))
    assert "Element 7: Action list complete." in restored
    assert "Additional action names changed" not in restored


def test_local_status_withdrawal_after_spill_retires_only_the_delivered_value(native_read, presenter):
    from regression.test_migrated_read_projection import keypad_observation

    source = Record()

    def status(value, *, shared=False):
        raw = keypad_observation({})
        for member in raw["nodes"][2:]:
            item = value if member["id"] == "4" else "" if shared else None
            if item is not None:
                member["properties"].append(property_row("windows.uia", "ItemStatus", provider_value(item)))
        aliases = {"root": "0", "outside": "11", **{str(i): str(i + 1) for i in range(10)}}
        return captured(native_read, source, raw, aliases)

    pending, missing = status("Pending"), status(None)
    presenter.delivered(pending)
    assert "Item status [elements 5]: <unknown>" in presenter.text(missing)
    assert "Item status" not in presenter.text(pending)
    literal = status("<unknown>")
    assert 'Item status: "<unknown>"' in presenter.text(literal)
    shared = status("", shared=True)
    current = presenter.text(shared)
    assert 'Elements 1–10 all have Item status: ""' in current
    assert "<unknown>" not in current
    presenter.delivered(missing)
    assert "Tree: unchanged" in presenter.text(missing)


def test_rejoining_shared_help_after_spill_pairs_the_current_owner_with_the_replacement(native_read, presenter):
    source = Record()
    exception = keypad(native_read, source, exception=4)
    presenter.delivered(exception)
    shared = keypad(native_read, source)
    restored = presenter.text(shared)
    assert "Elements 1–9 all have Help: Press to enter a digit" in restored
    assert "5 button Key-4" in restored and "Help: Press to enter a digit" in restored
    assert "Key-3" not in restored and "Key-5" not in restored
    assert "Shortcut unavailable" not in restored
    assert "Tree: unchanged" in presenter.text(exception)
    presenter.delivered(shared)
    assert "Tree: unchanged" in presenter.text(shared)


def paired_editors(engine, source, owner, field, value):
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "Panel", children=["left", "right"])]
    for i, token in enumerate(("left", "right")):
        editor = macos_node(token, "AXTextArea", "Notes", box=(155 * i, 0, 145, 43), children=[])
        editor["properties"].append(ax_field("AXEditable", True))
        if token == owner:
            editor["properties"].append(ax_field(field, value))
        if token != owner or field != "AXValue":
            editor["properties"].append(ax_field("AXValue", ""))
        raw["nodes"].append(editor)
    return captured(engine, source, raw, {"root": "0", "left": "1", "right": "2"})


@pytest.mark.parametrize(
    ("field", "label", "value"),
    [
        ("AXHelp", "Help", "Enter the address"),
        ("AXDescription", "Description", "Enter a complete address including postal code"),
    ],
)
def test_moving_detail_between_packed_controls_changes_its_owner(native_read, presenter, field, label, value):
    source = Record()
    before = paired_editors(native_read, source, "left", field, value)
    after = paired_editors(native_read, source, "right", field, value)
    assert before["refs"] == after["refs"] == {"0": "root", "1": "left", "2": "right"}
    presenter.delivered(before)
    delta = presenter.text(after)
    assert before["state"].text != after["state"].text
    assert ' | 2 text area Notes, Value: ""' in after["state"].text
    assert f"1 {label}: {value}" in before["state"].text
    assert f"2 {label}: {value}" in after["state"].text
    assert f"2 {label}: {value}" in delta
    presenter.delivered(after)
    assert "Tree: unchanged" in presenter.text(after)


def test_changed_paragraph_in_packed_row_keeps_its_owner(native_read, presenter):
    source = Record()
    before = paired_editors(native_read, source, "right", "AXValue", "First\nSecond")
    after = paired_editors(native_read, source, "right", "AXValue", "First\nChanged")
    presenter.delivered(before)
    delta = presenter.text(after)
    assert "2 Value:" in delta and "| Changed" in delta
    assert "1 Value:" not in delta and "| Second" not in delta
