# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""WeakIdentityMap exposes its live values so callers never reach into ``_items``."""

import gc
import inspect

from computer_use.identity import WeakIdentityMap
from computer_use.session.bindings import SessionBindings


class _Key:
    pass


def test_values_returns_only_values_of_live_keys():
    store = WeakIdentityMap()
    alive, dead = _Key(), _Key()
    store.set(alive, "alive")
    store.set(dead, "dead")
    del dead
    gc.collect()

    assert store.values() == ["alive"]


def test_bound_running_reads_states_through_the_public_interface():
    assert "_items" not in inspect.getsource(SessionBindings.bound_running)
