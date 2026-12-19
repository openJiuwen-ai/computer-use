# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Aliases, preview and delivery are separate views of one captured UI."""

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument, ComparisonTree, native_current_tree
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.document import DisplayDocument
from manual.observation_work import controls, rows

from regression.accessibility.test_control_display_text import button_frame
from regression.accessibility.test_read_work import numbered, traced_capture
from regression.test_migrated_read_projection import macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value, value


def sample():
    raw = observation("macos")
    raw["nodes"] = [
        macos_node("root", "AXWindow", "element 9", children=["button", "second"]),
        macos_node("button", "AXButton", "9", children=[], action="AXShowMenu"),
        macos_node("second", "AXButton", "element 10", children=[], action="AXPress"),
    ]
    return raw


def prepare(snap, trace=True):
    prepared = prepare_snapshot(snap, public_api=True, trace=trace)
    return prepared, DisplayDocument.tree(prepared).text


@pytest.mark.parametrize("rows", [False, True])
def test_number_order_retains_spatial_caption_priority_without_deleting_it_from_the_view(native_read, rows):
    keys = ["entry2", "label1", "entry1", "label2"] if rows else ["label1", "entry1"]
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "form", box=(0, 0, 160, 100), children=keys)]
    for key in keys:
        label = key.startswith("label")
        title = key if label or rows else ""
        box = (0 if label else (80 if rows else 26), 30 if key.endswith("2") else 0, 20, 10)
        node = macos_node(key, "AXStaticText" if label else "AXTextField", title, children=[], box=box)
        node["properties"].append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
        raw["nodes"].append(node)
    cap = traced_capture(native_read, raw)
    snap = numbered(cap)
    expected = ["label1", "entry1", "label2", "entry2"] if rows else ["entry1"]
    assert snap.preview_tokens() == ["root", *expected]
    real, text = prepare(snap)
    assert "label1" in text and set(real.refs) == set(snap.refs)
    assert cap.read_work()["roots"]["root"]["relation_builds"] == 1


@pytest.mark.parametrize("offset", [0, 8, 9, 99])
def test_preview_numbering_and_public_render_share_one_analysis(native_read, offset):
    cap = traced_capture(native_read, sample())
    first = numbered(cap)
    assert first.preview_tokens() == ["root", "button", "second"]
    preview = cap.read_work()["roots"]["root"]
    assert not preview.get("atom_builds")
    formal = numbered(cap, offset)
    prepared, text = prepare(formal)
    assert f"{offset} window element 9" in text
    assert f"{offset + 1} button 9" in text and "Actions: AXShowMenu" in text
    assert f"{offset + 2} button element 10" in text
    assert formal.numbered.refs == formal.refs and first.numbered.refs == first.refs
    assert formal.numbered.element_details(str(offset + 1), [])
    assert prepared.refs == tuple(formal.refs)
    counts = cap.read_work()
    root = counts["roots"]["root"]
    assert counts["semantic_builds"] == root["relation_builds"] == root["layout_builds"] == 1
    assert root["atom_builds"] == 3
    again, after = prepare(formal)
    assert after == text and again.refs == prepared.refs
    assert first.preview_tokens() == ["root", "button", "second"]
    after = cap.read_work()
    root = after["roots"]["root"]
    assert after["semantic_builds"] == root["relation_builds"] == root["layout_builds"] == 1
    assert root["atom_builds"] == 3


def test_relabel_does_not_mutate_live_captures_or_bind_visible_numbers_inside_titles(native_read):
    cap = traced_capture(native_read, button_frame("DEG", name="element 9"))
    snapshots = [numbered(cap, offset) for offset in (8, 9, 99)]
    prepared = [prepare(snap) for snap in snapshots]
    for offset, snap, (view, text) in zip((8, 9, 99), snapshots, prepared, strict=True):
        assert f'{offset + 1} button element 9 [text {offset + 2}: "DEG"]' in text
        assert DisplayDocument.tree(view).text == text
        assert "DEG" in snap.numbered.element_details(str(offset + 2), [])
        assert snap.numbered.refs == snap.refs
        assert view.handle.presentation_evidence()[0]["sources"][0]["source"] == str(offset)
        assert snap.numbered.delivery_coverage() == numbered(
            traced_capture(native_read, button_frame("DEG", name="element 9")), offset
        ).numbered.delivery_coverage()
    counts = cap.read_work()
    root = counts["roots"]["root"]
    assert counts["semantic_builds"] == root["relation_builds"] == root["layout_builds"] == 1


