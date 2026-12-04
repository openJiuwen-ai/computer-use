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


def test_unsupported_platform_auto_image_stays_without_visual_table(monkeypatch):
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture"})

    observation = app.read(view="image", visual="auto")

    # Unsupported drivers never pay for a second OCR capture.
    assert views == ["image"]
    assert observation.visual is None
    assert app._visual is None


def test_unsupported_platform_always_image_reports_empty_table(monkeypatch):
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture"})

    observation = app.read(view="image", visual="always")

    assert views == ["image"]
    assert observation.visual is not None
    assert app._visual is not None


def _capture_with_ocr(tree_text):
    output = BytesIO()
    Image.new("RGB", (40, 20), "white").save(output, format="PNG")
    png = decode_capture(
        {
            "id": "frame",
            "kind": "window",
            "scope": "scope",
            "startedAt": 0.0,
            "completedAt": 1.0,
            "width": 40,
            "height": 20,
            "png": base64.b64encode(output.getvalue()).decode(),
            "visualText": {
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

    observation = app.read(view="both", visual="auto")

    # Document text means the both-capture stays off-like (no OCR).
    assert views == ["tree", "both"]
    assert observation.visual is None


def test_auto_visual_keeps_ocr_evidence_for_an_unnamed_surface(monkeypatch):
    tree = '0 window "WPS"\n1 文本 (clickable) 源数据.xlsx'
    base, png = _capture_with_ocr(tree)
    app, views = _fake_visual_app(monkeypatch, {"nativeCapture", "nativeVisualText"}, base)

    observation = app.read(view="both", visual="auto")

    assert views == ["tree", "both"]
    assert observation.visual is not None
    assert [element.label for element in observation.visual.elements] == ["Hidden"]
    # OCR was the reason this read attached references; the recognized text is
    # part of the evidence for the surface that has no names.
    assert capture_metadata(png)["visualText"]["status"] == "complete"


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
    assert "currently Windows" in observation.visual.detail
    assert observation.get("marked") is None
