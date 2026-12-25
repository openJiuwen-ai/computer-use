# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""MCP output geometry and subsequent input share the actual delivered PNG space."""

import base64
import random
import unittest
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

import pytest
from computer_use.client.computer import computer_for_controller
from computer_use.client.execution import execution_scope
from computer_use.client.factory import session_controller
from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.client.images import image_delivery_epoch, image_delivery_required, register_image
from computer_use.errors import ComputerUseError
from computer_use.identity import Record, freeze
from computer_use.interaction.query.instances.scope import adopt, member_target
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.window_parts import WindowPart
from computer_use.native.contracts import HostPolicy
from computer_use.native.transport import ConnectionPort
from computer_use.protocol.captures import capture_metadata, decode_capture
from computer_use.protocol.png import PNG, png_size
from computer_use.session import images as images_state
from computer_use.session.desktop_store import DesktopImageAccess, DesktopStore
from computer_use.session.events import observation_completed, register_observation_delivery
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.observation import (
    CapturedTextDocument,
    lazy_observation,
    observation_document,
    observation_screenshot,
)
from computer_use.visual.model import VisualIndex
from computer_use.visual.point_preview import render_point_preview
from computer_use.visual.rulers import render_screenshot
from computer_use_mcp.image_delivery import prepare_image, project_document
from computer_use_mcp.runtime import Runtime
from PIL import Image

from regression.compatibility.global_input_fixtures import PrimitiveConnection
from regression.test_compat_d34_read_contracts import directory, setup, window


def encoded_image(size, *, noise_seed=None):
    pixels = (Image.new("RGB", size, "white") if noise_seed is None else
              Image.frombytes("RGB", size, random.Random(noise_seed).randbytes(3 * size[0] * size[1])))
    with pixels as image:
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return PNG(buffer.getvalue())


def desktop_document(size, *, captured=True):
    width, height = size
    value = {
        "canvas": {"width": width, "height": height},
        "frontmost": {"name": "Fixture", "selector": "fixture"},
        "displays": [
            {
                "name": "Display",
                "rect": {"x": 0, "y": 0, "width": width, "height": height},
                "captured": captured,
                "error": None if captured else "capture unavailable",
            }
        ],
        "windows": [
            {
                "app": "Fixture",
                "title": "Target document",
                "selector": "fixture",
                "rect": {"x": 814, "y": 150, "width": 800, "height": 600},
            }
        ],
        "omittedWindows": 0,
    }
    return value, DisplayDocument.join(
        [DisplayText("desktop", (freeze(value), freeze({"fixture": 2}), freeze({"0": 7})))]
    )


@pytest.mark.parametrize(("output_size", "margins", "send_pixels"), [
    ((82, 59), (0, 0), False), ((93, 73), (2, 3), True),
])
def test_host_resizes_the_public_desktop_screenshot(tmp_path, monkeypatch, output_size, margins, send_pixels):
    source_size = (100, 80)
    source = decode_capture({
        "id": "original", "kind": "desktop", "scope": "desktop", "startedAt": 1, "completedAt": 2,
        "width": 100, "height": 80, "png": base64.b64encode(encoded_image(source_size)).decode("ascii"),
    }, "desktop")
    facts, _ = desktop_document(source_size)
    facts.update(frontmost=None, windows=[])
    connection = PrimitiveConnection(tmp_path / "wire.jsonl")
    controller = session_controller(ConnectionPort(connection, HostPolicy()))
    controller.desktop_reader.read = AsyncMock(return_value={
        "desktopRef": "original", "binding": {"session": "session"}, "screenshot": source,
        "observation": facts, "observed": {"id": "observation", "startedAt": 1, "completedAt": 2},
        "document": DisplayDocument.join((DisplayText("desktop", (freeze(facts),)),)),
    })
    monkeypatch.setattr(images_state, "_delivery_required", True)
    with computer_for_controller(controller) as computer:
        result = computer.read(view="image")
        public = result.screenshot
        public_size = (164, 118)
        assert result.screenshot_metadata.output_size == public_size
        assert result.screenshot_metadata.source_size == source_size
        assert result.screenshot_metadata.kind == "desktop"
        assert result.screenshot_metadata.mapping.content_extent == source_size
        assert png_size(public) == {"width": public_size[0], "height": public_size[1]}
        assert capture_metadata(public)["id"] == "original"
        host = ImageCoordinates(public_size, output_size, margins)
        shown = render_screenshot(public, host)
        if send_pixels:
            with Image.open(BytesIO(shown)) as visible, BytesIO() as buffer:
                visible.paste("blue", (24, 19, 28, 23))
                visible.save(buffer, format="PNG")
                shown = buffer.getvalue()
        with pytest.raises(ComputerUseError, match="not been returned"):
            computer.point((25, 20))
        images_state.image_delivered(public, host, pixels=shown if send_pixels else None)
        point = computer.point((25, 20))
        assert point.preview() == render_point_preview(shown, (25, 20))
        computer.click(target=point)
        locator = next(request for method, request in connection.requests if method == "locatePoint")
        assert locator["target"]["capture"] == "original"
        assert locator["point"] == pytest.approx({
            "x": 25 * public_size[0] / (output_size[0] - margins[0]),
            "y": 20 * public_size[1] / (output_size[1] - margins[1]),
        })
        width, height = host.delivered_point(source_size)
        computer.point((width - 0.01, height - 0.01))
        for edge in ((width, 1), (1, height), (output_size[0] - 1, 1)):
            with pytest.raises(ComputerUseError, match="ruler margin"):
                computer.point(edge)


class ImageDeliveryCoordinateTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.previous_delivery = images_state._delivery_required
        self.events, self.deliveries = [], []
        self.runtime = Runtime(self.events.append)
        self.source = Record()
        self.store = DesktopStore(DesktopImageAccess(register_image, image_delivery_epoch, image_delivery_required))
        self.runtime.task_namespace.update(
            map_point=lambda x, y: self.runtime.executor.call(self.store.map_parameters, "click", {"x": x, "y": y}),
            assert_unseen=lambda: self.runtime.executor.call(self.assert_unseen),
        )

    async def asyncTearDown(self):
        await self.runtime.close()
        for setter in (
            set_action_handler,
            set_diagnostic_handler,
            set_execution_guard,
            set_observation_handler,
            set_preview_handler,
            set_text_page_handler,
        ):
            setter(None)
        images_state._delivery_required = self.previous_delivery

    def capture(self, size=(3968, 1238), *, screenshot=True, full=False, details_document=None, ref="desktop:fixture"):
        facts, document = desktop_document(size, captured=screenshot)
        png = encoded_image(size) if screenshot else None
        state = lazy_observation(document, png, details_document=details_document)

        def publish():
            self.store.record(
                {
                    "desktopRef": ref,
                    "binding": {"session": "session"},
                    "observation": facts,
                    "screenshot": png,
                }
            )
            register_observation_delivery(state, lambda: self.deliveries.append(state))
            observation_completed(
                {
                    "source": self.source,
                    "scope": "desktop",
                    "view": "desktop",
                    "state": state,
                    "document": document,
                    "refs": [],
                    "full": full,
                }
            )
            return state

        self.runtime.task_namespace["read"] = lambda: self.runtime.executor.call(publish)
        return facts, document, state

    def assert_unseen(self):
        self.assertEqual(self.deliveries, [])
        with self.assertRaises(ComputerUseError) as failure:
            self.store.target(True)
        self.assertIn("not been returned", str(failure.exception))

    async def execute(self, code, *, reset_images=False):
        if reset_images:
            self.runtime.executor.call(images_state.reset_image_delivery)
        return await self.runtime.execute(
            {
                "code": code,
                "executionId": len(self.events) + 1,
            }
        )

    def assert_delivery(self, result, size=(2048, 657)):
        self.assertFalse(result.get("isError"), result)
        images = [base64.b64decode(block["data"]) for block in result["content"] if block["type"] == "image"]
        self.assertEqual(len(images), 1)
        self.assertEqual(png_size(images[0]), {"width": size[0], "height": size[1]})
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn(f"Screenshot: desktop {size[0]}x{size[1]}", text)
        self.assertIn(f"Image: desktop {size[0]}x{size[1]}", text)
        self.assertIn("window=7; application: computer.app(2)", text)
        self.assertNotIn("3968x1238", text)
        self.assertEqual(text.count("Desktop: full view"), 1)
        return text

    async def test_automatic_delivery_binds_a_text_image_pair_and_preserves_source_capture(self):
        facts, document, state = self.capture()
        source = state.screenshot
        original_png = memoryview(source).tobytes()
        result = await self.execute("obs = read()\nassert_unseen()")
        text = self.assert_delivery(result)
        self.assertIn('"Display" (0, 0, 1984, 619)', text)
        self.assertIn('"Target document" (407, 75, 400, 300)', text)
        self.assertEqual(self.deliveries, [state])
        # A button visually at (515, 125) returns to the source target (1030, 250),
        # rather than the failing log's doubled (2060, 500).
        self.assertEqual(self.store.map_parameters("click", {"x": 515, "y": 125}), {"x": 1030, "y": 250})
        self.store.check_coordinates(515, 125)
        self.assertIn("Screenshot: desktop 2048x657", state.text)
        self.assertEqual(png_size(state.screenshot), {"width": 2048, "height": 657})
        self.assertIs(observation_document(state), document)
        self.assertIs(observation_screenshot(state), source)
        self.assertIn("Screenshot: desktop 3968x1238", document.text)
        self.assertEqual(facts["windows"][0]["rect"]["x"], 814)
        self.assertEqual(memoryview(source).tobytes(), original_png)

    async def test_desktop_caption_example_reaches_global_input_with_image_scaling(self):
        fixture_directory = TemporaryDirectory()
        self.addCleanup(fixture_directory.cleanup)
        connection = PrimitiveConnection(Path(fixture_directory.name) / "wire.jsonl")
        self.addAsyncCleanup(connection.aclose)
        with execution_scope(self.runtime.executor):
            controller = session_controller(ConnectionPort(connection, HostPolicy()))
            computer = computer_for_controller(controller)
        self.store = controller.desktop
        self.runtime.task_namespace["computer"] = computer
        self.capture()
        result = await self.execute("obs = read()")
        image = next(block for block in result["content"] if block["type"] == "image")
        caption = image["_meta"]["computer-use"]["caption"]
        self.assertIn("Displayed pixels from top-left (x right, y down).", caption)
        self.assertIn("Image point: p = computer.point((x, y))", caption)
        self.assertIn("Global click: computer.click(target=p)", caption)
        self.assertNotIn("coordinate target=Computer", caption)
        # Follow the code actually delivered beside the PNG. The native stub
        # maps capture pixels to a display with origin (-300, 40).
        point_example = next(
            line.removeprefix("Image point: ") for line in caption.splitlines() if line.startswith("Image point: ")
        )
        click_example = next(
            line.removeprefix("Global click: ") for line in caption.splitlines() if line.startswith("Global click: ")
        )
        for point in ((1137, 323), (100, 50)):
            connection.clear_requests()
            result = await self.execute(point_example.replace("(x, y)", repr(point)) + "\n" + click_example)
            self.assertFalse(result.get("isError"), result)
            self.assertEqual(
                [method for method, _ in connection.requests], ["locatePoint", "begin", "execute", "finish"]
            )
            self.assertEqual(connection.requests[0][1]["point"], {"x": point[0] * 2, "y": point[1] * 2})
            parameters = connection.requests[1][1]["intent"]["parameters"]
            self.assertEqual((parameters["x"], parameters["y"]), (point[0] * 2 - 300, point[1] * 2 + 40))
        # Device-level input stays independent of this earlier image.
        connection.clear_requests()
        result = await self.execute("computer.click(at=(-200, -80))")
        self.assertFalse(result.get("isError"), result)
        self.assertEqual([method for method, _ in connection.requests], ["begin", "execute", "finish"])
        self.assertEqual(connection.requests[0][1]["intent"]["parameters"]["x"], -200)

    async def test_point_preview_can_accompany_an_explicit_retained_click(self):
        for platform in ("macos", "windows", "linux"):
            with self.subTest(platform=platform), TemporaryDirectory() as directory_name:
                connection = PrimitiveConnection(
                    Path(directory_name) / "wire.jsonl", platform=platform,
                    extra_capabilities=("nativeGlobalInputIntentsV1", "nativeGlobalInput:click"),
                )
                self.addAsyncCleanup(connection.aclose)
                with execution_scope(self.runtime.executor):
                    controller = session_controller(ConnectionPort(connection, HostPolicy()))
                    self.runtime.task_namespace["computer"] = computer_for_controller(controller)
                self.store = controller.desktop
                self.capture()
                self.assert_delivery(await self.execute("obs = read()"))

                result = await self.execute(
                    "p = computer.point((515, 125))\npreview_png = p.preview()\ncomputer.click(target=p)"
                )
                images = [b for b in result["content"] if b["type"] == "image"]
                self.assertEqual(len(images), 1, [b.get("text") for b in result["content"]])
                self.assertIn("3x magnified crop", images[0]["_meta"]["computer-use"]["caption"])
                self.assertEqual(png_size(base64.b64decode(images[0]["data"])), {"width": 640, "height": 351})
                self.assertEqual(base64.b64decode(images[0]["data"]), self.runtime.task_namespace["preview_png"])
                self.assertFalse(result.get("isError"), result)
                methods = [method for method, _ in connection.requests]
                self.assertEqual(methods, ["locatePoint", "begin", "execute", "finish"])
                self.assertEqual(connection.requests[0][1]["point"], {"x": 1030, "y": 250})


    async def test_point_preview_and_correction_stay_bound_to_the_original_desktop(self):
        for platform in ("macos", "windows", "linux"):
            with self.subTest(platform=platform), TemporaryDirectory() as directory_name:
                connection = PrimitiveConnection(
                    Path(directory_name) / "wire.jsonl", platform=platform,
                    extra_capabilities=("nativeGlobalInputIntentsV1", "nativeGlobalInput:click"),
                )
                self.addAsyncCleanup(connection.aclose)
                with execution_scope(self.runtime.executor):
                    controller = session_controller(ConnectionPort(connection, HostPolicy()))
                    self.runtime.task_namespace["computer"] = computer_for_controller(controller)
                self.store = controller.desktop
                self.capture()
                self.assert_delivery(await self.execute("obs = read()"))

                result = await self.execute(
                    "p = computer.point((515, 125))\npreview_png = p.preview()"
                )
                images = [b for b in result["content"] if b["type"] == "image"]
                self.assertEqual(len(images), 1, [b.get("text") for b in result["content"]])
                self.assertIn("3x magnified crop", images[0]["_meta"]["computer-use"]["caption"])
                self.assertEqual(png_size(base64.b64decode(images[0]["data"])), {"width": 640, "height": 351})
                self.assertEqual(base64.b64decode(images[0]["data"]), self.runtime.task_namespace["preview_png"])
                self.assertFalse(result.get("isError"), result)
                self.assertEqual(result["_meta"]["computer-use"]["receipts"], [])
                self.assertEqual(connection.requests, [])

                self.capture((1120, 600), ref="desktop:new")
                await self.execute("new = read()")
                result = await self.execute("page = obs.read_details()\np = p.at((520, 128))\np.preview()")
                self.assertEqual(result["content"][0]["text"], self.runtime.task_namespace["page"].text)
                (detail,) = [block for block in result["content"] if block["type"] == "image"]
                self.assertIn("2048x657", detail["_meta"]["computer-use"]["caption"])
                result = await self.execute("computer.click(target=p)")
                self.assertFalse(result.get("isError"), result)
                methods = [method for method, _ in connection.requests]
                self.assertEqual(methods, ["locatePoint", "begin", "execute", "finish"])
                locator = connection.requests[0][1]
                self.assertEqual(locator["target"]["capture"], "desktop:fixture")
                self.assertEqual(locator["point"], {"x": 1040, "y": 256})

    async def test_windows_window_image_failure_delivers_a_desktop_point(self):
        member = window("A")
        catalog = {**directory(member), "platform": "windows"}
        with execution_scope(self.runtime.executor):
            controller, ui, state = setup(catalog)
            controller.port.connection.platform = "windows"
            adopt(controller, ui, catalog)
            ui._anchor = member["window"]
            computer = computer_for_controller(controller)
        pipeline = InterfaceReadPipeline(controller)
        pipeline.windows.member = AsyncMock(
            return_value=WindowPart(
                member_target(state, member),
                gaps=(ObservationGap("image", "observation_unavailable", "window capture failed"),),
            )
        )
        size = (3968, 1238)
        desktop, document = desktop_document(size)
        controller.desktop_reader.read = AsyncMock(
            return_value={
                "desktopRef": "desktop-capture",
                "binding": {"session": "session"},
                "observation": desktop,
                "screenshot": encoded_image(size),
                "document": document,
            }
        )
        points = []
        self.runtime.task_namespace.update(
            computer=computer,
            read_window=lambda: self.runtime.executor.run(
                lambda: pipeline.collect_resolved(ui, "both", False, None, catalog, None, None, None)
            ),
            retain_point=points.append,
        )

        result = await self.execute("obs = read_window()")
        text = self.assert_delivery(result)
        self.assertIn("window capture failed", text)
        image = next(block for block in result["content"] if block["type"] == "image")
        caption = image["_meta"]["computer-use"]["caption"]
        constructor = next(line for line in caption.splitlines() if line.startswith("Image point: "))
        command = constructor.removeprefix("Image point: ").replace("(x, y)", "(515, 125)")
        result = await self.execute(command + "\nretain_point(p)")
        self.assertFalse(result.get("isError"), result)
        self.assertEqual(points[0]._binding.capture, "desktop-capture")
        self.assertIsNone(points[0]._binding.surface)
        self.assertEqual(points[0]._point, (1030, 250))

    async def test_windows_point_uses_last_delivered_frame_until_buffered_capture_is_returned(self):
        fixture_directory = TemporaryDirectory()
        self.addCleanup(fixture_directory.cleanup)
        connection = PrimitiveConnection(Path(fixture_directory.name) / "wire.jsonl", platform="windows")
        self.addAsyncCleanup(connection.aclose)
        await connection.connect()
        with execution_scope(self.runtime.executor):
            controller = session_controller(ConnectionPort(connection, HostPolicy()))
            computer = computer_for_controller(controller)
        self.store = controller.desktop
        points = []
        self.runtime.task_namespace.update(computer=computer, retain_point=points.append)
        self.capture(ref="old-frame")
        self.assert_delivery(await self.execute("obs = read()"))

        # A click may collect a new screenshot for its attached observation.
        # The model still has the preceding frame throughout this tool call.
        self.capture((100, 80), ref="buffered-frame")
        result = await self.execute(
            "retain_point(computer.point((515, 125)))\nnew = read()\nretain_point(computer.point((515, 125)))"
        )
        self.assertFalse(result.get("isError"), result)
        self.assertEqual([point._binding.capture for point in points], ["old-frame", "old-frame"])
        self.assertEqual([point._point for point in points], [(1030, 250), (1030, 250)])
        result = await self.execute("retain_point(computer.point((20, 10)))")
        self.assertFalse(result.get("isError"), result)
        self.assertEqual(points[-1]._binding.capture, "buffered-frame")
        self.assertEqual(points[-1]._point, (20, 10))

    async def test_ordinary_string_operations_keep_the_actual_delivered_pixel_space(self):
        for expression in (
            "obs.text.splitlines()",
            "'\\n'.join(obs.text.splitlines())",
            "f'{obs.text}'",
            "str(obs.text)",
        ):
            with self.subTest(expression=expression):
                self.deliveries.clear()
                self.capture()
                result = await self.execute(f"obs = read()\nprint({expression})")
                self.assertFalse(result.get("isError"), result)
                images = [base64.b64decode(block["data"]) for block in result["content"] if block["type"] == "image"]
                self.assertEqual([png_size(png) for png in images], [{"width": 2048, "height": 657}])
                text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
                self.assertIn("(407, 75, 400, 300)", text)
                self.assertNotIn("(814, 150, 800, 600)", text)
                self.assertNotIn("3968x1238", text)
                self.assertEqual(self.store.map_parameters("click", {"x": 515, "y": 125}), {"x": 1030, "y": 250})

    async def test_default_desktop_details_share_the_public_image_pixel_space(self):
        _, document, state = self.capture()
        result = await self.execute("obs = read()\nprint(obs.read_details().text)")
        self.assertFalse(result.get("isError"), result)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn("Captured details (same observation)", text)
        self.assertIn("2048x657", text)
        self.assertNotIn("3968x1238", text)
        self.assertIn("(407, 75, 400, 300)", state.read_details().text)
        self.assertIn("3968x1238", document.text)

    async def test_explicit_native_details_keep_their_screen_space(self):
        details = CapturedTextDocument("AX bounds in screen points: (814, 150, 800, 600)")
        _, _, state = self.capture(details_document=details)
        result = await self.execute("obs = read()\nprint(obs.read_details().text)")
        self.assertFalse(result.get("isError"), result)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn(details.text, text)
        self.assertIn("2048x657", state.text)
        self.assertIn(details.text, state.read_details().text)

    async def test_explicit_observation_and_full_text_prints_use_delivery_geometry(self):
        for print_code in ("print(obs)", "print(obs.text)", "print(obs.text[:20])", "print(obs.text[-20:])"):
            with self.subTest(print_code=print_code):
                self.deliveries.clear()
                _, _, state = self.capture()
                result = await self.execute(f"obs = read()\n{print_code}\nassert_unseen()")
                self.assert_delivery(result)
                self.assertEqual(self.deliveries, [state])

    async def test_high_detail_screenshot_fits_the_wire_budget_and_maps_the_delivered_pixels(self):
        size = (1440, 1440)
        with patch(__name__ + ".encoded_image", return_value=encoded_image(size, noise_seed=42)):
            self.capture(size)
        result = await self.execute("state = read()\nprint_image(state.screenshot)")
        images = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual(len(images), 1, [b["text"] for b in result["content"] if b["type"] == "text"])
        self.assertFalse(result.get("isError"))
        self.assertLess(len(images[0]["data"]), 8 * 1024 * 1024)
        with Image.open(BytesIO(base64.b64decode(images[0]["data"]))) as shown:
            width, height = shown.size
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn(f"Screenshot: desktop {width}x{height}", text)
        actual = self.store.map_parameters("click", {"x": 735, "y": 602})
        self.assertAlmostEqual(actual["x"], 735 * size[0] / (width - 64))
        self.assertAlmostEqual(actual["y"], 602 * size[1] / (height - 38))
        with self.assertRaisesRegex(ComputerUseError, "ruler margin"):
            self.store.map_parameters("click", {"x": width - 1, "y": 602})

    async def test_redelivered_observation_text_matches_the_actual_png(self):
        size = (1000, 1000)
        with patch(__name__ + ".encoded_image", return_value=encoded_image(size, noise_seed=0)):
            _, _, state = self.capture(size)
        first = await self.execute("original = read()")
        self.assertFalse(first.get("isError"))
        saved = state.screenshot
        self.runtime.task_namespace["filler"] = encoded_image(size, noise_seed=1)
        result = await self.execute("print_image(filler)\nread()")
        self.assertFalse(result.get("isError"))
        _, desktop = (block for block in result["content"] if block["type"] == "image")
        frame = png_size(base64.b64decode(desktop["data"]))
        self.assertLess(frame["width"], png_size(saved)["width"])
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn(f"Screenshot: desktop {frame['width']}x{frame['height']}", text)
        self.assertIs(state.screenshot, saved)
        self.assertIn("Screenshot: desktop 1064x1038", state.text)

        marked = state.with_visual(VisualIndex(frame_id="frame", elements=()), PNG(saved))
        self.runtime.task_namespace["read_marked"] = lambda: self.runtime.executor.call(
            observation_completed,
            {"source": self.source, "scope": "desktop", "view": "desktop", "state": marked, "refs": [], "full": True},
        )
        result = await self.execute("print_image(filler)\nread_marked()")
        self.assertFalse(result.get("isError"), [b.get("text") for b in result["content"]])
        _, annotated = (block for block in result["content"] if block["type"] == "image")
        frame = png_size(base64.b64decode(annotated["data"]))
        self.assertIn(f"Screenshot: desktop {frame['width']}x{frame['height']}", result["content"][2]["text"])

    async def test_actual_rounded_png_dimensions_scale_each_axis_independently(self):
        _, document, state = self.capture((2301, 933))
        result = await self.execute("obs = read()")
        self.assert_delivery(result, (2048, 842))
        delivery = prepare_image(observation_screenshot(state))
        projected = project_document(document, delivery.coordinates)
        rect = projected.parts[0].values[0]["windows"][0]["rect"]
        self.assertAlmostEqual(rect["x"], 814 * 1984 / 2301)
        self.assertAlmostEqual(rect["y"], 150 * 804 / 933)
        self.assertNotEqual(1984 / 2301, 804 / 933)
        actual = self.store.map_parameters("click", {"x": rect["x"], "y": rect["y"]})
        self.assertAlmostEqual(actual["x"], 814)
        self.assertAlmostEqual(actual["y"], 150)
        self.assertEqual(document.parts[0].values[0]["canvas"]["width"], 2301)

    async def test_text_only_read_has_no_projection_or_image_authority(self):
        _, _, state = self.capture(screenshot=False)
        result = await self.execute("obs = read()\nprint(obs.text)")
        self.assertFalse(result.get("isError"), result)
        self.assertEqual([block["type"] for block in result["content"]], ["text"])
        self.assertIn("Screenshot: unavailable", result["content"][0]["text"])
        self.assertIn('"Target document" (814, 150, 800, 600)', result["content"][0]["text"])
        self.assertEqual(self.deliveries, [state])
        with self.assertRaises(ComputerUseError):
            self.store.target(True)

    async def test_crop_and_delivery_epoch_cannot_authorize_an_unseen_source(self):
        _, _, state = self.capture()
        await self.execute("obs = read()")
        with Image.open(BytesIO(state.screenshot)) as image, image.crop((800, 150, 1220, 800)) as crop:
            buffer = BytesIO()
            crop.save(buffer, format="PNG")
        self.runtime.task_namespace["crop"] = buffer.getvalue()
        result = await self.execute("print_image(crop)", reset_images=True)
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn("source unknown", text)
        self.assertNotIn("Image point", text)
        with self.assertRaises(ComputerUseError):
            self.store.map_parameters("click", {"x": 515, "y": 125})
        # Printing the known source also does not grant authority inside that call.
        result = await self.execute("print_image(obs.screenshot)\nmap_point(515, 125)")
        self.assertTrue(result.get("isError"), result)
        self.assertIn("not been returned", result["content"][-1]["text"])
        self.assertEqual(self.store.map_parameters("click", {"x": 515, "y": 125}), {"x": 1030, "y": 250})

    async def test_saved_public_text_and_png_describe_the_same_presentation(self):
        _, document, state = self.capture()
        file = StringIO()
        png_file = BytesIO()
        self.runtime.task_namespace.update(file=file, png_file=png_file)
        result = await self.execute("obs = read()\nprint(obs.text, file=file)\npng_file.write(obs.screenshot)")
        self.assert_delivery(result)
        self.assertIn("2048x657", file.getvalue())
        self.assertIn("2048x657", state.text)
        self.assertEqual(png_size(png_file.getvalue()), {"width": 2048, "height": 657})
        self.assertIn("3968x1238", document.text)
        self.assertEqual(png_size(observation_screenshot(state)), {"width": 3968, "height": 1238})

    async def test_retained_presentation_keeps_its_own_source_after_a_different_resize(self):
        _, _, first = self.capture()
        first_source = observation_screenshot(first)
        await self.execute("old = read()")
        first_png, first_text = first.screenshot, str(first.text)
        first_delivery = self.runtime.presentation_images.prepared(first_png)[1]
        _, _, second = self.capture()
        with patch(
            "computer_use_mcp.runtime.prepare_image", side_effect=lambda png: prepare_image(png, max_dimension=1024)
        ):
            await self.execute("new = read()")
        self.assertEqual(png_size(second.screenshot), {"width": 1024, "height": 337})
        self.assertIsNot(first_source, observation_screenshot(second))
        self.assertIs(first.screenshot, first_png)
        self.assertEqual(str(first.text), first_text)
        # Both exact public PNG and its explicit bytes conversion re-emit the
        # original pair; neither aliases the later observation or resizes again.
        with patch("computer_use_mcp.runtime.prepare_image", side_effect=AssertionError("unexpected re-encoding")):
            result = await self.execute(
                "print(f'{old.text}')\nprint_image(bytes(old.screenshot))\nprint_image(old.screenshot)"
            )
        text = self.assert_delivery(result)
        self.assertNotIn("1024x337", text)
        self.assertIs(self.runtime.presentation_images.prepared(bytes(first_png))[1], first_delivery)
        self.assertIs(first_delivery.source, first_source)

    async def test_equal_pixels_from_an_unrelated_buffer_do_not_inherit_presentation_authority(self):
        _, _, state = self.capture()
        await self.execute("obs = read()")
        for copy in (PNG(memoryview(state.screenshot).tobytes()), memoryview(state.screenshot).tobytes()):
            self.runtime.task_namespace["copy"] = copy
            result = await self.execute("print_image(copy)", reset_images=True)
            self.assertFalse(result.get("isError"), result)
            text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
            self.assertIn("source unknown", text)
            with self.assertRaisesRegex(ComputerUseError, "not been returned"):
                self.store.map_parameters("click", {"x": 515, "y": 125})
        await self.execute("print_image(bytes(obs.screenshot))")
        self.assertEqual(self.store.map_parameters("click", {"x": 515, "y": 125}), {"x": 1030, "y": 250})

    async def test_mutated_presentation_cannot_reuse_original_capture_authority(self):
        self.capture()
        self.runtime.task_namespace["replacement"] = encoded_image((100, 80))
        await self.execute("obs = read()\nsaved = bytes(obs.screenshot)")
        result = await self.execute("obs.screenshot[:] = replacement\nprint_image(obs.screenshot)", reset_images=True)
        self.assertFalse(result.get("isError"), result)
        images = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual(
            [png_size(base64.b64decode(block["data"])) for block in images], [{"width": 100, "height": 80}]
        )
        self.assertIn("source unknown", images[0]["_meta"]["computer-use"]["caption"])
        with self.assertRaisesRegex(ComputerUseError, "not been returned"):
            self.store.map_parameters("click", {"x": 515, "y": 125})
        # The earlier immutable bytes still denote the exact original view.
        await self.execute("print_image(saved)")
        self.assertEqual(self.store.map_parameters("click", {"x": 515, "y": 125}), {"x": 1030, "y": 250})

    async def test_explicit_image_before_text_keeps_one_matching_delivery(self):
        self.capture()
        result = await self.execute("obs = read()\nprint_image(obs.screenshot)\nprint(obs.text)")
        self.assert_delivery(result)
        # Caption/observation now precede the image, rather than printing an
        # explicit image first and an automatic copy after its text.
        self.assertEqual([block["type"] for block in result["content"]], ["text", "text", "image"])

    async def test_only_the_latest_buffered_capture_commits_its_observation_context(self):
        _, _, first = self.capture()
        self.runtime.task_namespace["first_read"] = self.runtime.task_namespace["read"]
        _, _, second = self.capture()
        result = await self.execute("old = first_read()\nobs = read()\nassert_unseen()")
        self.assert_delivery(result)
        self.assertEqual(len(self.deliveries), 1)
        self.assertIs(self.deliveries[0], second)
        self.assertIsNot(self.deliveries[0], first)

    async def test_mutating_png_bytes_cannot_reuse_a_prepared_output(self):
        self.runtime.task_namespace.update(png=encoded_image((4096, 1278)), replacement=encoded_image((100, 80)))
        result = await self.execute("print_image(png)\npng[:] = replacement\nprint_image(png)")
        self.assertFalse(result.get("isError"), result)
        sizes = [png_size(base64.b64decode(block["data"])) for block in result["content"] if block["type"] == "image"]
        self.assertEqual(sizes, [{"width": 2048, "height": 639}, {"width": 100, "height": 80}])

    async def test_a_mutated_source_cannot_acknowledge_its_unprinted_replacement(self):
        original, replacement = encoded_image((20, 20)), encoded_image((30, 30))
        deliveries = []

        def register_replacement():
            register_image(
                original, {"kind": "window", "selector": "fixture", "delivered": lambda: deliveries.append(True)}
            )

        register_image(original, {"kind": "window", "selector": "fixture"})
        self.runtime.task_namespace.update(
            png=original,
            replacement=replacement,
            register_replacement=lambda: self.runtime.executor.call(register_replacement),
        )
        result = await self.execute("print_image(png)\npng[:] = replacement\nregister_replacement()")
        self.assertFalse(result.get("isError"), result)
        images = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual([png_size(base64.b64decode(block["data"])) for block in images], [{"width": 84, "height": 58}])
        self.assertEqual(deliveries, [])
        self.assertIn("source unknown", images[0]["_meta"]["computer-use"]["caption"])

    async def test_explicit_desktop_full_keeps_its_captured_view_before_a_later_default_read(self):
        _, _, first = self.capture(full=True)
        self.runtime.task_namespace["first_read"] = self.runtime.task_namespace["read"]
        _, _, second = self.capture((100, 80))
        result = await self.execute("old = first_read()\nobs = read()\nassert_unseen()")
        self.assertFalse(result.get("isError"), result)
        images = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual(
            [png_size(base64.b64decode(block["data"])) for block in images],
            [{"width": 2048, "height": 657}, {"width": 164, "height": 118}],
        )
        self.assertEqual(self.deliveries, [first, second])

    async def test_explicit_desktop_print_keeps_its_captured_view_before_a_later_default_read(self):
        _, _, first = self.capture()
        self.runtime.task_namespace["first_read"] = self.runtime.task_namespace["read"]
        _, _, second = self.capture((100, 80))
        result = await self.execute("old = first_read()\nprint(old)\nobs = read()\nassert_unseen()")
        self.assertFalse(result.get("isError"), result)
        self.assertEqual(sum(block["type"] == "image" for block in result["content"]), 2)
        self.assertEqual(self.deliveries, [first, second])


