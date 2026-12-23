# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A key can carry a location only with the model's delivered window image."""

import hashlib
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import ComputerUseError, Element
from computer_use.client.targets import image_target
from computer_use.diagnostics import local_failure
from computer_use.native.contracts import Knowledge
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.interfaces import WindowIdentity

from regression.test_application_window_lifetimes import directory, image_for, ref, setup, surface
from regression.test_image_gesture_scope import capture


def positioned():
    controller, app = setup()
    controller.transport.capabilities = ("nativeWindowPointKeyV1",)
    window = ref(app, "a")
    image = image_for("a", "original-a")
    original = replace(capture("a"), target=image.pieces[0].image.target)
    image.png = original.image
    image.pieces = (replace(image.pieces[0], image=original),)
    image.digest = hashlib.sha256(image.png).digest()
    image.delivered_coordinates = ImageCoordinates((100, 80), (50, 40))
    controller.interfaces.windows.retain_image(app._instance, image, 1)
    controller.reader.directory._query = AsyncMock(return_value=directory(surface("a"), surface("b"), focus="b"))
    controller.interfaces.write = SimpleNamespace(arun=AsyncMock(return_value="dispatched"))
    return controller, app, window, original.target


@pytest.mark.parametrize(("retained", "fixed"), [(False, True), (True, True), (True, False)])
def test_key_at_a_delivered_point_keeps_its_capture_and_maps_once(retained, fixed):
    controller, app, window, target = positioned()
    point = (10, 12)
    if retained:
        point = app.point(point, window=window)
        other = image_for("b", "new-b")
        controller.interfaces.windows.retain_image(app._instance, other, 2)
        app._instance.delivered_image = other
    assert app.press_key("Tab", at=point, window=window if fixed else None) == "dispatched"
    write = controller.interfaces.write.arun
    write.assert_awaited_once()
    action = write.await_args.args[0]
    assert action.target == target
    assert action.intent.kind == "key"
    assert action.intent.parameters == {"key": "Tab", "at": {"x": 20, "y": 24}}
    assert not action.intent.global_input


@pytest.mark.parametrize(
    ("condition", "error"),
    [
        ("legacy", "unsupported_operation"),
        ("other", "unsupported_operation"),
        ("outside", "invalid_request"),
        ("other-window", "snapshot_expired"),
        ("other-controller", "stale_target"),
        ("element", "invalid_request"),
        ("desktop", "invalid_request"),
    ],
)
def test_unavailable_point_key_never_drops_the_point_or_sends_a_regular_key(condition, error):
    controller, app, window, target = positioned()
    point = app.point((10, 12), window=window)
    if condition == "legacy":
        controller.transport.capabilities = ()
    elif condition == "other":
        controller.transport.platform = "windows"
    elif condition == "outside":
        point = (50, 12)
    elif condition == "other-window":
        window = ref(app, "b")
    elif condition == "other-controller":
        point = positioned()[1].point((10, 12), window=window)
    elif condition == "element":
        binding = replace(target, node="node", capture=None)
        point = Element(controller, app, {"binding": binding}, _internal=True).target
    elif condition == "desktop":
        desktop = {
            "desktopRef": "display", "binding": {"session": target.session},
            "observation": {"displays": []}, "screenshot": capture("a").image,
        }
        controller.desktop = SimpleNamespace(point=lambda *p: (desktop, p, ImageCoordinates((100, 80), (50, 40))))
        point = image_target(controller, None, (10, 12))
    with pytest.raises(ComputerUseError) as raised:
        app.press_key("a", at=point, window=window)
    assert raised.value.code == error
    if condition == "desktop":
        assert "desktop point" in raised.value.detail
    controller.interfaces.write.arun.assert_not_awaited()


@pytest.mark.parametrize("retained", [False, True])
def test_fixed_single_image_key_uses_live_native_admission_without_a_directory_poll(retained):
    controller, app, window, target = positioned()
    point = app.point((10, 12), window=window) if retained else (10, 12)
    assert app.press_key("a", at=point, window=window) == "dispatched"
    controller.reader.directory._query.assert_not_awaited()
    controller.interfaces.write.arun.assert_awaited_once()
    assert controller.interfaces.write.arun.await_args.args[0].target == target


