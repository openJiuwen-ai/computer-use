# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""New owned Windows dialogs need a query root for the next App.element call."""

import pytest
from compat_application_fixtures import directory, surface
from computer_use.interaction.read.views.collection import CollectionPlan
from computer_use.interaction.read.views.related import RelatedRead
from computer_use.native.contracts import Binding
from computer_use.session.interfaces import WindowIdentity


def test_popup_recovers_missing_tree_once_after_isolated_worker_replaces_its_root():
    form = surface("form")
    popup = surface("menu", parent="form")
    key = WindowIdentity.of(popup)
    related = RelatedRead(
        Binding("session", form["instance"], "form", form["surface"], "item"),
        (WindowIdentity.of(form),),
    )
    plan = CollectionPlan("form", "both", related)

    def update(node):
        facts = dict(directory(form, {**popup, "node": node}, focus=None), platform="windows")
        plan.update(facts, {item["window"]: item for item in facts["surfaces"]})

    update("old")
    while plan.next() is not None:
        pass
    plan.captured_components[key] = frozenset({"image"})
    update("old")
    assert plan.next() is None
    update("fresh")
    assert plan.next() == (key, "tree", False)
    update("replaced-again")
    assert plan.next() is None


@pytest.mark.parametrize("has_initial_root", [False, True])
def test_only_the_new_owned_popup_adds_tree_work_to_visual_feedback(has_initial_root):
    original, independent = surface("form"), surface("other")
    known = surface("tool", parent="form")
    child = surface("save", parent="form", accessible=has_initial_root)
    unrelated = surface("independent", parent="other")
    related = RelatedRead(
        Binding("session", original["instance"], "form", original["surface"], "menu-entry"),
        tuple(map(WindowIdentity.of, [original, independent, known])),
    )
    plan = CollectionPlan("form", "image", related)

    def update(dialog):
        facts = dict(directory(original, independent, known, dialog, unrelated, focus=None), platform="windows")
        plan.update(facts, {item["window"]: item for item in facts["surfaces"]})

    update(child)
    key = WindowIdentity.of(child)
    if not has_initial_root:
        assert plan.requested[key] == {"image"}
        while plan.next() is not None:
            pass
        update(surface("save", parent="form"))
        assert plan.next() == (key, "tree", False)
    assert plan.requested[key] == {"image", "tree"}
    for other in (original, known, unrelated):
        assert plan.requested[WindowIdentity.of(other)] == {"image"}


def test_reused_window_slot_is_not_the_original_parent():
    original = surface("form")
    replacement, child = surface("form", scope="new"), surface("save", parent="form")
    related = RelatedRead(
        Binding("session", original["instance"], "form", original["surface"], "menu-entry"),
        (WindowIdentity.of(original),),
    )
    plan = CollectionPlan("form", "image", related)
    facts = dict(directory(replacement, child, focus=None), platform="windows")
    plan.update(facts, {item["window"]: item for item in facts["surfaces"]})
    assert all(components == {"image"} for components in plan.requested.values())
