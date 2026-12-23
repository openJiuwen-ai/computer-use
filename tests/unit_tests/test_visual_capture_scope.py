# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep OCR collection scoped to reads that request visual references."""

from __future__ import annotations

import asyncio
import base64
from io import BytesIO

import computer_use.client.computer as computer_module
import computer_use.native.transport as transport_module
import pytest
from computer_use.client.computer import App
from computer_use.native.contracts import Binding, HostPolicy
from computer_use.native.transport import ConnectionPort
from computer_use.protocol.captures import capture_metadata, decode_capture
from computer_use.session.capture_options import visual_text_scope
from computer_use.session.observation import CapturedTextDocument, lazy_observation
from PIL import Image


class _CaptureConnection:
    protocol_version = 6
    platform = "windows"
    session_identity = ("generation", "session")

    def __init__(self, capabilities):
        self.capabilities = frozenset(capabilities)
        self.sent = []

    async def request(self, method, params, options=None, *, decode_response=None):
        self.sent.append(dict(params))
        return {"kind": "capture", "binding": {"session": "session"}, "image": object(), "coordinates": {}}


def _port(capabilities):
    connection = _CaptureConnection(capabilities)
    port = ConnectionPort(connection, HostPolicy())
    port._operations["operation"] = (connection.session_identity, None)
    return connection, port


def test_capture_request_schema_accepts_visual_text():
    from computer_use.protocol.execution import decode_capture_request

    request = decode_capture_request(
        {
            "operation": "operation",
            "target": {
                "session": "session",
                "instance": "instance",
                "rootWindow": "window",
                "surface": "surface",
                "node": None,
                "capture": None,
            },
            "kind": "window",
            "maxDimension": 2048,
            "visualText": True,
        }
    )

    assert request["visualText"] is True


def test_capture_requests_ocr_only_for_a_visual_read(monkeypatch):
    target = Binding("session", None, None, "surface")
    monkeypatch.setattr(transport_module, "decode_binding", lambda value: target)
    monkeypatch.setattr(transport_module, "capture_metadata", lambda image: {"width": 10, "height": 10})
    connection, port = _port({"nativeVisualText"})

    async def run():
        await port.capture("operation", target, 2048, 1000)
        with visual_text_scope(True):
            await port.capture("operation", target, 2048, 1000)

    asyncio.run(run())

    assert "visualText" not in connection.sent[0]
    assert connection.sent[1]["visualText"] is True


def test_capture_ignores_ocr_requests_without_driver_support(monkeypatch):
    target = Binding("session", None, None, "surface")
    monkeypatch.setattr(transport_module, "decode_binding", lambda value: target)
    monkeypatch.setattr(transport_module, "capture_metadata", lambda image: {"width": 10, "height": 10})
    connection, port = _port({"nativeCapture"})

    async def run():
        with visual_text_scope(True):
            await port.capture("operation", target, 2048, 1000)

    asyncio.run(run())

    assert "visualText" not in connection.sent[0]


class _Executor:
    def register(self, controller):
        pass

    def run(self, operation):
        return asyncio.run(operation())


class _Transport:
    def __init__(self, capabilities):
        self.capabilities = frozenset(capabilities)


class _State:
    delivered_coordinates = None


def _fake_visual_app(monkeypatch, capabilities, base=None):
    if base is None:
        base = lazy_observation(CapturedTextDocument('0 window "Designer"'), screenshot=b"source-png")
    views = []

    class Controller:
        _executor = _Executor()
        transport = _Transport(capabilities)

        def run(self, request):
            views.append(request.view)
            return base

        def state(self, owner):
            return _State()

    def fake_operation(factory):
        async def value():
            return factory()

        return value()

    monkeypatch.setattr(computer_module, "operation", fake_operation)
    app = object.__new__(App)
    app._controller = Controller()
    app._executor = _Executor()
    app._window_title = None
    app._visual = None
    app._visual_frame = None
    app._visual_window = None
    return app, views


