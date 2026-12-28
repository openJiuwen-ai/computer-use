# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared switches for tree retention and reuse."""

import os


def enabled() -> bool:
    """Whether tree reuse is switched on for this process.

    Reuse is on unless the operator sets ``COMPUTER_USE_TREE_CACHE=0``: an unchanged
    interface must not be captured twice, so the default has to be the cheap path.
    """
    return os.environ.get("COMPUTER_USE_TREE_CACHE", "1") != "0"


def incremental() -> bool:
    """Opt in to merging isolated value changes into immutable window snapshots."""
    return enabled() and os.environ.get("COMPUTER_USE_TREE_INCREMENTAL") == "1"
