# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A merged tree and a supplemental image retain separate coordinate authority."""

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from computer_use.client.images import image_label
from computer_use.interaction.read.acquisition.images.composite.pipeline import InterfaceImagePipeline
from computer_use.interaction.read.views.collection import CollectionPlan
from computer_use.interaction.read.views.window_parts import WindowPart, merge_member_capture
from computer_use.interaction.read.views.window_reader import WindowReader
from computer_use.native.lifecycle import OperationLease
from computer_use.native.scopes import window_binding
from computer_use.session.interfaces import WindowIdentity

from regression.test_compat_d34_read_contracts import directory, setup, window
from regression.test_compat_dynamic_observation import parent_result, pixels, tree

pytestmark = pytest.mark.usefixtures("native_read")


def fixed_image(controller, app, item, target, image):
    operation = OperationLease("fixed", window_binding(target), lambda: 1000)
    controller.reader.images.collect = AsyncMock(return_value=image)
    part = asyncio.run(WindowReader(controller).member(app, item, "image", read=operation))
    controller.reader.images.collect.assert_awaited_once_with(operation)
    return part


@pytest.mark.parametrize("later", [
    "fresh", "partial", "replaced", "ended", "reparented", "unknown_parent", "wrong_application", "later_tree",
])
def test_supplemental_pixels_need_their_own_member_evidence(later):
    owner, item = window("Owner"), window("Editor")
    source = directory(item, owner, reasons=("unrelated child",))
    controller, app, state = setup(source)
    observed = parent_result(state, item, source, source)
    image = pixels(state, item)
    first = WindowPart(observed.target, observed.tree, source=observed)
    supplement = fixed_image(controller, app, item, observed.target, image)
    part = merge_member_capture([first], supplement, recollecting=False, upgraded_tree=False)
    if later == "later_tree":
        newer = WindowPart(observed.target, tree(item, "Newer"))
        part = merge_member_capture([part], newer, recollecting=False, upgraded_tree=False)
    current = dict(item)
    if later == "replaced":
        current["surface"] = "another"
    if later == "reparented":
        current.update(parent="Owner", parentState="known")
    if later == "unknown_parent":
        current.update(parentState="unknown")
    final = directory(
        current, owner, reasons=("other child",) if later == "partial" else (),
        ended=(item,) if later == "ended" else (),
    )
    final["observed"] = {"id": "new", "startedAt": 3, "completedAt": 4}
    if later == "wrong_application":
        final["application"] = "different"
    controller, app, _ = setup(final)
    canvas, _ = InterfaceImagePipeline(controller).run(app, [part])

    mapped = later in ("fresh", "partial", "later_tree")
    assert canvas.png is image.image
    if later != "later_tree":
        assert part.tree is observed.tree and part.source is observed
    assert ("Image point for window=" in image_label(canvas.png)) is mapped
    if mapped:
        assert canvas.for_window("Editor").hit((5, 5))[0].image.target == image.target
    else:
        assert canvas.for_window("Editor") is None


@pytest.mark.parametrize(("confirmed", "reparented", "reused"), [
    (False, False, False), (True, False, False), (True, True, False), (True, True, True),
])
def test_later_tree_cannot_reclassify_retained_window_pixels(confirmed, reparented, reused):
    item = window("Editor")
    before = directory(item)
    controller, app, state = setup(before)
    image = pixels(state, item)
    observed = replace(parent_result(state, item, before, before), image=image, scope_confirmed=confirmed)
    first = WindowPart(observed.target, observed.tree, image, source=observed, image_directory=before)
    newer = WindowPart(observed.target, tree(item, "Newer"))
    if reparented:
        moved = directory(window("Editor", parent="Owner"), window("Owner"))
        controller, app, _ = setup(moved)
        if reused:
            newer.image, newer.image_directory = image, moved
    merged = merge_member_capture([first], newer, recollecting=False, upgraded_tree=False)
    canvas, _ = InterfaceImagePipeline(controller).run(app, [merged])

    assert merged.tree is newer.tree and canvas.png is image.image
    assert ("Image point for window=" in image_label(canvas.png)) is (confirmed and not reparented)