@pytest.mark.parametrize("visual", ["auto", "always"])
def test_tree_read_ignores_visual_and_stays_tree_only(monkeypatch, visual):
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"})

    observation = app.read(view="tree", visual=visual)

    assert views == ["tree"]
    assert observation.visual is None
    assert app._visual is None


@pytest.mark.parametrize("view", ["image", "both"])
def test_unsupported_platform_auto_stays_without_visual_table(monkeypatch, view):
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture"})

    app._controller.transport.platform = "windows"
    observation = app.read(view=view, visual="auto")

    # Unsupported drivers never pay for a second OCR capture.
    assert views == [view]
    assert observation.visual is None
    assert app._visual is None


@pytest.mark.parametrize("platform", ["linux", "windows", "macos"])
def test_unsupported_platform_always_image_reports_empty_table(monkeypatch, platform):
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture"})
    app._controller.transport.platform = platform

    observation = app.read(view="image", visual="always")

    assert views == ["image"]
    assert observation.visual.source == "unavailable"
    assert "source=unavailable" in observation.text
    assert app._visual is observation.visual


def _capture_with_ocr(tree_text, *, frame_id='frame', visual=None):
    output = BytesIO()
    Image.new("RGB", (40, 20), "white").save(output, format="PNG")
    png = decode_capture(
        {
            "id": frame_id,
            "kind": "window",
            "scope": "scope",
            "startedAt": 0.0,
            "completedAt": 1.0,
            "width": 40,
            "height": 20,
            "png": base64.b64encode(output.getvalue()).decode(),
            "visualText": visual or {
                "source": "windowsOCR",
                "status": "complete",
                "language": "en",
                "truncated": False,
                "lines": [{"text": "Hidden", "rect": {"x": 1, "y": 1, "width": 10, "height": 8}}],
            },
        },
        "window",
        scope="scope",
    )
    return lazy_observation(CapturedTextDocument(tree_text), screenshot=png), png


def test_auto_image_with_tree_not_requested_stays_off_like(monkeypatch):
    # Image-only omits the tree on purpose; auto must not treat that as an AX miss
    # and pay for a second OCR capture (would make auto slower than off on image paths).
    base, _ = _capture_with_ocr("Tree: not requested\n0 window \"Code\"")
    calls = {"n": 0}
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"}, base)
    original_run = app._controller.run

    def counting_run(request):
        calls["n"] += 1
        return original_run(request)

    app._controller.run = counting_run
    observation = app.read(view="image", visual="auto")

    assert views == ["image"]
    assert calls["n"] == 1
    assert observation.visual is None


def test_tree_needs_visual_ignores_not_requested():
    assert App._tree_needs_visual("Tree: not requested\n0 window \"A\"") is False
    assert App._tree_needs_visual("Tree: unavailable") is True
    assert App._tree_needs_visual('0 window "Code"\n1 Chrome Legacy Window') is True


def test_named_text_rows_counts_localized_roles_by_structure():
    chinese = "\n".join(f"{number} 文本 (clickable) 标签{number}" for number in range(1, 10))
    english = "\n".join(f'{number} text (clickable) Label row {number}' for number in range(1, 10))
    assert App._named_text_rows(chinese) == 9
    assert App._named_text_rows(english) == 9
    # Long/multi-word labels count as content coverage and skip OCR.
    assert App._tree_needs_visual(f'0 window "Form"\n{english}') is False


def test_sidebar_names_do_not_prove_canvas_content_is_covered():
    sidebar = '0 window "Designer"\n' + "\n".join(f'{number} button "Nav{number}"' for number in range(1, 11))
    assert App._named_text_rows(sidebar) >= 8
    assert App._content_named_rows(sidebar) == 0
    assert App._tree_needs_visual(sidebar) is True
    canvas = sidebar + '\n11 canvas "Board"'
    assert App._tree_needs_visual(canvas) is True


def test_auto_visual_skips_ocr_capture_when_the_tree_is_complete(monkeypatch):
    tree = '0 window "Form"\n' + "\n".join(
        f'{number} text (clickable) Field label {number}' for number in range(1, 4)
    )
    base = lazy_observation(CapturedTextDocument(tree), screenshot=b"source-png")
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"}, base)
    app._controller.transport = None  # Direct controllers still use the text probe.

    observation = app.read(view="both", visual="auto")

    assert views == ["tree", "both"]
    assert observation.visual is None


