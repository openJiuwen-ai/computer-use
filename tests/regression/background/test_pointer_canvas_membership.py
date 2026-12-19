# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise member-specific input against one delivered App image."""

import asyncio
from base64 import b64encode
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import App, ComputerUseError
from computer_use.client.factory import session_controller
from computer_use.interaction.query.instances.scope import adopt
from computer_use.interaction.read.acquisition.images.capture import WindowImage
from computer_use.interaction.read.acquisition.images.composite.pipeline import InterfaceImagePipeline
from computer_use.interaction.read.views.window_parts import WindowPart
from computer_use.native.contracts import Binding
from computer_use.native.scopes import RunningApplication
from computer_use.protocol.captures import capture_metadata, decode_capture
from computer_use.session.images import image_delivered
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.state import AppState
from PIL import Image


def _member(key, parent=None):
    return {
        "window": key, "surface": f"surface:{key}", "instance": f"instance:{key}",
        "nativeWindow": True, "kind": "window", "parent": parent, "parentState": "known" if parent else "none",
        "modal": None, "node": None, "accessibility": False, "title": key,
    }


def _part(member, offset, color, *, y=0, scale=1, capture=None):
    buffer = BytesIO()
    Image.new("RGBA", (8, 8), color).save(buffer, format="PNG")
    key = member["window"]
    binding = Binding("test-session", member["instance"], key, member["surface"], capture=capture or f"capture:{key}")
    pixels = decode_capture({
        "id": binding.capture, "kind": "window", "scope": binding.surface, "width": 8, "height": 8,
        "startedAt": 3, "completedAt": 4, "png": b64encode(buffer.getvalue()).decode(),
    }, "window", binding.surface)
    coordinates = {"nativeSpace": "screen", "toNative": [scale, 0, 0, scale, offset, y]}
    return WindowPart(binding, image=WindowImage(binding, pixels, {}, coordinates))


def _delivered_app(monkeypatch, members, parts):
    initial = {
        "session": "test-session", "application": "test-app", "platform": "macos", "surfaces": members,
        "stopReasons": [], "observed": {"id": "catalogue", "startedAt": 1, "completedAt": 2},
        "provider": {"status": "notRequested"},
    }
    controller = session_controller(allow_global_input=False)
    monkeypatch.setattr(controller.transport, "_hello", {
        "session": initial["session"], "platform": "macos", "capabilities": ["nativeVisualSurfaceQuery"],
    })
    app = object.__new__(App)
    app._controller = controller
    app._executor = SimpleNamespace(run=lambda call: asyncio.run(call()))
    app._anchor = app._window_title = None
    app._instance = controller.interfaces.windows.application("test-session", "test-app", "Fixture")
    controller.register(app, {"selector": "test-app", "_nativeState": AppState(
        "test-app", running=RunningApplication("test-app", "Fixture", "test-session"),
    )})
    adopt(controller, app, initial)
    canvas, _ = InterfaceImagePipeline(controller).run(app, parts)
    image_delivered(canvas.png)
    assert app._instance.delivered_image is canvas
    directory = AsyncMock()
    write = AsyncMock(return_value={"status": "dispatched", "detail": "sent once", "target": "window"})
    monkeypatch.setattr(controller.reader.directory, "scoped_surfaces", directory)
    monkeypatch.setattr(controller.engine, "execute", write)
    return app, canvas, initial, directory, write


