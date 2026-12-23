# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A shorter client message is useful evidence only for the same observed objects."""

import asyncio
import gzip
import hashlib
import json
from copy import deepcopy

import pytest
from manual.observation_replay import replay

from regression.accessibility.test_retained_delivery import companion


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def test_a_shared_property_changes_only_one_recipient_per_probe(native_read):
    from manual.observation_sensitivity import probes, verify

    raw = companion("Angle")
    raw["propertyPool"] = []
    for node in raw["nodes"][1:3]:
        for index, prop in enumerate(node["properties"]):
            if prop["key"][-1] == "Name":
                if not raw["propertyPool"]:
                    raw["propertyPool"].append(prop)
                node["properties"][index] = {"property": 0}
    wire = json.dumps(raw).encode()
    variants = list(probes(wire, {"button", "label"}))
    assert len(variants) == 3
    for _, _, _, _, variant in variants:
        assert variant.count(b"Jk7Z") == 1
    result = verify(wire)
    assert result["checked"] == 5
    assert result["issues"] == []
    assert "Angle" not in str(result) and "Caret" not in str(result)
    assert verify(wire, stride=2)["checked"] == 3
    assert verify(wire, stride=2, start=1)["checked"] == 2


def test_single_slot_audit_handles_empty_values_and_detects_marker_collisions(native_read):
    from manual.observation_sensitivity import verify

    empty = verify(json.dumps(companion("")).encode())
    assert empty["empty"] == 2 and empty["issues"] == []
    with pytest.raises(ValueError, match="marker"):
        verify(json.dumps(companion("Jk7Z")).encode())


def test_enablement_audit_keeps_pooled_neighbours_intact_and_reports_unavailable_inputs(native_read):
    from manual.observation_sensitivity import verify_enablement

    raw = companion("Angle")
    raw["propertyPool"] = []
    for node in raw["nodes"][1:4]:
        for index, prop in enumerate(node["properties"]):
            if prop["key"][-1] == "IsEnabled":
                if not raw["propertyPool"]:
                    raw["propertyPool"].append(prop)
                node["properties"][index] = {"property": 0}
    data = json.dumps(raw).encode()
    report = verify_enablement(data, [0, 1, 3], previous=[data])
    assert report["checked"] == 6 and report["skipped"] == [0]
    assert {r["ref"] for r in report["results"]} == {1, 3}
    for row in report["results"]:
        assert row["bindings"] and row["detail"] and row["body"] and row["delta"] and row["restore"]
        # The provider still returned true on a partial read. The public
        # presentation, checked above, must reflect the loss of certainty.
        assert row["reported"] is {"flip": False, "partial": True, "missing": None}[row["kind"]]
    assert len({r["input"] for r in report["results"]}) == 6
    assert "Angle" not in str(report) and "Caret" not in str(report)
    with pytest.raises(ValueError, match="reference"):
        verify_enablement(data, [999])


