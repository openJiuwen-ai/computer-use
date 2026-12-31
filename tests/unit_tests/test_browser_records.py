# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Snapshot contract for read-only DOM records."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from test_browser_paging import _tab

from computer_use.browser.schema import _VALIDATOR
from computer_use.browser.session import _valid_observation
from computer_use_browser import records


def test_records_have_no_action_refs_or_cursor():
    action = {"kind": "snapshot", "domWatch": "records", "afterSnapshotId": "a" * 32}
    assert _VALIDATOR.is_valid(action) and _valid_observation(action)
    for conflict in [{"focusRefs": ["e1"]}, {"mode": "vision"}, {"cursor": "a" * 32}]:
        assert not _VALIDATOR.is_valid(action | conflict)
        assert not _valid_observation(action | conflict)


def test_records_recheck_document(monkeypatch):
    tab, frame = _tab([])
    tab.observation_context = 1
    result = {"value": {"records": [], "patch": False}}
    monkeypatch.setattr(records.changes, "evaluate", AsyncMock(return_value=result))
    tab.frame = AsyncMock(return_value={**frame, "loaderId": "other"})
    with pytest.raises(records.Rejected, match="document_changed"):
        asyncio.run(records.snapshot(tab, frame, None))


def test_record_query_contract():
    query = {
        "table": 0, "where": [{"field": 1, "op": "gte", "value": 2}],
        "sort": {"field": 2, "direction": "desc"}, "select": [0, "status"],
        "aggregate": {"op": "mean", "field": 3}, "limit": 5,
    }
    action = {"kind": "snapshot", "domWatch": "records", "recordQuery": query}
    assert _valid_observation(action) and _VALIDATOR.is_valid(action)
    for invalid in [{"limit": -1}, {"select": [1, 1]}, {"script": "foo"}, {"where": [{"op": "eval"}]}]:
        bad = action | {"recordQuery": invalid}
        assert not _valid_observation(bad) and not _VALIDATOR.is_valid(bad)
    assert not _valid_observation(action | {"domWatch": "start"})
    assert not _VALIDATOR.is_valid(action | {"domWatch": "start"})