@pytest.mark.parametrize(
    ("offset", "scale", "start", "extent", "size"),
    [(4, 1, 4, 8, 12), (5.5, 1.1875, 6, 9, 15)],
)
def test_delivered_composite_attachment_hit_matches_drawn_bounds(monkeypatch, offset, scale, start, extent, size):
    window, popup = _member("document"), _member("popup", "document")
    parts = (_part(window, 0, "red"), _part(popup, offset, "green", y=offset, scale=scale))
    app, canvas, initial, directory, write = _delivered_app(monkeypatch, [window, popup], parts)
    directory.return_value = initial
    with Image.open(BytesIO(canvas.png)) as png:
        assert png.size == (size, size)
        assert png.getpixel((start - 1, start)) == (255, 0, 0, 255)
        assert png.getpixel((start, start)) == png.getpixel((size - 1, size - 1)) == (0, 128, 0, 255)

    point = (size - 0.5, size - 0.5)
    local = (size - 0.5 - start) * 8 / extent
    assert app.click(at=point)["status"] == "dispatched"
    write.assert_awaited_once()
    intent, target = write.await_args.args
    assert target == parts[1].target
    assert (intent.parameters["x"], intent.parameters["y"]) == pytest.approx((local, local))

    assert tuple((piece.window, piece.box) for piece in canvas.pieces) == (
        ("document", (0, 0, 8, 8)), ("popup", (start, start, extent, extent)),
    )
    assert canvas.hit((start - 1, start))[0].window == "document"
    with pytest.raises(ComputerUseError, match="gap outside the captured windows"):
        canvas.hit((size + 0.25, size - 0.5))


@pytest.mark.parametrize("gesture", ["click", "drag", "scroll"])
@pytest.mark.parametrize("retained", [False, True])
def test_input_uses_the_visible_document_under_a_clear_attachment(monkeypatch, gesture, retained):
    window, popup = _member("document"), _member("popup", "document")
    parts = (_part(window, 0, "red"), _part(popup, 4, (0, 0, 0, 0)))
    app, canvas, initial, directory, write = _delivered_app(monkeypatch, [window, popup], parts)
    directory.return_value = initial
    with Image.open(BytesIO(canvas.png)) as png:
        assert png.getpixel((6, 2)) == (255, 0, 0, 255)
    point = app.point((6, 2)) if retained else (6, 2)
    if gesture == "click":
        app.click(at=point)
    elif gesture == "drag":
        app.drag(point, (1, 2))
    else:
        app.scroll("down", at=point)
    write.assert_awaited_once()
    intent, target = write.await_args.args
    assert intent.kind == gesture and target == parts[0].target
    assert (intent.parameters["fromX" if gesture == "drag" else "x"],
            intent.parameters["fromY" if gesture == "drag" else "y"]) == (6, 2)


@pytest.mark.parametrize("alpha", [0, 128])
def test_visible_contributor_controls_scope_in_a_composite(monkeypatch, alpha):
    window, popup = _member("document"), _member("popup", "document")
    parts = (_part(window, 0, "red"), _part(popup, 4, (0, 0, 255, alpha)))
    _, canvas, _, _, _ = _delivered_app(monkeypatch, [window, popup], parts)
    document, attachment = canvas.pieces
    unconfirmed = replace(attachment, scope_confirmed=False)
    partial = replace(canvas, pieces=(document, unconfirmed))
    if alpha:
        with pytest.raises(ComputerUseError, match="scope is unconfirmed"):
            partial.hit((6, 2))
        assert canvas.for_window("popup").hit((6, 2))[0] is attachment
    else:
        assert partial.hit((6, 2))[0] is document
        with pytest.raises(ComputerUseError):
            canvas.for_window("popup").hit((6, 2))
    assert partial.hit((6, 2), scope_required=False)[0] is unconfirmed


def test_retained_overlap_keeps_only_the_point_mappings_after_a_new_read(monkeypatch):
    window, popup, sibling = _member("document"), _member("popup", "document"), _member("sibling")
    parts = (_part(window, 0, "red"), _part(popup, 4, (0, 0, 0, 0)), _part(sibling, 20, "blue"))
    app, _, _, _, _ = _delivered_app(monkeypatch, [window, popup, sibling], parts)
    point = app.point((6, 2))
    controller = app._controller
    new_part = _part(window, 0, "red")
    fresh, _ = InterfaceImagePipeline(controller).run(app, (new_part,))
    image_delivered(fresh.png)
    state = app._instance
    # Drop fixed-window caches to isolate the point's own native retention.
    state.window_images.clear()
    state.sampled_window_images.clear()
    state.delivered_image = None
    windows = controller.interfaces.windows
    assert windows.capture_references() == {"capture:document", "capture:popup"}
    del point
    assert not windows.capture_references()


