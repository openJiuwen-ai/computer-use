# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest
from computer_use.protocol.directory import decode_directory


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"windowLayoutToken": "incarnation:3"}, "incarnation:3"),
        ({"windowLayoutToken": "other:3"}, None),
        ({"windowLayoutToken": "incarnation:6"}, None),
        ({"windowLayoutToken": "incarnation:0"}, None),
        ({"windowLayoutToken": "incarnation:-1"}, None),
        ({"windowLayoutToken": ["incarnation:3"]}, None),
        ({"windowLayoutToken": None}, None),
        ({}, None),
    ],
)
def test_directory_keeps_only_exact_window_layout_evidence(fields, expected):
    surface = {
        "window": "window",
        "instance": "instance",
        "surface": "surface",
        "node": "root",
        "title": "Document",
        "kind": "window",
        "parent": None,
        "parentState": "none",
        "modal": False,
        "nativeWindow": True,
        "accessibility": True,
    }
    stamp = {
        "session": "session",
        "application": "application",
        "incarnation": "incarnation",
        "token": "incarnation:5",
    }
    directory = {
        "kind": "surfaces",
        "session": "session",
        "platform": "macos",
        "application": "application",
        "appChange": stamp,
        "observed": {"id": "sample", "startedAt": 1, "completedAt": 2},
        "stopReasons": [],
        "rootDiscoveryComplete": True,
        "provider": {"status": "ready", "attribute": None, "writeStatus": None},
        "surfaces": [{**surface, **fields}],
    }
    decoded = decode_directory(directory)

    assert decoded["appChange"] == stamp
    assert decoded["surfaces"] == [surface if expected is None else {**surface, "windowLayoutToken": expected}]
    del directory["appChange"]
    assert decode_directory(directory)["surfaces"] == [surface]
