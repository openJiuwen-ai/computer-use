# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A scoped drag binds raw pixels to the latest image delivered in that scope."""

import asyncio
import base64
import hashlib
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import App, Computer, ComputerUseError
from computer_use.interaction.write.ui.pipeline import InterfacePointerPipeline
from computer_use.native.contracts import Binding
from computer_use.protocol.captures import decode_capture
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.interface_images import ImagePiece, InterfaceImage, signature
from computer_use.session.windows import WindowReferences
from PIL import Image


def canvas(window, ref, *, transparent_pixel=None):
    buf = BytesIO()
    pixels = Image.new("RGBA", (80, 40), (20, 50, 80, 255))
    if transparent_pixel is not None:
        pixels.putpixel(transparent_pixel, (0, 0, 0, 0))
    pixels.save(buf, format="PNG")
    png = decode_capture(
        {
            "id": ref,
            "kind": "window",
            "scope": window,
            "startedAt": 1,
            "completedAt": 1,
            "width": 80,
            "height": 40,
            "png": base64.b64encode(buf.getvalue()).decode("ascii"),
        },
        "window",
    )
    capture = SimpleNamespace(image=png, target=Binding("s", "app", window, window, capture=ref))
    return InterfaceImage(
        png,
        (ImagePiece(window, capture, (0, 0, 80, 40)),),
        (),
        delivered_coordinates=ImageCoordinates((80, 40), (40, 20)),
    )


@pytest.fixture
def drag_view(monkeypatch):
    app = object.__new__(App)
    app._executor = SimpleNamespace(run=lambda call: asyncio.run(call()))
    controller = SimpleNamespace(
        adapters=object(), interfaces=SimpleNamespace(windows=WindowReferences()), run=AsyncMock()
    )
    app._controller, app._anchor = controller, None
    app._instance = SimpleNamespace(delivered_image=canvas("other", "other-capture"))
    window = SimpleNamespace(_anchor="window", _window_ref=7, _instance=app._instance, _image=canvas("window", "original"))

    async def resolve_scope(received_controller, received_app, ref):
        assert received_controller is controller and received_app is app
        if ref is None:
            return app
        assert ref == 7
        return window

    monkeypatch.setattr("computer_use.interaction.agent.scope.request_scope", resolve_scope)
    return app, window


@pytest.mark.parametrize("raw_first", [False, True])
@pytest.mark.parametrize("window_ref", [None, 7])
def test_app_drag_mixes_latest_pixels_and_retained_point_in_either_order(drag_view, raw_first, window_ref):
    app, window = drag_view
    retained = app.point((5, 6), window=window_ref)
    raw = (12, 15)
    start, end = (raw, retained) if raw_first else (retained, raw)
    app.drag(start, end, window=window_ref)
    request = app._controller.run.await_args.args[0]
    scope, image = (app, app._instance.delivered_image) if window_ref is None else (window, window._image)
    assert request.owner is scope and request.image.png is image.png
    assert request.points == (((12, 15), (5, 6)) if raw_first else ((5, 6), (12, 15)))
    assert [request.image.hit(point)[1] for point in request.points] == (
        [(24, 30), (10, 12)] if raw_first else [(10, 12), (24, 30)]
    )


@pytest.mark.parametrize("raw_first", [False, True])
@pytest.mark.parametrize("window_ref", [None, 7])
def test_app_drag_preserves_mixed_point_capture_conflicts_before_dispatch(drag_view, raw_first, window_ref):
    app, window = drag_view
    retained = app.point((5, 6), window=7)
    window._image = canvas("window", "replacement")
    start, end = ((12, 15), retained) if raw_first else (retained, (12, 15))
    with pytest.raises(ComputerUseError, match="same captured window"):
        app.drag(start, end, window=window_ref)
    app._controller.run.assert_not_awaited()


def test_computer_drag_keeps_raw_screen_point_and_retained_locator(drag_view):
    app, _ = drag_view
    retained = app.point((5, 6), window=7)
    computer = object.__new__(Computer)
    computer._controller, computer._executor = app._controller, app._executor
    computer.drag((-12, 15), retained)
    request = app._controller.run.await_args.args[0]
    assert request.intent.global_input
    assert request.points == ((-12, 15), retained)


@pytest.mark.parametrize("window_ref", [None, 7])
def test_app_drag_with_two_retained_points_keeps_the_original_canvas(drag_view, window_ref):
    app, window = drag_view
    original = window._image
    start, end = app.point((5, 6), window=7), app.point((12, 15), window=7)
    window._image = canvas("window", "replacement")
    app.drag(start, end, window=window_ref)
    request = app._controller.run.await_args.args[0]
    assert request.owner is window
    assert request.image.png is original.png
    assert request.points == ((5, 6), (12, 15))