@pytest.mark.parametrize("change", ["ended", "reparented", "ancestor-ended"])
def test_stale_composite_member_preserves_other_delivered_window_pixels(monkeypatch, change):
    parent, popup, sibling = _member("parent"), _member("popup", "parent"), _member("sibling")
    parts = (_part(popup, 0, "red"), _part(sibling, 16, "green"))
    app, canvas, initial, directory, write = _delivered_app(monkeypatch, [parent, popup, sibling], parts)
    assert len(canvas.pieces) == 2
    if change == "ended":
        fresh = dict(initial, surfaces=[parent, sibling], endedWindows=[popup])
    elif change == "reparented":
        fresh = dict(initial, surfaces=[parent, dict(popup, parent="sibling"), sibling])
    else:
        fresh = dict(initial, surfaces=[popup, sibling], endedWindows=[parent])
    parent_ref = next(ref for ref, window in app._instance.windows.items() if window == parent["window"])
    original = app.point((1, 2))
    directory.return_value = fresh

    with pytest.raises(ComputerUseError) as failure:
        app.click(at=original, window=parent_ref)
    assert failure.value.code in ("snapshot_expired", "stale_target")
    write.assert_not_awaited()

    # An ended generation stays retired even if the provider later reports it again.
    if change != "reparented":
        directory.return_value = initial
    assert app.click(at=(17, 2))["status"] == "dispatched"
    intent, target = write.await_args.args
    assert target == parts[1].target
    assert intent.parameters == {"x": 1.0, "y": 2.0, "button": "left", "count": 1}
    assert app._instance.delivered_image is canvas
    assert not canvas.expired

    with pytest.raises(ComputerUseError):
        app.click(at=original, window=parent_ref)
    write.assert_awaited_once()


@pytest.mark.parametrize("ended", [False, True])
def test_directory_timeout_keeps_the_new_native_capture_for_live_input_only(monkeypatch, ended):
    window = _member("document")
    app, _, initial, directory, write = _delivered_app(monkeypatch, [window], (_part(window, 0, "red"),))
    new = _part(window, 0, "green", capture="recent")
    new.image = new.image.retain_root(new.target, initial)
    new.source = SimpleNamespace(scope_confirmed=False, source_directory=initial)
    canvas, _ = InterfaceImagePipeline(app._controller).run(app, [new])
    image_delivered(canvas.png)
    directory.return_value = dict(initial, surfaces=[], endedWindows=[window]) if ended else initial
    if ended:
        with pytest.raises(ComputerUseError, match="original window binding changed"):
            app.click(at=(1, 2))
        write.assert_not_awaited()
    else:
        app.click(at=(1, 2))
        write.assert_awaited_once()
        assert write.await_args.args[1] == new.image.target


def test_expired_single_window_image_keeps_no_coordinate_authority(monkeypatch):
    window = _member("document")
    part = _part(window, 0, "red", y=0.5, scale=1.1875)
    app, canvas, initial, directory, write = _delivered_app(monkeypatch, [window], (part,))
    assert canvas.png is part.image.image
    assert canvas.hit((7.5, 7.5))[1] == (7.5, 7.5)
    directory.return_value = dict(initial, surfaces=[], endedWindows=[window])

    with pytest.raises(ComputerUseError, match="original window binding changed"):
        app.click(at=(1, 2))
    assert canvas.expired
    with pytest.raises(ComputerUseError, match="no current image mapping"):
        app.click(at=(1, 2))
    write.assert_not_awaited()