@pytest.mark.parametrize("old_confirmed", [False, True])
@pytest.mark.parametrize("case", [
    "fixed", "changed", "wrong", "unknown_parent", "missing_capture", "reused", "unverified", "no_directory",
])
def test_fixed_frame_is_independent_of_prior_tree_confirmation(old_confirmed, case):
    item = window("Editor")
    if case == "unknown_parent":
        item.update(parentState="unknown")
    before = directory(item, reasons=("other child",))
    controller, app, state = setup(before)
    observed = replace(parent_result(state, item, before, before), scope_confirmed=old_confirmed)
    image = pixels(state, item)
    if case == "changed":
        image = replace(image, scope_changed=True)
    if case == "wrong":
        image = replace(image, target=replace(image.target, surface="wrong"))
    if case == "missing_capture":
        image = replace(image, target=replace(image.target, capture=None))
    if case == "reused":
        observed = replace(observed, image=image)
    first = WindowPart(observed.target, observed.tree, observed.image, source=observed)
    if case in ("unverified", "no_directory"):
        origin = before if case == "unverified" else None
        supplement = WindowPart(observed.target, image=image, image_directory=origin)
    else:
        supplement = fixed_image(controller, app, item, observed.target, image)
    part = merge_member_capture([first], supplement, recollecting=False, upgraded_tree=False)
    canvas, _ = InterfaceImagePipeline(controller).run(app, [part])

    assert canvas.png is image.image and part.source is observed
    mapped = case == "fixed" or case == "reused" and old_confirmed
    assert ("Image point for window=" in image_label(canvas.png)) is mapped


def test_absent_capture_ids_do_not_equate_independent_images():
    item = window("Editor")
    before = directory(item)
    before["platform"] = "linux"
    _, _, state = setup(before)
    image = pixels(state, item)
    first = replace(image, target=window_binding(image.target))
    second = replace(first, image=pixels(state, item, capture="other").image)
    prior = WindowPart(first.target, image=first)
    fresh = WindowPart(second.target, image=second)
    merged = merge_member_capture([prior], fresh, recollecting=False, upgraded_tree=False)
    assert merged.image is second


@pytest.mark.parametrize("case", ["fixed", "historical", "detached", "separate", "parent_changed", "attempted"])
def test_attached_source_only_reuses_current_host_pixels(case):
    host, child = window("Form"), window("Source")
    child["content"] = {"kind": "unknown", "host": "Form", "evidence": "nativeWindowID"}
    current = directory(host, child, reasons=("unrelated child",))
    controller, app, state = setup(current)
    observed = parent_result(state, host, current, current)
    if case in ("detached", "separate", "parent_changed", "attempted"):
        observed = replace(observed, scope_confirmed=True)
    image = pixels(state, host)
    if case == "historical":
        observed = replace(observed, image=image)
        second = WindowPart(observed.target, tree(host, "Newer"))
    else:
        second = fixed_image(controller, app, host, observed.target, image)
    first = WindowPart(observed.target, observed.tree, observed.image, source=observed, image_directory=current)
    part = merge_member_capture([first], second, recollecting=False, upgraded_tree=False)
    plan = CollectionPlan("Form", "both")
    plan.update(current, state.members)
    plan.captured(host, part)
    identity = WindowIdentity.of(child)
    if case == "attempted":
        assert plan.next() == (identity, "both", False)
    plan.reuse_attached_content(current, [part], state.members)
    if case == "historical":
        assert plan.next() == (identity, "both", False)
        return
    if case != "attempted":
        assert plan.next() == (identity, "tree", False)
    assert plan.reused_images[identity]["window"] == "Form"
    if case == "fixed":
        return

    if case == "parent_changed":
        host = dict(host, parentState="unknown")
    else:
        child = window("Source", parent=None if case == "detached" else "Form")
    later = directory(host, child)
    members = {row["window"]: row for row in later["surfaces"]}
    plan.update(later, members)
    plan.reuse_attached_content(later, [part], members)
    expected = None if case in ("attempted", "detached") else (identity, "image", False)
    assert plan.next() == expected
    record = next(row for row in plan.coverage(later, [part], {"Form"}) if row["window"] == "Source")
    assert "image" not in record["included"] and "image" not in record.get("reused", {})
