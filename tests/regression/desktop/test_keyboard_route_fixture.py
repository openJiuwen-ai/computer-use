# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from pathlib import Path
from runpy import run_path

import pytest


@pytest.fixture
def samples(monkeypatch):
    manual = Path(__file__).resolve().parents[2] / "manual"
    monkeypatch.syspath_prepend(str(manual))
    verdict = run_path(str(manual / "macos_keyboard_route.py"))["verdict"]
    phases = ["before", "during", "after"]
    edits = [
        {"phase": phase, "downNs": start, "editNs": start + 1, "front": True, "responder": True, "key": True}
        for phase, start in zip(phases, (10, 45, 90), strict=True)
    ]
    original = {"edits": edits, "received": phases, "foregroundLost": False}
    target = {"received": [], "front": False, "downs": [0, 1], "selections": [0, 1], "sampleNs": 93}
    clicks = [{"startNs": 20, "endNs": 30}, {"startNs": 40, "endNs": 50}]
    return verdict, original, target, clicks


def test_keyboard_marker_must_arrive_and_edit_within_one_public_call(samples):
    verify, original, target, clicks = samples
    assert verify(original, target, clicks, 80) == "verified"
    original["edits"][1].update(downNs=29, editNs=42)
    assert verify(original, target, clicks, 80) == "markerOutsideClick"
    original["edits"][1].update(downNs=34, editNs=35)
    assert verify(original, target, clicks, 80) == "markerOutsideClick"


def test_foreground_sampling_and_misdelivery_are_independent_of_matched_text(samples):
    verify, original, target, clicks = samples
    assert verify({**original, "edits": []}, target, clicks, 80) == "missingOrDuplicateEdit"
    assert verify(original, {**target, "received": ["during"]}, clicks, 80) == "interference"
    assert verify({**original, "foregroundLost": True}, target, clicks, 80) == "interference"
    assert verify({**original, "received": ["during"]}, target, clicks, 80) == "missingOrDuplicateKey"
    assert verify(original, {**target, "selections": [0, 0, 1]}, clicks, 80) == "backgroundEffectMismatch"
    assert verify(original, {**target, "sampleNs": 84}, clicks, 80) == "incompleteCoverage"
    assert verify(original, target, clicks, 95) == "incompleteCoverage"
    original["edits"][1]["responder"] = False
    assert verify(original, target, clicks, 80) == "editorIdentityChanged"


def test_concurrent_typing_checks_both_editors_and_the_exact_overlap(samples):
    verify, original, target, calls = samples
    target.update(typedCount=16, onlySdkText=True, sdkKeyDowns=16)
    calls = [dict(call, length=8) for call in calls]
    assert verify(original, target, calls, 80, typing=True) == "verified"
    assert verify(dict(original, sdkKeyDowns=1), target, calls, 80, typing=True) == "interference"
    for mismatch in [{"typedCount": 8}, {"typedCount": 17}, {"onlySdkText": False}]:
        assert verify(original, target | mismatch, calls, 80, typing=True) == "backgroundEffectMismatch"
    original["edits"][1].update(downNs=35, editNs=36)
    assert verify(original, target, calls, 80, typing=True) == "markerOutsideClick"