@pytest.mark.parametrize("retained", [False, True])
@pytest.mark.parametrize("gesture", ["click", "drag", "scroll"])
@pytest.mark.parametrize("composite", [False, True])
def test_app_image_pointer_uses_exact_native_root_during_directory_omission(monkeypatch, gesture, retained, composite):
    window, sibling = _member("document"), _member("sibling")
    part = _part(window, 0, "red")
    members = [window, sibling] if composite else [window]
    parts = (part, _part(sibling, 16, "green")) if composite else (part,)
    app, canvas, initial, directory, write = _delivered_app(monkeypatch, members, parts)
    assert len(canvas.pieces) == len(parts)
    point = app.point((1, 2)) if retained else (1, 2)
    directory.return_value = dict(initial, surfaces=[sibling])

    if gesture == "click":
        result = app.click(at=point)
        expected = {"x": 1.0, "y": 2.0, "button": "left", "count": 1}
    elif gesture == "drag":
        result = app.drag(point, (5, 6))
        expected = {"fromX": 1.0, "fromY": 2.0, "toX": 5.0, "toY": 6.0}
    else:
        result = app.scroll("down", at=point, pages=0.5)
        expected = {"x": 1.0, "y": 2.0, "direction": "down", "pages": 0.5}

    assert result["status"] == "dispatched"
    write.assert_awaited_once()
    intent, target = write.await_args.args
    assert target == part.target
    assert intent.kind == gesture
    assert intent.parameters == expected
    assert set(app._instance.members) == {"sibling"}
    assert not canvas.expired


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_omitted_root_revalidates_only_the_clicked_member(monkeypatch, platform):
    window, popup = _member("document"), _member("popup", "document")
    parts = (_part(window, 0, "red"), _part(popup, 4, "green"))
    app, canvas, initial, directory, write = _delivered_app(monkeypatch, [window, popup], parts)
    app._controller.transport._hello["platform"] = platform
    directory.return_value = dict(initial, platform=platform, surfaces=[popup], stopReasons=["partial"])
    assert canvas.hit((1, 2))[0].window == "document"
    assert app.click(at=(1, 2))["status"] == "dispatched"
    assert write.await_args.args[1] == parts[0].target

    # The covered pixel belongs to the popup. An App click may only address that
    # popup. Its connection to an explicitly selected omitted parent still needs proof.
    assert canvas.hit((6, 2))[0].window == "popup"
    point = app.point((6, 2))
    parent_ref = app._controller.interfaces.windows.reference("test-session", "test-app", WindowIdentity.of(window))
    with pytest.raises(ComputerUseError):
        app.click(at=point, window=parent_ref)
    write.assert_awaited_once()
    assert app.click(at=point)["status"] == "dispatched"
    assert write.await_args.args[1] == parts[1].target
    assert not canvas.expired


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_unconfirmed_parent_of_original_window_keeps_its_pixel_map(monkeypatch, platform):
    window = _member("document")
    part = _part(window, 0, "red")
    app, canvas, initial, directory, write = _delivered_app(monkeypatch, [window], (part,))
    app._controller.transport._hello["platform"] = platform
    for current in (dict(window, parentState="unknown"), window):
        directory.return_value = dict(initial, platform=platform, surfaces=[current])
        assert app.click(at=(1, 2))["status"] == "dispatched"
        assert write.await_args.args[1] == part.target
        assert not canvas.expired
    assert write.await_count == 2


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
@pytest.mark.parametrize("scope", ["app", "exact-window"])
@pytest.mark.parametrize("change", ["omitted", "ended", "replaced"])
def test_retained_node_click_keeps_its_original_window(monkeypatch, platform, scope, change):
    window = dict(_member("document"), node="root", accessibility=True)
    part = _part(window, 0, "red")
    app, _, initial, directory, write = _delivered_app(monkeypatch, [window], (part,))
    app._controller.transport._hello["platform"] = platform
    identity = WindowIdentity.of(window)
    target = replace(part.target, node="original-button", capture=None)
    app._instance.refs["41"] = {"binding": target, "window_identity": identity, "scope_kind": "window"}
    element = app.element(41)
    ref = next(iter(app._instance.windows))
    if change == "replaced":
        current, ended = [dict(window, instance="new-instance")], []
    elif change == "ended":
        current, ended = [], [window]
    else:
        current, ended = [], []
    directory.return_value = dict(initial, platform=platform, surfaces=current, endedWindows=ended, stopReasons=["partial"])
    call = element.click if scope == "app" else lambda: app.click(at=element.target, window=ref)
    if change == "omitted":
        assert call()["status"] == "dispatched"
        write.assert_awaited_once()
        assert write.await_args.args[1] == target
    else:
        with pytest.raises(ComputerUseError) as failure:
            call()
        assert failure.value.code == "stale_target"
        write.assert_not_awaited()


