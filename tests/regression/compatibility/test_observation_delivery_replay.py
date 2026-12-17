# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A replay follows the same observation through the worker and the reference client."""

import asyncio
import hashlib
import json

import pytest

from regression.test_migrated_read_provider_facts import PROVIDERS, observation, property_row, value


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("platform", sorted(PROVIDERS))
def test_same_frame_and_mutation_survive_to_client(tmp_path, platform, monkeypatch):
    from manual.observation_replay import replay

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
    raw = observation(platform)
    entries = raw["nodes"][0]["properties"]
    source, _, _, _, name = PROVIDERS[platform]
    files = []
    for number, title in enumerate(("Parcel-100", "Parcel-100", "Parcel-102")):
        entries[1] = property_row(source, name, value(title))
        path = tmp_path / f"{number}.json"
        path.write_text(json.dumps(raw))
        files.append(path)

    first, same, changed = asyncio.run(replay(files))
    assert first["input"]["sha256"] == hashlib.sha256(files[0].read_bytes()).hexdigest()
    assert same["input"]["sha256"] == first["input"]["sha256"]
    assert first["input"]["fields"][name] == {"value": 1}
    assert first["refs"] == same["refs"] == changed["refs"]
    assert "Parcel-100" in first["full"] and "Parcel-102" in changed["full"]
    assert "Parcel-100" in first["client"] and "Parcel-102" in changed["client"]
    assert all(row["client"] == "\n\n".join(row["blocks"]) for row in (first, same, changed))
    assert "Parcel-100" not in same["client"]
    assert changed["retained"][-1] == changed["client"]
    assert len(changed["retained"]) == 3
    assert first["engine"] == changed["engine"]


@pytest.mark.usefixtures("native_read")
def test_replay_timing_is_opt_in_and_preserves_the_worker_and_client_results(tmp_path, monkeypatch):
    from manual.observation_replay import replay

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
    frame = tmp_path / "frame.json"
    frame.write_text(json.dumps(observation("macos")))
    frames = [frame, frame]
    plain = asyncio.run(replay(frames))
    timed = asyncio.run(replay(frames, timings=True))
    for normal, measured in zip(plain, timed, strict=True):
        durations = measured.pop("timings_ns")
        assert normal == measured
        assert durations["history"] >= 0
        worker = durations["worker"]
        assert set(worker) == {"open", "capture", "number", "prepare", "publish", "full_text"}
        assert all(stage["wall"] >= 0 and stage["cpu"] >= 0 for stage in worker.values())
        assert durations["execute"] >= sum(stage["wall"] for stage in worker.values())


def test_native_field_inventory_handles_pool_and_does_not_call_unknown_empty():
    from manual.observation_replay import field_inventory

    raw = {
        "propertyPool": [
            {"key": ["windows.uia", "ItemStatus"], "value": {"data": ""}},
            {"key": ["windows.uia", "ItemStatus"], "state": "not_read"},
        ],
        "nodes": [{"properties": [{"property": 0}, {"property": 1}]}, {"properties": None}],
    }
    assert field_inventory(raw) == {"ItemStatus": {"empty": 1, "not_read": 1}}


def test_numeric_property_ids_do_not_collide_with_named_fields_in_a_json_report():
    from manual.observation_replay import field_inventory

    raw = observation("windows")
    raw["nodes"][0]["properties"].extend([
        property_row("windows.uia", 30005, value("A")),
        property_row("windows.uia", "30005", value("")),
    ])
    fields = json.loads(json.dumps(field_inventory(raw)))
    assert fields["windows.uia[30005]"] == {"value": 1}
    assert fields["30005"] == {"empty": 1}


def test_replay_counts_pooled_empty_strings_like_inline_values():
    from manual.observation_replay import field_inventory

    raw = {
        "metadataValues": [{"nativeType": "BSTR", "data": ""}, {"nativeType": "BSTR", "data": "Pending"}],
        "propertyPool": [{"key": ["windows.uia", "ItemStatus"], "value": {"metadataValue": 0}}],
        "nodes": [
            {"properties": [{"property": 0}, {"key": ["windows.uia", "ItemStatus"], "value": {"metadataValue": 1}}]}
        ],
    }
    assert field_inventory(raw) == {"ItemStatus": {"empty": 1, "value": 1}}