@pytest.mark.parametrize("missing", ["parent", "native", "membership", "modal", "floating", "unbound", "click"])
def test_image_key_keeps_visual_membership_recovery_outside_the_proved_root(missing):
    controller, app, window, target = positioned()
    member = app._instance.members["a"]
    identity = WindowIdentity.of(member)
    if missing == "membership":
        evidence = app._instance.evidence
        evidence[identity] = replace(evidence[identity], membership=Knowledge.UNKNOWN)
    elif missing == "native":
        member["nativeWindow"] = False
    elif missing == "modal":
        member["modal"] = True
    elif missing == "parent":
        member["parentState"] = "unknown"
    elif missing == "floating":
        member["kind"] = "panel"
    elif missing == "unbound":
        app._instance.delivered_image = app._instance.window_images[identity]
        window = None
    if missing == "click":
        assert app.click(at=(10, 12), window=window) == "dispatched"
    else:
        assert app.press_key("Tab", at=(10, 12), window=window) == "dispatched"
    controller.reader.directory._query.assert_awaited_once()
    assert controller.interfaces.write.arun.await_args.args[0].target == target


def test_image_key_never_retries_after_a_live_modal_rejects_the_retained_root():
    controller, app, window, target = positioned()
    controller.interfaces.write.arun.side_effect = local_failure("live sheet", "blocked_by_modal")
    with pytest.raises(ComputerUseError) as failure:
        app.press_key("a", at=(10, 12), window=window)
    assert failure.value.code == "blocked_by_modal"
    controller.reader.directory._query.assert_not_awaited()
    controller.interfaces.write.arun.assert_awaited_once()
    assert controller.interfaces.write.arun.await_args.args[0].target == target


@pytest.mark.parametrize("gesture", ["click", "drag", "scroll"])
@pytest.mark.parametrize("dialog", [False, True])
@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_fixed_capture_gesture_has_no_window_to_reselect(gesture, dialog, platform):
    controller, app, window, target = positioned()
    controller.transport.platform = platform
    controller.transport.capabilities += ("nativeRetainedInputScopeV1",)
    if dialog:
        # The dialog itself is the requested window, not a member selected
        # from a composite of the document and its children.
        app._instance.members["a"].update(kind="dialog", parentState="known", parent="b")
    point = app.point((10, 12), window=window)
    app._instance.delivered_image = image_for("b", "new-b")
    if gesture == "click":
        assert app.click(at=point, window=window) == "dispatched"
    elif gesture == "drag":
        assert app.drag(point, (20, 23), window=window) == "dispatched"
    else:
        assert app.scroll("down", at=point, window=window) == "dispatched"
    controller.reader.directory._query.assert_not_awaited()
    controller.interfaces.write.arun.assert_awaited_once()
    action = controller.interfaces.write.arun.await_args.args[0]
    assert action.target == target and action.intent.kind == gesture and not action.intent.global_input


@pytest.mark.parametrize("code", ["blocked_by_modal", "snapshot_expired"])
def test_fixed_capture_gesture_propagates_live_native_verdict_once(code):
    controller, app, window, target = positioned()
    controller.transport.capabilities += ("nativeRetainedInputScopeV1",)
    controller.interfaces.write.arun.side_effect = local_failure("changed window", code)
    with pytest.raises(ComputerUseError) as failure:
        app.click(at=(10, 12), window=window)
    assert failure.value.code == code
    controller.reader.directory._query.assert_not_awaited()
    controller.interfaces.write.arun.assert_awaited_once()
    assert controller.interfaces.write.arun.await_args.args[0].target == target


@pytest.mark.parametrize("missing", ["membership", "native", "platform", "legacy_windows", "unbound"])
def test_fixed_capture_gesture_keeps_membership_recovery(missing):
    controller, app, window, target = positioned()
    controller.transport.capabilities += ("nativeRetainedInputScopeV1",)
    member = app._instance.members["a"]
    identity = WindowIdentity.of(member)
    if missing == "membership":
        evidence = app._instance.evidence
        evidence[identity] = replace(evidence[identity], membership=Knowledge.UNKNOWN)
    elif missing == "native":
        member["nativeWindow"] = False
    elif missing == "platform":
        controller.transport.platform = "linux"
    elif missing == "legacy_windows":
        controller.transport.platform = "windows"
        controller.transport.capabilities = ()
    else:
        app._instance.delivered_image = app._instance.window_images[identity]
        window = None
    assert app.click(at=(10, 12), window=window) == "dispatched"
    controller.reader.directory._query.assert_awaited_once()
    assert controller.interfaces.write.arun.await_args.args[0].target == target