@pytest.mark.parametrize("kind", ["node", "pixel"])
def test_direct_target_survives_temporary_directory_query_failure(monkeypatch, kind):
    window = dict(_member("document"), node="root", accessibility=True)
    part = _part(window, 0, "red")
    app, canvas, _, directory, write = _delivered_app(monkeypatch, [window], (part,))
    node = replace(part.target, capture=None, node="button")
    app._instance.refs["41"] = {"binding": node, "scope_kind": "window"}
    directory.side_effect = ComputerUseError({
        "code": "observation_incomplete", "effect": "none", "target": "directory", "detail": "Catalogue unavailable.",
    })
    if kind == "node":
        result = app.element(41).click()
    else:
        result = app.click(at=(1, 2))
    assert result["status"] == "dispatched"
    write.assert_awaited_once()
    assert write.await_args.args[1] == (node if kind == "node" else part.target)
    assert not canvas.expired


@pytest.mark.parametrize("scoped", [False, True])
def test_newly_used_reference_can_reach_original_node_after_partial_linux_discovery(monkeypatch, scoped):
    window = dict(_member("document"), node="root", accessibility=True)
    part = _part(window, 0, "red")
    app, _, initial, directory, write = _delivered_app(monkeypatch, [window], (part,))
    node = replace(part.target, capture=None, node="button")
    # Production snapshots initially carry the native binding. They may not yet
    # have passed through validate_snapshot to cache a WindowIdentity.
    app._instance.refs["41"] = {"binding": node, "scope_kind": "window"}
    ref = next(iter(app._instance.windows))
    app._controller.transport._hello["platform"] = "linux"
    partial = dict(initial, platform="linux", surfaces=[], stopReasons=[], rootDiscoveryComplete=False)
    adopt(app._controller, app, partial)
    directory.return_value = partial
    result = app.element(41, window=ref if scoped else None).click()
    assert result["status"] == "dispatched"
    write.assert_awaited_once()
    assert write.await_args.args[1] == node


@pytest.mark.parametrize("change", ["replaced", "reparented", "non-native", "attachment"])
def test_native_member_preserves_app_scope_and_lifetime(monkeypatch, change):
    sibling = _member("sibling")
    window = _member("document", "sibling" if change == "attachment" else None)
    if change == "non-native":
        window["nativeWindow"] = False
    current = [sibling]
    if change == "replaced":
        current.append(dict(window, surface="replacement-surface", instance="replacement"))
    if change == "reparented":
        current.append(dict(window, parent="sibling", parentState="known"))
    app, canvas, initial, directory, write = _delivered_app(
        monkeypatch, [sibling, window], (_part(window, 0, "red"),)
    )
    directory.return_value = dict(initial, surfaces=current)

    if change in ("replaced", "non-native"):
        with pytest.raises(ComputerUseError) as failure:
            app.click(at=(1, 2))
        assert failure.value.code == ("snapshot_expired" if change == "replaced" else "observation_incomplete")
        assert canvas.expired == (change == "replaced")
        write.assert_not_awaited()
    else:
        assert app.click(at=(1, 2))["status"] == "dispatched"
        assert write.await_args.args[1] == canvas.pieces[0].image.target