def test_capture_scope_resolves_pooled_surface_or_uses_session_roots():
    from manual.observation_replay import window_scope

    first = observation("macos")
    before = window_scope(first)
    first["metadataValues"] = [first["read"]["details"][-1][1]]
    first["read"]["details"][-1][1] = {"metadataValue": 0}
    assert window_scope(first) == before
    first["read"]["details"].pop()
    missing = window_scope(first)
    assert missing != before
    first["roots"] = ["unrelated"]
    assert window_scope(first) != missing


@pytest.mark.usefixtures("native_read")
def test_optional_trace_belongs_to_the_delivered_frame(tmp_path, monkeypatch):
    from manual.observation_replay import replay

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
    raw = observation("windows")
    path = tmp_path / "source.json"
    path.write_text(json.dumps(raw))
    original, detailed = (asyncio.run(replay([path], facts=on))[0] for on in (False, True))
    evidence = detailed.pop("facts")
    assert "facts" not in original
    assert evidence["nodes"][0]["ref"] == next(iter(original["refs"]))
    for key in ("engine", "refs", "input", "full", "blocks", "client", "retained"):
        assert detailed[key] == original[key]


@pytest.mark.usefixtures("native_read")
def test_replay_uses_the_recorded_driver_capabilities_for_default_actions(tmp_path, monkeypatch):
    from manual.observation_replay import replay

    from regression.test_migrated_read_projection import keypad_observation
    from regression.test_migrated_read_provider_facts import provider_value

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
    raw = keypad_observation({})
    for item in raw["nodes"]:
        if item["id"].isdigit():
            item["properties"].extend([
                property_row("windows.uia", "IsEnabled", provider_value(True)),
                property_row("toolkit", "actions", provider_value([{"name": "Invoke.Invoke"}]), read={"complete": True}),
            ])
    path = tmp_path / "buttons.json"
    path.write_text(json.dumps(raw))
    baseline, = asyncio.run(replay([path]))
    features = ["nativeKeyboardIntents", "nativeActionIntents", "nativeKeyboardIntents"]
    capable, = asyncio.run(replay([path], capabilities=features))
    assert capable["input"]["capabilities"] == sorted(set(features))
    assert baseline["input"]["sha256"] == capable["input"]["sha256"]
    assert baseline["refs"] == capable["refs"]
    assert "Invoke.Invoke" in baseline["client"]
    assert "Invoke.Invoke" not in capable["client"] and "Key-4" in capable["client"]


@pytest.mark.usefixtures("native_read")
def test_replay_numbers_visible_controls_before_unread_sources_in_sdk_order(tmp_path, monkeypatch):
    from manual.observation_replay import replay

    from regression.test_migrated_read_projection import macos_node

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
    raw = observation("macos")
    first, second = (
        macos_node(token, "AXButton", "Activate", children=[], action="AXPress") for token in ("first", "second")
    )
    unread = dict(first, id="unread", properties=None, read={"issues": [{"reason": "not_read"}]})
    root = macos_node("root", "AXWindow", "Inbox", children=["first", "second"])
    frames = []
    for order in ([root, unread, second, first], [root, first, second, unread]):
        path = tmp_path / f"{len(frames)}.json"
        path.write_text(json.dumps(dict(raw, nodes=order)))
        frames.append(path)

    initial, same = asyncio.run(replay(frames, facts=True))
    assert initial["refs"] == same["refs"] == {"0": "root", "1": "first", "2": "second", "3": "unread"}
    assert initial["targets"]["prepared"] == ["0", "1", "2"]
    assert initial["targets"]["unobserved"] == ["3"]
    assert initial["facts"]["nodes"][1]["details_element"] == 3
    assert "Tree: unchanged" in same["client"]


@pytest.mark.usefixtures("native_read")
def test_replay_publishes_current_public_cursor_even_for_unchanged_tree(tmp_path, monkeypatch):
    from manual.observation_replay import replay

    from regression.compatibility.test_sparse_relation_pages import page

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path / "logs"))
    frames = []
    for index in range(2):
        path = tmp_path / f"{index}.json"
        path.write_text(json.dumps(page(["first", "third"], cursor=f"native-{index}")))
        frames.append(path)
    first, renewed = asyncio.run(replay(frames, capabilities=["nativeRelationPages"]))
    assert 'app.element(0).read(cursor="p1")' in first["client"]
    assert 'app.element(0).read(cursor="p2")' in renewed["client"]
    assert "p1" not in renewed["client"] and "native-" not in renewed["client"]
    assert "Tree: unchanged" in renewed["client"]