def test_cancelled_analysis_never_bypasses_budget_on_retry_or_cache_hit(native_read):
    cap = traced_capture(native_read, sample())
    snap = numbered(cap)

    def cancel():
        raise TimeoutError("cancelled")

    with pytest.raises(TimeoutError):
        snap.preview_tokens(cancel)
    with pytest.raises(TimeoutError):
        snap.numbered.prepare(checkpoint=cancel)
    assert snap.preview_tokens() == ["root", "button", "second"]
    first, text = prepare(snap)
    with pytest.raises(TimeoutError):
        snap.preview_tokens(cancel)
    with pytest.raises(TimeoutError):
        snap.numbered.prepare(checkpoint=cancel, trace=True)
    assert "Actions: AXShowMenu" in text
    assert prepare(snap)[1] == DisplayDocument.tree(first).text


@pytest.mark.parametrize("view", ["document", "baseline", "current"])
def test_cached_comparison_still_consults_the_current_caller(native_read, view):
    cap = traced_capture(native_read, sample())
    doc = DisplayDocument.tree(prepare_snapshot(numbered(cap), trace=True))
    first = ComparisonDocument.capture(doc)

    def cancelled():
        raise TimeoutError("stop comparison reuse")

    with pytest.raises(TimeoutError, match="stop comparison reuse"):
        if view == "document":
            ComparisonDocument.capture(doc, checkpoint=cancelled)
        elif view == "baseline":
            ComparisonTree.capture(doc.parts[0], checkpoint=cancelled)
        else:
            native_current_tree(doc.parts[0], checkpoint=cancelled)
    assert ComparisonDocument.capture(doc).trees[0] is first.trees[0]
    assert cap.read_work()["roots"]["root"]["layout_builds"] == 1


@pytest.mark.parametrize("operation", ["render", "comparison"])
@pytest.mark.parametrize("cached", [False, True])
def test_native_delivery_checks_cancellation_even_below_one_batch(native_read, operation, cached):
    cap = traced_capture(native_read, sample())
    handle = prepare_snapshot(numbered(cap), trace=True).handle
    if cached:
        assert "AXShowMenu" in handle.render(False).text()
    before = cap.read_work()["roots"]["root"]["unused_atoms"]

    def cancelled():
        raise TimeoutError("cancelled before delivery")

    with pytest.raises(TimeoutError, match="cancelled before delivery"):
        if operation == "comparison":
            handle.comparison([], 0, False, checkpoint=cancelled)
        else:
            handle.render(False, checkpoint=cancelled)
    assert cap.read_work()["roots"]["root"]["unused_atoms"] == before
    assert "AXShowMenu" in handle.render(False).text()
    assert handle.comparison([], 0, False) is not None


@pytest.mark.parametrize("preview_first", [False, True])
def test_cancel_after_cache_lookup_preserves_the_completed_analysis(native_read, preview_first):
    cap = traced_capture(native_read, sample())
    snap = numbered(cap)
    if preview_first:
        snap.preview_tokens()
    else:
        prepare(snap)
    calls = 0

    def cancel():
        nonlocal calls
        calls += 1
        if calls == (3 if preview_first else 2):
            raise TimeoutError("stopped after lookup")

    other = numbered(cap, 99)
    with pytest.raises(TimeoutError):
        if preview_first:
            other.numbered.prepare(checkpoint=cancel, trace=True)
        else:
            other.preview_tokens(cancel)
    assert other.preview_tokens() == ["root", "button", "second"]
    assert "100 button 9" in prepare(other)[1]
    assert cap.read_work()["roots"]["root"]["relation_builds"] == 1


