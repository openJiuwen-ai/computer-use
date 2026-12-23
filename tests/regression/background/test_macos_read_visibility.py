# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exact window or node visibility preparation is a private native operation intent."""

import pytest
from computer_use.protocol.execution import decode_begin


def request(*, target=None, prepare=True):
    return {
        "mode": "read",
        "target": target or {
            "session": "s", "instance": "i", "rootWindow": "w", "surface": "r", "node": None, "capture": None,
        },
        "intent": {"kind": "read", "parameters": {"windowVisibility": True} if prepare else {}},
    }


def test_read_visibility_accepts_only_exact_window_scope():
    value = request()
    assert decode_begin(value) == value
    element = request(target={**value["target"], "node": "status"})
    assert decode_begin(element) == element
    for field, invalid in (("capture", "image"), ("rootWindow", None), ("surface", None), ("instance", None)):
        target = {**value["target"], field: invalid}
        with pytest.raises(ValueError):
            decode_begin(request(target=target))
    assert decode_begin(request(prepare=False)) == request(prepare=False)