@pytest.mark.parametrize("evidence", ["parent", "content-host"])
def test_unknown_attachment_can_recover_without_redelivering_its_image(monkeypatch, evidence):
    root, panel = _member("document"), _member("panel", "document")
    part = _part(panel, 0, "blue")
    app, canvas, initial, directory, write = _delivered_app(monkeypatch, [root, panel], [part])
    point = app.point((1, 2))
    parent_ref = next(key for key, row in app._instance.windows.items() if row == root["window"])
    directory.return_value = dict(initial, surfaces=[root, dict(panel, parent=None, parentState="unknown")])
    with pytest.raises(ComputerUseError) as failure:
        app.click(at=point, window=parent_ref)
    assert failure.value.code == "observation_incomplete"
    write.assert_not_awaited()
    assert not canvas.expired
    # In the App scope the original panel is a directly addressed native window.
    assert app.click(at=(1, 2))["status"] == "dispatched"
    assert write.await_args.args[1] == part.target
    confirmed = panel if evidence == "parent" else dict(
        panel, parent=None, parentState="unknown",
        content={"kind": "popup", "host": root["window"], "evidence": "visibleNativeMenu"},
    )
    directory.return_value = dict(initial, surfaces=[root, confirmed])
    assert app.click(at=point, window=parent_ref)["status"] == "dispatched"
    assert write.await_args.args[1] == part.target


@pytest.mark.parametrize(("before", "after"), [
    ("grandparent", "grandparent"), (None, "grandparent"), (None, "unknown"),
])
def test_fixed_window_click_ends_the_membership_check_at_the_requested_window(monkeypatch, before, after):
    grandparent = _member("grandparent")
    parent, child = _member("parent", before), _member("child", "parent")
    parts = [_part(parent, 0, "red"), _part(child, 20, "blue"), _part(grandparent, 40, "green")]
    app, _, initial, directory, write = _delivered_app(monkeypatch, [parent, child, grandparent], parts)
    parent_ref = next(ref for ref, window in app._instance.windows.items() if window == "parent")
    point = app.point((21, 2))
    updated = dict(parent, parent=None, parentState="unknown") if after == "unknown" else _member("parent", after)
    directory.return_value = dict(initial, surfaces=[updated, child, grandparent])
    assert app.click(at=point, window=parent_ref)["status"] == "dispatched"
    write.assert_awaited_once()
    intent, target = write.await_args.args
    assert target == parts[1].target
    assert intent.parameters == {"x": 1.0, "y": 2.0, "button": "left", "count": 1}


@pytest.mark.parametrize(("old_parent", "new_parent", "fixed", "permitted"), [
    ("owner", "panel", True, True), ("panel", "owner", True, True),
    ("owner", "other", True, False), ("other", "owner", True, False), ("owner", "other", False, True),
])
def test_reparented_pixel_retains_the_addressed_window_and_requested_scope(
    monkeypatch, old_parent, new_parent, fixed, permitted,
):
    family = [_member("owner"), _member("panel", "owner"), _member("other")]
    child = _member("child", old_parent)
    part = _part(child, 0, "blue")
    app, _, initial, directory, write = _delivered_app(monkeypatch, [*family, child], [part])
    owner_ref = next(ref for ref, window in app._instance.windows.items() if window == "owner") if fixed else None
    point = app.point((1, 2))
    directory.return_value = dict(initial, surfaces=[*family, _member("child", new_parent)])
    if not permitted:
        with pytest.raises(ComputerUseError) as failure:
            app.click(at=point, window=owner_ref)
        assert failure.value.code == "snapshot_expired"
        write.assert_not_awaited()
        return
    assert app.click(at=point, window=owner_ref)["status"] == "dispatched"
    write.assert_awaited_once()
    intent, target = write.await_args.args
    assert target == part.target and (intent.parameters["x"], intent.parameters["y"]) == (1.0, 2.0)