class DeliveryProjectionTests(unittest.TestCase):
    def test_projection_preserves_nested_structure_and_non_image_geometry(self):
        _, desktop = desktop_document((4096, 1278))
        source = DisplayDocument.join(["Window screen bounds: (814, 150, 800, 600)", desktop.indented()])
        projected = project_document(source, prepare_image(encoded_image((4096, 1278))).coordinates)
        self.assertIn("Window screen bounds: (814, 150, 800, 600)", projected.text)
        self.assertIn("Screenshot: desktop 2048x639", projected.text)
        self.assertIn("Screenshot: desktop 4096x1278", source.text)

    def test_projection_rejects_a_different_source_canvas(self):
        _, document = desktop_document((4096, 1278))
        coordinates = prepare_image(encoded_image((2301, 933))).coordinates
        with self.assertRaisesRegex(ValueError, "does not belong"):
            project_document(document, coordinates)


def test_uncompressed_image_that_fits_after_lossless_encoding_keeps_all_pixels():
    buffer = BytesIO()
    with Image.new("RGB", (1536, 1536), "orange") as image:
        image.save(buffer, format="PNG", compress_level=0)
    png = PNG(buffer.getvalue())

    delivery = prepare_image(png)

    assert delivery.source is png
    assert delivery.coordinates.delivered_size == (1536, 1536)
    assert len(base64.b64encode(delivery.png)) < 8 * 1024 * 1024 - 256 * 1024
    with Image.open(BytesIO(delivery.png)) as fitted:
        assert fitted.getpixel((120, 373))[:3] == (255, 165, 0)


