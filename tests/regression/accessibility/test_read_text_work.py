# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A long passive string needs only delivered slices and a reachable source."""

import pytest
from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline, SnapshotRenderRequest
from computer_use.interaction.read.presentation.document import DisplayDocument
from manual.observation_work import long_text

from regression.accessibility.test_numbered_analysis import prepare
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_read_work import numbered, traced_capture
from regression.accessibility.test_source_layout import switches
from regression.test_migrated_read_projection import ax_field
from regression.test_migrated_read_provider_facts import value

NEEDLE = "警告😀ID100"


def shared_title(title, targets=("switch", "two")):
    raw = switches(targets=targets)
    raw["nodes"][1]["properties"][1] = ax_field("AXTitle", title)
    return raw


@pytest.mark.parametrize("repeat", [128, 8192])
@pytest.mark.parametrize("shared", [True, False])
def test_one_source_title_can_describe_two_numbered_controls_without_recopying_it(native_read, repeat, shared):
    title = "信用额度😀" * repeat
    targets = ("switch", "two") if shared else ("switch",)
    cap = traced_capture(native_read, shared_title(title, targets))
    assert "switch" in numbered(cap).preview_tokens()
    for offset in (9, 99):
        snap = numbered(cap, offset)
        view, body = prepare(snap)
        assert body.count(title) == 1
        assert "AXShowMenu" in body and "Actions: AXPress" in body
        assert body.count("[x] check box") == 2
        assert title in snap.numbered.element_details(str(offset + 1), [])
        if shared:
            assert body.count(f"Labeled by: {offset + 1}") == 2
            assert f"Labels for: {offset + 2}, {offset + 3}" in body
            plan, = view.handle.presentation_evidence()
            assert sum(row["attribute"] == "titleRef" for row in plan["fields"]) == 2
        else:
            assert "Labeled by:" not in body and f"{offset + 2} [x] check box" in body
    work = cap.read_work()["roots"]["root"]
    assert work["source_edges"] == 3 + len(targets)
    assert work["relation_builds"] == work["layout_builds"] == 1
    assert work["adopted_text_bytes"] == len(title.encode()) * len(targets)
    assert work["composed_text_bytes"] == 0
    assert work["unused_slots"] == work["slot_rebuilds"] == 0


def test_updated_long_label_and_retracted_membership_change_the_visible_relationship(native_read):
    title = "Permissions for this group " * 16
    shared = document(native_read, shared_title(title))
    new = document(native_read, shared_title(title + "revised"))
    single = document(native_read, shared_title(title, ("switch",)))
    assert shared[1].text.count(title) == 1
    assert "revised" in delta(shared, new) and "Labels for: 2, 3" in delta(shared, new)
    assert "Labeled by: 1" in delta(single, shared)
    assert "Labeled by: 1" not in single[1].text and title in delta(shared, single)
    assert "Labeled by: 1" not in document(native_read, shared_title("Sound"))[1].text


def test_a_local_read_keeps_the_full_title_and_wait_literal_when_sharing_is_not_applicable(native_read):
    title = "Example " * 64 + NEEDLE
    cap = traced_capture(native_read, shared_title(title))
    snap = numbered(cap)
    for share in (True, False, True):
        req = SnapshotRenderRequest(snap, compact=True, public_api=True, share_descriptions=share, until_text=NEEDLE)
        view = PrepareSnapshotPipeline().run(req)
        text = DisplayDocument.tree(view).text
        assert view.matches_until_text()
        assert text.count(title) == (1 if share else 3)
        assert text.count("Labeled by:") == (2 if share else 0)


@pytest.mark.parametrize("source", ["partial-text", "partial-relationship", "local-name"])
def test_sharing_cannot_erase_incomplete_provenance_or_a_native_name(native_read, source):
    title = "Permission requested " * 14
    raw = shared_title(title)
    if source == "partial-text":
        raw["nodes"][1]["properties"][1]["read"] = {"complete": False}
    elif source == "local-name":
        raw["nodes"][2]["properties"][1] = ax_field("AXTitle", title)
    else:
        relation = raw["nodes"][1]["properties"][-1]["read"]
        relation["complete"] = False
        changes = {"state": value("partial"), "total": value(3)}
        relation["details"] = [[key, changes.get(key, prior)] for key, prior in relation["details"]]
    snap, doc = document(native_read, raw)
    assert "2 [x] check box" in doc.text and doc.text.count("AXShowMenu") == 1
    if source == "local-name":
        assert doc.text.count(title) == 2 and "3 [x] check box Labeled by: 1" in doc.text
        assert snap.capture.node_view("switch")["name"] == title
    else:
        assert doc.text.count(title) == 3 and "Labeled by:" not in doc.text
        if source == "partial-relationship":
            assert "Label relation: partly outside" in doc.text


@pytest.mark.parametrize("count", [1024, 65_536])
def test_long_text_reuses_source_until_the_requested_excerpt_or_detail(native_read, count):
    cap = traced_capture(native_read, long_text(count, complete=True, middle=NEEDLE))
    snap = numbered(cap)
    assert snap.preview_tokens() == ["root"]
    pipeline = PrepareSnapshotPipeline()

    def excerpt(literal):
        req = SnapshotRenderRequest(snap, trace=True, compact=True, public_api=True, until_text=literal)
        view = pipeline.run(req)
        return view, DisplayDocument.tree(view).text

    original, text = excerpt(None)
    assert "[excerpt: 480/" in text and "captured details: element 0" in text
    assert text.startswith("0 static text Start ") and " end " in text and NEEDLE not in text
    work = cap.read_work()["roots"]["root"]
    assert work["excerpt_source_bytes"] == len(NEEDLE.encode()) + 10 + 8 * count
    assert 0 < work["excerpt_copied_bytes"] <= 480 * 4
    assert work["excerpt_endpoints"] == 4
    found, with_match = excerpt(NEEDLE)
    assert NEEDLE in with_match and found.matches_until_text()
    missing, without_match = excerpt("ID100另一个")
    assert NEEDLE not in without_match and not missing.matches_until_text()
    assert DisplayDocument.tree(original).text == text
    assert NEEDLE in snap.numbered.element_details("0", [])
    assert cap.read_work()["roots"]["root"]["layout_builds"] == 1


def test_uncertain_action_coverage_preserves_the_complete_text(native_read):
    cap = traced_capture(native_read, long_text(1024, middle=NEEDLE))
    snap = numbered(cap)
    view = PrepareSnapshotPipeline().run(SnapshotRenderRequest(snap, compact=True, public_api=True))
    text = DisplayDocument.tree(view).text
    assert NEEDLE in text and "Action list: incomplete" in text
    assert "[excerpt: " not in text