def test_auto_visual_with_document_text_stays_off_like(monkeypatch):
    tree = (
        '0 window "Dialog"\nDocument text: already readable\n'
        + "\n".join(f'{number} 文本 (clickable) 标签{number}' for number in range(1, 10))
    )
    base, _ = _capture_with_ocr(tree)
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"}, base)
    app._controller.transport = None  # Direct controllers still use the text probe.

    observation = app.read(view="both", visual="auto")

    # Document text means the both-capture stays off-like (no OCR).
    assert views == ["tree", "both"]
    assert observation.visual is None


def test_auto_visual_keeps_ocr_evidence_for_an_unnamed_surface(monkeypatch):
    tree = '0 window "WPS"\n1 文本 (clickable) 源数据.xlsx'
    base, png = _capture_with_ocr(tree)
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"}, base)
    app._controller.transport.platform = "windows"

    observation = app.read(view="both", visual="auto")

    assert views == ["both"]
    assert observation.visual is not None
    assert [element.label for element in observation.visual.elements] == ["Hidden"]
    # OCR was the reason this read attached references; the recognized text is
    # part of the evidence for the surface that has no names.
    assert capture_metadata(png)["visualText"]["status"] == "complete"


@pytest.mark.parametrize("gap", [False, True, None])
@pytest.mark.parametrize("window", [7, None])
def test_windows_auto_uses_this_windows_tree_and_keeps_new_ocr(monkeypatch, gap, window):
    from types import SimpleNamespace

    from computer_use.session.capture_options import visual_text_requested, window_visual_text

    # A different member can have readable content, even when this one
    # exposes no tree. A decision based on the joined text would lose it.
    text = '0 window "Dialog"\nDocument text: already readable'
    plain = lazy_observation(CapturedTextDocument(text), screenshot=b"source-png")
    annotated, png = _capture_with_ocr(text)
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"})
    app._controller.transport.platform = "windows"
    member = None if gap is None else SimpleNamespace(capture=SimpleNamespace(visual_text_needed=lambda: gap))
    requests = []

    def read(request):
        views.append(request.view)
        if request.view == "tree":
            return plain
        with window_visual_text(member):
            requests.append(visual_text_requested())
            return annotated if requests[-1] else plain

    app._controller.run = read
    observed = app.read(view="both", window=window, visual="auto")

    assert views == ["both"] and requests == [gap is not False]
    assert not visual_text_requested()
    if gap is False:
        assert observed.visual is None
    else:
        assert [item.label for item in observed.visual.elements] == ["Hidden"]
        assert app._visual_window == window
        assert capture_metadata(png)["visualText"]["status"] == "complete"


def test_windows_cold_auto_cancel_clears_request_and_leaves_no_probe(monkeypatch):
    from types import SimpleNamespace

    from computer_use.session.capture_options import visual_text_requested, window_visual_text

    monkeypatch.setattr(computer_module, "sys", SimpleNamespace(platform="win32"))
    app, views = _fake_visual_app(monkeypatch, ())
    transport = app._controller.transport

    def cancel(request):
        views.append(request.view)
        transport.platform = "windows"
        transport.capabilities = frozenset({"nativeCapture", "nativeVisualText"})
        with window_visual_text(None):
            assert visual_text_requested() is (request.view == "both")
            raise asyncio.CancelledError

    app._controller.run = cancel
    with pytest.raises(asyncio.CancelledError):
        app.read(view="both", visual="auto")
    assert views == ["both"]
    assert not visual_text_requested()
    assert app._visual is None


def test_forced_visual_keeps_the_full_ocr_text_for_diagnostics(monkeypatch):
    tree = '0 window "WPS"\n1 文本 (clickable) 源数据.xlsx'
    base, png = _capture_with_ocr(tree)
    app, _ = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"}, base)

    observation = app.read(view="both", visual="always")

    assert observation.visual is not None
    assert capture_metadata(png)["visualText"]["status"] == "complete"