def test_incompressible_image_fits_base64_budget_and_keeps_actual_inverse():
    from random import Random

    size = (1536, 1536)
    buffer = BytesIO()
    with Image.frombytes("RGBA", size, Random(3).randbytes(4 * size[0] * size[1])) as image:
        image.save(buffer, format="PNG", compress_level=0)
    png = PNG(buffer.getvalue())

    delivery = prepare_image(png)

    assert delivery.source is png
    assert len(base64.b64encode(delivery.png)) < 8 * 1024 * 1024 - 256 * 1024
    with Image.open(BytesIO(delivery.png)) as fitted:
        assert delivery.coordinates.delivered_size == fitted.size
        assert fitted.width == fitted.height < size[0]
        assert delivery.coordinates.delivered_point((768, 768)) == (fitted.width / 2, fitted.height / 2)


def test_raw_image_delivery_validates_crc_without_roundtripping_through_base64():
    png = encoded_image((12, 8))
    with patch("base64.b64encode", side_effect=AssertionError("PNG validation must not encode wire data")):
        assert prepare_image(png).png == png
        png[-1] ^= 1
        with unittest.TestCase().assertRaisesRegex(ValueError, "corrupt PNG"):
            prepare_image(png)


def test_opaque_overlay_keeps_the_raw_pixel_grid_when_dropping_unused_alpha_suffices():
    from random import Random

    from computer_use.visual.model import VisualElement, VisualIndex
    from computer_use.visual.render import render_marks
    from computer_use_mcp import image_delivery

    size = (256, 256)
    buffer = BytesIO()
    with Image.frombytes("RGB", size, Random(3).randbytes(3 * size[0] * size[1])) as image:
        image.save(buffer, format="PNG")
    png = PNG(buffer.getvalue())
    item = VisualElement(ref=1, label="Cargo", rect=(50, 100, 70, 12), frame_id="window")
    index = VisualIndex(frame_id="window", elements=(item,))
    marked = render_marks(png, index)
    limit = 201000
    assert len(png) < limit < len(marked)

    with patch.object(image_delivery, "_MAX_PNG_BYTES", limit):
        delivery = prepare_image(png, marked=marked, visual=index)
        plain = prepare_image(png)

    assert delivery.coordinates == plain.coordinates
    assert len(delivery.png) <= limit
    with Image.open(BytesIO(delivery.png)) as result, Image.open(BytesIO(marked)) as original:
        assert result.convert("RGBA").tobytes() == original.convert("RGBA").tobytes()


