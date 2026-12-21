# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Count real read stages on one capture without reading extra text or issuing input."""

import gzip
import hashlib
import json
from copy import deepcopy

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from manual import observation_work
from manual.observation_work import cancellation_probe, table

from regression.test_migrated_read_projection import ax_field, macos_node
from regression.test_migrated_read_provider_facts import observation


def traced_capture(engine, raw, *, trace=True):
    wire = json.dumps(raw).encode()
    return engine.open_read_frame("json", wire, len(wire), trace=trace).capture("window", [])


def numbered(capture, offset=0):
    aliases = {token: str(i + offset) for i, token in enumerate(capture.source_tokens)}
    return NativeSnapshot.number(capture, aliases)


def test_series_rejects_swapped_frames_and_emits_only_aggregate_read_evidence(native_read, tmp_path):
    data = json.dumps(table(4)).encode()
    (tmp_path / "sample.json.gz").write_bytes(gzip.compress(data))
    entry = {"id": "case-a", "path": "sample.json.gz", "sha256": hashlib.sha256(data).hexdigest(), "capabilities": []}
    manifest = tmp_path / "cases.json"
    manifest.write_text(json.dumps([entry]), encoding="utf-8")
    samples = observation_work.series_inputs(manifest)
    assert len(samples) == 11
    report = observation_work.measure_series({"case-a": samples["case-a"]}, 2)
    sample = report["samples"]["case-a"]
    assert sample["input_sha256"] == entry["sha256"]
    assert sample["references"] == 21 and len(sample["refs_sha256"]) == len(sample["output_sha256"]) == 64
    assert len(sample["wall_cpu_ns"]) == 2 and "total" in sample["cold_wall_cpu_ns"]
    assert "Ledger" not in repr(report) and "sample.json" not in repr(report)
    manifest.write_text(json.dumps([entry, entry]), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        observation_work.series_inputs(manifest)
    (tmp_path / "sample.json.gz").write_bytes(json.dumps(table(5)).encode())
    with pytest.raises(ValueError, match="digest"):
        observation_work.series_inputs(manifest)


def test_comparing_series_distinguishes_output_differences_from_incompatible_inputs(native_read):
    from manual.observation_compare import compare

    wire = json.dumps(table(4)).encode()
    base = observation_work.measure_series({"case-a": (wire, "macos", [])}, 2)
    after = deepcopy(base)
    summary = compare([base], [after])
    assert summary["external"]["warm"]["all"]["n"] == 2
    assert summary["external"]["warm"]["all"]["cpu_delta_ci_ms"] == [0, 0]
    sample = after["samples"]["case-a"]
    sample["output_sha256"] = "0" * 64
    assert compare([base], [after])["changed_output"] == ["case-a"]
    sample["refs_sha256"] = "1" * 64
    assert compare([base], [after])["changed_refs"] == ["case-a"]
    sample["capabilities_sha256"] = "2" * 64
    with pytest.raises(ValueError, match="input"):
        compare([base], [after])


def test_interrupted_stages_can_be_retried_without_changing_the_wide_table(native_read):
    work = cancellation_probe(native_read, json.dumps(table(32)).encode(), [])
    assert set(work) == {"preview", "prepare", "render", "comparison"}
    assert all(1 <= step["stop_at"] <= step["polls"] for step in work.values())
    assert "Ledger" not in repr(work)


@pytest.mark.parametrize("trace", [False, True])
def test_work_is_capture_local_opt_in_and_does_not_force_a_render(native_read, trace):
    raw = observation("macos")
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Private title", children=["button"]),
        macos_node("button", "AXButton", "Publish", children=[], action="AXPress"),
    ]
    capture = traced_capture(native_read, raw, trace=trace)
    initial = capture.read_work()
    snapshot = numbered(capture)
    prepared = prepare_snapshot(snapshot, public_api=True)
    before = capture.read_work()
    assert "Publish" in DisplayDocument.tree(prepared).text
    report = capture.read_work()
    if not trace:
        assert initial is before is report is None
        return
    assert initial["observed_nodes"] == 2 and not initial["roots"]
    assert report["semantic_builds"] == 1
    assert report["native_relation_builds"] == 1
    counts = report["roots"]["root"]
    assert counts["relation_builds"] == counts["layout_builds"] == 1
    assert counts["layout_inputs"] == 2
    assert counts["atoms_before_layout"] == 0
    assert counts["atom_builds"] == 2
    unrendered = before["roots"]["root"]
    assert unrendered["unused_atoms"] == unrendered["unused_slots"] == 2
    assert counts["unused_atoms"] == counts["unused_slots"] == 0
    instances = capture.read_work(details=True)["instances"]
    assert len(instances) == 4 and all(row["consumed"] for row in instances)
    assert {row["owner"] for row in instances} == {0, 1}
    assert {row["slot"] for row in instances} == {None, "name"}
    assert "Private title" not in repr(instances)
    assert counts["slot_builds"] == 2
    assert "Private title" not in json.dumps(report)
    assert capture.read_work() == report
    assert before["roots"]["root"]["relation_builds"] == 1
    assert traced_capture(native_read, raw).read_work() == initial


@pytest.mark.parametrize("distinct", [False, True])
def test_qualified_deferred_urls_need_no_throwaway_text_slots(native_read, distinct):
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "Bookmarks", children=["a", "b"])]
    for name in "ab":
        link = macos_node(name, "AXLink", "Open", children=[], action="AXPress")
        link["properties"].append(ax_field("AXURL", "https://example.test/" + (name if distinct else "both")))
        raw["nodes"].append(link)
    capture = traced_capture(native_read, raw)
    snap = numbered(capture)
    rendered = DisplayDocument.tree(prepare_snapshot(snap, public_api=True, trace=True))
    assert rendered.text.count("URL: https://example.test/") == (2 if distinct else 0)
    for name in "ab":
        actual = snap.numbered.element_details(snap.aliases[name], [])
        assert "https://example.test/" + (name if distinct else "both") in actual
    work = capture.read_work(details=True)
    assert sum(item["slot"] == "url" for item in work["instances"]) == (2 if distinct else 0)
    assert work["roots"]["root"]["unused_slots"] == 0


def test_number_changes_do_not_reparse_source_edges(native_read):
    raw = observation("macos")
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Sheet", children=["button"]),
        macos_node("button", "AXButton", "9", children=[], action="AXPress"),
    ]
    capture = traced_capture(native_read, raw)
    for offset in (8, 9, 99):
        snapshot = numbered(capture, offset)
        prepared = prepare_snapshot(snapshot, public_api=True)
        assert f"{offset + 1} button 9" in DisplayDocument.tree(prepared).text
    assert capture.read_work()["native_relation_builds"] == 1