def test_forced_visual_without_driver_support_reports_an_empty_table(monkeypatch):
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture"})

    observation = app.read(view="both", visual="always")

    assert views == ["both"]
    assert observation.visual is not None
    assert observation.visual.elements == ()
    assert observation.visual.source == "unavailable"
    assert "currently Windows" in observation.visual.detail
    assert observation.get("marked") is None


def _vision(status="complete", *, reason="", lines=(), frame_id="frame", tree="Tree: full", source="macOSVision"):
    visual = {
        "source": source,
        "status": status,
        "language": "auto",
        "lines": list(lines),
        "truncated": status == "partial",
    }
    if reason:
        visual["reason"] = reason
    return _capture_with_ocr(tree, frame_id=frame_id, visual=visual)[0]


def _line(label="Cargo", **attributes):
    return {"text": label, "rect": {"x": 1, "y": 1, "width": 14, "height": 10}, **attributes}


@pytest.mark.parametrize("confidence", [0.0, 0.37, 1.0, None])
def test_vision_preserves_provider_confidence_and_unknown_for_legacy_payloads(monkeypatch, confidence):
    line = _line() if confidence is None else _line(confidence=confidence)
    base = _vision(lines=[line])
    app, _ = _fake_visual_app(monkeypatch, {"nativeVisualText"}, base)

    observed = app.read(view="image", visual="always")

    (item,) = observed.visual.elements
    assert item.source == observed.visual.source == "macOSVision"
    assert item.confidence == confidence
    assert item.frame_id == "frame"
    assert item.center == (8, 6)


@pytest.mark.parametrize("confidence", [-0.1, 1.01, True, "1", float("nan")])
def test_vision_confidence_schema_rejects_invalid_numbers(confidence):
    with pytest.raises(ValueError):
        _vision(lines=[_line(confidence=confidence)])


@pytest.mark.parametrize(
    ("status", "reason", "lines", "expected"),
    [
        ("unavailable", "recognition exceeded budget", [], "recognition exceeded budget"),
        ("complete", "", [], "no text"),
        ("partial", "", [_line()], "no additional"),
    ],
)
@pytest.mark.parametrize("source", ["macOSVision", "windowsOCR"])
def test_empty_visual_indexes_distinguish_timeout_no_text_and_covered_text(
    monkeypatch, status, reason, lines, expected, source,
):
    base = _vision(status, reason=reason, lines=lines, tree='0 window "W"\n1 button "Cargo"', source=source)
    app, _ = _fake_visual_app(monkeypatch, {"nativeVisualText"}, base)

    observed = app.read(view="both", visual="always")

    assert observed.visual.source == source
    assert observed.visual.elements == ()
    assert observed.visual.truncated is (status == "partial")
    assert expected in observed.visual.detail.lower()
    assert observed.screenshot is not None


def test_unavailable_is_not_a_native_ocr_provider():
    with pytest.raises(ValueError):
        _vision(source="unavailable")


@pytest.mark.parametrize("supported", [False, True])
def test_vision_confidence_requires_consumer_and_driver_support(monkeypatch, supported):
    from computer_use.protocol.execution import decode_capture_request

    target = Binding("session", "app", "window", "surface")
    monkeypatch.setattr(transport_module, "decode_binding", lambda value: target)
    monkeypatch.setattr(transport_module, "capture_metadata", lambda image: {"width": 10, "height": 10})
    capabilities = {"nativeVisualText"}
    if supported:
        capabilities.add("nativeVisualTextConfidence")
    connection, port = _port(capabilities)
    connection.platform = "macos"

    async def run():
        await port.capture("operation", target, 2048, 1000)
        with visual_text_scope(True):
            await port.capture("operation", target, 2048, 1000)

    asyncio.run(run())
    plain, recognized = map(decode_capture_request, connection.sent)
    assert "visualTextConfidence" not in plain
    assert ("visualTextConfidence" in recognized) is supported


