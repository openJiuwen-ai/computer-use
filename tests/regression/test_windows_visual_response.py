# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recover post-input evidence without changing an exact window's input scope."""

import io
from types import SimpleNamespace

import pytest
from computer_use.interaction.read.views.windows_content import WindowsWindowSource
from computer_use.native.queries import write_result_observation
from computer_use.protocol.directory import decode_directory
from computer_use.protocol.png import PNG
from PIL import Image, ImageDraw


def test_detached_document_adds_current_text_even_if_old_pixels_are_not_blank(monkeypatch):
    from compat_application_fixtures import directory, surface

    item = dict(surface("a"), detachedDocument=True)
    raw = dict(directory(item, surface("b")), platform="windows")
    raw["provider"]["status"] = "available"
    detached, ordinary = decode_directory(raw)["surfaces"]
    monkeypatch.setattr("computer_use.protocol.captures.capture_metadata", lambda _: {})
    capture = SimpleNamespace(image=object())
    assert not WindowsWindowSource.supplement_visual_result(capture, detached)
    with write_result_observation():
        assert WindowsWindowSource.supplement_visual_result(capture, detached)
        assert not WindowsWindowSource.supplement_visual_result(capture, ordinary)


@pytest.mark.parametrize("fallback", [True, False])
@pytest.mark.parametrize("blank", [True, False])
def test_only_incomplete_blank_result_pixels_need_local_uia(monkeypatch, fallback, blank):
    content = Image.new("RGB", (640, 380), "white")
    draw = ImageDraw.Draw(content)
    draw.rectangle((0, 0, 639, 35), "gray")
    if not blank:
        draw.rectangle((160, 112, 418, 205), "purple")
    stream = io.BytesIO()
    content.save(stream, format="PNG")
    capture = SimpleNamespace(image=PNG(stream.getvalue()))
    monkeypatch.setattr(
        "computer_use.protocol.captures.capture_metadata",
        lambda _: {"stopReasons": ["compositor unavailable"] if fallback else []},
    )
    source = WindowsWindowSource
    assert not source.supplement_visual_result(capture, {})
    with write_result_observation():
        assert source.supplement_visual_result(capture, {}) == (fallback and blank)
        assert source.supplement_visual_result(None, {})
        assert not source.supplement_visual_result(SimpleNamespace(image=PNG(b"invalid")), {})
    assert bytes(capture.image) == stream.getvalue()


def test_strict_postwrite_reports_owned_window_without_exposing_its_content():
    parent = {"window": "form", "parentState": "none", "parent": None}
    other = {"window": "other", "parentState": "none", "parent": None, "title": "unrelated"}
    popup = {"window": "popup", "parentState": "known", "parent": "form", "title": "private"}
    notice = WindowsWindowSource.owned_window_notice
    assert not notice("form", [parent, other])
    assert not notice("form", [parent, {**popup, "parentState": "unknown"}])
    assert not notice("form", [other, popup])
    assert not notice("form", [parent, {**popup, "parent": "other"}])
    assert not notice(None, [parent, popup])
    message = notice("form", [parent, other, popup])
    assert "owned window" in message and "private" not in message and "unrelated" not in message