def test_capture_instrumentation_respects_trace_of_each_publication(native_read):
    cap = traced_capture(native_read, sample())
    snap = numbered(cap)
    snap.preview_tokens()
    for trace in (False, True, False):
        view, _ = prepare(snap, trace)
        assert bool(view.handle.presentation_evidence()[0]["stages"]) == trace
    assert cap.read_work()["roots"]["root"]["layout_builds"] == 1


def test_detail_lookup_shares_source_positions_but_never_another_views_numbers(native_read):
    raw = sample()
    raw["read"]["issues"] = [{"reason": "timeout", "detail": "global note"}]
    for node in raw["nodes"]:
        node["properties"].append(
            property_row(
                "macos.ax", "AXDescription", None, state="error",
                read={"issues": [{"reason": "failure", "detail": node["id"] + " failed"}]},
            )
        )
    cap = traced_capture(native_read, raw)
    first = numbered(cap, 1).numbered
    other = cap.with_aliases({"root": "77", "button": "1", "second": "400"})
    assert not cap.read_work().get("detail_index_builds")
    for view, ref, targets in [(first, "1", '"2","3"'), (other, "77", '"1","400"'), (first, "1", '"2","3"')]:
        text = view.element_details(ref, ["current"])
        assert '"scope":["current"]' in text and '"targets":[' + targets + "]" in text
        assert "root failed" in text and "button failed" not in text and "second failed" not in text
        assert text.index('"index":1,"ref":"' + ref + '"') < text.index('"index":4,"ref":null') < text.index("global note")
        with pytest.raises(ValueError, match="not recorded"):
            view.element_details("0" + ref, [])
    assert "button failed" in other.element_details("1", [])
    assert cap.read_work()["detail_index_builds"] == 1
    assert cap.read_work()["detail_alias_builds"] == 2
    assert not cap.read_work()["roots"]


@pytest.mark.parametrize("cyclic", [False, True])
def test_only_the_owner_of_a_typed_element_value_needs_new_fields(native_read, cyclic):
    keys = [f"item-{idx}" for idx in range(100)]
    raw = observation("macos")
    box = macos_node(keys[0], "AXComboBox", "element 9", children=["root"] if cyclic else [])
    target = value({"ref": keys[8]}, "AXUIElement")
    box["properties"].extend([
        property_row("macos.ax", "AXValue", target),
        property_row("macos.ax", "AXAllowedValues", value({"items": [target, value("element 9")]}, "CFArray")),
    ])
    raw["nodes"] = [
        macos_node("root", "AXWindow", "element 9", children=keys),
        box,
        *(macos_node(key, "AXButton", key, children=[], action="AXPress") for key in keys[1:]),
    ]
    cap = traced_capture(native_read, raw)
    old, text = prepare(numbered(cap))
    assert 'Allowed values: [{"element":"9"},"element 9"], Value: element 9' in text
    new, after = prepare(numbered(cap, 100))
    fresh, expected = prepare(numbered(traced_capture(native_read, raw), 100))
    assert 'Allowed values: [{"element":"109"},"element 9"], Value: element 109' in after
    assert after == expected and new.handle.presentation_evidence() == fresh.handle.presentation_evidence()
    assert DisplayDocument.tree(old).text == text
    work = cap.read_work()["roots"]["root"]
    assert work["alias_field_updates"] == 1
    assert work["relation_builds"] == work["layout_builds"] == 1