@pytest.mark.parametrize("platform", ["android", "ios"])
def test_enablement_audit_distinguishes_an_unchanged_body_from_a_receiver_update(native_read, platform):
    from manual.observation_sensitivity import verify_enablement

    from regression.accessibility.test_mobile_snapshot import mobile, node

    android = platform == "android"
    caption = (
        {"className": "android.widget.TextView", "text": "Help"}
        if android
        else {"elementType": "staticText", "label": "Help"}
    )
    command = "ACTION_CLICK" if android else "More details"
    text = node(platform, "root", {**caption, "isEnabled": True}, edges={"children": []}, actions=[{"name": command}])
    report = verify_enablement(json.dumps(mobile(platform, [text])).encode(), [0])
    (missing,) = [r for r in report["results"] if r["kind"] == "missing"]
    assert not missing["body"] and missing["delta"] and missing["restore"]
    assert missing["notice"] and missing["resumed"]


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_remove_one_command_from_a_shared_record_and_keep_its_other_recipients(native_read, platform):
    from manual.observation_sensitivity import verify_commands

    from regression.accessibility.test_contextual_markers import markers

    raw = markers(platform, interactive=True, disabled=True)
    mac = platform == "macos"
    coverage = {"complete": True, "details": [["total", {"nativeType": "System.Int32", "data": 2}]]}
    if mac:
        raw["metadataValues"] = [{"nativeType": "CFNumber.q", "data": {"integer": "3"}}]
        for node in raw["nodes"][2:]:
            node["properties"][-1]["read"]["details"] = [["total", {"metadataValue": 0}]]
    else:
        prop = raw["nodes"][2]["properties"][-1]
        raw["readMetadata"] = [coverage]
        prop["read"] = {"metadataRead": 0}
        raw["propertyPool"] = [prop]
        for node in raw["nodes"][2:]:
            node["properties"][-1] = {"property": 0}
    data = json.dumps(raw).encode()
    caps = ("nativeActionIntents",)
    report = verify_commands(data, ["invoke", "show_menu"], caps)
    assert report["checked"] == (12 if mac else 6) and not report["skipped"]
    assert "Station" not in str(report) and "AXPress" not in str(report)
    assert {r["ref"] for r in report["results"] if r["disabled"]} == {4}
    assert len({r["input"] for r in report["results"]}) == report["checked"]
    for row in report["results"]:
        assert row["bindings"] and row["paired"] is mac and row["isolated"] and row["detail"]
        if not row["disabled"]:
            assert row["body"] and row["delta"] and row["restore"]
    sample = verify_commands(data, ["invoke"], caps, start=1, stride=2, limit=2)
    assert [(r["ref"], r["kind"]) for r in sample["results"]] == [(3, "invoke"), (5, "invoke")]
    with pytest.raises(ValueError, match="stride"):
        verify_commands(data, ["show_menu"], stride=0)


def test_identical_occurrences_form_one_command_but_a_conflict_cannot_be_guessed(native_read):
    from manual.observation_sensitivity import verify_commands

    from regression.accessibility.test_contextual_markers import markers

    raw = markers(interactive=True)
    for node in raw["nodes"][2:]:
        prop = node["properties"][-1]
        items = prop["value"]["data"]["items"]
        items.insert(0, deepcopy(items[0]))
    items[0]["data"]["fields"].append(["description", {"nativeType": "CFString", "data": "Now press"}])
    report = verify_commands(json.dumps(raw).encode(), ["invoke"], ["nativeActionIntents"])
    assert report["checked"] == 5 and report["skipped"] == [{"ref": 7, "kind": "invoke"}]
    assert all(row["occurrences"] == 2 and row["isolated"] and row["body"] for row in report["results"])


def test_geometry_audit_does_not_displace_content_aliased_through_a_pool():
    from manual.observation_sensitivity import geometry_variant

    raw = companion("DEG")
    props = raw["nodes"][1]["properties"]
    index = next(i for i, p in enumerate(props) if p["key"][-1] == "BoundingRectangle")
    box = props[index]
    raw["metadataValues"] = [box["value"]]
    box["value"] = {"metadataValue": 0}
    raw["propertyPool"] = [box]
    props[index] = {"property": 0}
    props.append({**box, "key": ["content", "Example"]})
    original = deepcopy(raw)
    count, wire = geometry_variant(json.dumps(raw).encode(), 2, -15, -70)
    after = json.loads(wire)
    assert count == 12
    moved = after["nodes"][1]["properties"][index]
    values = {k: v["data"] for k, v in moved["value"]["data"]["fields"]}
    assert values["x"] == 25 and values["y"] == -30
    assert after["metadataValues"] == original["metadataValues"]
    assert after["nodes"][1]["properties"][-1] == original["nodes"][1]["properties"][-1]


@pytest.mark.parametrize("platform", ["windows", "android", "ios"])
def test_geometry_replay_checks_layout_without_emitting_interface_text(native_read, platform):
    from manual.observation_sensitivity import verify_geometry

    from regression.accessibility.test_contextual_mobile import repeated_command

    raw = companion("DEG") if platform == "windows" else repeated_command(platform)
    report = verify_geometry(json.dumps(raw).encode())
    assert report["checked"] == 3 and report["issues"] == []
    assert report["coordinates"] == (12 if platform == "windows" else 28)
    assert "Angle" not in str(report) and "Language" not in str(report)
    for node in raw["nodes"]:
        node["properties"] = []
    with pytest.raises(ValueError, match="coordinate"):
        verify_geometry(json.dumps(raw).encode())