@pytest.fixture
def transparent_drag_view(drag_view, monkeypatch):
    app, window = drag_view
    controller = app._controller
    image = canvas("window", "original", transparent_pixel=(24, 30))
    members = {
        "window": {"window": "window", "surface": "window", "parent": None, "parentState": "known", "modal": False},
    }
    window._image = replace(image, digest=hashlib.sha256(image.png).digest(), membership=signature(members))
    window._strict_window = True
    app._instance.members = members
    app._instance.evidence = {}
    app._instance.session = None
    controller.port = SimpleNamespace(calls=SimpleNamespace(retired=False), platform="macos")
    controller.state = lambda ui: SimpleNamespace(running=None)
    controller.adapters = SimpleNamespace(image_delivery_required=lambda: False)
    write = AsyncMock()
    pipeline = InterfacePointerPipeline(controller, write)
    monkeypatch.setattr("computer_use.interaction.query.instances.scope.refresh", AsyncMock())

    async def run(request):
        return await pipeline.run(window, request.intent, request.points, request.options, None, image=request.image)

    controller.run = run
    return app, window, write


@pytest.mark.parametrize("retained", [None, "start", "end"])
@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_scoped_drag_can_end_in_a_transparent_pixel_of_its_bound_window(transparent_drag_view, retained, platform):
    app, window, write = transparent_drag_view
    app._controller.port.platform = platform
    start = app.point((5, 6), window=7) if retained == "start" else (5, 6)
    end = app.point((12, 15), window=7) if retained == "end" else (12, 15)
    app.drag(start, end, window=7)
    request = write.arun.await_args.args[0]
    assert request.target == window._image.pieces[0].image.target
    assert dict(request.intent.parameters) == {"fromX": 10, "fromY": 12, "toX": 24, "toY": 30}


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_transparent_release_does_not_admit_a_transparent_press_click_or_wheel(transparent_drag_view, platform):
    app, _, write = transparent_drag_view
    app._controller.port.platform = platform
    point = app.point((12, 15), window=7)
    for action in (
        lambda: app.drag(point, (5, 6), window=7),
        lambda: app.click(at=point, window=7),
        lambda: app.scroll("down", at=point, window=7),
    ):
        with pytest.raises(ComputerUseError, match="outside confirmed visible window pixels"):
            action()
    write.arun.assert_not_awaited()


def test_other_platform_keeps_verified_pixels_for_drag_release(transparent_drag_view):
    app, _, write = transparent_drag_view
    app._controller.port.platform = "linux"
    with pytest.raises(ComputerUseError, match="outside confirmed visible window pixels"):
        app.drag((5, 6), (12, 15), window=7)
    write.arun.assert_not_awaited()


def test_scoped_drag_release_preserves_bounds_and_live_membership(transparent_drag_view):
    app, _, write = transparent_drag_view
    with pytest.raises(ComputerUseError, match="outside the delivered image"):
        app.drag((5, 6), (40, 15), window=7)
    app._instance.members.clear()
    with pytest.raises(ComputerUseError, match="original window binding changed"):
        app.drag((5, 6), (12, 15), window=7)
    write.arun.assert_not_awaited()


@pytest.mark.parametrize("narrow_view", [False, True])
@pytest.mark.parametrize("overlaps_release", [False, True])
def test_transparent_drag_release_uses_local_composite_coverage(transparent_drag_view, narrow_view, overlaps_release):
    app, window, write = transparent_drag_view
    canvas = window._image
    sibling = replace(canvas.pieces[0], window="sibling", box=(20 if overlaps_release else 60, 0, 20, 40))
    # The transparent pixel in the upper window reveals the lower member only at overlap.
    composite = replace(canvas, pieces=(sibling, *canvas.pieces))
    window._image = replace(canvas, source_canvas=composite) if narrow_view else composite
    if overlaps_release:
        with pytest.raises(ComputerUseError, match="outside confirmed visible window pixels"):
            app.drag((5, 6), (12, 15), window=7)
        write.arun.assert_not_awaited()
    else:
        app.drag((5, 6), (12, 15), window=7)
        write.arun.assert_awaited_once()
        request = write.arun.await_args.args[0]
        assert request.target == canvas.pieces[0].image.target
        assert dict(request.intent.parameters) == {"fromX": 10, "fromY": 12, "toX": 24, "toY": 30}


