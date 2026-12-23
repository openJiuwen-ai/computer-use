# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pair work is measured separately from candidate generation and printed output."""

import pytest
from manual.observation_work import cards, flat_rows, rows

from regression.accessibility.test_source_layout import trace_root


@pytest.mark.parametrize("count", [16, 128])
def test_record_run_visits_each_card_once_and_checks_one_parent_inventory(native_read, count):
    snapshot, doc, root = trace_root(native_read, cards(count))
    (collection,) = [row for row in root["layout"] if row["layout"] == "record-blocks"]
    assert len(collection["children"]) == count
    for i in (0, count // 2, count - 1):
        assert f'Order {i},' in doc.text and f"Summary {i} " in doc.text
        assert f'{snapshot.aliases[f"b-{i}"]} button Open, Actions: AXPress' in doc.text
    counts = snapshot.capture.read_work()["roots"]["root"]
    assert counts["record_parent_members"] == count
    assert counts["record_region_visits"] == 3 * count


@pytest.mark.parametrize("count", [16, 128])
def test_sibling_rows_do_not_rescan_the_entire_window_for_document_headers(native_read, count):
    snapshot, doc, root = trace_root(native_read, rows(count))
    counts = snapshot.capture.read_work()["roots"]["root"]
    observed = len(root["sources"])
    assert observed == 4 * count + 1
    for i in (0, count // 2, count - 1):
        assert f"Order {i}" in doc.text and f"Value {i}" in doc.text
        assert snapshot.aliases[f"{i}-open"] in doc.parts[0].prepared.refs
    # At most two source visits and one lookup for each containment edge.
    assert counts["document_flow_visits"] <= 3 * observed


@pytest.mark.parametrize("count", [128, 256])
@pytest.mark.parametrize("coincident", [False, True])
def test_sparse_bands_and_exact_ties_keep_every_native_receiver(native_read, count, coincident):
    snapshot, doc, root = trace_root(native_read, flat_rows(count, coincident=coincident))
    counts = snapshot.capture.read_work()["roots"]["root"]
    assert len(root["sources"]) == 3 * count + 1
    for i in (0, count // 2, count - 1):
        assert f'{snapshot.aliases[f"open-{i}"]} button Open {i}' in doc.text
        assert f"title-{i}" in doc.text and f"status-{i}" in doc.text
    # Only the inner caption intersects a button's potential bounds. The
    # outer label is too far even for the most permissive side relation.
    assert counts["label_pair_checks"] == (1 if coincident else count)
    assert counts["label_candidates"] == counts["label_pair_checks"]
    assert counts["label_max_bucket"] == (count if coincident else 1)
    assert counts["label_deferred"] == 0
    assert counts["member_parent_edits"] == int(not coincident)
    assert counts["member_index_builds"] <= 2
    assert counts["member_links"] <= 2 * (4 * count + 1)
    assert counts["group_members"] == len(root["sources"])
    assert counts["group_recovery_sources"] <= 3 * len(root["sources"])
    assert counts["choice_visits"] <= 2 * counts["choice_candidates"]
    assert doc.text.count("Label [") == (0 if coincident else count)
    if not coincident:
        for i in (0, count // 2, count - 1):
            assert f'Label [{snapshot.aliases[f"status-{i}"]} static text Value: status-{i}]' in doc.text
