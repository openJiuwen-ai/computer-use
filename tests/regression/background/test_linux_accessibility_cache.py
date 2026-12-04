# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def access(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "os_adapter/linux/src"))
    from computer_use_linux.objects.native_accessibility import NativeAccessibility

    adapter = NativeAccessibility.__new__(NativeAccessibility)
    adapter._state = "ready"
    adapter.ctx = None
    adapter.dead = {}
    adapter.native_key = id
    adapter.glib = SimpleNamespace(Error=RuntimeError)
    return adapter


def test_live_reads_again_without_changing_application_cache_policy(access):
    first, second = (SimpleNamespace(contains=lambda _: False) for _ in range(2))
    legacy = SimpleNamespace(
        get_state_set=Mock(side_effect=[first, second]), get_role=Mock(return_value="entry"), set_cache_mask=Mock()
    )
    access._a = SimpleNamespace(
        Accessible=legacy,
        Cache=SimpleNamespace(NONE=0),
        StateType=SimpleNamespace(DEFUNCT="defunct"),
        Role=SimpleNamespace(INVALID="invalid"),
    )
    field = object()
    assert access.live(field) is first
    assert access.live(field) is second
    legacy.set_cache_mask.assert_not_called()
    assert legacy.get_state_set.call_count == 2


def test_refresh_invalidates_only_the_requested_object_when_supported(access):
    api = SimpleNamespace(clear_cache_single=Mock(), clear_cache=Mock(), set_cache_mask=Mock())
    access._a = SimpleNamespace(Accessible=api)
    field = object()
    access.refresh(field)
    api.clear_cache_single.assert_called_once_with(field)
    api.clear_cache.assert_not_called()
    api.set_cache_mask.assert_not_called()
