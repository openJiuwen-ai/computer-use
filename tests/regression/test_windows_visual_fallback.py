# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An unavailable window image leaves Windows desktop pixels usable."""

import asyncio
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.diagnostics import local_failure
from computer_use.interaction.query.instances.scope import adopt, member_target
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.images.fixed import FixedWindowImagePipeline
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.window_parts import WindowPart
from computer_use.protocol.png import PNG
from computer_use.session.capture_options import visual_text_requested, visual_text_scope
from computer_use.session.observation_data import observation_data
from PIL import Image

from .test_compat_d34_read_contracts import directory, setup, window


@pytest.mark.parametrize(("platform", "view"), [("windows", "both"), ("macos", "both"), ("windows", "tree")])
def test_failed_window_capture_delivers_independent_desktop_pixels(platform, view):
    member = window("A")
    catalog = {**directory(member), "platform": platform}
    controller, ui, state = setup(catalog)
    controller.port.connection.platform = platform
    adopt(controller, ui, catalog)
    ui._anchor = member["window"]
    pipeline = InterfaceReadPipeline(controller)
    pipeline.windows.member = AsyncMock(
        return_value=WindowPart(
            member_target(state, member),
            gaps=(ObservationGap("image", "observation_unavailable", "window geometry unavailable"),),
        )
    )
    with Image.new("RGB", (20, 10), "white") as bitmap, BytesIO() as output:
        bitmap.save(output, format="PNG")
        screenshot = PNG(output.getvalue())
    desktop = {
        "canvas": {"width": 20, "height": 10},
        "frontmost": None,
        "windows": [],
        "omittedWindows": 0,
        "displays": [{"name": "Display", "rect": {"x": 0, "y": 0, "width": 20, "height": 10}, "captured": True}],
    }
    captured = {
        "desktopRef": "desktop-capture",
        "observation": desktop,
        "screenshot": screenshot,
        "document": DisplayDocument.join((DisplayText("desktop", (desktop,)),)),
    }
    controller.desktop_reader.read = AsyncMock(return_value=captured)

    observation = asyncio.run(pipeline.collect_resolved(ui, view, False, None, catalog, None, None, None))

    if platform == "windows" and view == "both":
        controller.desktop_reader.read.assert_awaited_once()
        assert observation.source_screenshot is screenshot
        with Image.open(BytesIO(observation.screenshot)) as frame, Image.open(BytesIO(screenshot)) as original:
            assert frame.size == (original.width + 64, original.height + 38)
            assert frame.crop((0, 0, *original.size)).tobytes() == original.convert("RGBA").tobytes()
        assert "Screenshot: desktop 84x48" in observation.text
        assert "Screenshot: unavailable." not in observation.text
        assert "window geometry unavailable" in observation.text
        assert controller.desktop.target(coordinates=True) == "desktop-capture"
        controller.desktop.check_coordinates(9, 4)
        assert ui._image is None
        assert state.input_context is None
        coverage = observation_data(observation)["window_coverage"][0]
        assert "image" in coverage["missing"] and "image" not in coverage["captured"]
    else:
        controller.desktop_reader.read.assert_not_awaited()
        assert observation.screenshot is None


def test_isolated_tree_timeout_captures_the_member_image_in_the_current_worker(monkeypatch):
    member = window("A")
    catalog = {**directory(member), "platform": "windows"}
    controller, ui, _ = setup(catalog)
    controller.port.connection.capabilities = ("nativeReadIsolation",)
    worker = 1

    async def timeout(*args, **kwargs):
        nonlocal worker
        worker += 1
        raise local_failure("the blocked provider worker exited", "execution_failed")

    async def capture(self, target):
        assert visual_text_requested()
        return SimpleNamespace(image=f"capture-worker-{worker}", gap=None)

    controller.reader.reader.read = AsyncMock(side_effect=timeout)
    monkeypatch.setattr(FixedWindowImagePipeline, "arun", capture)

    with visual_text_scope(None):
        part = asyncio.run(InterfaceReadPipeline(controller).windows.member(ui, member, "both", component_budget_ms=2000))

    assert not visual_text_requested()
    assert part.image == "capture-worker-2"
    assert part.tree is None
    assert part.gaps == (ObservationGap("tree", "execution_failed", "the blocked provider worker exited"),)


