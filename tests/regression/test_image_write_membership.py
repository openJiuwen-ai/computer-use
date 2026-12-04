# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Capture identity is stable across current modal state and unrelated windows."""

from types import SimpleNamespace

import pytest
from computer_use.interaction.write.ui.membership import capture_membership
from computer_use.native.contracts import Knowledge

ROOT = ("root", "surface", None, "none", False)
CHILD = ("child", "child-surface", "root", "known", False)


def membership(before, after, target):
    image = SimpleNamespace(membership=before, identities=())
    members = {
        key: {"window": key, "surface": surface, "parent": parent, "parentState": state, "modal": modal}
        for key, surface, parent, state, modal in after
    }
    ui = SimpleNamespace(_instance=SimpleNamespace(members=members), _anchor=None)
    return capture_membership(image, ui, target)


def test_nonmodal_scrollbar_window_does_not_expire_original_window_pixels():
    assert membership((ROOT,), (CHILD, ROOT), "root") is Knowledge.YES
    grandchild = ("grandchild", "nested-surface", "child", "known", False)
    assert membership((ROOT,), (grandchild, CHILD, ROOT), "root") is Knowledge.YES


@pytest.mark.parametrize(
    "child",
    [
        (*CHILD[:4], True),
        (*CHILD[:4], None),
        ("child", "child-surface", "root", "unknown", False),
        ("child", "child-surface", "other", "known", False),
    ],
)
def test_new_modal_or_unconfirmed_surfaces_leave_input_readiness_to_native(child):
    assert membership((ROOT,), (ROOT, child), "root") is Knowledge.YES


@pytest.mark.parametrize("surface", ["other-surface", "replacement-surface"])
def test_independent_nonmodal_peer_does_not_change_captured_target(surface):
    peer = ("other", "other-surface", None, "none", False)
    fresh_peer = ("other", surface, None, "none", False)
    child = ("other-child", "other-child-surface", "other", "known", False)
    assert membership((ROOT,), (ROOT, fresh_peer, child), "root") is Knowledge.YES
    assert membership((ROOT, peer), (ROOT, fresh_peer, child), "root") is Knowledge.YES
    if surface != peer[1]:
        assert membership((ROOT, peer), (ROOT, fresh_peer), "other") is Knowledge.NO


@pytest.mark.parametrize("modal", [True, None])
def test_new_independent_modal_or_unknown_modality_does_not_change_capture_identity(modal):
    peer = ("other", "other-surface", None, "none", modal)
    assert membership((ROOT,), (ROOT, peer), "root") is Knowledge.YES


def test_unknown_parent_peer_does_not_change_original_target_binding():
    peer = ("other", "other-surface", None, "unknown", False)
    assert membership((ROOT,), (ROOT, peer), "root") is Knowledge.YES


def test_later_observation_of_original_parent_does_not_replace_the_child_binding():
    child = ("child", "child-surface", "root", "known", False)
    assert membership((child,), (child, ROOT), "child") is Knowledge.YES


@pytest.mark.parametrize(
    "current",
    [
        (),
        (("root", "replacement", *ROOT[2:]),),
        (("root", "surface", "new-parent", "known", False),),
    ],
)
def test_original_identity_and_parent_binding_cannot_change(current):
    assert membership((ROOT,), current, "root") is Knowledge.NO


def test_missing_parent_evidence_leaves_original_binding_unconfirmed():
    unknown = ("root", "surface", None, "unknown", False)
    assert membership((ROOT,), (unknown,), "root") is Knowledge.UNKNOWN


def test_unknown_nonmodal_evidence_can_be_refined_and_composite_targets_stay_fixed():
    assert membership(((*ROOT[:4], None),), (ROOT,), "root") is Knowledge.YES
    sibling = ("other", "other-surface", None, "none", False)
    assert membership((ROOT, sibling), (ROOT, sibling), "root") is Knowledge.YES
    assert membership((ROOT, sibling), (ROOT, sibling, CHILD), "root") is Knowledge.YES
    for modal in (True, None):
        assert membership((ROOT, sibling), (ROOT, sibling, (*CHILD[:4], modal)), "root") is Knowledge.YES


@pytest.mark.parametrize("modal", [True, False, None])
def test_modal_state_of_addressed_member_or_ancestor_is_not_capture_identity(modal):
    assert membership((ROOT,), ((*ROOT[:4], modal),), "root") is Knowledge.YES
    assert membership((ROOT, CHILD), ((*ROOT[:4], modal), (*CHILD[:4], modal)), "child") is Knowledge.YES


@pytest.mark.parametrize(
    "current",
    [
        (CHILD,),
        (("root", "replacement", *ROOT[2:]), CHILD),
        (("root", "surface", "new-parent", "known", False), CHILD),
    ],
)
def test_captured_ancestor_remains_part_of_addressed_child_binding(current):
    assert membership((ROOT, CHILD), current, "child") is Knowledge.NO


def test_unknown_target_and_captured_parent_cycle_cannot_resolve_an_original_binding():
    assert membership((ROOT,), (ROOT,), "uncaptured") is Knowledge.NO
    root_cycle = ("root", "surface", "child", "known", False)
    assert membership((root_cycle, CHILD), (root_cycle, CHILD), "child") is Knowledge.NO