def test_detail_digest_covers_non_printed_and_unobserved_sources(native_read, tmp_path, monkeypatch):
    from manual.observation_context import compare

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
    paths = []
    for step, mode in enumerate(("DEG", "RAD", "RAD")):
        path = tmp_path / f"{step}.json"
        path.write_text(json.dumps(companion(mode)), encoding="utf-8")
        paths.append(path)
    frames = asyncio.run(replay(paths, detail_digests=True))
    regular = asyncio.run(replay(paths))
    assert [{k: v for k, v in frame.items() if k != "detail_sha256"} for frame in frames] == regular
    for frame in frames:
        assert frame["detail_sha256"].keys() == frame["refs"].keys()
        assert len(set(frame["detail_sha256"].values())) == 5
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    data = json.dumps(frames).encode()
    (a / "Private-title.json").write_bytes(data)
    (b / "Private-title.json.gz").write_bytes(gzip.compress(data))
    report = compare(a, b)
    assert report["details"] == report["refs"] == 15 and report["frames"] == 3
    assert report["platforms"]["windows"]["later"] == [sum(len(r["client"]) for r in frames[1:])] * 2
    assert not any(name in json.dumps(report) for name in ("Private-title", "external", "RAD", "DEG"))


def sample(text="Confidential button"):
    return {
        "input": {"platform": "linux", "nodes": 1, "sha256": digest("frame"), "capabilities": ["click"]},
        "engine": digest("extension"),
        "refs": {"0": "private node"},
        "targets": {"prepared": ["0"], "outside_window": [], "unobserved": []},
        "detail_sha256": {"0": digest("secret detail")},
        "observed": [{"index": 0, "sha256": digest(text)}],
        "context": [{"index": 0, "mode": "full", "requires": []}],
        "blocks": [text],
        "full": text,
        "client": text,
        "retained": [text],
    }


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r["input"].update(capabilities=[]),
        lambda r: r["input"].update(sha256=digest("other")),
        lambda r: r["refs"].update({"0": "different"}),
        lambda r: r["targets"].update(prepared=[]),
        lambda r: r["detail_sha256"].update({"0": digest("changed")}),
        lambda r: r.pop("detail_sha256"),
        lambda r: r["observed"][0].update(sha256=digest("other")),
        lambda r: r.update(retained=["other"]),
        lambda r: r["context"][0].update(requires=[[0, 0]]),
    ],
)
def test_unpaired_or_inconsistent_delivery_is_not_a_win(change):
    from manual.observation_context import compare_frames

    original = sample()
    smaller = deepcopy(original)
    change(smaller)
    with pytest.raises(ValueError) as error:
        compare_frames([original], [smaller])
    assert "Confidential" not in str(error.value) and "private" not in str(error.value)


def test_trimming_is_visible_in_the_report_separately_from_body_changes():
    from manual.observation_context import compare_frames

    original = sample()
    after = sample("button")
    after.update(client="trim", retained=["trim"])
    group = compare_frames([original], [after])
    assert group["full"] == [len(original["full"]), 6]
    assert group["first"] == [len(original["client"]), 4]
    assert group["trimmed"] == [0, 1]
    assert group["changed"] == [0]
    assert "Confidential" not in str(group)


def test_unpublished_raw_nodes_do_not_count_as_published_refs():
    from manual.observation_context import compare_frames

    row = sample()
    row["input"]["nodes"] = 5
    group = compare_frames([row], [deepcopy(row)])
    assert group["raw_nodes"] == 5
    assert group["refs"] == group["details"] == 1


@pytest.mark.parametrize("key", ["٠", "00", "-1", "abc"])
def test_noncanonical_refs_are_rejected_even_on_both_sides(key):
    from manual.observation_context import compare_frames

    row = sample()
    row["refs"][key] = row["refs"].pop("0")
    row["detail_sha256"][key] = row["detail_sha256"].pop("0")
    row["targets"]["prepared"] = [key]
    with pytest.raises(ValueError, match="refs"):
        compare_frames([row], [deepcopy(row)])


def test_partial_detail_verification_is_rejected_even_when_paired():
    from manual.observation_context import compare_frames

    first, second = sample(), sample()
    second["retained"] = [first["client"], second["client"]]
    second.pop("detail_sha256")
    with pytest.raises(ValueError, match="detail"):
        compare_frames([first, second], [first, second])