@pytest.mark.parametrize(
    "reason,options,relations",
    [
        ("window", {"window": (5, False, None, [3], True, True)}, 1),
        ("recovery", {"recovery_prefix": 7}, 1),
        ("literal", {"until_text": "element 9"}, 1),
        ("trace", {"trace": True}, 1),
        ("descriptions", {"share_descriptions": False}, 2),
        ("public_api", {"public_api": False}, 2),
        ("compact", {"compact": False}, 2),
    ],
)
def test_publication_cache_matches_real_inputs_and_reports_scope_of_reuse(native_read, reason, options, relations):
    cap = traced_capture(native_read, sample())
    snap = numbered(cap)
    before = snap.numbered.prepare()
    text = before.render(False).text()
    other = snap.numbered.prepare(**options)
    expected = numbered(traced_capture(native_read, sample())).numbered.prepare(**options)
    assert other.render(False).text() == expected.render(False).text()
    assert other.refs() == expected.refs()
    assert other.presentation_evidence() == expected.presentation_evidence()
    assert before.render(False).text() == text
    assert snap.numbered.prepare(**options).render(False).text() == expected.render(False).text()
    counts = cap.read_work()
    assert counts["semantic_builds"] == counts["preparation_hits"] == 1
    assert counts["preparation_miss_cold"] == counts["preparation_miss_" + reason] == 1
    assert counts["roots"]["root"]["relation_builds"] == relations


def test_a_new_capture_with_the_same_session_and_observation_id_cannot_reuse_a_view(native_read):
    old = traced_capture(native_read, button_frame("DEG"))
    new = traced_capture(native_read, button_frame("RAD"))
    first, text = prepare(numbered(old))
    assert old.id == new.id and old.session == new.session
    assert '[text 2: "DEG"]' in text and '[text 2: "RAD"]' in prepare(numbered(new))[1]
    assert DisplayDocument.tree(first).text == text
    for cap in (old, new):
        counts = cap.read_work()
        assert counts["preparation_miss_cold"] == counts["semantic_builds"] == 1
        assert counts["roots"]["root"]["layout_builds"] == 1


@pytest.mark.parametrize("raw", [sample(), button_frame("DEG"), rows(6)], ids=["buttons", "owned", "records"])
@pytest.mark.parametrize("details", [True, False])
def test_comparisons_name_synthetic_rows_and_targets_in_the_published_view(native_read, raw, details):
    def packet(cap, offset):
        snap = numbered(cap, offset)
        view, _ = prepare(snap)
        return snap, DisplayDocument.tree(view, details=details).scoped(("window",))

    cap = traced_capture(native_read, raw)
    first, old = packet(cap, 0)
    rebound, after = packet(cap, 99)
    fresh, expected = packet(traced_capture(native_read, raw), 99)
    assert after.text == expected.text and rebound.refs == fresh.refs
    assert plan_document_diff(old, old, first.refs, first.refs).mode == "unchanged"
    assert plan_document_diff(after, expected, rebound.refs, fresh.refs).mode == "unchanged"
    assert cap.read_work()["roots"]["root"]["layout_builds"] == 1


@pytest.mark.parametrize("stage", ["layout", "atoms"])
def test_budget_can_stop_a_single_wide_root_inside_preparation_without_publishing_it(native_read, stage):
    raw = controls(512, 0)
    cap = traced_capture(native_read, raw)
    snap = numbered(cap)
    snap.preview_tokens()

    def cancel():
        counts = cap.read_work()["roots"]["root"]
        if stage == "layout" and counts.get("layout_builds"):
            raise TimeoutError("interrupted layout")
        if stage == "atoms" and counts.get("atom_builds"):
            raise TimeoutError("interrupted atoms")

    with pytest.raises(TimeoutError, match="interrupted " + stage):
        snap.numbered.prepare(checkpoint=cancel, trace=True)
    work = cap.read_work()["roots"]["root"]
    built = work.get("atom_builds", 0)
    if stage == "layout":
        assert built == 0
    else:
        assert 0 < built < 513
    assert prepare(snap)[1] == prepare(numbered(traced_capture(native_read, raw)))[1]
    again = cap.read_work()["roots"]["root"]
    assert again["layout_builds"] == 2 and again["atom_builds"] == built + 513
    assert again["unused_atoms"] == built and again["consumed_atoms"] == 513