def test_first_use_of_retained_reference_rejects_same_surface_replacement(monkeypatch):
    window = dict(_member("document"), node="root", accessibility=True)
    part = _part(window, 0, "red")
    app, _, initial, directory, write = _delivered_app(monkeypatch, [window], (part,))
    node = replace(part.target, capture=None, node="button")
    app._instance.refs["41"] = {"binding": node, "scope_kind": "window"}
    replaced = dict(initial, surfaces=[dict(window, instance="other-process")])
    adopt(app._controller, app, replaced)
    directory.return_value = replaced
    with pytest.raises(ComputerUseError) as failure:
        app.element(41).click()
    assert failure.value.code == "stale_target"
    write.assert_not_awaited()


@pytest.mark.parametrize("scope", ["app", "window", "exact-title"])
def test_windows_read_with_only_desktop_pixels_keeps_original_coordinate_space(monkeypatch, scope):
    from computer_use.interaction.read.acquisition.components.support import ObservationGap
    from computer_use.interaction.read.acquisition.images.fixed import FixedWindowImagePipeline
    from computer_use.session.observation_data import observation_data

    member = _member("owned-document")
    original = _part(member, 200, "red")
    app, _, catalogue, directory, write = _delivered_app(monkeypatch, [member], [original])
    controller = app._controller
    controller.transport._hello["platform"] = "windows"
    directory.return_value = {**catalogue, "platform": "windows"}
    capture = AsyncMock(return_value=SimpleNamespace(image=None, gap=ObservationGap(
        "image", "observation_incomplete", "The window did not supply its pixels."
    )))
    monkeypatch.setattr(FixedWindowImagePipeline, "arun", capture)
    buffer = BytesIO()
    Image.new("RGB", (12, 8), "green").save(buffer, format="PNG")
    png = decode_capture({
        "id": "desktop:1", "kind": "desktop", "scope": "desktop", "width": 12, "height": 8,
        "startedAt": 3, "completedAt": 4, "png": b64encode(buffer.getvalue()).decode(),
    }, "desktop")
    visible = {
        "screenshot": png, "desktopRef": "desktop:1", "document": "Visible desktop",
        "observation": {"displays": [{"captured": True, "rect": {"x": 0, "y": 0, "width": 12, "height": 8}}]},
    }
    desktop = AsyncMock(return_value=visible)
    monkeypatch.setattr(controller.desktop_reader, "read", desktop)
    if scope == "exact-title":
        app._window_title, app._title_window_ref = member["title"], 0
    result = app.read(view="image", window=0) if scope == "window" else app.read(view="image")
    capture.assert_awaited_once()
    data = observation_data(result)
    assert all("image" not in row["included"] for row in data["window_coverage"])
    if scope == "exact-title":
        assert result.screenshot is None
        desktop.assert_not_awaited()
    else:
        assert result.source_screenshot is png
        with Image.open(BytesIO(result.screenshot)) as frame, Image.open(BytesIO(png)) as original:
            assert frame.size == (original.width + 64, original.height + 38)
            assert frame.crop((0, 0, *original.size)).tobytes() == original.convert("RGBA").tobytes()
        assert "Showing the visible desktop" in result.text
        desktop.assert_awaited_once()
        assert capture_metadata(result.screenshot)["id"] == "desktop:1"
        image_delivered(result.screenshot)
        state, point, coordinates = controller.desktop.point(9, 4)
        assert state is visible and point == (9, 4)
        assert coordinates.content_size == (12, 8)
        with pytest.raises(ComputerUseError, match="ruler margin"):
            controller.desktop.point(12, 4)
        if scope == "app":
            assert app._image is None
    write.assert_not_awaited()