def test_resized_numbered_view_cannot_exceed_delivery_budget_with_a_large_profile():
    from random import Random

    from computer_use.visual.model import VisualElement, VisualIndex
    from computer_use.visual.render import render_marks
    from computer_use_mcp import image_delivery

    size = (256, 256)
    output = BytesIO()
    with Image.frombytes("RGBA", size, Random(6).randbytes(4 * size[0] * size[1])) as image:
        image.save(output, format="PNG", icc_profile=Random(16).randbytes(65000))
    png = PNG(output.getvalue())
    item = VisualElement(ref=1, label="Cargo", rect=(50, 100, 70, 12), frame_id="window")
    index = VisualIndex(frame_id="window", elements=(item,))
    marked = render_marks(png, index)
    with patch.object(image_delivery, "_MAX_PNG_BYTES", 201000):
        delivery = prepare_image(png, marked=marked, visual=index)

    assert len(delivery.png) <= 201000
    with Image.open(BytesIO(delivery.png)) as result:
        assert result.size == delivery.coordinates.delivered_size
        assert result.mode == "RGBA"
        assert result.getextrema()[3][0] < 255


def test_numbered_image_preserves_a_nearby_label_already_named_by_accessibility():
    from computer_use.protocol.captures import decode_capture
    from computer_use.visual.index import build_visual_index
    from computer_use.visual.render import render_marks

    source = decode_capture(
        {
            "id": "window", "kind": "window", "scope": "surface", "width": 240, "height": 180,
            "startedAt": 1, "completedAt": 2, "png": base64.b64encode(encoded_image((240, 180))).decode("ascii"),
            "visualText": {
                "source": "macOSVision", "status": "complete", "truncated": False, "language": "en",
                "lines": [
                    {"text": "Tools", "rect": {"x": 80, "y": 54, "width": 70, "height": 24}},
                    {"text": "Export", "rect": {"x": 80, "y": 90, "width": 70, "height": 22}},
                ],
            },
        },
        "window", "surface",
    )
    index = build_visual_index(source, tree_text='1 button "Tools"')
    assert [item.label for item in index.elements] == ["Export"]
    marked = render_marks(source, index)
    fitted = prepare_image(source, max_dimension=120, marked=marked, visual=index)
    assert fitted.annotations == ("Export",)
    assert fitted.coordinates.delivered_size == (120, 90)
    for png, scale in ((marked, 1), (fitted.png, 2)):
        with Image.open(BytesIO(png)) as image:
            body = image.crop((80 // scale, 54 // scale, 150 // scale, 78 // scale)).convert("RGB")
            assert body.getextrema() == ((255, 255),) * 3
            assert image.getpixel((80 // scale, 90 // scale))[:3] == (255, 47, 179)


def test_resampling_does_not_hold_the_decoded_rgb_source_and_its_rgba_copy():
    import weakref

    from computer_use.visual.model import VisualElement, VisualIndex
    from computer_use.visual.render import render_marks

    source = encoded_image((240, 180))
    item = VisualElement(ref=1, label="Export", rect=(80, 90, 70, 22), frame_id="window")
    index = VisualIndex(frame_id="window", elements=(item,))
    original_open, original_resize = Image.open, Image.Image.resize
    decoded, duplicated = [], []

    def observe_open(*args, **kwargs):
        opened = original_open(*args, **kwargs)
        decoded.append(weakref.ref(opened))
        return opened

    def observe_resize(image, *args, **kwargs):
        if decoded and image.size == (240, 180) and image.mode == "RGBA":
            original = decoded[-1]()
            if original is not None and original is not image:
                try:
                    original.getpixel((0, 0))
                except ValueError:  # The decoded image was already closed.
                    pass
                else:
                    duplicated.append(original.mode)
        return original_resize(image, *args, **kwargs)

    with patch.object(Image, "open", new=observe_open), patch.object(Image.Image, "resize", new=observe_resize):
        fitted = prepare_image(source, max_dimension=120)
        marked = render_marks(source, index, coordinates=fitted.coordinates)

    assert png_size(marked) == png_size(fitted.png) == {"width": 120, "height": 90}
    assert duplicated == []
