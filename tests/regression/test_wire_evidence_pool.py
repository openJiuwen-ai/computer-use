# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared evidence has a stable size, separate per-use charges and detached returned values."""

import pytest
from computer_use.protocol.observation.adapters import wire

from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


@pytest.mark.parametrize("properties", [False, True])
def test_repeated_pool_use_sizes_each_entry_once_but_charges_and_detaches_each_copy(monkeypatch, properties):
    raw = observation("windows" if properties else "macos")
    status = {"state": "unsupported", "detail": "Unavailable"}
    raw["metadataValues"] = [provider_value(status)]
    issue = {"reason": "unsupported", "nativeStatus": {"metadataValue": 0}}
    raw["readMetadata"] = [{"complete": False, "issues": [issue]}, {"complete": True}]
    if properties:
        raw["propertyPool"] = [
            property_row("windows.uia", "ItemStatus", None, state="unsupported", read={"metadataRead": 0})
        ]

    decoder = wire.DriverWire(raw)
    measured = []

    def track(value):
        measured.append(repr(value))
        return measured[-1]

    monkeypatch.setattr(wire, "repr", track, raising=False)

    def read():
        if properties:
            return decoder.property({"property": 0}).read
        return decoder.read_info({"metadataRead": 0})

    before = decoder._expansion_remaining
    first = read()
    cost = before - decoder._expansion_remaining
    assert cost > 0
    first["issues"][0]["nativeStatus"]["state"] = "changed"
    decoder._expansion_remaining = 2 * cost
    assert read()["issues"][0]["nativeStatus"]["state"] == "unsupported"
    assert read()["issues"] == [{"reason": "unsupported", "nativeStatus": status}]
    assert decoder._expansion_remaining == 0
    with pytest.raises(ValueError, match="expansion budget"):
        read()
    assert len(measured) <= 1


def test_similar_fields_in_different_slots_keep_their_own_expansion_cost():
    raw = observation("macos")
    raw["readMetadata"] = [
        {"complete": False, "issues": [{"reason": "unknown", "detail": text}]} for text in ("", "a\x00b")
    ]
    decoder = wire.DriverWire(raw)
    for slot in (0, 1, 0, 1):
        before = decoder._expansion_remaining
        read = decoder.read_info({"metadataRead": slot})
        assert before - decoder._expansion_remaining == 4 * len(repr(read))


@pytest.mark.parametrize(
    "invalid",
    [
        {"read": {}, "value": None},
        {"key": ["macos.ax", "AXTitle"], "read": {}},
        {"key": ["macos.ax", "AXTitle"], "value": None, "unknown": {}},
        [("key", ["macos.ax", "AXTitle"]), ("value", None)],
    ],
)
def test_matching_field_count_does_not_excuse_missing_or_unknown_keys(invalid):
    with pytest.raises(ValueError, match="unexpected or missing"):
        wire.record(invalid, {"key", "value"}, {"read"})
    record = {"key": ["macos.ax", "AXTitle"], "value": None, "read": {}}
    assert wire.record(record, {"key", "value"}, {"read"}) is record