@pytest.mark.parametrize(
    ("owner", "name", "focus", "content", "invoke", "expected"),
    [
        ("Button", "", False, True, False, False),
        ("TabItem", "", False, True, False, False),
        ("Group", "", False, False, False, True),
        ("Group", "", False, True, False, True),
        ("Button", "Poster text", False, True, False, True),
        ("Button", "", True, True, False, True),
        ("Button", "", None, True, False, True),
        ("Button", "", False, True, True, True),
    ],
)
def test_windows_auto_distinguishes_passive_icons_from_independent_images(
    native_read, owner, name, focus, content, invoke, expected,
):
    from regression.accessibility.test_compound_caption_delivery import uia_node
    from regression.test_migrated_read_projection import uia_relation
    from regression.test_migrated_read_provider_facts import observation, open_capture, property_row, provider_value

    raw = observation("windows")
    root = raw["nodes"][0]
    root["properties"].append(uia_relation("RawViewChildren", ["owner", "one", "two", "three"]))
    picture = uia_node(
        "picture", "Image", name, (2, 2, 24, 24), "owner", [],
        IsControlElement=content, IsContentElement=content,
        **({} if focus is None else {"IsKeyboardFocusable": focus}),
    )
    actions = [{"name": "Invoke.Invoke"}] if invoke else []
    picture["properties"].append(property_row("toolkit", "actions", provider_value(actions), read={"complete": True}))
    raw["nodes"].extend([
        uia_node("owner", owner, "Open items", (1, 1, 60, 30), "root", ["picture"]),
        picture,
        *(uia_node(token, "Text", token, (80, y, 50, 20), "root", [])
          for token, y in zip(("one", "two", "three"), (0, 20, 40), strict=True)),
    ])
    capture = open_capture(native_read, raw)
    assert capture.visual_text_needed() is expected
    assert capture.node_view("picture")["role"] == "image"


@pytest.mark.parametrize(
    ("owner", "picture", "title", "expected"),
    [
        ("Window", (24, 9, 30, 30), "Preview", False),
        ("Window", (24, 9, 30, 30), "Other", True),
        ("Window", (24, 9, 420, 600), "Preview", True),
        ("Window", (24, 480, 30, 30), "Preview", True),
        ("Button", (0, 0, 24, 24), "Preview", False),
        ("Button", (1, 0, 24, 24), "Preview", True),
        ("TabItem", (0, -1, 24, 24), "Preview", True),
        ("Button", (0, 0, 0, 24), "Preview", True),
    ],
)
def test_windows_auto_requires_positive_icon_geometry(native_read, owner, picture, title, expected):
    from regression.accessibility.test_compound_caption_delivery import uia_node
    from regression.test_migrated_read_projection import uia_relation
    from regression.test_migrated_read_provider_facts import observation, open_capture

    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["owner", "one", "two", "three"]))
    owner_box = (0, 0, 480, 798) if owner == "Window" else (0, 0, 24, 24)
    children = ["picture", "title"] if owner == "Window" else ["picture"]
    raw["nodes"].extend([
        uia_node("owner", owner, "Preview", owner_box, "root", children),
        uia_node(
            "picture", "Image", "", picture, "owner", [],
            IsControlElement=False, IsContentElement=False, IsKeyboardFocusable=False,
        ),
        *(uia_node(token, "Text", token, (80, y, 50, 20), "root", [])
          for token, y in zip(("one", "two", "three"), (80, 100, 120), strict=True)),
    ])
    if owner == "Window":
        raw["nodes"].append(uia_node("title", "Text", title, (72, 12, 54, 24), "owner", []))
    assert open_capture(native_read, raw).visual_text_needed() is expected


@pytest.mark.parametrize(
    ("role", "name", "body", "expected"),
    [
        ("Pane", "Chrome Legacy Window", "File Edit", True),
        ("Pane", "Preview", "Chrome Legacy Window", False),
        ("Text", "Chrome Legacy Window", "File Edit", False),
        ("Group", "Chrome Legacy Window", "File Edit", False),
        ("Pane", "About Chrome Legacy Window", "File Edit", False),
        ("Pane", "Preview", "File Edit", False),
    ],
)
def test_windows_auto_recognizes_the_provider_pane_independently_of_document_text(
    native_read, role, name, body, expected,
):
    from regression.accessibility.test_compound_caption_delivery import uia_node
    from regression.test_migrated_read_projection import uia_relation
    from regression.test_migrated_read_provider_facts import observation, open_capture

    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["document", "panel"]))
    raw["nodes"].extend([
        uia_node("document", "Document", "", (1, 1, 50, 20), "root", [], **{"Text.DocumentRange": body}),
        uia_node("panel", role, name, (1, 21, 500, 400), "root", []),
    ])

    assert open_capture(native_read, raw).visual_text_needed() is expected