def test_windows_explicit_preparation_rebinds_original_window_before_capturing_its_pixels(monkeypatch):
    from computer_use.interaction.read.acquisition.images.fixed import FixedWindowImagePipeline
    from computer_use.interaction.read.views.windows_content import ObservationPreparationPipeline

    member = _member("original")
    part = _part(member, 145, "blue")
    app, _, old, directory, write = _delivered_app(monkeypatch, [member], [part])
    app._controller.transport._hello["platform"] = "windows"
    steps = []

    async def catalogue(*args, **kwargs):
        title = "After restore" if "prepare" in steps else "Before restore"
        steps.append("directory")
        return {**old, "platform": "windows", "surfaces": [{**member, "title": title}]}

    async def prepare(_stage, target):
        assert target == replace(part.target, capture=None)
        steps.append("prepare")
        return {"activation": "requested", "raiseStatus": "requested", "foreground": True, "redraw": "unknown"}

    async def capture(_stage, target):
        assert target == replace(part.target, capture=None)
        steps.append("capture")
        return SimpleNamespace(image=part.image, gap=None)

    directory.side_effect = catalogue
    monkeypatch.setattr(ObservationPreparationPipeline, "arun", prepare)
    monkeypatch.setattr(FixedWindowImagePipeline, "arun", capture)
    result = app.read(view="image", window=0, allow_foreground=True)
    assert steps == ["directory", "prepare", "directory", "capture"]
    assert "After restore" in result.text and "Before restore" not in result.text
    assert result.source_screenshot is part.image.image
    with Image.open(BytesIO(result.screenshot)) as frame, Image.open(BytesIO(part.image.image)) as original:
        assert frame.size == (original.width + 64, original.height + 38)
        assert frame.crop((0, 0, *original.size)).tobytes() == original.convert("RGBA").tobytes()
    write.assert_not_awaited()


@pytest.mark.parametrize("form", ["two-nodes", "node-pixel", "pixel-node"])
@pytest.mark.parametrize("scope", ["app", "fixed"])
@pytest.mark.parametrize("catalogue", ["partial", "replaced"])
def test_drag_preserves_both_original_endpoints_across_partial_discovery(monkeypatch, scope, form, catalogue):
    window = dict(_member("document"), node="root", accessibility=True)
    part = _part(window, 0, "red")
    app, _, initial, directory, write = _delivered_app(monkeypatch, [window], (part,))
    start = replace(part.target, node="start", capture=None)
    end = replace(start, node="end")
    app._instance.refs.update({"41": {"binding": start, "scope_kind": "window"},
                               "42": {"binding": end, "scope_kind": "window"}})
    ref = next(iter(app._instance.windows)) if scope == "fixed" else None
    first = app.point((2, 2)) if form == "pixel-node" else app.element(41).target
    last = app.point((4, 4)) if form == "node-pixel" else app.element(42).target
    rows = [] if catalogue == "partial" else [dict(window, instance="replacement")]
    directory.return_value = dict(initial, surfaces=rows, stopReasons=["incomplete"])
    if catalogue == "replaced":
        with pytest.raises(ComputerUseError) as failure:
            app.drag(first, last, window=ref)
        assert failure.value.code == "stale_target"
        write.assert_not_awaited()
    else:
        assert app.drag(first, last, window=ref)["status"] == "dispatched"
        write.assert_awaited_once()
        intent, target = write.await_args.args
        assert target == (start if form == "two-nodes" else part.target)
        assert intent.kind == "drag"
        if form != "pixel-node":
            assert intent.parameters["from"]["element"]["node"] == start.node
        if form != "node-pixel":
            assert intent.parameters["to"]["element"]["node"] == end.node


def test_partial_directory_cannot_join_drag_endpoints_from_different_windows(monkeypatch):
    original, other = _member("document"), _member("other")
    parts = [_part(original, 0, "red"), _part(other, 20, "blue")]
    app, _, initial, directory, write = _delivered_app(monkeypatch, [original, other], parts)
    for ref, part in zip(("41", "42"), parts, strict=True):
        app._instance.refs[ref] = {"binding": replace(part.target, node="endpoint", capture=None), "scope_kind": "window"}
    start, end = app.element(41).target, app.element(42).target
    directory.return_value = dict(initial, surfaces=[], stopReasons=["incomplete"])
    with pytest.raises(ComputerUseError) as failure:
        app.drag(start, end)
    assert failure.value.code == "observation_incomplete"
    write.assert_not_awaited()