@pytest.mark.parametrize("window", [7, None])
@pytest.mark.parametrize("view", ["both", "image"])
def test_macos_auto_reads_one_observation_and_keeps_canvas_text(monkeypatch, view, window):
    # Frame controls and their help can be verbose even with no exposed body.
    tree = '0 window "Canvas"\n' + "\n".join(
        f'{i} button "Window management control {i}"' for i in range(1, 5)
    )
    base = _vision(lines=[_line()], tree=tree) if view == "both" else lazy_observation(
        CapturedTextDocument(""), screenshot=b"source-png"
    )
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"}, base)
    app._controller.transport.platform = "macos"

    observed = app.read(view=view, window=window, visual="auto")

    assert views == [view]
    if view == "both":
        assert [item.label for item in observed.visual.elements] == ["Cargo"]
        assert app._visual_window == window
    else:
        assert observed.visual is None


@pytest.mark.parametrize("tree_wants_text", [None, False, True])
@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_capture_uses_only_the_current_tree_to_request_ocr(monkeypatch, tree_wants_text, platform):
    from types import SimpleNamespace

    from computer_use.interaction.read.acquisition.components.support import collect_component

    tree = None if tree_wants_text is None else SimpleNamespace(
        capture=SimpleNamespace(visual_text_needed=lambda: tree_wants_text)
    )
    target = Binding("session", "app", "window", "surface")
    monkeypatch.setattr(transport_module, "decode_binding", lambda value: target)
    monkeypatch.setattr(transport_module, "capture_metadata", lambda image: {"width": 10, "height": 10})
    connection, port = _port({"nativeCapture", "nativeVisualText"})
    connection.platform = platform

    async def capture():
        return await port.capture("operation", target, 2048, 1000)

    async def run():
        with visual_text_scope(None):  # automatic decision at pixel collection
            await collect_component(port, "image", capture, captured_tree=tree)
        await capture()

    asyncio.run(run())
    assert connection.sent[0].get("visualText", False) is (tree_wants_text is not False)
    assert "visualText" not in connection.sent[1]


def test_automatic_coverage_removes_ocr_from_registered_image_and_bytes_alias(monkeypatch):
    from computer_use.client.images import image_label, image_metadata, register_image

    base = _vision(lines=[_line()], tree='0 window "Board"\n1 button "Cargo"')
    png = base.source_screenshot
    register_image(png, {"kind": "window", "selector": "Board", "windows": (7,)})
    alias = bytes(png)
    assert "Cargo" in image_label(alias)
    app, _ = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"}, base)
    app._controller.transport.platform = "macos"

    observed = app.read(view="both", window=7, visual="auto")

    assert observed.visual is None
    assert "visualText" not in capture_metadata(png)
    for image in (png, alias):
        assert image_metadata(image) is capture_metadata(png)
        assert "Cargo" not in image_label(image)


@pytest.mark.parametrize("cancelled", [False, True])
def test_connection_reader_does_not_retain_or_reuse_its_startup_observation(cancelled):
    import gc
    import weakref

    from computer_use.native.connection import Connection
    from computer_use.session.capture_options import (
        prepare_visual_observation,
        visual_text_requested,
        window_visual_text,
    )

    async def run():
        connection = Connection(lambda: None)
        gate = asyncio.Event()
        held = _vision(lines=[_line()])
        retained = weakref.ref(held)

        def finish(_value, state=held):
            return state

        async def listener():
            await gate.wait()
            return visual_text_requested(), prepare_visual_observation(None)

        try:
            with visual_text_scope(None, prepare=finish), window_visual_text(None):
                # First-use startup launches connection readers in this same
                # context. They outlive the capture, including cancellation.
                reader = connection._track(listener())
                assert visual_text_requested()
                assert prepare_visual_observation(None) is held
                if cancelled:
                    raise asyncio.CancelledError
        except asyncio.CancelledError:
            assert cancelled
        del held, finish
        gc.collect()
        assert retained() is None
        gate.set()
        assert await reader == (False, None)

    asyncio.run(run())