@pytest.mark.parametrize("narrow_view", [False, True])
@pytest.mark.parametrize("peer_above", [False, True])
def test_overlapping_clear_release_keeps_pressed_window(transparent_drag_view, narrow_view, peer_above):
    app, window, write = transparent_drag_view
    original = window._image
    pressed = original.pieces[0]
    # At canvas (24, 30) the peer's native pixel is (4, 30).
    peer = replace(canvas("peer", "peer", transparent_pixel=(4, 30)).pieces[0], box=(20, 0, 80, 40))
    ordered = (pressed, peer) if peer_above else (peer, pressed)
    composite = replace(original, pieces=ordered)
    window._image = replace(original, source_canvas=composite) if narrow_view else composite

    app.drag((5, 6), (12, 15), window=7)

    write.arun.assert_awaited_once()
    request = write.arun.await_args.args[0]
    assert request.target == pressed.image.target
    assert dict(request.intent.parameters) == {"fromX": 10, "fromY": 12, "toX": 24, "toY": 30}


@pytest.mark.parametrize("peer_in_scope", [False, True])
@pytest.mark.parametrize("retain_end", [False, True])
def test_visible_resampled_peer_remains_a_distinct_drag_destination(transparent_drag_view, peer_in_scope, retain_end):
    app, window, write = transparent_drag_view
    original = window._image
    # One transparent native pixel does not erase a whole output pixel when the peer is reduced 4:1.
    peer = replace(canvas("peer", "peer", transparent_pixel=(16, 30)).pieces[0], box=(20, 0, 20, 40))
    composite = replace(original, pieces=(*original.pieces, peer))
    window._image = composite if peer_in_scope else replace(original, source_canvas=composite)
    end = app.point((12, 15), window=7) if retain_end else (12, 15)
    with pytest.raises(ComputerUseError) as failure:
        app.drag((5, 6), end, window=7)
    assert failure.value.code == ("unsupported_operation" if peer_in_scope else "invalid_request")
    assert failure.value.effect == "none"
    write.arun.assert_not_awaited()


@pytest.mark.parametrize("retained", ["start", "end", "both"])
def test_retained_drag_points_use_the_same_composite_for_release(transparent_drag_view, retained):
    app, window, write = transparent_drag_view
    original = window._image
    peer = replace(canvas("peer", "peer", transparent_pixel=(4, 30)).pieces[0], box=(20, 0, 80, 40))
    window._image = replace(original, pieces=(*original.pieces, peer))
    start, end = (5, 6), (12, 15)
    if retained in ("start", "both"):
        start = app.point(start, window=7)
    if retained in ("end", "both"):
        end = app.point(end, window=7)

    app.drag(start, end, window=7)

    write.arun.assert_awaited_once()
    request = write.arun.await_args.args[0]
    assert request.target == original.pieces[0].image.target
    assert dict(request.intent.parameters) == {"fromX": 10, "fromY": 12, "toX": 24, "toY": 30}


def test_retained_drag_cannot_borrow_an_endpoint_from_a_different_window_view(transparent_drag_view):
    app, window, write = transparent_drag_view
    original = window._image
    peer = replace(canvas("peer", "peer", transparent_pixel=(4, 30)).pieces[0], box=(20, 0, 80, 40))
    composite = replace(original, pieces=(*original.pieces, peer))
    window._image = replace(original, source_canvas=composite)
    start = app.point((5, 6), window=7)
    window._image = replace(original, source_canvas=composite, pieces=(peer,))
    end = app.point((12, 15), window=7)

    with pytest.raises(ComputerUseError, match="same captured window"):
        app.drag(start, end, window=7)
    write.arun.assert_not_awaited()


@pytest.mark.parametrize("endpoints", ["start", "end", "both"])
def test_scoped_drag_accepts_element_handles_without_reentering_the_public_session(drag_view, endpoints):
    from computer_use import Element

    app, window = drag_view

    def element(node):
        field = object.__new__(Element)
        field._controller, field._owner = app._controller, window
        field._snapshot = {"binding": Binding("s", "app", "window", "window", node)}
        return field

    first = element("first") if endpoints in ("start", "both") else (5, 6)
    last = element("last") if endpoints in ("end", "both") else (12, 15)
    app.drag(first, last, window=7)
    request = app._controller.run.await_args.args[0]
    assert request.owner is window
    assert request.points == tuple(item._snapshot if isinstance(item, Element) else item for item in (first, last))
